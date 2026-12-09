"""Subprocess fixture. Not an AI model; used only to test runtime ownership."""
import json
import os
from http.server import BaseHTTPRequestHandler, HTTPServer

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def do_GET(self):
        result={"version":"fixture"} if self.path=="/api/version" else {"models":[]}
        raw=json.dumps(result).encode()
        self.send_response(200);self.send_header("Content-Length",str(len(raw)));self.end_headers();self.wfile.write(raw)

if __name__=="__main__":
    if os.environ.get("OLLAMA_NO_CLOUD")!="1": raise SystemExit(2)
    host,port=os.environ["OLLAMA_HOST"].split(":")
    if host!="127.0.0.1": raise SystemExit(3)
    if os.environ.get("PRACTICE_TEST_NO_MARKER")=="1": raise SystemExit(4)
    with HTTPServer((host,int(port)),Handler) as httpd:
        print("Ollama cloud disabled: true",flush=True)
        httpd.serve_forever()
