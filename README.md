# Syntax Relay

**Natural voice coding, with an exact-syntax mode when precision matters.**

A free, local-first desktop dictation workspace for Python, other source languages, and ordinary text. Speak explicit syntax and Relay turns the transcript into editable source. No account, API key, subscription, or inference server. The formatter is usable without installing any speech dependencies.

> Development release (0.2.0). The formatter and core behavior have automated tests. Desktop integration and real microphone recognition require platform testing before relying on this as a daily driver.

## Use in your browser

Open [Syntax Relay](https://syntax-relay.vercel.app/) on a desktop, phone or tablet. No installation, account or API key is required. The browser formatter runs locally in JavaScript. Its default voice engine downloads a pinned quantized Whisper model and runs in a dedicated browser worker using WebAssembly. Browser on-device recognition and explicitly consented browser speech service are optional alternatives. Keyboard dictation and manual entry remain available when speech APIs are absent. The browser edition is not a system-wide keyboard service. The native edition uses faster-whisper; the browser edition uses Transformers.js and ONNX Runtime. First-use model downloads, memory use, speed and microphone support vary by device. Its source is in `web/`.

## Standalone desktop downloads

The [standalone desktop build workflow](https://github.com/henryeckersley/Syntax-Relay/actions/workflows/package.yml) builds and smoke-tests self-contained archives for Apple Silicon and Intel macOS, Windows x64 and Linux x64/ARM64. Open a successful run and download the artifact matching your device. macOS builds are ad-hoc signed only (not Developer ID signed or notarized), Windows builds are unsigned, and Linux still requires compatible system audio/graphics libraries. These are early distribution builds; a successful offscreen test does not establish microphone access or all hardware behavior.

## Quick start — no system Python required

The source installer provides its own architecture-appropriate Python 3.12 runtime using a pinned, checksum-verified upstream uv distribution. It keeps the runtime, application environment and cache inside this clone. It does not require Homebrew, administrator access, a preinstalled Python, or changes to shell profiles.

**macOS (13+) / Linux** from the repository:

```sh
sh scripts/install.sh --launch
```

**Windows x64**, in PowerShell:

```powershell
.\scripts\install.ps1 -Launch
```

Windows ARM has a formatter-only `-Core` profile; native local speech remains unsupported. On Linux, compatible system PortAudio and Qt graphics libraries are still needed. On Debian/Ubuntu use the distribution package manager for these system libraries if missing.

An existing compatible Python 3.11/3.12 can also run `python3 scripts/install.py --launch`; the `--bootstrap` switch provisions the private runtime when needed. Run `git pull --ff-only` before upgrading. The installer preserves previous environments and refuses to overwrite an invalid one. After installation, launch again with `.venv-relay/bin/python -m syntax_relay.cli app` on macOS/Linux or `.venv-relay\Scripts\python.exe -m syntax_relay.cli app` on Windows.

Choose **small.en** for improved accuracy, **base.en** for a faster balance, or **tiny.en** on constrained hardware, and click **Set up voice** or **Install model**. This explicit action downloads the English speech weights (roughly 148 MB for base.en). Tiny is lighter, small/medium trade speed and memory for recognition quality. After installation, recognition runs on the CPU from local files. The desktop starts with optional global keyboard monitoring and automatic insertion disabled on a fresh installation.

1. Select **Python · natural**, **Python · exact commands**, **Generic code**, or **Plain dictation**.
2. Click **Start dictation**, speak naturally and pause between statements, then stop. Alternatively, enable the global hold shortcut in Voice settings and hold **Control + Option/Alt + Space** in your editor. A non-activating indicator shows the recording state. Release to transcribe.
3. Review the editable transcript and formatted output. Correct recognition mistakes and choose **Format transcript** again. Copy the result into your editor.
4. For a faster workflow, opt into copying output after a global shortcut, or opt into guarded single-line paste. Multiline output is never automatically pasted. All automatic clipboard/paste settings reset on restart.

On macOS, allow microphone access for the Python/terminal process and grant Accessibility and Input Monitoring if you enable the global shortcut. The app cannot bypass permission dialogs. On Windows, check microphone privacy settings. Quit from the tray to end background monitoring. Closing the window hides it when a tray is available.

## Device compatibility

The full local speech desktop targets macOS 13+ (Apple Silicon and Intel), 64-bit Windows on x86-64, and modern glibc-based Linux on x86-64 and ARM64. These are targets, not a guarantee for every configuration: wheels, system audio, OS permissions and processor instruction support can vary. The CI matrix publishes actual test results. Windows on ARM currently has no native CTranslate2 wheel in the supported upstream distribution; x64 emulation may work, but is not certified. Linux distributions based on musl, 32-bit systems, iOS, Android and ChromeOS without a supported Linux environment do not have a full supported desktop build.

If native dependencies are unavailable, `python3 scripts/install.py --core` installs the text-to-code CLI into its own environment without speech, Qt or audio libraries. This is an explicit reduced-capability profile, not a substitute for live voice recognition. Run `.venv-relay-core/bin/python -m syntax_relay.cli format "x equals one"` (Windows: `.venv-relay-core\Scripts\python.exe`).

The desktop can still format text and transcribe local audio files if a physical microphone or the system audio service is unavailable. Use the microphone button to retry after changing permissions or the input device. Inference detects available CPU precision and limits worker threads to avoid monopolizing the machine. Start with tiny.en on low-memory or slow machines; base.en is a general-purpose default. Larger models need more memory and time. Native GPU acceleration is not enabled by default.

## Speak naturally

| Spoken | Suggested Python |
| --- | --- |
| def square x, return x times x | `def square(x):` followed by an indented `return x * x` |
| x equals one enter y equals two | `x = 1` then `y = 2` |
| for each i in range ten print i | `for i in range(10):` then indented `print(i)` |
| x equals one return y equals two | two assignments, with an ambiguity warning |
| x equals quote a slash n b quote | a string containing a newline escape |

Pauses and statement context are used to infer structure; there is no requirement to say “new line” after every statement. An isolated `return` in a function remains a Python keyword, while `return` between assignments can be interpreted as a line break with a warning. Inferred code can be wrong. The original transcript remains editable; natural-mode automatic paste is disabled. Exact syntax is available when a phrase must not be interpreted. The engine is a contextual rule-based interpreter, not a general programming-intent generator.

## Speak this

```text
define function square open parenthesis x close parenthesis colon new line indent return x times x
```

```python
def square(x):
    return x * x
```

```text
snake case user name end literal equals string literal Ada Lovelace end literal
```

```python
user_name = "Ada Lovelace"
```

Natural mode infers common function signatures, block indentation, conditional branches and statement boundaries. Explicit `indent`, `dedent` and exact commands remain available for unambiguous structure. Say `string literal … end literal` to protect natural-language contents from syntax replacement. Use `identifier … end literal` for exact capitalization or names that collide with a reserved word. Generic mode supplies symbols and basic common keywords; it is not a JavaScript/Rust/C++ semantic compiler. Plain dictation does not reinterpret spoken programming commands.

See [spoken language reference](docs/COMMANDS.md) for the full grammar, examples and limitations.

## Command line

```sh
# No speech packages required for this command.
python -m pip install .
syntax-relay format 'x equals minus five' --check
syntax-relay format 'def square x return x times x' --natural --check-module
printf 'snake case user count end literal equals three' | syntax-relay format

# Optional audio dependencies, without a graphical desktop.
python -m pip install '.[speech]'
syntax-relay install-model base.en
syntax-relay transcribe ./example.wav --mode python
```

The CLI writes source to standard output and warnings to standard error. `format --check` parses a Python snippet without executing it. Use `format --check-module` to compile a complete module without executing it and detect contextual errors such as a return outside a function. Nonzero return codes report errors or formatter warnings. Use `--mode text` for unmodified dictation or `--mode generic` for other languages.

## Privacy and security

- Microphone capture starts only from a button, tray action, or explicitly enabled hold shortcut. Audio is held in bounded memory; no audio history is written.
- Model download is a separate explicit operation. Recognition loads a known model directory with `local_files_only=True`. There is no remote fallback, runtime account, advertising or transcript analytics in this project.
- The keyboard listener tracks only the three shortcut keys and does not store typing. Output is never run, imported, submitted, or sent as a command.
- Python validation is an AST parse, not execution, and does not prove correctness. Automatic paste is off by default, restricted to single printable lines and TextEdit or Notepad only (integrated-terminal IDEs use manual paste or opt-in clipboard copying) with a best-effort foreground check. It cannot guarantee the same text field inside an editor; do not enable it in a terminal or sensitive field. Copying changes the OS clipboard, which may be synchronized or retained by other software.
- Settings contain model selection, formatting preferences and optional vocabulary. Avoid entering secrets as vocabulary hints. No transcript history is stored by Relay. Third-party dependencies and OS behavior are outside this guarantee.

Read the [threat model](docs/SECURITY.md) and [architecture](docs/ARCHITECTURE.md) for detailed boundaries.

## Development

```sh
python -m pip install -e '.[test]'
python -m pytest -q
python -m compileall -q src
```

CI runs core tests on Python 3.11 and 3.12 on x64 and ARM runners, including Windows ARM. Desktop CI covers Linux x64/ARM64, macOS Intel/Apple Silicon and Windows x64; an additional speech job downloads a model and checks actual local inference against a synthetic speech sample. A separate clean desktop installation matrix validates native dependency imports and an offscreen desktop smoke test. Physical microphones and OS permission prompts still need real-device coverage. See [release checklist](docs/RELEASE.md).

## Credits and license

MIT-licensed original project code. The speech backend uses [faster-whisper](https://github.com/SYSTRAN/faster-whisper), [CTranslate2](https://github.com/OpenNMT/CTranslate2), Whisper model weights, PortAudio, and the libraries listed in `pyproject.toml`. Qt for Python is available under its applicable LGPL/GPL/commercial licenses. Dependencies retain their own licenses. Source installation does not redistribute their binaries or model weights. [Handy](https://github.com/cjpais/Handy) and the [Talon community voice coding](https://talon.wiki/Voice%20Coding/voice-coding-overview/) documentation informed the interaction design; this is an independent implementation, not a fork or affiliated product.

## Guided real-world testing

[Voice and interaction test sheet](docs/VOICE-TESTS.md): spoken Python examples, shortcut and focus tests, download and recovery checks, and a privacy-conscious feedback template. Test targets are not guaranteed recognition results.

### Desktop interfaces

On macOS, `syntax-relay app` opens the AppKit workspace and menu-bar utility, using the system appearance and native visual-effect material. `syntax-relay app --classic` opens the existing cross-platform workspace on Mac as a compatibility option. Windows and Linux retain the cross-platform desktop UI and shared local recognition and formatter. Browser and Windows ARM support remain subject to the documented limitations. Native Mac UI is a development revision until its device and packaged tests pass.

The native Mac interface registers its selected global shortcut with the operating system rather than listening to all key events. If a combination is unavailable, choose another in Settings. Microphone access is still required. The classic Qt interface and other operating systems have their own shortcut permission requirements.

### Overlay-first Mac use

After updating and running `sh scripts/install.sh --launch`, Relay is also available in your user Applications folder (`~/Applications/Relay.app`). This is a source-backed launcher, not a standalone bundled runtime. Close older Relay processes before updating. Enable global dictation and copy in Settings once. F8 is the new default (Fn+F8 if your keyboard treats F8 as media); choose Control+Space or the original chord if the OS reserves it. Configured launches stay in the menu bar. Optional direct insertion requires explicit Accessibility permission and is restricted to unchanged focused editable text areas in supported editors; elsewhere copy/paste remains the safe fallback.

### Recovering a result on Mac

A result that needs review stays visible until opened. Click the island or menu-bar waveform to open the latest result. Recent captures holds up to ten completed captures in memory, including raw transcript and interpreted code. Retry recording uses the last audio still in memory. Quit/restart clears this session history; no audio or transcripts are written to disk. A dot beside the menu-bar waveform indicates an unread result or error.

Mac recognition runs in a separate local process with a bounded pipe protocol. If the model crashes or hangs, the application keeps the last recorded audio in memory and shows a retryable error. Completed capture history remains session-only; a full OS/app termination still clears it. Use Copy latest transcript or copy the result to a document before quitting. No persistent recording history is enabled.

### If the Mac launcher does not open

`~/Applications/Relay.app` is a small source-backed launcher, not the runtime itself. The runtime remains in the repository's `.venv-relay` and `.relay-runtime` directories. `sh scripts/install.sh --launch` now opens the native app directly in Terminal and shows the window during setup, so startup errors are not hidden by LaunchServices. To open an existing installation without reinstalling, run `cd ~/Syntax-Relay && .venv-relay/bin/python -m syntax_relay.cli app --show`. Leave Terminal open while this process runs. If Relay is already running, quit the existing instance from its menu before starting another. No files need to be deleted.

Mac Settings now exposes press-to-start / press-to-stop as an alternative to holding the key. The recording ceiling is five minutes. The menu action **Copy capture diagnostics** reports the selected mode/model, stop reason, captured duration, overflow and elapsed processing time without copying any audio or transcript. This helps distinguish a keyboard release, duration limit, and speech-engine failure. Session history remains private and in memory only.
