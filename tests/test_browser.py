"""Optional Chromium acceptance checks; requires Playwright and local Chromium."""
import json
import os
import shutil
import threading
import unittest
from pathlib import Path

from practice_local.catalog import DEFAULT_MODEL
from practice_local.runtime import DemoRuntime, RuntimeUnavailable
from practice_local.server import LocalServer

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None


CHROMIUM = os.getenv("CHROMIUM_PATH") or shutil.which("chromium")


@unittest.skipUnless(
    os.getenv("RUN_BROWSER_E2E") == "1" and sync_playwright and CHROMIUM,
    "Set RUN_BROWSER_E2E=1 with Playwright and a local Chromium executable",
)
class BrowserTests(unittest.TestCase):
    def setUp(self):
        self.runtime = BrowserFixtureRuntime()
        self.server = LocalServer(0, self.runtime)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.playwright = sync_playwright().start()
        self.browser = self.playwright.chromium.launch(executable_path=CHROMIUM, args=["--no-sandbox"])
        self.context = self.browser.new_context(
            viewport={"width": 1440, "height": 940}, accept_downloads=True
        )
        self.context.grant_permissions(
            ["clipboard-read", "clipboard-write"], origin=self.server.origin
        )
        self.context.add_init_script(
            """window.showDirectoryPicker=async()=>({
              name:'synthetic-folder',
              getFileHandle:async name=>({createWritable:async()=>({
                write:async content=>{window.__noteFolderExport={name,content};},
                close:async()=>{}
              })})
            });"""
        )
        self.page = self.context.new_page()
        self.requests = []
        self.errors = []
        self.page.on("request", lambda request: self.requests.append(request.url))
        self.page.on("pageerror", lambda error: self.errors.append(str(error)))
        self.page.goto(self.server.origin)
        self.page.get_by_text(
            "Interface test only. Replies are scripted; no AI model is running."
        ).wait_for()

    def tearDown(self):
        self.context.close()
        self.browser.close()
        self.playwright.stop()
        self.server.shutdown()
        self.thread.join()

    def assert_local_requests_only(self):
        self.assertTrue(self.requests)
        self.assertTrue(all(url.startswith(self.server.origin + "/") for url in self.requests))
        self.assertEqual(self.errors, [])

    def test_workspace(self):
        page = self.page
        self.assertEqual(page.title(), "Note · Local writing assistant")
        self.assertTrue(page.locator(".note-brand img").evaluate("image => image.naturalWidth > 0"))
        self.assertTrue(page.locator(".oc-brand img").evaluate("image => image.naturalWidth > 0"))
        self.assertEqual(page.locator("#ack").count(), 0)

        page.get_by_role("button", name="Practice email", exact=True).click()
        self.assertFalse(page.locator("#send").is_disabled())
        page.locator("#send").click()
        page.get_by_text("Scripted fixture response, not model-generated.").wait_for()
        self.assertIn("Subject: Your inquiry", page.locator(".msg.assistant").inner_text())
        self.assertTrue(page.locator(".assistant-avatar").evaluate("image => image.naturalWidth > 0"))
        self.assertEqual(page.locator(".message-meta time").count(), 2)
        self.assertTrue(page.locator(".message-meta time").first.get_attribute("datetime"))
        self.assertEqual(page.locator(".msg button.small-copy").count(), 2)
        page.locator(".msg.assistant button.small-copy").click()
        page.get_by_text("Copied", exact=True).wait_for()

        page.locator("#model").select_option("qwen3:4b")
        page.locator("#prompt").fill("Make it shorter.")
        page.locator("#send").click()
        page.locator(".msg.assistant").nth(1).wait_for()
        self.assertEqual(self.runtime.models_used[-1], "qwen3:4b")

        page.get_by_role("button", name="New conversation").click()
        self.assertEqual(page.locator(".msg").count(), 0)
        self.assertEqual(page.locator("#history-list .history-item").count(), 1)
        page.get_by_role("button", name="Set up a model").click()
        page.locator("#os-win").click()
        self.assertIn(
            'py -3 "$HOME\\Downloads\\local-llm-practice\\run.py" pull',
            page.locator("#install-command").inner_text(),
        )
        page.locator("input[value='qwen3:1.7b']").check()
        self.assertIn("qwen3:1.7b", page.locator("#verify-command").inner_text())
        page.get_by_role("button", name="Prompt ideas").click()
        page.get_by_role("button", name="English → French", exact=True).click()
        self.assertIn("Translate into natural Québec French", page.locator("#prompt").input_value())

        page.get_by_role("button", name="Settings", exact=True).click()
        page.locator("#remember-chats").check()
        page.get_by_role("button", name="Chat", exact=True).click()
        long_prompt = "Fictional planning note " + "x" * 10_000
        page.locator("#prompt").fill(long_prompt)
        self.assertEqual(len(page.locator("#prompt").input_value()), len(long_prompt))
        page.locator("#send").click()
        page.get_by_text("Scripted fixture response, not model-generated.").last.wait_for()
        page.reload()
        page.locator(".msg.user").last.wait_for()
        self.assertEqual(page.locator(".msg.user .msg-body").last.inner_text(), long_prompt)
        self.assertIn("note.workspace.v1", page.evaluate("Object.keys(localStorage).join(',')"))

        page.get_by_role("button", name="Rename conversation").click()
        page.locator("#chat-name").fill("Synthetic conversation")
        page.get_by_role("button", name="Save name").click()
        self.assertEqual(page.locator("#page-title").inner_text(), "Synthetic conversation")

        page.get_by_role("button", name="Settings", exact=True).click()
        page.locator("#remember-references").check()
        page.get_by_role("button", name="References", exact=True).click()
        page.locator("#ref-title").fill("Fictional standard")
        reference = "Consentement, confidentialité et tenue de dossiers. Règle fictive de documentation."
        page.locator("#ref-file").set_input_files(
            {"name": "fictional-standard.txt", "mimeType": "text/plain", "buffer": reference.encode()}
        )
        page.get_by_text("Text extracted locally.", exact=False).wait_for()
        self.assertEqual(page.locator("#ref-text").input_value(), reference)
        page.get_by_role("button", name="Add reference").click()
        page.get_by_text("Reference added to your local library.", exact=True).wait_for()
        page.reload()
        self.assertEqual(page.locator("#reference-count").inner_text(), "(1)")

        page.get_by_role("button", name="Chat", exact=True).click()
        page.get_by_role("button", name="Review against OPQ", exact=True).click()
        page.locator(".msg.assistant").nth(1).wait_for()
        evidence = page.locator(".msg.assistant .source-evidence pre").last.text_content()
        self.assertIn("Fictional standard", evidence)
        self.assertIn("Consentement", evidence)

        shortcuts = [
            "Summarize", "Shorten", "Expand", "Polish", "Québec French", "English",
            "Shorthand", "Plain language", "Bullet points", "Check accuracy",
        ]
        for label in shortcuts:
            expected = page.locator(".msg.assistant").count() + 1
            page.get_by_role("button", name=label, exact=True).click()
            page.locator(".msg.assistant").nth(expected - 1).wait_for()

        page.get_by_role("button", name="Settings", exact=True).click()
        page.locator("#remember-references").uncheck()
        self.assertIsNone(page.evaluate("localStorage.getItem('note.references.v1')"))
        with page.expect_download() as download_event:
            page.locator("#save-txt").click()
        text_download = download_event.value
        self.assertTrue(text_download.suggested_filename.endswith(".txt"))
        self.assertIn("Synthetic conversation", Path(text_download.path()).read_text(encoding="utf-8"))
        with page.expect_download() as download_event:
            page.locator("#save-json").click()
        json_download = download_event.value
        self.assertTrue(json_download.suggested_filename.endswith(".json"))
        exported = json.loads(Path(json_download.path()).read_text(encoding="utf-8"))
        self.assertTrue(exported["messages"])
        page.locator("#save-folder").click()
        page.get_by_text("Saved a text copy in the selected folder: synthetic-folder.", exact=True).wait_for()
        self.assertIn("Synthetic conversation", page.evaluate("window.__noteFolderExport.content"))

        page.get_by_role("button", name="Chat", exact=True).click()
        page.once("dialog", lambda dialog: dialog.accept())
        page.get_by_role("button", name="Delete conversation").click()
        self.assertEqual(page.locator("#history-list .history-item").count(), 1)
        self.assertNotIn("Synthetic conversation", page.locator("#history-list").inner_text())
        self.assertEqual(page.locator(".msg").count(), 0)
        page.get_by_role("button", name="Settings", exact=True).click()
        page.locator("#remember-chats").uncheck()
        self.assertIsNone(page.evaluate("localStorage.getItem('note.workspace.v1')"))

        page.locator("#theme").click()
        self.assertEqual(page.locator("html").get_attribute("data-theme"), "dark")
        for width in (375, 768, 1440):
            page.set_viewport_size({"width": width, "height": 844})
            self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), width)
        self.assert_local_requests_only()

    def test_failed_request_restores_prompt_for_local_retry(self):
        self.runtime.fail_next_chat = True
        prompt = "Synthetic retry prompt"
        self.page.locator("#prompt").fill(prompt)
        self.page.locator("#send").click()
        self.page.get_by_text("Synthetic local fixture failure.", exact=True).wait_for()
        self.assertEqual(self.page.locator("#prompt").input_value(), prompt)
        self.assertEqual(self.page.locator(".msg").count(), 0)
        self.page.locator("#send").click()
        self.page.get_by_text("Scripted fixture response, not model-generated.").wait_for()
        self.assertEqual(self.page.locator("#prompt").input_value(), "")
        self.assertEqual(self.runtime.models_used, ["qwen3:1.7b", "qwen3:1.7b"])
        self.assert_local_requests_only()

    def test_streaming_preview_completion_failure_and_release(self):
        gate=threading.Event()
        class Streaming(BrowserFixtureRuntime):
            fail=False
            released=False
            def status(self):
                return {**super().status(), "streaming":True, "performance":{
                    "profile":"balanced","requested_cache_precision":"q8_0",
                    "keep_alive_seconds":120,"free_memory_available":True}}
            def chat_stream(self, model, messages, on_delta, on_plan=None):
                on_plan({"context_tokens":4096,"omitted_turns":0})
                on_delta("Fictional ")
                if not gate.wait(8):
                    raise RuntimeUnavailable("Fixture timeout")
                if self.fail:
                    raise RuntimeUnavailable("Synthetic streamed failure")
                on_delta("draft.")
                return {"text":"Fictional draft.","demo":True,"truncated":False,
                        "timing":{"first_token_ms":100,"wall_duration_ms":200,"tokens_per_second":25},
                        "inference":{"context_tokens":4096,"omitted_turns":0}}
            def free_memory(self):
                self.released=True
                return [DEFAULT_MODEL]
        runtime=Streaming()
        self.server.runtime=runtime
        page=self.page
        page.reload()
        page.get_by_text("Interface test only. Replies are scripted; no AI model is running.").wait_for()
        page.locator("#prompt").fill("Synthetic first prompt")
        page.locator("#send").click()
        try:
            page.wait_for_function("document.querySelector('.streaming-draft .msg-body')?.textContent.includes('Fictional')")
            self.assertIn("Fictional",page.locator(".streaming-draft .msg-body").inner_text())
            self.assertTrue(page.locator("#send").is_disabled())
            self.assertEqual(page.locator(".msg.assistant:not(.streaming-draft)").count(),0)
        finally:
            gate.set()
        page.locator(".msg.assistant:not(.streaming-draft)").wait_for()
        self.assertIn("25.0 tokens/s",page.locator("#inference-status").inner_text())
        runtime.fail=True
        gate.clear()
        page.locator("#prompt").fill("Synthetic failed prompt")
        page.locator("#send").click()
        try:
            page.locator(".streaming-draft").wait_for()
        finally:
            gate.set()
        page.get_by_text("Synthetic streamed failure",exact=True).wait_for()
        self.assertEqual(page.locator("#prompt").input_value(),"Synthetic failed prompt")
        self.assertEqual(page.locator(".msg.assistant").count(),1)
        page.get_by_role("button",name="Settings",exact=True).click()
        page.get_by_role("button",name="Free model memory",exact=True).click()
        page.get_by_text("Model unloaded. Your next reply will reload it.",exact=True).wait_for()
        self.assertTrue(runtime.released)
        self.assert_local_requests_only()


class BrowserFixtureRuntime(DemoRuntime):
    def __init__(self):
        self.models_used = []
        self.fail_next_chat = False

    def status(self):
        result = super().status()
        result["models"] = [DEFAULT_MODEL, "qwen3:4b"]
        return result

    def chat(self, model, messages):
        self.models_used.append(model)
        if self.fail_next_chat:
            self.fail_next_chat = False
            raise RuntimeUnavailable("Synthetic local fixture failure.")
        return super().chat(model, messages)
