# Note · Local writing assistant

**An educational workspace by [Therapist in the Loop](https://therapistintheloop.org/), with [OneClick Practice](https://www.oneclickreceipts.com/).**

Learn how to install, run and evaluate an AI language model on your own computer. The workspace uses Ollama to run a downloaded model locally, with a simple chat interface, a library of practice-oriented prompts and an illustrated setup guide. It does not require a paid AI subscription, a cloud AI account or a programming background.

**Version 0.2.0 · Educational preview**

> **Important:** Use this software only with fictional, generic or public information. Do not enter client information, clinical notes, recordings, case histories or other confidential material. This application has not been independently security-audited or clinically validated. Running AI locally is not, by itself, a guarantee of confidentiality or legal compliance. [Read the privacy and scope guidance](SECURITY.md).

![Note local writing workspace with OneClick branding](docs/screenshots/01-workspace.png)

*Fresh macOS Chromium screenshot in clearly labelled test mode. Fixture replies are scripted; normal chat uses the installed local model.*

[Français : guide de démarrage](docs/demarrage-fr.md) · [Prompting exercises](docs/prompting.md) · [Technical verification](docs/verification.md)

## What does running AI locally mean?

A language model is a collection of learned numerical parameters, stored as files on your computer. **Ollama** is the program that loads those files and generates responses. **Python** runs this project's browser-based interface. The interface opens at an address on your own machine, not at an external website.

| Component | What it does | Where it runs |
| --- | --- | --- |
| Local AI workspace | Chat, prompt examples, setup guide | Your browser and computer |
| Ollama | Runs the selected language model | Your computer |
| Model weights | The learned parameters used to generate text | Your local disk |

You need internet access to download the software and model. After installation, the intended workflow uses local inference without a cloud fallback. The offline verification step below helps you test this on your own computer. The application is not designed for clinical records or decision support.

## 1. Check your computer before downloading

- **Mac:** macOS 14 (Sonoma) or later. Apple silicon is preferable; compatible Intel Macs run Ollama on the processor. [Official Mac requirements](https://docs.ollama.com/macos).
- **Windows:** a supported Windows installation meeting [Ollama's Windows requirements](https://docs.ollama.com/windows), including compatible hardware and drivers. Ollama specifies Windows 10 22H2 or later. Prefer a currently security-supported operating system.
- Start with at least **8 GB of installed memory (RAM)** as a practical suggestion, not a verified minimum. 16 GB is preferable for larger models. Available memory also depends on other running applications.
- **Free storage:** Ollama itself, Python, the extracted app and model files all need disk space. On Windows, Ollama documents at least 4 GB for its program installation alone. For a fresh installation on either platform, aim for at least 8 GB free for the small model, or 10 GB for the 4B model. Check again after installing the programs; the model-drive thresholds below apply at that point.

To see storage on a Mac, open **Apple menu → System Settings → General → Storage**. To see memory, open **Apple menu → About This Mac**. On Windows, press **Windows + E**, select **This PC**, and check the drive's available space; go to **Settings → System → About** for installed RAM.

## 2. Download this project

1. At the top of this GitHub repository, click the green **Code** button, then **Download ZIP**. You do not need to install Git or create a GitHub account to download public source files.
2. Open your Downloads folder. On Mac, double-click the ZIP. On Windows, right-click it and select **Extract All**. Open the extracted folder containing `run.py` and `START_HERE.html`. Windows may create an extra enclosing directory.
3. For the commands in this README, place that folder directly inside **Downloads** and name it `local-llm-practice` (GitHub normally adds `-main`). Do not replace a folder containing your own work. If you already have an earlier version, keep this one in a separate folder and use its actual path instead.
4. Double-click `START_HERE.html` inside the extracted folder. It opens an illustrated setup guide before Python or Ollama has been installed. The GitHub HTML source viewer is not the interactive guide; open the file you extracted onto your computer.

## 3. Install the two free programs

### macOS

1. Download [Python for macOS](https://www.python.org/downloads/macos/), version 3.10 or newer. Open the installer package and follow its instructions.
2. Download [Ollama for Mac](https://ollama.com/download/mac). Open the downloaded installer, move Ollama into Applications if prompted, then launch it once. Allow it to install its command-line tool when prompted.
3. Press **Command (⌘) + Space**, type **Terminal**, then press **Return**. A window opens with a command prompt. Click inside the window, paste the commands below using **Command + V**, and press **Return** after each. Do not type the example prompt symbol (`%` or `$`).

```bash
python3 --version
```

```bash
ollama --version
```

You should see version information, not a command-not-found error. If Ollama is missing, open it from Applications, complete its command-line setup and reopen Terminal. If Python reports a version earlier than 3.10, install a supported version before continuing.

![Mac setup and command-window example](docs/screenshots/05-terminal-mac.png)

*The command window is a labelled instructional illustration, not a native macOS screenshot.*

### Windows

1. Download [Python for Windows](https://www.python.org/downloads/windows/), version 3.10 or newer. Follow the installer and enable the option to add Python to PATH if offered.
2. Download [Ollama for Windows](https://ollama.com/download/windows) and run its installer. Open Ollama once after installation.
3. Press the **Windows key**, type **Windows PowerShell**, then press **Enter**. Open the ordinary PowerShell window, not an administrator session. Click inside it and paste using **Ctrl + V** (or right-click), then press **Enter** after each command. Do not type the example `PS ...>` prompt.

```powershell
py -3 --version
```

```powershell
ollama --version
```

If `py` is not recognized, try `python --version`. If it reports Python 3.10 or newer, replace `py -3` with `python` in the Windows commands throughout this guide. If neither works, reinstall Python or reopen PowerShell after installation.

![Windows setup and PowerShell example](docs/screenshots/06-terminal-windows.png)

*The command window is an instructional illustration, not a native Windows screenshot.*

## 4. Open the guided setup and inspect your device

Run the command for your operating system. All commands from here assume the folder location from Step 2. They can be run from any directory. You can also drag the actual `run.py` file into your command window after typing `python3 ` (Mac) or `py -3 ` (Windows) to insert its path, then add the desired arguments.

**Mac**

```bash
python3 "$HOME/Downloads/local-llm-practice/run.py" doctor
```

**Windows**

```powershell
py -3 "$HOME\Downloads\local-llm-practice\run.py" doctor
```

Look for the Python version, Ollama executable status, model storage folder, available disk space and installed memory. If the model drive is low on storage, stop before downloading. The following command opens the interactive setup interface, with copyable commands and measured device information. It does not run an AI model.

**Mac**

```bash
python3 "$HOME/Downloads/local-llm-practice/run.py" setup
```

**Windows**

```powershell
py -3 "$HOME\Downloads\local-llm-practice\run.py" setup
```

If your browser does not open, enter `http://127.0.0.1:8766` in its address bar. In the sidebar select **Set up a model** and choose your operating system.

![Interactive setup with local device measurements](docs/screenshots/04-setup-mac.png)

*Captured in the development environment; your hardware readings will differ.*

## 5. Choose and download your model

A smaller model usually needs less storage and memory, but may make more mistakes. Start with `qwen3:1.7b` and test whether it can follow simple writing instructions. Larger models are not inherently more reliable for every task.

| Supported model | Approx. download | Aim for this much free space after installing Python and Ollama | Suggested RAM |
| --- | ---: | ---: | ---: |
| [`qwen3:1.7b`](https://ollama.com/library/qwen3:1.7b) | 1.4 GB | 3 GB | 8 GB |
| [`qwen3:4b`](https://ollama.com/library/qwen3:4b) | 2.5 GB | 5 GB | 16 GB preferred |
| [`llama3.2:3b`](https://ollama.com/library/llama3.2:3b) | 2.0 GB | 4 GB | 8–16 GB |

Download sizes are indicative registry values. Tags, hardware requirements and licenses may change. These are starting suggestions, not tested minimums or clinical model recommendations. The current application accepts these three tags; other models are outside its tested scope.

![Model selection and disk-space guidance](docs/screenshots/07-model-disk-check.png)

Return to the command window running the setup guide and press **Ctrl + C** to stop it. Keep the internet connected for the download. Run one of these commands:

**Mac**

```bash
python3 "$HOME/Downloads/local-llm-practice/run.py" pull --model qwen3:1.7b
```

**Windows**

```powershell
py -3 "$HOME\Downloads\local-llm-practice\run.py" pull --model qwen3:1.7b
```

Wait until the download completes. The helper checks the model-drive free space before a new download, and reuses eligible weights already installed. You can change the model tag to one of the other supported tags if you have enough space. Use the same tag in all later commands.

Ollama normally keeps the model files in `~/.ollama/models` (Mac) or `%USERPROFILE%\.ollama\models` (Windows). An `OLLAMA_MODELS` environment variable can override this location. The `doctor` command reports the intended model-store path and drive. Do not delete individual blobs manually. No model weights are included in this repository. Review the license of any model you download.

## 6. Verify real inference without internet access

This is the most important step. On Mac, switch Wi-Fi off from the menu bar. On Windows, press **Windows + A** to open Quick Settings and turn Wi-Fi off. Disconnect Ethernet, tethering and any other network connection as well. Keep the command window open. Run the verification command:

**Mac**

```bash
python3 "$HOME/Downloads/local-llm-practice/run.py" verify --model qwen3:1.7b
```

**Windows**

```powershell
py -3 "$HOME\Downloads\local-llm-practice\run.py" verify --model qwen3:1.7b
```

The command starts a separate Ollama instance on the local computer, checks for its documented cloud-disabled startup marker, and sends a fixed fictional prompt. Successful output includes the generated text, runtime version, installed model digest and timing fields, followed by a `PASS` message. If any check fails, the command stops; it does not invent a response or switch to a cloud service. Do not bypass the check.

**This is your own acceptance test**, not a certification of security. The script cannot determine whether all of your network connections really are disconnected. A real synthetic inference run on a Mac is recorded in [verification](docs/verification.md); Windows inference and installation have not been tested here.

## 7. Start a conversation

Stay offline for your first chat. Run:

**Mac**

```bash
python3 "$HOME/Downloads/local-llm-practice/run.py" --model qwen3:1.7b
```

**Windows**

```powershell
py -3 "$HOME\Downloads\local-llm-practice\run.py" --model qwen3:1.7b
```

The app opens in your browser. If not, copy the printed local address, normally `http://127.0.0.1:8766`. Keep the command window open while you use it. Check the selected model and the **On device** status, and use non-confidential text only. The first response may take longer as Ollama loads the model.

Note accepts up to 12,000 typed characters per message. Its writing shortcuts operate on the most recent reply. Import public standards in References, then select **Review against OPQ** or **Use references**. Relevant passages are selected by local lexical matching, and the exact excerpts used can be inspected beneath the reply. The model cannot establish professional compliance. The larger context can use more memory and make small-model generation slower. Refreshed desktop and mobile screenshots use explicitly labelled scripted replies; they do not represent live model output.

The workspace has a white theme and a dark theme, a prompt library, model setup and privacy guidance. Use the sun/moon button to switch themes.

![Dark theme of the local workspace](docs/screenshots/03-dark-mode.png)

![Reference library on desktop](docs/screenshots/15-references.png)

![Reference library on mobile](docs/screenshots/12-mobile-references.png)

![Conversation settings on mobile](docs/screenshots/13-mobile-settings.png)

### Try these three messages in the same conversation

First, ask for a draft using fictional details:

```text
Draft a brief, warm email for a fictional private practice that is not
accepting new clients. Do not promise future availability. Use a placeholder
for a public professional-directory link. Keep it under 100 words.
```

Then ask a follow-up:

```text
Make it shorter, while preserving the meaning and all constraints.
```

Finally:

```text
Translate your last draft into natural Québec French. Do not add new facts.
```

Check whether the model follows the instructions and uses the previous message. It can still invent information, miss constraints or mistranslate. Treat every answer as a draft. For additional exercises and a small evaluation rubric, see [Prompting a local model](docs/prompting.md).

![Two-turn conversation during application testing](docs/screenshots/02-multiturn-fixture.png)

*This interaction uses the labelled test fixture to demonstrate the conversation flow, not measured language-model quality.*

### How conversation context works

The workspace resends up to five recent complete user/assistant exchanges with the current request, subject to a combined 30,000-character budget and an adaptive model context of up to 12,288 tokens (character counts are approximate token budgets). Older complete turns are omitted when needed; the interface reports these omissions and the selected context. It does not train or change the model with each message, and it does not automatically summarize earlier turns. For a longer exchange, ask for a short summary, review it, and use only the safe information you need in a new chat.

By default conversations stay in the open page's memory. New conversation opens a fresh thread; old threads remain available until the page closes. Settings allows explicit opt-in to unencrypted local browser history and text or JSON exports. Supported browsers also offer an explicit folder picker. Turning off history removes Note's saved browser entry, but not already exported files or forensic traces. Choose a non-synced folder; browser, OS and backup settings remain your responsibility.

## 8. When finished, or when something goes wrong

Select **New conversation**, close the browser tab, then return to the command window and press **Ctrl + C** to stop the workspace and its managed model process. The downloaded model stays on your disk for next time. You do not need to repeat the download for each session.

| Problem | What to do |
| --- | --- |
| `can't open file ... run.py` | The folder path is wrong or the ZIP has not been extracted. Locate the actual `run.py` in Finder/File Explorer. Drag it into the command window after the Python command. |
| Python or Ollama is not found | Reopen the command window after installation. Run the two version checks in Step 3. On Windows, use `python` if the launcher is unavailable and the version is supported. |
| Not enough disk space | Run `doctor`; free space on the model drive before downloading, or choose the smaller supported model. |
| Model not installed | While online, run the `pull` command with the same supported tag. Repeat the offline verification before chatting. |
| Cloud-disabled marker cannot be verified | Update Ollama using its official installer and try again. Do not remove the safety check. |
| Port already in use | Stop the other Local AI session with Ctrl+C. If only the browser port is occupied, use `--port 8767` and open the new address printed in the terminal. |
| Slow response or insufficient memory | Close other memory-intensive applications, use the smallest supported model, shorten the prompt and allow it to load. Do not treat a timeout as proof that the model produced a response. |

To reclaim model space, close the workspace and use Ollama's own model-management commands (`ollama list`, then for example `ollama rm qwen3:1.7b` with the ordinary Ollama service running and the same model store). Removing a model means you will need to download it again to use it. Consult [Ollama's documentation](https://docs.ollama.com/faq) for storage configuration and platform-specific troubleshooting.

## Privacy, limitations and professional responsibilities

This project is designed for proportionate use of AI: learning and generic administrative drafting, not processing clinical information. It starts a loopback-only managed runtime, explicitly disables Ollama cloud features, checks the startup marker, restricts model tags, and does not expose tools, web search or external connectors. It does not intentionally log prompts. Conversation persistence is off by default; local browser history and exports are explicit options. These controls have limitations, and local software cannot guarantee the behaviour of your operating system, browser, other applications or a third-party runtime.

Read [SECURITY.md](SECURITY.md) before use. Avoid identifiable or confidential material, including indirectly identifying case details. Do not rely on this application for clinical decisions, diagnosis, treatment, crisis intervention or record keeping. Review all generated text and independently verify facts and references.

The [Therapist in the Loop website privacy policy](https://therapistintheloop.org/privacy) covers its website and related services, not automatically this downloaded application or the model/runtime. External links only open when you choose them. TIL and OneClick logos are local assets. Do not interpret their inclusion as clinical validation.

For further reading: [Ollama local-only configuration](https://docs.ollama.com/faq), [Canadian privacy regulators' principles for responsible generative AI](https://www.priv.gc.ca/en/privacy-topics/technology/artificial-intelligence/gd_principles_ai/) and [Ordre des psychologues du Québec: psychologie et intelligence artificielle](https://www.ordrepsy.qc.ca/-/psychologie-et-intelligence-artificielle).

## For developers and contributors

The application uses Python's standard library and plain HTML, CSS and JavaScript. No additional Python packages are required for normal operation. Optional local PDF text extraction requires Python's pypdf package (install in your local Python environment); text/Markdown import and pasted excerpts require no dependency. It binds to `127.0.0.1`, with the application on port 8766 and its managed Ollama runtime on port 11435. Do not expose either service to the internet or a local network.

From the extracted project directory, run the regression suite:

```bash
python -m unittest discover -s tests -v
node --test tests/test_history.js
```

Use `python3` or `py -3` if necessary. Node.js is only required for the JavaScript tests. The optional browser test requires Playwright. See the [architecture](docs/architecture.md), [verification protocol](docs/verification.md) and [test results](docs/test-results.txt). The public preview includes test fixtures for developers; the ordinary chat command never falls back to them.

| Verification | Status for this preview |
| --- | --- |
| Python and Chromium browser tests | 31 passed on macOS with Playwright and Chrome |
| JavaScript tests | 12 passed |
| Desktop and mobile UI | Inspected at 375, 390, 768 and 1440 px; screenshots refreshed |
| Actual Ollama generation | Qwen3 1.7B handled a 7,105-character synthetic prompt and follow-up locally |
| Local-only behavior | Cloud-disabled startup marker verified; browser requests stayed on loopback; no external requests observed |
| macOS subprocess startup fixture | Passed 10 consecutive runs; reported pre-existing timeout not reproduced |
| PDF import | Not run; optional `pypdf` package is absent. Text-file import was verified |
| Windows and independent review | Not tested here; security and clinical review remain pending |
| Independent security and clinical review | Pending; no clinical use supported |

Report bugs using only fictional data. Report suspected security issues privately to the maintainer, rather than posting confidential content in GitHub issues. Contributions are welcome to improve the installation guide, accessibility, model verification and AI-literacy exercises. Please do not add clinical workflows without a separate safety and governance review.

## About the project

[![Therapist in the Loop](practice_local/static/til-wordmark.png)](https://therapistintheloop.org/) &nbsp; [![OneClick](practice_local/static/oneclick.png)](https://www.oneclickreceipts.com/)

**[Therapist in the Loop](https://therapistintheloop.org/)** is an AI-literacy initiative for mental health professionals. **[OneClick Practice](https://www.oneclickreceipts.com/)** develops administrative software for independent practitioners. This is a standalone educational project, not a OneClick practice account or a clinical product.

Application source code and original documentation are provided under the [MIT License](LICENSE). Logos, trademarks and third-party models have their own rights and terms; see [branding](docs/branding.md). Model weights and external installers are not distributed here.

## Inference profiles and NoteBench

Note defaults to the `balanced` profile: adaptive context buckets (2,048–12,288 tokens, normally at least 4,096), streamed replies, one loaded model and one parallel request, requested eight-bit key/value cache and Flash Attention on supported backends, and at most 120 seconds of model retention when the OS reports normal memory pressure. For constrained devices, use `python3 run.py serve --model qwen3:1.7b --profile low-memory`; this releases the model after each reply. The `quality` profile requests the full-precision cache with bounded retention. The context estimate is conservative but is not an exact tokenizer; if a long request cannot fit, split it. The Settings panel can release model memory and displays local timings. See [NoteBench](docs/notebench.md) for measurement, interpretation and a blinded writing-quality review workflow.

To compare the current installed Qwen3 1.7B with the legacy configuration, stop Note, then run:

```sh
python3 run.py bench --model qwen3:1.7b --suite smoke --profiles legacy,adaptive-f16,adaptive-q8,balanced
```

No model download, private chat data or cloud service is used by this benchmark. It writes synthetic results locally. The final model/cache configuration must be validated on the target hardware; measured improvements are not guaranteed.
