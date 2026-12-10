import contextlib
import http.client
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest.mock import patch

from practice_local.performance import (PROFILES, CONTEXT_TIERS, ContextBudgetError,
                                        configure_env, estimated_tokens, plan_request)
from practice_local.runtime import OllamaClient, ManagedOllama, RuntimeUnavailable, InvalidRequest

MODEL = "qwen3:1.7b"
TAG = {"name": MODEL, "model": MODEL, "size": 1400000000, "digest": "a"*64,
       "details": {"format": "gguf", "quantization_level": "Q4_K_M"}}
MESSAGES = [{"role": "user", "content": "Draft one short sentence for a fictional workshop."}]

class PlanningTests(unittest.TestCase):
    def test_adaptive_context_and_retention(self):
        p = plan_request(MESSAGES, PROFILES["balanced"], pressure=False)
        self.assertEqual(p.context, 4096)
        self.assertEqual(p.keep_alive, 120)
        self.assertEqual(p.predict, 384)
        self.assertEqual(p.messages, MESSAGES)
        warm = plan_request(MESSAGES, PROFILES["balanced"], False, 8192)
        self.assertEqual(warm.context, 8192)
        for pressure in (True, None):
            self.assertEqual(plan_request(MESSAGES, PROFILES["balanced"], pressure).keep_alive, 0)
        self.assertEqual(plan_request(MESSAGES, PROFILES["legacy"]).context, 12288)
        self.assertEqual(plan_request(MESSAGES, PROFILES["low-memory"], True).context, 2048)

    def test_long_context_preserves_latest_and_drops_complete_pairs(self):
        messages = [{"role": "user", "content": "x"*10000},
                    {"role": "assistant", "content": "y"*10000},
                    {"role": "user", "content": "Éléments de rédaction " * 400}]
        p = plan_request(messages, PROFILES["balanced"], False)
        self.assertIn(p.context, CONTEXT_TIERS)
        self.assertEqual(p.messages[-1], messages[-1])
        self.assertEqual(p.omitted_turns, 1)
        self.assertEqual(p.messages, messages[2:])
        self.assertGreater(p.context, 4096)
        self.assertLessEqual(p.estimated_prompt_tokens + p.predict, p.context)
        with self.assertRaises(ContextBudgetError):
            plan_request([{"role": "user", "content": "é"*18000}], PROFILES["balanced"], False)

    def test_profile_environment_isolated_and_disk_cache_disabled(self):
        original = {"OLLAMA_NUM_PARALLEL": "99", "OLLAMA_KV_CACHE_TYPE": "q4_0",
                    "OLLAMA_KV_CACHE_SIZE": "9000", "OLLAMA_FLASH_ATTENTION": "0"}
        env = configure_env(original, PROFILES["balanced"])
        self.assertEqual(env["OLLAMA_NUM_PARALLEL"], "1")
        self.assertEqual(env["OLLAMA_MAX_LOADED_MODELS"], "1")
        self.assertEqual(env["OLLAMA_KV_CACHE_TYPE"], "q8_0")
        self.assertEqual(env["OLLAMA_FLASH_ATTENTION"], "1")
        self.assertEqual(env["OLLAMA_KV_CACHE_SIZE"], "0")
        self.assertEqual(original["OLLAMA_NUM_PARALLEL"], "99")
        runtime = ManagedOllama(profile="balanced")
        self.assertEqual(runtime.env["OLLAMA_HOST"], "127.0.0.1:11435")
        self.assertEqual(runtime.env["OLLAMA_NO_CLOUD"], "1")

class StreamFixture(BaseHTTPRequestHandler):
    events = []
    posts = []
    resident = []
    redirect = False
    def log_message(self, *args):
        pass
    def send_bytes(self, data, content_type="application/json"):
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)
    def do_GET(self):
        rows = [TAG] if self.path == "/api/tags" else type(self).resident
        self.send_bytes(json.dumps({"models": rows}).encode())
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        type(self).posts.append((self.path, body))
        if type(self).redirect:
            self.send_response(302)
            self.send_header("Location", "https://example.invalid/")
            self.end_headers()
            return
        if self.path == "/api/generate":
            type(self).resident = []
            self.send_bytes(b'{"done":true,"done_reason":"unload"}')
        else:
            data = b"".join((json.dumps(e, ensure_ascii=False)+"\n").encode() if isinstance(e, dict) else e
                            for e in type(self).events)
            self.send_bytes(data, "application/x-ndjson")

@contextlib.contextmanager
def stream_server(events, resident=None, redirect=False):
    StreamFixture.events = events
    StreamFixture.resident = [] if resident is None else resident
    StreamFixture.posts = []
    StreamFixture.redirect = redirect
    with HTTPServer(("127.0.0.1", 0), StreamFixture) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield OllamaClient(server.server_port, "balanced")
        finally:
            server.shutdown()
            thread.join()

def delta(text):
    return {"message": {"role": "assistant", "content": text}, "done": False}

def done():
    return {"message": {"role": "assistant", "content": ""}, "done": True,
            "done_reason": "stop", "eval_count": 5, "eval_duration": 250000000,
            "prompt_eval_count": 45, "prompt_eval_duration": 50000000}

class StreamProtocolTests(unittest.TestCase):
    @patch("practice_local.runtime.memory_snapshot", return_value={"pressure": False})
    def test_stream_and_timings(self, _):
        with stream_server([delta("Bonjour "), delta("à tous."), done()]) as client:
            chunks, plans = [], []
            result = client.chat_stream(MODEL, MESSAGES, chunks.append, on_plan=plans.append)
            self.assertEqual(chunks, ["Bonjour ", "à tous."])
            self.assertEqual(result["text"], "Bonjour à tous.")
            self.assertEqual(result["timing"]["tokens_per_second"], 20)
            self.assertIsNotNone(result["timing"]["first_token_ms"])
            self.assertEqual(result["timing"]["prompt_eval_count"], 45)
            self.assertEqual(plans[0]["context_tokens"], 4096)
            request = StreamFixture.posts[0][1]
            self.assertTrue(request["stream"])
            self.assertFalse(request["think"])
            self.assertFalse(request["truncate"])
            self.assertFalse(request["shift"])
            self.assertEqual(request["keep_alive"], 120)
            self.assertEqual(request["options"]["num_predict"], 384)

    def test_missing_done_error_tool_call_and_redirect(self):
        for events, redirect in [
            ([delta("Partial")], False),
            ([delta("Partial"), {"error": "internal"}], False),
            ([b"not json\n"], False),
            ([{"message":{"role":"assistant","content":"text","tool_calls":[{}]},"done":True}], False),
            ([], True),
        ]:
            with self.subTest(events=events, redirect=redirect), stream_server(events, redirect=redirect) as client:
                with self.assertRaises(RuntimeUnavailable):
                    client.chat_stream(MODEL, MESSAGES, lambda _: None)

    def test_unload_own_resident_allowlisted_model(self):
        with stream_server([], resident=[{**TAG}]) as client:
            self.assertEqual(client.free_memory(), [MODEL])
            self.assertEqual(StreamFixture.posts, [("/api/generate", {"model":MODEL,"keep_alive":0,"stream":False})])
            self.assertEqual(client.retained_until, 0.0)

    def test_cloud_model_never_posts(self):
        with stream_server([]) as client:
            with self.assertRaises(InvalidRequest):
                client.chat_stream("remote-model", MESSAGES, lambda _: None)
            self.assertEqual(StreamFixture.posts, [])
