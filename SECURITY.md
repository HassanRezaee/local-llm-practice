# Security and scope

**This is an educational, single-user reference implementation released as a public preview. It has not been independently security audited, clinically validated, or certified compliant with privacy legislation. Do not use it with client data, clinical records or actual case histories.**

## Threat model

The project aims to keep ordinary generic-text interactions on one computer, with no application-level cloud fallback, reduce inadvertent persistence, and prevent a typical unrelated website from invoking the application's chat endpoint. It assumes a trusted operating system, trusted Python and Ollama installation, and a browser without untrusted extensions. It is not a sandbox against malicious local applications, a compromised model/runtime, another user on the same machine, or forensic recovery. It is not a multi-user server and must not be published on the internet or a local area network.

| Boundary | Implemented control | Residual risk |
| --- | --- | --- |
| Browser → Python | Loopback-only bind, exact Host/Origin check, per-process request token, content type and size checks, no CORS | Local processes can access loopback; no multi-user authentication |
| Browser UI | No external JS, fonts or analytics, restrictive CSP, no database; opt-in unencrypted localStorage for history and public references; safe DOM text rendering, spellcheck disabled on prompt | Browser or OS may persist data, extensions may read memory, clipboard may sync |
| Python → Ollama | Fixed loopback address and port, HTTP client with no redirect/proxy support, no arbitrary endpoint, no tools | Trusted runtime remains part of security boundary |
| Ollama | Own process with cloud disabled, confirmed startup log marker, allowlist of installed local GGUF tags, bounded in-memory retention or immediate unload according to profile and OS pressure; disk KV caching disabled where supported | Tags and metadata are not proof of official weight authenticity; other runtime logs/cache behaviours unverified |
| Input | Persistent scope notice, bounded message count/size and fixed system instructions | No reliable sensitive-data detection, no guarantee the model follows system instructions |
| Output | Text only, no automatic actions, clear draft/demo labels | Hallucinations, harmful or incorrect responses, user may copy unreviewed content |
| Runtime failure | Errors returned locally; no automatic model download, remote routing or fallback | Slow or stuck requests may continue briefly after closing the page; stop the workspace if necessary |

## Operator checklist

- Use an up-to-date personal device, full-disk encryption, appropriate screen locking and restricted local accounts. Do not share the workspace port.
- Install Python and Ollama from official sources. Review the model license and record the tag and digest. Treat downloads as an explicit network-enabled operation.
- Disconnect the network, run the `verify` command and then the first live chat. Check the startup marker and actual response. This does not verify the system against every possible egress mechanism.
- Disable cloud-assisted typing, enhanced spell-check, dictation, browser extensions and clipboard synchronization where appropriate. Never paste confidential or identifying material.
- Clear conversations when finished, close the app and stop the managed runtime. Clearing displayed messages and unloading model weights are not guaranteed secure deletion of data in operating-system caches, logs, memory or backups.
- Do not add attachments, recording, clinical documentation or patient-specific decisions without a separate design and governance process. System prompts and acknowledgement boxes are not clinical safeguards.

## Professional considerations

Local execution does not itself satisfy professional confidentiality, privacy, consent, retention, security or accuracy requirements. Consult your regulator and applicable legal/privacy guidance for any proposed use of personal information. Canadian privacy regulators explicitly discuss necessity, proportionality, safeguards, accuracy and special scrutiny for sensitive contexts. See the [OPC principles](https://www.priv.gc.ca/en/privacy-topics/technology/artificial-intelligence/gd_principles_ai/) and the [OPQ discussion](https://www.ordrepsy.qc.ca/-/psychologie-et-intelligence-artificielle).

Report suspected vulnerabilities privately to the repository owner. Do not include real client information, credentials or clinical content in an issue, screenshot or reproduction. Use synthetic reproduction data only.

## Note local storage and reference library

History and reference persistence are off by default. Explicit opt-in uses browser localStorage scoped to the loopback origin; this is not encryption, authentication or secure deletion. Exports are user-controlled files and may be synchronized by the operating system. Use only non-confidential material. Public reference documents are treated as untrusted data; the assistant uses limited excerpts, not a comprehensive regulatory assessment. Optional PDF extraction processes locally selected PDFs only and is not a sandbox for hostile PDFs; import trusted official publications, or paste text. No cloud extraction or web fetching is implemented. Clearing history does not delete exports or backups.

### In-memory inference cache and performance diagnostics

The balanced profile may retain model weights and conversation-derived KV state in memory for up to 120 seconds after an inference request when memory pressure permits. Use the explicit Free model memory control or exit Note to unload. The low-memory profile unloads after each reply. Disk conversation cache is explicitly disabled using the supported Ollama setting. Unloading is not secure erasure. Streaming uses the same local Host, Origin, token and body-validation controls as ordinary chat. Partial responses are not committed to history; no external telemetry or prompt logging is introduced. NoteBench only uses original fictional test cases checked into the repository; its local outputs are not automatically uploaded.
