"""Optional actual Chromium smoke test; requires Playwright and a Chromium executable."""
import os
import shutil
import threading
import unittest
from practice_local.server import LocalServer
from practice_local.runtime import DemoRuntime

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

@unittest.skipUnless(os.getenv("RUN_BROWSER_E2E") == "1" and sync_playwright and (os.getenv("CHROMIUM_PATH") or shutil.which("chromium")), "Set RUN_BROWSER_E2E=1 with Playwright and unrestricted local Chromium")
class BrowserTests(unittest.TestCase):
    def test_workspace(self):
        with LocalServer(0,DemoRuntime()) as server:
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            try:
                with sync_playwright() as p:
                    browser=p.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH") or shutil.which("chromium"),args=["--no-sandbox"])
                    page=browser.new_page(viewport={"width":1280,"height":900});requests=[];errors=[]
                    page.on("request",lambda r:requests.append(r.url));page.on("pageerror",lambda e:errors.append(str(e)))
                    page.goto(server.origin);page.get_by_text("Interface test only. Replies are scripted; no AI model is running.").wait_for()
                    page.get_by_role("button",name="Practice email",exact=True).click();self.assertTrue(page.locator("#send").is_disabled())
                    page.locator("#ack").check();page.locator("#send").click();page.get_by_text("Scripted fixture response, not model-generated.").wait_for();self.assertIn("Subject: Your inquiry",page.locator(".msg.assistant").inner_text())
                    page.get_by_role("button",name="New conversation").click();self.assertEqual(page.locator(".msg").count(),0);self.assertFalse(page.locator("#ack").is_checked())
                    page.get_by_role("button",name="Set up a model").click();page.locator("#os-win").click();self.assertIn('py -3 "$HOME\\Downloads\\local-llm-practice\\run.py" pull',page.locator("#install-command").inner_text())
                    page.locator("input[value='qwen3:1.7b']").check();self.assertIn("qwen3:1.7b",page.locator("#verify-command").inner_text())
                    page.get_by_role("button",name="Prompt ideas").click();page.get_by_role("button",name="English → French",exact=True).click();self.assertIn("Translate into natural Québec French",page.locator("#prompt").input_value())
                    page.reload();page.get_by_text("Interface test only. Replies are scripted; no AI model is running.").wait_for();self.assertEqual(page.locator(".msg").count(),0);self.assertEqual(page.locator("#prompt").input_value(),"")
                    self.assertEqual(page.evaluate("localStorage.length + sessionStorage.length"),0);page.locator('#theme').click();self.assertEqual(page.locator('html').get_attribute('data-theme'),'dark');self.assertTrue(all(url.startswith(server.origin+"/") for url in requests));self.assertEqual(errors,[])
                    page.set_viewport_size({"width":390,"height":844});self.assertEqual(page.evaluate("document.documentElement.scrollWidth"),390);browser.close()
            finally:server.shutdown();thread.join()
