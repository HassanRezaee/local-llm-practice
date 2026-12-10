# Architecture and design choices

The educational workflow is intentionally simpler than a clinical application. Python's standard library serves a small static application; Ollama handles model inference. There is no build step or package installation for the application itself.

| Module | Responsibility |
| --- | --- |
| `run.py` | Explicit CLI actions: serve, pull, verify, setup, doctor. Owns runtime lifecycle. |
| `catalog.py` | Static model allowlist, generic examples, fixed educational system prompt. |
| `runtime.py` | Validate chat shape and local metadata; manage child process; HTTP protocol client. |
| `server.py` | Exact local routes, response security headers, request token and same-origin checks, generation lock. |
| `static/app.js` | Page-local conversation state, safe text rendering, prompt catalogue and setup commands. |
| `static/history.js` | Bounded recent complete message pairs. |
| `static/setup.js` / `device.py` | OS-specific instructions and local-only device diagnostics. |
| `static/styles.css` | Responsive, dependency-free visual system. |
| `tests/` | Validation, loopback API contracts, child-process lifecycle, optional real browser smoke. |

The browser selects up to five most recent complete user/assistant exchanges within a 30,000-character request budget; the backend inserts its fixed system message. It rejects system-role messages and unexpected fields, and verifies the selected model is locally listed immediately before generation. It accepts text messages only. Public reference excerpts are selected locally in the browser and appended to the current user message. The model has no tools or external network APIs. Optional bounded PDF extraction occurs on the loopback server, using locally installed pypdf. One generation is permitted at a time, and a request has a finite timeout. No conversation state is held persistently by the backend.

Managed Ollama starts on `127.0.0.1:11435`, separate from a user's ordinary Ollama instance. It is launched with an explicit `OLLAMA_HOST`, `OLLAMA_NO_CLOUD=1`, debug disabled, and a request to disable supported disk KV caching. The startup output is drained, not saved; the application checks the official cloud-disabled log marker. It does not silently reuse an existing server. The local model check requires a supported tag, a nonempty digest, a meaningful model size and GGUF metadata, and rejects declared remote aliases. This is a conservative operational gate, not a cryptographic provenance guarantee. Ollama may have platform-specific behaviour not covered by our fixture tests.

The setup-only backend is the normal no-model path and cannot generate replies. The test-fixture backend is a separate implementation with explicitly scripted responses, retained for developer regression tests. It cannot send model requests. Demo mode is an intentional CLI selection, never a fallback after live inference fails. Live chat uses a same-origin, token-protected newline-delimited JSON stream and only persists a completed response. Scripted fixtures retain the non-streaming JSON route. It does not send output externally. Optional browser-local persistence is explicitly enabled by the user; otherwise multiple threads remain only in page memory. Local file exports are explicit. Copying a draft is a user-controlled action with the normal clipboard risks.

## Evidence versus assumptions

The unit and integration tests exercise actual Python HTTP sockets and a managed subprocess fixture. The browser acceptance suite navigates to the real loopback app in Chromium and uses a scripted runtime; the screenshot walkthrough also uses native Chromium navigation with scripted responses. Separate macOS acceptance exercised real `qwen3:1.7b` inference on synthetic content; see [verification](verification.md). This evidence does not cover Windows, offline-network operation, independent security review or clinical use. The terminal illustrations are not native OS screenshots.

## Local inference optimization

`performance.py` selects a bounded context and output budget, with explicit complete-turn omission reporting, and configures a single loaded model and parallel request. `runtime.py` retains the model for at most two minutes when OS memory pressure is normal, releases its own idle model when elevated pressure is observed, and disables disk caching. `server.py` exposes the same-origin streaming and explicit memory-release endpoints. The `bench` CLI measures installed model performance using only synthetic cases; no user text is collected. See [NoteBench](notebench.md).
