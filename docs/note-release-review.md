# Note workspace redesign — acceptance before main

This branch replaces the old branding with Note; adapts Remy's message-group, avatar, timestamp, copy and history behavior to the existing dependency-free browser interface; adds a longer composer, explicit local chat history, file exports and local public reference library. It removes the per-message acknowledgement from both browser and API. It retains the educational/non-confidential scope and loopback/cloud-disabled controls. It does not promise compliance. Existing screenshot/verification evidence is historical.

## Local acceptance
1. Preserve any local uncommitted work. Fetch the note-workspace-redesign branch and check for changes to main.
2. Stop only the existing local-llm-practice run.py instance and its owned managed Ollama on port 11435; do not kill unrelated Python or Ollama processes. Preserve downloaded model weights and local data.
3. Run Python unit tests, Node tests, optional actual browser smoke, and a real Ollama synthetic long prompt + follow-up using the already-installed model. Investigate the macOS startup-fixture timeout reproduced on the original main; do not weaken the cloud-disabled marker check.
4. Inspect desktop/mobile, light/dark; verify no external requests; test long text, shortcut buttons, failed request recovery, model switching, chat restore only after opting in, rename, delete, folder export, reference import, source excerpts, and grounding.
5. PDF extraction is optional (pypdf); text/Markdown and paste work without dependencies. Verify PDF import with a synthetic public PDF if installed. No scanned PDF OCR is bundled.
6. Regenerate screenshots and verification evidence for the release if publishing them; rebuild MANIFEST.sha256 from tracked files except the manifest itself after any changes. Do not commit actual conversations, reference documents, local logs or weights.
7. Fast-forward or reconcile main only after local validation. Start a single real local instance at 127.0.0.1:8766 with the installed preferred model and open the browser. No deployment or hosted inference is necessary.
