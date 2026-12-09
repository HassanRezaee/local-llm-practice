# Note workspace redesign — acceptance record

Reviewed the implementation at commit `54d694165b0ea5b96ffb2d1595c0100bcaa476db` on macOS before merging to `main`. This work retains the educational, non-confidential scope and local-only runtime checks.

## Outcome

- The local checkout was clean before review. The prior Note process on port 8766 and its owned Ollama child on 11435 were stopped. The separate Ollama desktop service and installed model weights were left intact.
- The Python and Chromium browser suite passed: 31 tests, zero skips. All 12 JavaScript tests and syntax checks passed. The subprocess startup fixture passed 10 consecutive runs on this Mac; the reported pre-existing macOS timeout did not reproduce on the original `main` or redesign branch. The cloud-disabled marker guard was not weakened.
- Actual Chrome interaction covered Note and OneClick branding, Remy-style messages and timestamps, copy controls, long prompts, two-model selection with a local fixture, conversation history opt-in, rename and delete, local reference persistence and text-file import, cited source excerpts, all 11 writing shortcuts, TXT/JSON/folder exports, responsive layouts and recovery after a local request failure.
- The installed `qwen3:1.7b` model generated replies to a 7,105-character synthetic prompt and follow-up. The app reported the cloud-disabled marker. Browser requests stayed on loopback, and listeners bound to `127.0.0.1:8766` and `127.0.0.1:11435`.
- README screenshots and verification evidence were refreshed from native Chromium on macOS. The browser walkthrough uses explicitly labelled scripted responses; it is separate from the live inference run.

The browser test harness was adjusted to use element waits compatible with the restrictive Content Security Policy and to select the excerpt attached to the assistant reply. The screenshot walkthrough now visits the loopback server so local browser storage works under the real origin. These changes are confined to verification and presentation; local-only runtime checks remain unchanged.

## Limits

PDF extraction was not tested because optional `pypdf` is not installed; text import and local excerpt retrieval passed. Only `qwen3:1.7b` was installed, so model switching used a multi-model test fixture. Windows, offline-network operation and independent security or clinical review were not tested. No compliance or confidentiality certification is implied.

See [verification](verification.md), [test results](test-results.txt) and [UI evidence](ui-verification.json) for the recorded run and commands.
