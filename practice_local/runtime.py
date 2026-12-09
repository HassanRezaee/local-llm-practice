"""Managed Ollama process and fixed-loopback JSON client. No cloud fallback."""
from __future__ import annotations
import http.client
import json
import os
import re
import shutil
import socket
import subprocess
import threading
import time
from pathlib import Path
from .catalog import MODELS, PROMPTS, SYSTEM
from .device import available_disk_bytes, model_directory

HOST = "127.0.0.1"
PORT = 11435
MAX_REPLY = 2_000_000
MAX_CHARS = 6000

class RuntimeUnavailable(Exception):
    pass

class InvalidRequest(Exception):
    pass


def validate_chat(data):
    if not isinstance(data, dict) or set(data) != {"model", "messages", "acknowledged"}:
        raise InvalidRequest("Invalid chat request.")
    model, messages = data["model"], data["messages"]
    if not isinstance(model, str) or model not in MODELS:
        raise InvalidRequest("Choose one of the supported local models.")
    if data["acknowledged"] is not True:
        raise InvalidRequest("Confirm that your text contains no client information.")
    if not isinstance(messages, list) or not 1 <= len(messages) <= 11 or len(messages) % 2 != 1:
        raise InvalidRequest("Start a new conversation before continuing.")
    total = 0
    clean = []
    for i, item in enumerate(messages):
        expected = "user" if i % 2 == 0 else "assistant"
        if not isinstance(item, dict) or set(item) != {"role", "content"} or item["role"] != expected:
            raise InvalidRequest("Invalid message sequence.")
        content = item["content"]
        if not isinstance(content, str) or not content.strip() or len(content) > 4000:
            raise InvalidRequest("A message is empty or too long.")
        total += len(content)
        clean.append({"role": expected, "content": content})
    if total > MAX_CHARS:
        raise InvalidRequest("Conversation is too long. Start a new chat to continue.")
    return model, clean


def eligible_models(response):
    """Allow exact tags with a local GGUF manifest; exclude remote aliases."""
    if not isinstance(response, dict) or not isinstance(response.get("models"), list):
        raise RuntimeUnavailable("Unexpected model-list response.")
    result = []
    for row in response["models"]:
        if not isinstance(row, dict):
            continue
        name = row.get("name")
        if not isinstance(name, str) or name not in MODELS or row.get("model", name) != name:
            continue
        if row.get("remote_model") or row.get("remote_host") or row.get("cloud"):
            continue
        size, digest, details = row.get("size"), row.get("digest"), row.get("details")
        if type(size) is not int or size < 1_000_000 or not isinstance(digest, str) or not re.fullmatch(r"[a-fA-F0-9]{64}", digest):
            continue
        if not isinstance(details, dict) or details.get("format") != "gguf":
            continue
        result.append(name)
    return sorted(set(result))


class OllamaClient:
    def __init__(self, port=PORT):
        self.port = port

    def request(self, method, path, payload=None, timeout=8):
        # HTTPConnection cannot follow redirects and does not use proxy environment variables.
        if (method, path) not in {("GET", "/api/version"), ("GET", "/api/tags"), ("POST", "/api/chat")}:
            raise RuntimeUnavailable("Unsupported runtime endpoint.")
        conn = http.client.HTTPConnection(HOST, self.port, timeout=timeout)
        try:
            conn.request(method, path, body=None if payload is None else json.dumps(payload).encode(), headers={"Content-Type": "application/json", "Connection": "close"})
            response = conn.getresponse()
            if response.status != 200:
                raise RuntimeUnavailable("The local runtime could not complete the request.")
            raw = response.read(MAX_REPLY + 1)
            if len(raw) > MAX_REPLY:
                raise RuntimeUnavailable("The local runtime returned too much data.")
            result = json.loads(raw)
            if not isinstance(result, dict) or "error" in result:
                raise RuntimeUnavailable("The local runtime returned an invalid response.")
            return result
        except (OSError, ValueError, http.client.HTTPException) as exc:
            raise RuntimeUnavailable("Cannot communicate with the local Ollama runtime.") from exc
        finally:
            conn.close()

    def models(self):
        return eligible_models(self.request("GET", "/api/tags"))

    def chat(self, model, messages):
        if model not in self.models():
            raise InvalidRequest("This model is not installed as an eligible local model. See Setup.")
        payload = {"model": model, "messages": [{"role": "system", "content": SYSTEM}, *messages],
                   "stream": False, "think": False, "keep_alive": 0,
                   "options": {"num_ctx": 4096, "num_predict": 384, "temperature": 0.2}}
        result = self.request("POST", "/api/chat", payload, timeout=240)
        message = result.get("message")
        if result.get("done") is not True or not isinstance(message, dict) or message.get("role") != "assistant" or message.get("tool_calls"):
            raise RuntimeUnavailable("The model returned an incomplete or unsupported response.")
        text = message.get("content")
        if not isinstance(text, str) or not text.strip() or len(text) > 4000:
            raise RuntimeUnavailable("The model did not return a usable text response.")
        timing = {k: result[k] for k in ("total_duration", "eval_count", "eval_duration", "load_duration") if type(result.get(k)) is int and result[k] >= 0}
        return {"text": text.strip(), "demo": False, "truncated": result.get("done_reason") == "length", "timing": timing}


