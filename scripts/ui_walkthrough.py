#!/usr/bin/env python3
"""Capture the Note interface in Chromium against a local scripted runtime.

The browser navigates the actual loopback server. Responses are scripted test
fixtures; this walk-through does not perform Ollama inference.
"""
import json
import os
from pathlib import Path
import shutil
import sys
import threading
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from practice_local.catalog import PROMPTS
from practice_local.runtime import DemoRuntime, SetupRuntime
from practice_local.server import LocalServer
from playwright.sync_api import sync_playwright


class RecordedFixture(DemoRuntime):
    def __init__(self):
        self.histories = []
    def chat(self, model, messages):
        self.histories.append(messages)
        if len(messages) > 1:
            return {"text": "Thank you for your interest. Our fictional practice is not accepting new clients. Please consult [public professional directory].", "demo": True, "truncated": False, "timing": {}}
        return super().chat(model, messages)


def render(browser, server):
    page = browser.new_page(viewport={"width":1440,"height":940}, device_scale_factor=1)
    calls, errors = [], []
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.on('request',lambda request:calls.append((request.method,urlsplit(request.url).netloc,urlsplit(request.url).path)))
    page.goto(server.origin)
    return page,calls,errors


def run():
    out=ROOT/'docs/screenshots';out.mkdir(exist_ok=True,parents=True)
    for path in out.glob('*.png'):path.unlink()
    fixture=RecordedFixture()
    with LocalServer(0,fixture) as server:
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            with sync_playwright() as p:
                browser=p.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH') or shutil.which('chromium'),args=['--no-sandbox'])
                page,calls,errors=render(browser,server)
                page.get_by_text('Interface test only. Replies are scripted; no AI model is running.').wait_for()
                page.locator('#initial-browser').click()
                assert page.locator('.note-brand img').evaluate('(x)=>x.naturalWidth>0')
                assert page.locator('.oc-brand img').evaluate('(x)=>x.naturalWidth>0')
                page.screenshot(path=str(out/'01-workspace.png'))
                page.get_by_role('button',name='Practice email',exact=True).click();assert not page.locator('#send').is_disabled()
                page.locator('#send').click();page.get_by_text('Scripted fixture response, not model-generated.').wait_for()
                assert 'Subject: Your inquiry' in page.locator('.msg.assistant').inner_text()
                page.locator('#prompt').fill('Make it shorter.');page.locator('#send').click();page.locator('.msg.assistant').nth(1).wait_for()
                assert fixture.histories[-1]==[{'role':'user','content':fixture.histories[0][0]['content']},{'role':'assistant','content':PROMPTS[0]['reply']},{'role':'user','content':'Make it shorter.'}]
                page.screenshot(path=str(out/'02-multiturn-fixture.png'))
                page.locator('#theme').click();assert page.locator('html').get_attribute('data-theme')=='dark';page.screenshot(path=str(out/'03-dark-mode.png'));page.locator('#theme').click()
                page.get_by_role('button',name='Settings',exact=True).click();page.get_by_role('button',name='Set up a model').click();page.screenshot(path=str(out/'04-setup-mac.png'))
                page.locator('#terminal-title').evaluate("el=>el.closest('.step').scrollIntoView({block:'start'})");page.screenshot(path=str(out/'05-terminal-mac.png'))
                page.locator('#os-win').click();assert 'py -3 "$HOME\\Downloads\\local-llm-practice\\run.py"' in page.locator('#launch-command').inner_text();page.locator('#terminal-title').evaluate("el=>el.closest('.step').scrollIntoView({block:'start'})");page.screenshot(path=str(out/'06-terminal-windows.png'))
                page.locator("input[value='qwen3:4b']").check();assert '--model qwen3:4b' in page.locator('#launch-command').inner_text();assert '5 GB' in page.locator('#disk-advice').inner_text();page.locator('#disk-advice').scroll_into_view_if_needed();page.screenshot(path=str(out/'07-model-disk-check.png'))
                page.locator('#back-chat').click();page.get_by_role('button',name='Prompt ideas').click();page.get_by_role('button',name='English → French',exact=True).click();assert 'Translate into natural Québec French' in page.locator('#prompt').input_value()
                page.get_by_role('button',name='Settings',exact=True).click();page.get_by_role('button',name='Privacy & limits').click();assert page.locator('.privacy-link a').get_attribute('href')=='https://therapistintheloop.org/privacy';page.screenshot(path=str(out/'08-privacy.png'))
                page.locator('#back-chat').click();page.locator('#back-chat').click();page.locator('#prompt').fill('');page.get_by_role('button',name='New chat').click();assert page.locator('.msg').count()==0
                page.set_viewport_size({'width':390,'height':844});assert page.evaluate('document.documentElement.scrollWidth')==390;page.screenshot(path=str(out/'09-mobile.png'))
                page.get_by_role('button',name='Settings',exact=True).click();page.get_by_role('button',name='Prompt ideas').click();page.screenshot(path=str(out/'11-mobile-prompts.png'))
                page.locator('#back-chat').click();page.get_by_role('button',name='References',exact=True).click();page.screenshot(path=str(out/'12-mobile-references.png'))
                page.get_by_role('button',name='Settings',exact=True).click();page.screenshot(path=str(out/'13-mobile-settings.png'))
                page.locator('#settings-view button[data-view="safety"]').click();page.screenshot(path=str(out/'14-mobile-privacy.png'))
                page.set_viewport_size({'width':1440,'height':940});page.locator('#back-chat').click();page.get_by_role('button',name='References',exact=True).click();page.screenshot(path=str(out/'15-references.png'))
                page.get_by_role('button',name='Settings',exact=True).click();page.screenshot(path=str(out/'16-settings.png'))
                assert not errors,errors
                assert all(host==server.host for _,host,_ in calls),calls
                assert [path for method,_,path in calls if method=='POST']==['/api/chat','/api/chat'],calls
                page.close()
                with LocalServer(0,SetupRuntime()) as setup:
                    t=threading.Thread(target=setup.serve_forever,daemon=True);t.start()
                    try:
                        page,setup_calls,setup_errors=render(browser,setup);page.get_by_text('Set up your local AI').wait_for();assert page.locator('#send').is_disabled();page.screenshot(path=str(out/'10-setup-only.png'));assert not setup_errors;assert all(m=='GET' and host==setup.host for m,host,_ in setup_calls);page.close()
                    finally:setup.shutdown();t.join()
                browser.close()
            evidence={'version':'0.2.0','mode':'explicitly labelled scripted UI fixture and setup-only runtime','browser_transport':'Native Chromium navigation and HTTP requests to the loopback fixture server; no Ollama inference','calls':calls,'checks':['Note and OneClick assets load locally','all browser requests stay on loopback','explicit first-run storage choice; writing shortcuts','two-turn history transmitted unchanged','theme toggle','macOS and Windows guide commands','selected-model disk recommendation','privacy link','conversation cleared','390px responsive viewport','prompt, reference, settings and privacy views at mobile and desktop','setup-only runtime refuses chat','no JavaScript errors'],'screenshots':sorted(p.name for p in out.glob('*.png')),'platform_note':'Captured on macOS using local Chromium; terminal windows in the guide are labeled illustrations, not native terminal screenshots.'}
            (ROOT/'docs/ui-verification.json').write_text(json.dumps(evidence,indent=2)+'\n');print(json.dumps(evidence,indent=2))
        finally:server.shutdown();thread.join()

if __name__=='__main__':run()
