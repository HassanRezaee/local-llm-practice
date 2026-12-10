"""Loopback web application. No database, analytics, CDN, or prompt logging."""
from __future__ import annotations
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
import threading
from .catalog import DEFAULT_MODEL, MODELS, PROMPTS
from .device import device_info
from .runtime import InvalidRequest, RuntimeUnavailable, validate_chat, MAX_CHARS, MAX_MESSAGE_CHARS, MAX_INPUT_CHARS, MAX_MESSAGES
from .references import extract_pdf, ReferenceError, MAX_PDF_BODY

STATIC = Path(__file__).resolve().parent / "static"
MAX_BODY = 250_000
ASSETS = {"/": ("index.html", "text/html; charset=utf-8"), "/app.js": ("app.js", "text/javascript; charset=utf-8"), "/styles.css": ("styles.css", "text/css; charset=utf-8"), "/icon.svg": ("icon.svg", "image/svg+xml")}
ASSETS.update({"/oneclick.png": ("oneclick.png", "image/png"), "/til-wordmark.png": ("til-wordmark.png", "image/png"), "/setup.js": ("setup.js", "text/javascript; charset=utf-8"), "/history.js": ("history.js", "text/javascript; charset=utf-8")})
ASSETS.update({"/workspace.js": ("workspace.js", "text/javascript; charset=utf-8"), "/remy-avatar.png": ("remy-avatar.png", "image/png")})
CSP = "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'; object-src 'none'"


class LocalServer(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 12
    allow_reuse_address = os.name != "nt"

    def __init__(self, port, runtime, preferred_model=DEFAULT_MODEL):
        self.runtime = runtime
        self.preferred_model = preferred_model
        self.token = secrets.token_urlsafe(32)
        self.generation = threading.Lock()
        super().__init__(("127.0.0.1", port), Handler)
        self.host = f"127.0.0.1:{self.server_port}"
        self.origin = f"http://{self.host}"

    def handle_error(self, request, client_address):
        # Suppress request/traceback output; errors are returned in generic form.
        pass


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"

    def setup(self):
        super().setup()
        self.connection.settimeout(8)

    def log_message(self, *args):
        pass

    def _send(self, code, body, content_type):
        try:
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Security-Policy", CSP)
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(body)
        except OSError:
            pass
        self.close_connection = True

    def _json(self, code, data):
        self._send(code, json.dumps(data, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def _error(self, code, msg):
        self._json(code, {"error": msg})

    def _host_ok(self):
        return self.headers.get_all("Host", []) == [self.server.host] and self.headers.get("Sec-Fetch-Site") not in {"cross-site"}

    def do_GET(self):
        if not self._host_ok():
            return self._error(403, "Use the local address printed in your terminal.")
        if self.path in ASSETS:
            name, content_type = ASSETS[self.path]
            return self._send(200, (STATIC / name).read_bytes(), content_type)
        if self.path == "/api/status":
            try:
                status = self.server.runtime.status()
            except RuntimeUnavailable:
                status = {"demo": False, "ready": False, "models": [], "cloud_disabled_marker": False}
            return self._json(200, {**status, "token": self.server.token, "catalog": MODELS, "device": device_info(), "preferred_model": self.server.preferred_model,
                                    "project_root": str(STATIC.parents[1]), "context": {"max_messages": MAX_MESSAGES, "max_chars": MAX_CHARS, "max_message_chars": MAX_MESSAGE_CHARS, "max_input_chars": MAX_INPUT_CHARS},
                                    "prompts": [{k: v for k, v in p.items() if k != "reply"} for p in PROMPTS]})
        return self._error(404, "Not found.")

    def do_POST(self):
        if not self._host_ok() or self.headers.get_all("Origin", []) != [self.server.origin] or not secrets.compare_digest(self.headers.get("X-Practice-Token", "").encode(), self.server.token.encode()):
            return self._error(403, "Request not from this workspace.")
        if self.path not in {"/api/chat", "/api/chat/stream", "/api/memory/release", "/api/references/extract"}:
            return self._error(404, "Not found.")
        if self.headers.get("Transfer-Encoding") or self.headers.get_content_type() != "application/json":
            return self._error(415, "Expected a JSON request.")
        limit = MAX_PDF_BODY if self.path == "/api/references/extract" else MAX_BODY
        lengths = self.headers.get_all("Content-Length", [])
        if len(lengths) != 1 or not lengths[0].isdigit() or len(lengths[0]) > 8 or not 0 < int(lengths[0]) <= limit:
            return self._error(413, "Request is too large or missing a length.")
        try:
            raw = self.rfile.read(int(lengths[0]))
            if len(raw) != int(lengths[0]):
                return self._error(400, "Incomplete request.")
            data = json.loads(raw.decode("utf-8"))
            if self.path == "/api/references/extract":
                return self._json(200, {"text": extract_pdf(data)})
            if self.path == "/api/memory/release":
                if data != {}:
                    raise InvalidRequest("Expected an empty request.")
            else:
                model, messages = validate_chat(data)
        except ReferenceError as exc:
            return self._error(422, str(exc))
        except (ValueError, OSError, RecursionError):
            return self._error(400, "Invalid JSON request.")
        except InvalidRequest as exc:
            return self._error(400, str(exc))
        if not self.server.generation.acquire(blocking=False):
            return self._error(429, "A reply is already being generated. Try again when it finishes.")
        try:
            if self.path == "/api/memory/release":
                release = getattr(self.server.runtime, "free_memory", None)
                if release is None:
                    return self._error(409, "No live local model is available.")
                return self._json(200, {"unloaded": release()})
            if self.path == "/api/chat/stream":
                stream = getattr(self.server.runtime, "chat_stream", None)
                if stream is None:
                    return self._error(409, "Streaming requires a live local runtime.")
                return self._stream_chat(stream, model, messages)
            result = self.server.runtime.chat(model, messages)
            return self._json(200, result)
        except InvalidRequest as exc:
            return self._error(400, str(exc))
        except RuntimeUnavailable as exc:
            return self._error(503, str(exc))
        except Exception:
            return self._error(500, "The local request failed. No cloud service was used by this application.")
        finally:
            self.server.generation.release()

    def _stream_chat(self, stream, model, messages):
        # HTTP/1.0 close-delimited stream. Same local origin and token checks as JSON chat.
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True

        def emit(event):
            self.wfile.write((json.dumps(event, ensure_ascii=False) + "\n").encode("utf-8"))
            self.wfile.flush()

        try:
            result = stream(model, messages, lambda delta: emit({"type": "delta", "text": delta}),
                            on_plan=lambda plan: emit({"type": "plan", "inference": plan}))
            emit({"type": "done", "result": result})
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
        except (InvalidRequest, RuntimeUnavailable) as exc:
            try:
                emit({"type": "error", "error": str(exc)})
            except OSError:
                pass
        except Exception:
            try:
                emit({"type": "error", "error": "Local generation failed. Retry your message."})
            except OSError:
                pass

    def do_OPTIONS(self):
        self._error(403, "Cross-origin access is not supported.")