def find_ollama():
    candidate = shutil.which("ollama")
    if candidate:
        return candidate
    for path in (Path("/Applications/Ollama.app/Contents/Resources/ollama"), Path.home() / "AppData/Local/Programs/Ollama/ollama.exe"):
        if path.is_file():
            return str(path)
    raise RuntimeUnavailable("Ollama was not found. Install it from ollama.com/download and reopen your terminal.")


def port_is_free(port):
    # Detect a listener rather than attempting a second bind, which can fail
    # transiently on platforms with TIME_WAIT sockets after an earlier pull.
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        try:
            return sock.connect_ex((HOST, port)) != 0
        except OSError:
            return False


class ManagedOllama:
    """Own a separate server; fail closed unless startup confirms cloud disabled."""
    def __init__(self, port=PORT):
        self.port = port
        self.client = OllamaClient(port)
        self.process = None
        self.cloud_disabled = threading.Event()
        self.env = {**os.environ, "OLLAMA_HOST": f"{HOST}:{port}", "OLLAMA_NO_CLOUD": "1",
                    "OLLAMA_DEBUG": "0", "OLLAMA_ORIGINS": "", "OLLAMA_KV_CACHE_SIZE": "0"}
        # Restrict the local-only interaction even on machines with a proxy configured.
        self.env["NO_PROXY"] = "127.0.0.1,localhost"
        self.env["no_proxy"] = "127.0.0.1,localhost"

    def _read_startup(self):
        # Never retain or emit runtime logs. Only observe the documented startup marker.
        assert self.process is not None and self.process.stdout is not None
        for line in self.process.stdout:
            if "ollama cloud disabled: true" in line.lower():
                self.cloud_disabled.set()

    def __enter__(self):
        if not port_is_free(self.port):
            raise RuntimeUnavailable(f"Port {self.port} is already in use. Close the other Practice Local session; no existing server will be reused.")
        self.exe = find_ollama()
        try:
            self.process = subprocess.Popen([self.exe, "serve"], env=self.env, stdin=subprocess.DEVNULL,
                                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                            text=True, encoding="utf-8", errors="replace")
            threading.Thread(target=self._read_startup, daemon=True).start()
            deadline = time.monotonic() + 30
            while time.monotonic() < deadline:
                if self.process.poll() is not None:
                    raise RuntimeUnavailable("Ollama could not start. Check installation and port availability.")
                if self.cloud_disabled.is_set():
                    try:
                        self.client.request("GET", "/api/version", timeout=1)
                        self.assert_ready()
                        return self
                    except RuntimeUnavailable:
                        pass
                time.sleep(0.2)
            raise RuntimeUnavailable("Could not verify Ollama's local-only startup marker. Update Ollama and try again. No prompts were sent.")
        except BaseException:
            self.close()
            raise

    def assert_ready(self):
        if self.process is None or self.process.poll() is not None or not self.cloud_disabled.is_set():
            raise RuntimeUnavailable("The managed local-only runtime is no longer available.")

    def status(self):
        self.assert_ready()
        return {"demo": False, "ready": True, "models": self.client.models(), "cloud_disabled_marker": True}

    def chat(self, model, messages):
        self.assert_ready()
        return self.client.chat(model, messages)

    def pull(self, model):
        self.assert_ready()
        if model not in MODELS:
            raise InvalidRequest("Unsupported model.")
        if model in self.client.models():
            return False  # Reuse the model store; do not download a second copy.
        free = available_disk_bytes(model_directory())
        required = int(MODELS[model]["free_gb"] * 1_000_000_000)
        if free is not None and free < required:
            raise InvalidRequest(f"Only {free / 1e9:.1f} GB free on the model drive. This guide requires {required / 1e9:.0f} GB before downloading {model}. Free space first.")
        # This is the only explicit network-requiring operation exposed by our CLI.
        subprocess.run([self.exe, "pull", model], env=self.env, check=True)
        if model not in self.client.models():
            raise RuntimeUnavailable("Downloaded model did not pass the local-model check.")
        return True

    def close(self):
        if self.process is not None:
            if self.process.poll() is None:
                self.process.terminate()
                try:
                    self.process.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    self.process.kill()
                    self.process.wait(timeout=4)
            if self.process.stdout:
                self.process.stdout.close()

    def __exit__(self, *exc):
        self.close()


class DemoRuntime:
    """Scripted UI examples, never represented as generated model output."""
    def status(self):
        return {"demo": True, "ready": True, "models": ["qwen3:4b"], "cloud_disabled_marker": False}

    def chat(self, model, messages):
        prompt = messages[-1]["content"]
        reply = next((p["reply"] for p in PROMPTS if p["prompt"] == prompt),
                     "This is a scripted demonstration, not an AI response. Choose an example from the prompt library or follow Setup to run your own local model.")
        return {"text": reply, "demo": True, "truncated": False, "timing": {}}


class SetupRuntime:
    """Offline instructions and hardware diagnostics; cannot generate replies."""
    def status(self):
        return {"demo": False, "setup_only": True, "ready": False, "models": [], "cloud_disabled_marker": False}

    def chat(self, model, messages):
        raise RuntimeUnavailable("Setup only. Start the local model workspace to chat.")
