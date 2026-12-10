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
from .performance import PROFILES, configure_env, memory_snapshot, plan_request, ContextBudgetError

HOST = "127.0.0.1"
PORT = 11435
MAX_REPLY = 2_000_000
MAX_CHARS = 30_000
MAX_MESSAGE_CHARS = 18_000
MAX_INPUT_CHARS = 12_000
MAX_MESSAGES = 11

class RuntimeUnavailable(Exception):
    pass

class InvalidRequest(Exception):
    pass


def validate_chat(data):
    if not isinstance(data, dict) or set(data) != {"model", "messages"}:
        raise InvalidRequest("Invalid chat request.")
    model, messages = data["model"], data["messages"]
    if not isinstance(model, str) or model not in MODELS:
        raise InvalidRequest("Choose one of the supported local models.")
    if not isinstance(messages, list) or not 1 <= len(messages) <= MAX_MESSAGES or len(messages) % 2 != 1:
        raise InvalidRequest("Start a new conversation before continuing.")
    total = 0
    clean = []
    for i, item in enumerate(messages):
        expected = "user" if i % 2 == 0 else "assistant"
        if not isinstance(item, dict) or set(item) != {"role", "content"} or item["role"] != expected:
            raise InvalidRequest("Invalid message sequence.")
        content = item["content"]
        if not isinstance(content, str) or not content.strip() or len(content) > MAX_MESSAGE_CHARS:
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
    def __init__(self, port=PORT, profile='balanced'):
        self.port = port
        self.profile = PROFILES[profile]
        self.retained_model = None
        self.retained_context = 0
        self.retained_until = 0.0

    def request(self, method, path, payload=None, timeout=8):
        # HTTPConnection cannot follow redirects and does not use proxy environment variables.
        if (method, path) not in {("GET", "/api/version"), ("GET", "/api/tags"), ("GET", "/api/ps"), ("POST", "/api/chat"), ("POST", "/api/generate")}:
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

    def running_models(self):
        response = self.request("GET", "/api/ps", timeout=2)
        models = response.get("models")
        if not isinstance(models, list):
            raise RuntimeUnavailable("Unexpected running-model response.")
        return [row for row in models if isinstance(row, dict)]

    def free_memory(self):
        """Unload only models in the allowlist that are already running here."""
        installed = set(self.models())
        unloaded = []
        for row in self.running_models():
            name = row.get("name")
            if not isinstance(name, str) or name not in installed or row.get("model", name) != name:
                continue
            result = self.request("POST", "/api/generate", {"model": name, "keep_alive": 0, "stream": False}, timeout=15)
            if result.get("done") is not True or result.get("done_reason") != "unload":
                raise RuntimeUnavailable("Could not confirm the local model was unloaded.")
            unloaded.append(name)
        self.retained_model = None
        self.retained_context = 0
        self.retained_until = 0.0
        # Ollama's unloading is asynchronous; verify resident-list state, not OS RSS.
        deadline = time.monotonic() + 3
        while True:
            remaining = [r for r in self.running_models() if isinstance(r.get("name"), str) and r["name"] in installed]
            if not remaining:
                return unloaded
            if time.monotonic() >= deadline:
                raise RuntimeUnavailable("Model unload was requested but has not yet completed.")
            time.sleep(.1)

    def _payload(self, model, messages, stream, predict_override):
        model, messages = validate_chat({"model": model, "messages": messages})
        if model not in self.models():
            raise InvalidRequest("This model is not installed as an eligible local model. See Setup.")
        pressure = None if self.profile.fixed_context or not self.profile.retain else memory_snapshot()["pressure"]
        if self.profile.name == "low-memory":
            pressure = True
        retained = self.retained_context if self.retained_model == model and time.monotonic() < self.retained_until else 0
        try:
            plan = plan_request(messages, self.profile, pressure, retained, predict_override)
        except ContextBudgetError as exc:
            raise InvalidRequest(str(exc)) from None
        payload = {"model": model, "messages": [{"role": "system", "content": SYSTEM}, *plan.messages],
                   "stream": stream, "think": False, "keep_alive": plan.keep_alive,
                   "options": {"num_ctx": plan.context, "num_predict": plan.predict, "temperature": 0.2}}
        if not self.profile.fixed_context:
            payload.update(truncate=False, shift=False)
        return payload, plan

    def _result(self, model, plan, final, text, started, first):
        if final.get("done") is not True or not isinstance(text, str) or not text.strip() or len(text) > 12_000:
            raise RuntimeUnavailable("The local model did not return a complete usable text response.")
        timing = {k: final[k] for k in ("total_duration", "eval_count", "eval_duration", "load_duration",
                  "prompt_eval_count", "prompt_eval_duration", "prompt_eval_cached_count")
                  if type(final.get(k)) is int and final[k] >= 0}
        timing["wall_duration_ms"] = round((time.monotonic() - started) * 1000, 2)
        timing["first_token_ms"] = None if first is None else round((first - started) * 1000, 2)
        if timing.get("eval_duration"):
            timing["tokens_per_second"] = round(timing.get("eval_count", 0) * 1e9 / timing["eval_duration"], 3)
        if plan.keep_alive:
            self.retained_model, self.retained_context = model, plan.context
            self.retained_until = time.monotonic() + plan.keep_alive
        else:
            self.retained_model, self.retained_context, self.retained_until = None, 0, 0.0
        return {"text": text.strip(), "demo": False,
                "truncated": final.get("done_reason") == "length", "timing": timing,
                "inference": {**plan.metadata(), "profile": self.profile.name,
                              "requested_cache_precision": self.profile.cache}}

    def chat(self, model, messages, predict_override=None):
        started = time.monotonic()
        payload, plan = self._payload(model, messages, False, predict_override)
        result = self.request("POST", "/api/chat", payload, timeout=480)
        message = result.get("message")
        if not isinstance(message, dict) or message.get("role") != "assistant" or message.get("tool_calls"):
            raise RuntimeUnavailable("The model returned an incomplete or unsupported response.")
        return self._result(model, plan, result, message.get("content"), started, None)

    def chat_stream(self, model, messages, on_delta, predict_override=None, on_plan=None):
        """Bounded newline-delimited JSON from the owned local runtime."""
        started = time.monotonic()
        payload, plan = self._payload(model, messages, True, predict_override)
        if on_plan:
            on_plan(plan.metadata())
        connection = http.client.HTTPConnection(HOST, self.port, timeout=480)
        first = None
        chunks = []
        chars = size = 0
        try:
            connection.request("POST", "/api/chat", body=json.dumps(payload).encode("utf-8"),
                               headers={"Content-Type": "application/json", "Connection": "close"})
            response = connection.getresponse()
            if response.status != 200:
                raise RuntimeUnavailable("The local model could not complete the request. If the text exceeds its context, split it into shorter sections.")
            while True:
                if time.monotonic() - started > 480:
                    raise RuntimeUnavailable("The local request exceeded its time limit.")
                line = response.readline(MAX_REPLY + 1)
                if not line:
                    raise RuntimeUnavailable("Local generation ended before its completion marker.")
                size += len(line)
                if size > MAX_REPLY:
                    raise RuntimeUnavailable("The local runtime returned too much data.")
                if not line.strip():
                    continue
                event = json.loads(line)
                if not isinstance(event, dict) or "error" in event:
                    raise RuntimeUnavailable("The local model could not complete the request.")
                msg = event.get("message", {})
                if not isinstance(msg, dict) or msg.get("role", "assistant") != "assistant" or msg.get("tool_calls"):
                    raise RuntimeUnavailable("The local model returned an unsupported response.")
                delta = msg.get("content", "")
                if not isinstance(delta, str):
                    raise RuntimeUnavailable("Invalid streamed text.")
                if delta:
                    chars += len(delta)
                    if chars > 12_000:
                        raise RuntimeUnavailable("The local reply exceeded its text limit.")
                    if first is None:
                        first = time.monotonic()
                    chunks.append(delta)
                    on_delta(delta)
                if event.get("done") is True:
                    return self._result(model, plan, event, "".join(chunks), started, first)
        except (OSError, ValueError, http.client.HTTPException) as exc:
            raise RuntimeUnavailable("Local generation was interrupted. Retry the original message.") from exc
        finally:
            connection.close()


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
    def __init__(self, port=PORT, profile='balanced', monitor=True):
        self.port = port
        self.profile = PROFILES[profile]
        self.client = OllamaClient(port, profile)
        self.work_lock = threading.Lock()
        self.monitor = monitor
        self.stop_monitor = threading.Event()
        self.monitor_thread = None
        self.process = None
        self.cloud_disabled = threading.Event()
        self.env = {**os.environ, "OLLAMA_HOST": f"{HOST}:{port}", "OLLAMA_NO_CLOUD": "1",
                    "OLLAMA_DEBUG": "0", "OLLAMA_ORIGINS": "", "OLLAMA_KV_CACHE_SIZE": "0"}
        self.env = configure_env(self.env, self.profile)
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
            raise RuntimeUnavailable(f"Port {self.port} is already in use. Close the other Note session; no existing server will be reused.")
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
                        if self.monitor and self.profile.retain:
                            self.monitor_thread = threading.Thread(target=self._watch_memory, daemon=True)
                            self.monitor_thread.start()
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
        return {"demo": False, "ready": True, "models": self.client.models(), "cloud_disabled_marker": True,
                "streaming": True, "performance": {"profile": self.profile.name, "requested_cache_precision": self.profile.cache,
                    "keep_alive_seconds": self.profile.retain, "free_memory_available": True}}

    def chat(self, model, messages, predict_override=None):
        self.assert_ready()
        with self.work_lock:
            return self.client.chat(model, messages, predict_override)

    def chat_stream(self, model, messages, on_delta, predict_override=None, on_plan=None):
        self.assert_ready()
        with self.work_lock:
            return self.client.chat_stream(model, messages, on_delta, predict_override, on_plan)

    def free_memory(self):
        self.assert_ready()
        with self.work_lock:
            return self.client.free_memory()

    def _watch_memory(self):
        # Do not interrupt active generation. Only reclaim our own idle model.
        while not self.stop_monitor.wait(8):
            if time.monotonic() >= self.client.retained_until:
                continue
            if not self.work_lock.acquire(blocking=False):
                continue
            try:
                self.assert_ready()
                if memory_snapshot()["pressure"] is True:
                    self.client.free_memory()
            except RuntimeUnavailable:
                pass
            finally:
                self.work_lock.release()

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
        self.stop_monitor.set()
        if self.monitor_thread and self.monitor_thread.is_alive():
            self.monitor_thread.join(timeout=3)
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
