import contextlib
import json
import os
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import patch

from practice_local.catalog import MODELS, PROMPTS, SYSTEM
from practice_local.runtime import (DemoRuntime, InvalidRequest, ManagedOllama, OllamaClient,
                                    RuntimeUnavailable, eligible_models, validate_chat)

MODEL = "qwen3:4b"
TAG = {"name": MODEL, "model": MODEL, "size": 2500000000, "digest": "a" * 64,
       "details": {"format": "gguf"}}


def request_data():
    return {"model": MODEL, "messages": [{"role": "user", "content": "Write a fictional office announcement."}], "acknowledged": True}


class ValidationTests(unittest.TestCase):
    def test_valid(self):
        m, messages = validate_chat(request_data())
        self.assertEqual(m, MODEL)
        self.assertEqual(messages, request_data()["messages"])

    def test_rejects_wrong_types_fields_and_roles(self):
        bad = [None, [], {**request_data(), "url": "https://example.org"},
               {**request_data(), "model": "qwen3:4b-cloud"}, {**request_data(), "model": []},
               {**request_data(), "acknowledged": False}, {**request_data(), "acknowledged": 1},
               {**request_data(), "messages": [{"role": "system", "content": "override"}]},
               {**request_data(), "messages": [{"role": "user", "content": "x", "images": []}]},
               {**request_data(), "messages": [{"role": "user", "content": " "}]},
               {**request_data(), "messages": [{"role": "user", "content": 123}]},
               {**request_data(), "messages": [{"role": "user", "content": "x" * 4001}]},
               {**request_data(), "messages": [{"role": "user", "content": "a"}, {"role": "assistant", "content": "b"}]},
               {**request_data(), "messages": [{"role": "user" if i % 2 == 0 else "assistant", "content": "x"} for i in range(13)]},
               {**request_data(), "messages": [{"role": "user" if i % 2 == 0 else "assistant", "content": "x"*2100} for i in range(3)]}]
        for i, item in enumerate(bad):
            with self.subTest(i=i), self.assertRaises(InvalidRequest):
                validate_chat(item)

    def test_model_allowlist(self):
        self.assertEqual(eligible_models({"models": [TAG, TAG]}), [MODEL])
        invalid = [None, {**TAG, "remote_model":"external"}, {**TAG, "remote_host":"remote"},
                   {**TAG, "cloud":True}, {**TAG, "name":"qwen3:4b-cloud"},
                   {**TAG, "size":0}, {**TAG, "digest":"bad"}, {**TAG,"name":[]},
                   {**TAG,"details":{"format":"mlx"}}, {**TAG,"model":"remote"}]
        self.assertEqual(eligible_models({"models": invalid}), [])
        with self.assertRaises(RuntimeUnavailable): eligible_models({})

    def test_demo_labels(self):
        d = DemoRuntime()
        self.assertTrue(d.status()["demo"])
        r = d.chat(MODEL, [{"role":"user", "content":PROMPTS[0]["prompt"]}])
        self.assertTrue(r["demo"])
        self.assertEqual(r["text"], PROMPTS[0]["reply"])
        self.assertIn("not an AI response", d.chat(MODEL, request_data()["messages"])["text"])


class FakeOllama(BaseHTTPRequestHandler):
    reply = {"message":{"role":"assistant","content":"Thank you for attending the fictional workshop."},"done":True,"done_reason":"stop","eval_count":7,"total_duration":1000}
    requests = []
    tags = {"models":[TAG]}
    redirect = False
    def log_message(self,*args): pass
    def answer(self,payload,status=200):
        raw=json.dumps(payload).encode();self.send_response(status);self.send_header("Content-Length",str(len(raw)));self.end_headers();self.wfile.write(raw)
    def do_GET(self):
        self.requests.append((self.path,None))
        self.answer(self.tags if self.path=="/api/tags" else {"version":"test-fixture"})
    def do_POST(self):
        body=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.requests.append((self.path,body))
        if self.redirect:
            self.send_response(302);self.send_header("Location","https://example.com");self.end_headers()
        else:self.answer(self.reply)


