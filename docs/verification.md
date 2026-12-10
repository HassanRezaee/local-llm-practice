> **Inference / NoteBench update:** The following v0.2.0 evidence predates the optimized inference branch. It must not be interpreted as validation of the new streaming, cache or benchmark features. Run the new regression tests and actual synthetic benchmark on the target Mac before merging.

# Verification and acceptance · v0.2.0

## macOS acceptance record · 9 December 2026

Run on the project Mac with Python 3.10.0, Node.js, Playwright, Google Chrome 158.0.8127.108 and Ollama 0.40.21. No user conversations, client material, imported documents or model weights were included in this repository or test evidence. All prompts and references were synthetic.

| Check | Result |
| --- | --- |
| Python unit, integration and Chromium browser suite | 31 passed; no skips |
| JavaScript history, persistence, retrieval and context tests | 12 passed |
| Note subprocess startup fixture | Passed 10 consecutive runs on this Mac. The reported pre-existing macOS timeout was not reproduced; the startup marker check remains enabled. The original `main` version also passed when checked. |
| Chromium interaction coverage | Note and OneClick branding, timestamps, per-message copy, model selection, long prompt, conversation restore, rename/delete, text-file reference import, source excerpts, all 11 writing shortcuts, TXT/JSON/folder exports, request-error retry, theme and mobile layouts |
| Real inference | Installed `qwen3:1.7b` generated a reply to a 7,105-character synthetic prompt and a follow-up. Both responses were real local model output, not fixtures. |
| Local-only evidence | `/api/status` reported `cloud_disabled_marker: true`; listeners were on `127.0.0.1:8766` and `127.0.0.1:11435`; all 13 browser requests during live inference stayed on `127.0.0.1`; no external browser request was observed. |
| Responsive visual review | Inspected chat, prompt ideas, setup, references, settings and privacy views at desktop and mobile sizes. Refreshed captures are in `screenshots/`. |
| PDF extraction | Not run because optional `pypdf` is not installed. Text-file import and local excerpt retrieval were verified. |
| Windows, offline-network operation, independent security or clinical review | Not tested in this run. |

The real-inference run used the app's separate managed Ollama process. Its configured host was `127.0.0.1:11435`, with `OLLAMA_NO_CLOUD=1`; the startup marker was required before the app reported ready. Browser CSP restricts network connections to `'self'`. This is evidence for the tested configuration, not proof about the operating system, browser extensions, keyboard services, backups or other applications. The network was not disconnected during this run, so this record does not claim an offline-network test.

The installed model list contained only `qwen3:1.7b`. Model selection behavior was exercised with a multi-model local fixture in Chromium; switching between independently installed real models was not possible on this device.

## Reproduce the checks

```bash
python3 -m unittest discover -s tests -v
node --test tests/test_history.js
node --check practice_local/static/app.js
node --check practice_local/static/workspace.js
RUN_BROWSER_E2E=1 CHROMIUM_PATH="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" python3 -m unittest tests.test_browser -v
CHROMIUM_PATH="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" python3 scripts/ui_walkthrough.py
```

For actual inference, use `python3 run.py verify --model qwen3:1.7b` for the fixed synthetic check, or start Note with `python3 run.py --model qwen3:1.7b` and try generic, fictional or public text. The app does not silently substitute a cloud response. Do not enter confidential or client information.

Screenshots from the UI walkthrough use explicitly labelled scripted replies. The native browser tests use a local scripted runtime; only the separate live inference run above used Ollama.
