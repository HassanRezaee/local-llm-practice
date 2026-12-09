#!/usr/bin/env python3
"""Capture real UI assets using a test-only local HTTP bridge.

Native loopback navigation is blocked in some sandboxes. This harness renders
our source in Chromium and sends API calls to the actual loopback HTTP server.
It does not perform Ollama inference or emulate a physical Mac or Windows PC.
"""
import base64
import http.client
import json
import os
from pathlib import Path
import shutil
import sys
import threading

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from practice_local.runtime import DemoRuntime, SetupRuntime
from practice_local.server import LocalServer, STATIC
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
    def bridge(path, method, body, headers):
        assert path in ('/api/status','/api/chat')
        calls.append((method,path))
        conn=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=12)
        try:
            conn.request(method,path,body=body,headers={**headers,'Origin':server.origin})
            r=conn.getresponse();return {'status':r.status,'body':r.read().decode()}
        finally:conn.close()
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.expose_function('fixture_http',bridge)
    html=(STATIC/'index.html').read_text().replace('<link rel="stylesheet" href="/styles.css">','<style>'+(STATIC/'styles.css').read_text()+'</style>')
    for script in ('history.js','workspace.js','setup.js','app.js'):
        html=html.replace(f'<script src="/{script}" defer></script>','')
    for filename,mime in [('icon.svg','image/svg+xml'),('oneclick.png','image/png'),('til-wordmark.png','image/png')]:
        html=html.replace('/'+filename,'data:'+mime+';base64,'+base64.b64encode((STATIC/filename).read_bytes()).decode())
    page.set_content(html)
    page.evaluate("""() => { window.fetch = async (path, opt={}) => { const r=await window.fixture_http(path,opt.method||'GET',opt.body||null,opt.headers||{});return {ok:r.status>=200&&r.status<300,status:r.status,json:async()=>JSON.parse(r.body)}; }; }""")
    for script in ('history.js','workspace.js','setup.js','app.js'):
        page.add_script_tag(content=(STATIC/script).read_text())
    # Dynamic reply avatar is also rendered from the real local icon, not requested from the Internet.
    avatar = 'data:image/png;base64,' + base64.b64encode((STATIC/'remy-avatar.png').read_bytes()).decode()
    page.evaluate("""avatar => { const observer=new MutationObserver(()=>document.querySelectorAll('.assistant-avatar[src="/remy-avatar.png"]').forEach(x=>x.src=avatar));observer.observe(document.getElementById('messages'),{childList:true,subtree:true}); }""", avatar)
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
                assert page.locator('.note-brand img').evaluate('(x)=>x.naturalWidth>0')
                assert page.locator('.oc-brand img').evaluate('(x)=>x.naturalWidth>0')
                page.screenshot(path=str(out/'01-workspace.png'))
                page.get_by_role('button',name='Practice email',exact=True).click();assert not page.locator('#send').is_disabled()
                page.locator('#send').click();page.get_by_text('Scripted fixture response, not model-generated.').wait_for()
                assert 'Subject: Your inquiry' in page.locator('.msg.assistant').inner_text()
                page.locator('#prompt').fill('Make it shorter.');page.locator('#send').click();page.wait_for_function('document.querySelectorAll(".msg.assistant").length===2')
                assert fixture.histories[-1]==[{'role':'user','content':fixture.histories[0][0]['content']},{'role':'assistant','content':page.locator('.msg.assistant .msg-body').first.inner_text()},{'role':'user','content':'Make it shorter.'}]
                page.screenshot(path=str(out/'02-multiturn-fixture.png'))
                page.locator('#theme').click();assert page.locator('html').get_attribute('data-theme')=='dark';page.screenshot(path=str(out/'03-dark-mode.png'));page.locator('#theme').click()
                page.get_by_role('button',name='Set up a model').click();page.screenshot(path=str(out/'04-setup-mac.png'))
                page.locator('#terminal-title').evaluate("el=>el.closest('.step').scrollIntoView({block:'start'})");page.screenshot(path=str(out/'05-terminal-mac.png'))
                page.locator('#os-win').click();assert 'py -3 "$HOME\\Downloads\\local-llm-practice\\run.py"' in page.locator('#launch-command').inner_text();page.locator('#terminal-title').evaluate("el=>el.closest('.step').scrollIntoView({block:'start'})");page.screenshot(path=str(out/'06-terminal-windows.png'))
                page.locator("input[value='qwen3:4b']").check();assert '--model qwen3:4b' in page.locator('#launch-command').inner_text();assert '5 GB' in page.locator('#disk-advice').inner_text();page.locator('#disk-advice').scroll_into_view_if_needed();page.screenshot(path=str(out/'07-model-disk-check.png'))
                page.get_by_role('button',name='Prompt ideas').click();page.get_by_role('button',name='English → French',exact=True).click();assert 'Translate into natural Québec French' in page.locator('#prompt').input_value()
                page.get_by_role('button',name='Privacy & limits').click();assert page.locator('.privacy-link a').get_attribute('href')=='https://therapistintheloop.org/privacy';page.screenshot(path=str(out/'08-privacy.png'))
                page.locator('#prompt').fill('');page.get_by_role('button',name='New conversation').click();assert page.locator('.msg').count()==0
                page.set_viewport_size({'width':390,'height':844});assert page.evaluate('document.documentElement.scrollWidth')==390;page.screenshot(path=str(out/'09-mobile.png'))
                assert not errors,errors
                assert [path for method,path in calls if method=='POST']==['/api/chat','/api/chat'],calls
                page.close()
                with LocalServer(0,SetupRuntime()) as setup:
                    t=threading.Thread(target=setup.serve_forever,daemon=True);t.start()
                    try:
                        page,setup_calls,setup_errors=render(browser,setup);page.get_by_text('Set up your local AI').wait_for();assert page.locator('#send').is_disabled();page.screenshot(path=str(out/'10-setup-only.png'));assert not setup_errors;assert all(m=='GET' for m,_ in setup_calls);page.close()
                    finally:setup.shutdown();t.join()
                browser.close()
            evidence={'version':'0.2.0','mode':'explicitly labelled scripted UI fixture and setup-only runtime','browser_transport':'test-only bridge to actual loopback HTTP server; native navigation was blocked by sandbox policy','calls':calls,'checks':['real local logo assets loaded','no mandatory acknowledgement; writing shortcuts','two-turn history transmitted unchanged','theme toggle','macOS and Windows guide commands','selected-model disk recommendation','privacy link','conversation cleared','390px responsive viewport','setup-only runtime refuses chat','no JavaScript errors'],'screenshots':sorted(p.name for p in out.glob('*.png')),'platform_note':'The terminal windows in the guide are labeled illustrations, not screenshots taken on actual Mac or Windows devices. Device values are actual Linux sandbox values.'}
            (ROOT/'docs/ui-verification.json').write_text(json.dumps(evidence,indent=2)+'\n');print(json.dumps(evidence,indent=2))
        finally:server.shutdown();thread.join()

if __name__=='__main__':run()
