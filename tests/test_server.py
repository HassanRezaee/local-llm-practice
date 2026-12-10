import http.client
import json
import threading
import unittest
from practice_local.runtime import DemoRuntime, RuntimeUnavailable
from practice_local.server import LocalServer
from practice_local.catalog import PROMPTS


class ServerTests(unittest.TestCase):
    def setUp(self):
        self.server=LocalServer(0,DemoRuntime()); self.thread=threading.Thread(target=self.server.serve_forever,daemon=True); self.thread.start()
        self.headers={"Origin":self.server.origin,"X-Practice-Token":self.server.token,"Content-Type":"application/json"}
        self.payload={"model":"qwen3:4b","messages":[{"role":"user","content":PROMPTS[0]["prompt"]}]}
    def tearDown(self):
        self.server.shutdown();self.server.server_close();self.thread.join()
    def request(self,method,path,body=None,headers=None):
        c=http.client.HTTPConnection("127.0.0.1",self.server.server_port,timeout=5)
        try:
            c.request(method,path,body=body,headers=headers or {});r=c.getresponse();return r.status,dict(r.getheaders()),r.read()
        finally:c.close()
    def post(self,payload=None,headers=None):
        return self.request("POST","/api/chat",json.dumps(self.payload if payload is None else payload),self.headers if headers is None else headers)
    def test_assets_and_headers(self):
        for p in ("/","/app.js","/styles.css","/icon.svg","/oneclick.png","/til-wordmark.png","/setup.js","/history.js","/workspace.js","/remy-avatar.png"):
            status,h,b=self.request("GET",p);self.assertEqual(status,200);self.assertEqual(h["Cache-Control"],"no-store");self.assertIn("connect-src 'self'",h["Content-Security-Policy"]);self.assertNotIn("Access-Control-Allow-Origin",h)
        self.assertEqual(self.request("GET","/../../README.md")[0],404)
        self.assertEqual(self.request("GET","/api/status?x=1")[0],404)
    def test_status_and_chat(self):
        s,h,b=self.request("GET","/api/status");d=json.loads(b);self.assertEqual(s,200);self.assertTrue(d["demo"]);self.assertEqual(d["token"],self.server.token);self.assertNotIn("reply",d["prompts"][0]);s,h,b=self.post();self.assertEqual(s,200);self.assertTrue(json.loads(b)["demo"]);self.assertEqual(json.loads(b)["text"],PROMPTS[0]["reply"])
    def test_origin_host_token_checks(self):
        for h in [{**self.headers,"Origin":"https://example.com"},{**self.headers,"Host":"evil.example"},{**self.headers,"X-Practice-Token":"wrong"},{**self.headers,"Sec-Fetch-Site":"cross-site"},{}]:
            self.assertEqual(self.post(headers=h)[0],403)
        self.assertEqual(self.request("GET","/api/status",headers={"Host":"evil.example"})[0],403)
        self.assertEqual(self.request("OPTIONS","/api/chat")[0],403)
    def test_unexpected_field_and_cloud_rejection(self):
        self.assertEqual(self.post({**self.payload,"acknowledged":False})[0],400)
        self.assertEqual(self.post({**self.payload,"model":"cloud-model"})[0],400)
    def test_invalid_body(self):
        self.assertEqual(self.request("POST","/api/chat","{",self.headers)[0],400)
        self.assertEqual(self.request("POST","/api/chat","{}",{**self.headers,"Content-Type":"text/plain"})[0],415)
        self.assertEqual(self.request("POST","/api/chat","x"*250001,self.headers)[0],413)
    def test_busy_reject(self):
        with self.server.generation:
            self.assertEqual(self.post()[0],429)
    def test_runtime_failure_no_fallback(self):
        class Broken(DemoRuntime):
            def chat(self,*a): raise RuntimeUnavailable("Local runtime unavailable.")
        self.server.runtime=Broken();s,h,b=self.post();self.assertEqual(s,503);self.assertNotIn("text",json.loads(b))

    def test_context_and_selected_model_metadata(self):
        self.server.preferred_model = "qwen3:1.7b"
        code, _, raw = self.request("GET", "/api/status")
        payload = json.loads(raw)
        self.assertEqual(code, 200)
        self.assertEqual(payload["preferred_model"], "qwen3:1.7b")
        self.assertEqual(payload["context"], {"max_messages": 11, "max_chars": 30000, "max_message_chars": 18000, "max_input_chars": 12000})
        self.assertIn("free_bytes", payload["device"])

    def test_followup_passes_prior_exchange_to_runtime(self):
        recorded=[]
        class Recording(DemoRuntime):
            def chat(self, model, messages):
                recorded.append(messages)
                return super().chat(model, messages)
        self.server.runtime=Recording()
        history=[{"role":"user","content":"Draft a fictional workshop invitation."}, {"role":"assistant","content":"You are invited to a fictional workshop."}, {"role":"user","content":"Make it shorter."}]
        code, _, _=self.post({**self.payload,"messages":history})
        self.assertEqual(code,200)
        self.assertEqual(recorded,[history])

    def test_long_prompt_without_checkbox(self):
        code, _, _ = self.post({"model":"qwen3:4b","messages":[{"role":"user","content":"texte " * 1800}]})
        self.assertEqual(code, 200)

    def test_reference_extraction_rejects_invalid_data(self):
        code, _, raw = self.request("POST","/api/references/extract",json.dumps({"pdf":"aGVsbG8="}),self.headers)
        self.assertEqual(code, 422)
        self.assertIn("error",json.loads(raw))
        self.assertEqual(self.request("POST","/api/references/extract","{}",{"Origin":"https://example.com","Content-Type":"application/json"})[0],403)

    def test_streaming_route_and_release_are_same_origin(self):
        class Streaming(DemoRuntime):
            def chat_stream(self, model, messages, on_delta, on_plan=None):
                on_plan({"context_tokens":4096,"omitted_turns":0})
                on_delta("Bonjour ")
                on_delta("à tous.")
                return {"text":"Bonjour à tous.","demo":True,"truncated":False,
                        "timing":{"first_token_ms":10},"inference":{"context_tokens":4096}}
            def free_memory(self):
                return ["qwen3:4b"]
        self.server.runtime=Streaming()
        status, headers, raw = self.request("POST","/api/chat/stream",json.dumps(self.payload),self.headers)
        self.assertEqual(status,200)
        self.assertIn("application/x-ndjson",headers["Content-Type"])
        self.assertEqual(headers["Cache-Control"],"no-store")
        events=[json.loads(line) for line in raw.splitlines()]
        self.assertEqual([e["type"] for e in events],["plan","delta","delta","done"])
        self.assertEqual(events[-1]["result"]["text"],"Bonjour à tous.")
        for path,body in [("/api/chat/stream",json.dumps(self.payload)),("/api/memory/release","{}")]:
            self.assertEqual(self.request("POST",path,body,{**self.headers,"Origin":"https://example.invalid"})[0],403)
            self.assertEqual(self.request("POST",path,body,{**self.headers,"X-Practice-Token":"wrong"})[0],403)
            with self.server.generation:
                self.assertEqual(self.request("POST",path,body,self.headers)[0],429)
        self.assertEqual(self.request("POST","/api/memory/release",'{"model":"remote"}',self.headers)[0],400)
        status,_,raw=self.request("POST","/api/memory/release","{}",self.headers)
        self.assertEqual(status,200)
        self.assertEqual(json.loads(raw)["unloaded"],["qwen3:4b"])

    def test_partial_stream_has_error_not_completion(self):
        class Broken(DemoRuntime):
            def chat_stream(self, model, messages, on_delta, on_plan=None):
                on_delta("Partial fictional reply")
                raise RuntimeUnavailable("Synthetic interruption")
        self.server.runtime=Broken()
        status,_,raw=self.request("POST","/api/chat/stream",json.dumps(self.payload),self.headers)
        self.assertEqual(status,200)
        self.assertEqual([json.loads(line)["type"] for line in raw.splitlines()],["delta","error"])
        self.assertFalse(self.server.generation.locked())