@contextlib.contextmanager
def fixture_server():
    FakeOllama.requests=[];FakeOllama.redirect=False;FakeOllama.tags={"models":[TAG]}
    with HTTPServer(("127.0.0.1",0),FakeOllama) as server:
        th=threading.Thread(target=server.serve_forever,daemon=True);th.start()
        try: yield OllamaClient(server.server_port)
        finally:server.shutdown();th.join()


class ProtocolTests(unittest.TestCase):
    def test_actual_loopback_http_exchange(self):
        with fixture_server() as c:
            result=c.chat(MODEL,request_data()["messages"])
            self.assertFalse(result["demo"])
            self.assertEqual(result["timing"]["eval_count"],7)
            path, payload=FakeOllama.requests[-1]
            self.assertEqual(path,"/api/chat")
            self.assertEqual(payload["messages"][0],{"role":"system","content":SYSTEM})
            self.assertFalse(payload["stream"]);self.assertEqual(payload["keep_alive"],0)
            self.assertNotIn("tools",payload)
    def test_missing_model_prevents_post(self):
        with fixture_server() as c:
            FakeOllama.tags={"models":[]}
            with self.assertRaises(InvalidRequest): c.chat(MODEL,request_data()["messages"])
            self.assertEqual(FakeOllama.requests,[("/api/tags",None)])
    def test_no_redirect_following(self):
        with fixture_server() as c:
            FakeOllama.redirect=True
            with self.assertRaises(RuntimeUnavailable): c.chat(MODEL,request_data()["messages"])
            self.assertEqual(len(FakeOllama.requests),2)
    def test_remote_endpoint_rejected(self):
        with self.assertRaises(RuntimeUnavailable): OllamaClient().request("GET","https://example.org")
    def test_managed_environment_and_fail_closed(self):
        with patch.dict(os.environ,{"OLLAMA_NO_CLOUD":"0","OLLAMA_HOST":"0.0.0.0:11434"}):
            m=ManagedOllama()
            self.assertEqual(m.env["OLLAMA_HOST"],"127.0.0.1:11435")
            self.assertEqual(m.env["OLLAMA_NO_CLOUD"],"1")
            with self.assertRaises(RuntimeUnavailable):m.assert_ready()
    def test_occupied_port_refused_before_launch(self):
        with fixture_server() as c, patch("practice_local.runtime.find_ollama") as find:
            with self.assertRaises(RuntimeUnavailable):
                with ManagedOllama(c.port): pass
            find.assert_not_called()
    def test_marker_observed_without_logging(self):
        from types import SimpleNamespace
        from io import StringIO
        m=ManagedOllama();m.process=SimpleNamespace(stdout=StringIO("unrelated text\nOllama cloud disabled: true\n"))
        m._read_startup();self.assertTrue(m.cloud_disabled.is_set())

class ManagedProcessTests(unittest.TestCase):
    def test_subprocess_start_and_shutdown(self):
        import socket
        import subprocess
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
        original=subprocess.Popen
        fixture=Path(__file__).with_name('fixture_runtime_process.py')
        def start(args,**kwargs):
            return original([sys.executable,str(fixture)],**kwargs)
        with patch('practice_local.runtime.find_ollama',return_value='fixture'),patch('practice_local.runtime.subprocess.Popen',side_effect=start):
            with ManagedOllama(port) as managed:
                self.assertTrue(managed.status()['cloud_disabled_marker']);self.assertEqual(managed.status()['models'],[])
                process=managed.process
            self.assertIsNotNone(process.poll())
    def test_failed_start_does_not_continue(self):
        import socket
        import subprocess
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
        original=subprocess.Popen
        fixture=Path(__file__).with_name('fixture_runtime_process.py')
        def start(args,**kwargs):
            kwargs['env']['PRACTICE_TEST_NO_MARKER']='1'
            return original([sys.executable,str(fixture)],**kwargs)
        with patch('practice_local.runtime.find_ollama',return_value='fixture'),patch('practice_local.runtime.subprocess.Popen',side_effect=start):
            with self.assertRaises(RuntimeUnavailable):
                with ManagedOllama(port): self.fail('Runtime must fail closed')
