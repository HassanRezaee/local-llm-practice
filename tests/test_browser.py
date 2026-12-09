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
                    page.get_by_role("button",name="Practice email",exact=True).click();self.assertFalse(page.locator("#send").is_disabled());self.assertEqual(page.locator("#ack").count(),0)
                    page.locator("#send").click();page.get_by_text("Scripted fixture response, not model-generated.").wait_for();self.assertIn("Subject: Your inquiry",page.locator(".msg.assistant").inner_text())
                    self.assertTrue(page.get_by_role("button",name="Shorten",exact=True).is_visible());self.assertEqual(page.locator(".message-meta time").count(),2);page.get_by_role("button",name="New conversation").click();self.assertEqual(page.locator(".msg").count(),0);self.assertEqual(page.locator("#history-list .history-item").count(),1)
                    page.get_by_role("button",name="Set up a model").click();page.locator("#os-win").click();self.assertIn('py -3 "$HOME\\Downloads\\local-llm-practice\\run.py" pull',page.locator("#install-command").inner_text())
                    page.locator("input[value='qwen3:1.7b']").check();self.assertIn("qwen3:1.7b",page.locator("#verify-command").inner_text())
                    page.get_by_role("button",name="Prompt ideas").click();page.get_by_role("button",name="English → French",exact=True).click();self.assertIn("Translate into natural Québec French",page.locator("#prompt").input_value())
                    page.reload();page.get_by_text("Interface test only. Replies are scripted; no AI model is running.").wait_for();self.assertEqual(page.locator(".msg").count(),0);self.assertEqual(page.locator("#prompt").input_value(),"")
                    self.assertEqual(page.evaluate("localStorage.length + sessionStorage.length"),0)
                    page.get_by_role("button",name="Settings",exact=True).click();page.locator("#remember-chats").check()
                    page.get_by_role("button",name="Chat",exact=True).click();page.locator("#prompt").fill("Fictional note " + "x"*10000);page.locator("#send").click();page.locator(".msg.assistant").wait_for()
                    page.reload();page.locator(".msg.assistant").wait_for();self.assertIn("Fictional note",page.locator(".msg.user").inner_text())
                    page.get_by_role("button",name="Rename conversation").click();page.locator("#chat-name").fill("Synthetic conversation");page.get_by_role("button",name="Save name").click();self.assertEqual(page.locator("#page-title").inner_text(),"Synthetic conversation")
                    page.get_by_role("button",name="References",exact=True).click();page.locator("#ref-title").fill("Fictional standard");page.locator("#ref-text").fill("Consentement, confidentialité et tenue de dossiers. Règle fictive de documentation.");page.get_by_role("button",name="Add reference").click()
                    page.get_by_role("button",name="Chat",exact=True).click();page.get_by_role("button",name="Review against OPQ").click();page.wait_for_function('document.querySelectorAll(".msg.assistant").length===2');self.assertIn("Fictional standard",page.locator(".source-evidence pre").last.text_content())
                    page.get_by_role("button",name="Settings",exact=True).click();page.locator("#remember-chats").uncheck();self.assertIsNone(page.evaluate("localStorage.getItem('note.workspace.v1')"))
                    page.once("dialog",lambda dialog:dialog.accept());page.get_by_role("button",name="Delete all conversation history").click();self.assertEqual(page.locator("#history-list .history-item").count(),0)
                    page.locator('#theme').click();self.assertEqual(page.locator('html').get_attribute('data-theme'),'dark');self.assertTrue(all(url.startswith(server.origin+"/") for url in requests));self.assertEqual(errors,[])
                    page.set_viewport_size({"width":390,"height":844});self.assertEqual(page.evaluate("document.documentElement.scrollWidth"),390);browser.close()
            finally:server.shutdown();thread.join()
