# Security and privacy

## Threat model

Protect users against accidental background capture, involuntary outbound audio, inadvertent code execution, uncontrolled memory consumption, and silent insertion into another app. This application is not a sandbox and cannot protect against a compromised OS, installed dependencies, malicious local model files, clipboard managers, or someone with access to process memory.

| Boundary | Control | Remaining risk |
|---|---|---|
| Microphone | Explicit start/stop, bounded capture, discard control | OS permissions, audio devices and memory copies outside app control |
| Network | Explicit model install, local directory for recognition, telemetry disabled for model download | Package/model download supply chain; OS/dependency networking not independently audited |
| Model source | Fixed Systran model IDs and pinned upstream commits; no custom remote model input or remote code loader | Local model file integrity is not independently cryptographically verified; validate model provenance before use |
| Code | AST parse or optional module compile without execution; never executes output | Valid source can still be malicious or incorrect if the user runs it |
| Paste | Off by default, session opt-in, printable single line only, TextEdit/Notepad allowlist, foreground identity check twice | Focus can change within editor or during race; clipboard changes and OS clipboard sync |
| Settings | Typed validation, size limit, atomic replace | Local preferences contain optional vocabulary and are not encrypted |
| Audio files | Regular local file, explicit demuxer allowlist, restricted protocol, size and decoded duration limits | Native audio decoder attack surface; avoid untrusted media |
| Global keys | Opt-in and only three keys used for the chord; no stored keystrokes | OS APIs deliver keyboard events to the listener; permission revocation may stop it |

No passwords, tokens, cloud accounts or network services are needed for recognition. Model packages and binary dependencies should come from their original maintainers. Installation runs third-party code with your local permissions; use a virtual environment. Keep Python and dependencies updated. Do not use automatic paste in terminals, password fields, exams or other contexts where insertion is prohibited. Do not treat a Python parse as a safety check.

## Reporting a vulnerability

Report reproducible, non-sensitive details via GitHub private vulnerability reporting when available on the repository. Do not include real recordings, secrets, user clipboard content, or credentials in public issues. Provide version, OS, reproduction steps, expected/actual behavior, and whether data leaves the process. No guaranteed response SLA is offered.
