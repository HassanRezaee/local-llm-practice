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
        self.page.locator("#storage-dialog").wait_for()
        self.assertTrue(self.page.locator("#initial-remember").is_checked())
        self.assertIsNone(self.page.evaluate("localStorage.getItem('note.workspace.v1')"))
        self.page.locator("#initial-browser").click()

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

        page.get_by_role("button", name="New chat").click()
        self.assertEqual(page.locator(".msg").count(), 0)
        self.assertEqual(page.locator("#history-list .history-item").count(), 1)
        page.get_by_role("button", name="Settings", exact=True).click()
        page.get_by_role("button", name="Set up a model").click()
        page.locator("#os-win").click()
        self.assertIn(
            'py -3 "$HOME\\Downloads\\local-llm-practice\\run.py" pull',
            page.locator("#install-command").inner_text(),
        )
        page.locator("input[value='qwen3:1.7b']").check()
        self.assertIn("qwen3:1.7b", page.locator("#verify-command").inner_text())
        page.locator("#back-chat").click()
        page.get_by_role("button", name="Prompt ideas").click()
        page.get_by_role("button", name="English → French", exact=True).click()
        self.assertIn("Translate into natural Québec French", page.locator("#prompt").input_value())

        page.get_by_role("button", name="Settings", exact=True).click()
        self.assertTrue(page.locator("#remember-chats").is_checked())
        page.locator("#back-chat").click()
        long_prompt = "Fictional planning note " + "x" * 10_000
        page.locator("#prompt").fill(long_prompt)
        self.assertEqual(len(page.locator("#prompt").input_value()), len(long_prompt))
        page.locator("#send").click()
        page.get_by_text("Scripted fixture response, not model-generated.").last.wait_for()
        page.reload()
        page.locator(".msg.user").last.wait_for()
        self.assertEqual(page.locator(".msg.user .msg-body").last.inner_text(), long_prompt)
        self.assertIn("note.workspace.v1", page.evaluate("Object.keys(localStorage).join(',')"))

        page.locator(".history-row:has(.current) .history-options").click()
        page.locator("#rename-chat").click()
        page.locator("#chat-name").fill("Synthetic conversation")
        page.get_by_role("button", name="Save name").click()
        self.assertIn("Synthetic conversation", page.locator("#history-list").inner_text())
        self.assertFalse(page.locator(".topbar").is_visible())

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
        page.locator("#back-chat").click()
        page.locator(".history-row:has(.current) .history-options").click()
        page.locator("#export-chat").click()
        self.assertTrue(page.locator("#export-formats").is_visible())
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

        page.once("dialog", lambda dialog: dialog.accept())
        page.locator("#delete-chat").click()
        self.assertEqual(page.locator("#history-list .history-item").count(), 1)
        self.assertNotIn("Synthetic conversation", page.locator("#history-list").inner_text())
        self.assertEqual(page.locator(".msg").count(), 0)
        page.get_by_role("button", name="Settings", exact=True).click()
        page.once("dialog", lambda dialog: dialog.accept())
        page.locator("#remember-chats").uncheck()
        self.assertIsNone(page.evaluate("localStorage.getItem('note.workspace.v1')"))

        page.locator("#theme").click()
        self.assertEqual(page.locator("html").get_attribute("data-theme"), "dark")
        for width in (375, 768, 1440):
            page.set_viewport_size({"width": width, "height": 844})
            self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), width)
        self.assert_local_requests_only()

    def test_anchored_conversation_dropdown_and_reply_alignment(self):
        page = self.page
        for prompt in ("Synthetic first chat", "Synthetic second chat"):
            page.locator("#prompt").fill(prompt)
            page.locator("#send").click()
            page.locator(".msg.assistant").wait_for()
            if prompt == "Synthetic first chat":
                page.locator("#new-chat").click()

        for width in (1440, 768, 375):
            page.set_viewport_size({"width": width, "height": 844})
            menu = page.locator("#conversation-menu")
            anchor = page.locator(".current-row .history-options" if width > 620 else "#mobile-chat-actions")
            anchor.click()
            self.assertTrue(menu.is_visible())
            self.assertEqual(menu.evaluate("el => el.tagName"), "DIV")
            self.assertEqual(anchor.get_attribute("aria-expanded"), "true")
            self.assertFalse(page.locator("#export-formats").is_visible())
            self.assertEqual(menu.locator(":scope > button").all_inner_texts(), ["Rename", "Export", "Delete"])
            self.assertEqual(page.locator("dialog[open]").count(), 0)
            bounds = menu.bounding_box()
            trigger = anchor.bounding_box()
            self.assertGreaterEqual(bounds["x"], 0)
            self.assertLessEqual(bounds["x"] + bounds["width"], width)
            self.assertTrue(abs(bounds["y"] - trigger["y"] - trigger["height"]) <= 7 or
                            abs(bounds["y"] + bounds["height"] - trigger["y"]) <= 7)
            page.locator("#export-chat").click()
            self.assertTrue(page.locator("#export-formats").is_visible())
            self.assertEqual(page.locator("#export-formats button").all_inner_texts(),
                             ["Text (.txt)", "JSON (.json)", "Choose folder"])
            page.keyboard.press("Escape")
            self.assertFalse(menu.is_visible())
            self.assertEqual(anchor.get_attribute("aria-expanded"), "false")
            self.assertTrue(anchor.evaluate("el => el === document.activeElement"))
            anchor.click()
            page.locator("#prompt").click()
            self.assertFalse(menu.is_visible())
            metrics = page.locator(".msg.assistant").evaluate("""el => {
              const avatar=el.querySelector('.assistant-avatar').getBoundingClientRect();
              const first=el.querySelector('.msg-body').firstElementChild;
              const line=first.getBoundingClientRect();
              return {delta:Math.abs(avatar.top+avatar.height/2-line.top-parseFloat(getComputedStyle(first).lineHeight)/2),
                      gap:line.left-avatar.right};
            }""")
            self.assertLessEqual(metrics["delta"], 1)
            self.assertGreaterEqual(metrics["gap"], 4)
            self.assertLessEqual(metrics["gap"], 7)

        page.set_viewport_size({"width": 1440, "height": 844})
        inactive = page.locator(".history-row:not(.current-row) .history-options")
        inactive.hover()
        inactive.click()
        self.assertIn("Synthetic second chat", page.locator(".current-row").inner_text())
        with page.expect_download() as download_event:
            page.locator("#export-chat").click()
            page.locator("#save-txt").click()
        self.assertIn("Synthetic first chat", Path(download_event.value.path()).read_text(encoding="utf-8"))
        page.keyboard.press("Escape")
        self.assertNotEqual(page.locator(".current-row").evaluate("el => getComputedStyle(el).backgroundColor"), "rgba(0, 0, 0, 0)")
        for theme in ("light", "dark"):
            self.assertEqual(page.locator("html").get_attribute("data-theme"), theme)
            self.assertEqual(page.locator("#theme").evaluate("el => getComputedStyle(el).borderTopWidth"), "0px")
            page.locator("#theme").click()
        self.assert_local_requests_only()

    def test_formatted_reply_and_untrusted_markup(self):
        page = self.page
        page.locator("#prompt").fill("Synthetic formatting test")
        page.locator("#send").click()
        reply = page.locator(".msg.assistant .msg-body")
        reply.locator("h3 strong").wait_for()
        self.assertEqual(reply.locator("h3 strong").inner_text(), "Heading")
        self.assertEqual(reply.locator("li strong").inner_text(), "Bold item")
        self.assertEqual(reply.locator("em").inner_text(), "italics")
        self.assertEqual(reply.locator("table td strong").inner_text(), "Value")
        self.assertEqual(reply.locator("pre").inner_text(), "**literal**")
        self.assertEqual(reply.locator("img, script, a").count(), 0)
        self.assertIn("<img", reply.inner_text())
        self.assert_local_requests_only()

    def test_first_run_session_only_persists_preference(self):
        page = self.page
        page.evaluate("localStorage.clear()")
        page.reload()
        page.locator("#storage-dialog").wait_for()
        self.assertTrue(page.locator("#initial-remember").is_checked())
        page.locator("#initial-session").click()
        page.locator("#prompt").fill("Synthetic session-only draft")
        page.locator("#send").click()
        page.locator(".msg.assistant").wait_for()
        self.assertIsNone(page.evaluate("localStorage.getItem('note.workspace.v1')"))
        page.reload()
        page.get_by_text("Interface test only. Replies are scripted; no AI model is running.").wait_for()
        self.assertEqual(page.locator(".msg").count(), 0)
        self.assertFalse(page.locator("#storage-dialog").is_visible())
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
        if messages[-1]["content"] == "Synthetic formatting test":
            return {"text": "## **Heading**\n\n- **Bold item**\n- *italics*\n\n| Key | Data |\n| --- | --- |\n| Example | **Value** |\n\n```\n**literal**\n```\n<img src=https://example.invalid/test>\n<script>alert(1)</script>", "demo": True, "truncated": False, "timing": {}}
        return super().chat(model, messages)
