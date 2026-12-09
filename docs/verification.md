> Historical evidence for the previous public preview. The Note redesign requires new browser, live-model and packaging verification; see [Note acceptance review](note-release-review.md).

# Verification and acceptance protocol · v0.2.0

Development environment: Linux, Python 3.13, Chromium. The runtime is standard-library Python. Test and development commands:

```bash
python -m unittest discover -s tests -v
node --test tests/test_history.js
node --check practice_local/static/app.js
node --check practice_local/static/setup.js
python scripts/ui_walkthrough.py
```

Results: 27 Python tests passed, 1 optional native-browser test skipped, 9 JavaScript tests passed. The browser harness exercised actual rendered source with real loopback HTTP requests via a development-only bridge, verified the payload of the second turn, checked the two themes, OS selection, copyable commands, disk guidance, clearing, mobile layout, and setup-only behavior. See `ui-verification.json`. Native Chromium navigation to a loopback server was separately attempted and blocked by administrator policy (`ERR_BLOCKED_BY_ADMINISTRATOR`). The captured screenshots are from the implemented UI. All fixture replies are explicitly labelled as such. No native macOS/Windows screenshots or actual Ollama responses have been produced here. The command-window examples are illustrations.

## Live acceptance on the clinician's own computer

1. Install Python and Ollama from official sources. Extract the project. Use `doctor` to record Python version, model-drive free space and installed memory. Download a supported model with `pull` while connected to the network. Existing weights in the same model store are reused.
2. Disconnect Wi-Fi, Ethernet and tethering. Run `verify --model qwen3:1.7b` using the appropriate full-path Python command from the guide. Confirm the actual generated text, runtime version, local digest, cloud-disabled marker and timing. This fixed test prompt uses no client material. The application does not itself certify that every network connection is disabled.
3. Start the workspace with `--model qwen3:1.7b`. Confirm the installed model is selected and the On device indicator appears. Send the fictional practice-email example, then “Make it shorter.” Review whether the reply refers to the previous text. Try the English-to-French exercise.
4. Verify new chat clears displayed messages and acknowledgement. Reload and confirm the application does not restore chat history. Run the same test in both themes.
5. With no network, verify both the UI and model continue to work. Check listeners with `lsof -nP -iTCP:8766 -iTCP:11435 -sTCP:LISTEN` on Mac or `Get-NetTCPConnection -LocalPort 8766,11435 -State Listen` on Windows; they should bind only to loopback. Stop using Ctrl+C and confirm the managed listeners are gone.
6. With the selected model unavailable, confirm chat fails locally rather than initiating a download or switching to a cloud provider. Do not disable the startup-marker guard.

Record only fictional prompts, versions and technical evidence. Do not upload clinical or identifiable data to an issue or test report. A successful offline run is useful evidence for that configuration, not certification or a complete security assessment. Actual Ollama inference and macOS/Windows acceptance remain outstanding for a supported release; independent security review is pending. The public educational preview is limited to generic, fictional and public information, with no clinical use. The interface is currently English; French examples and a French setup guide are provided.
