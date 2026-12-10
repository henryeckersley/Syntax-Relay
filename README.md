# Syntax Relay

**Speak code, not a description of code.**

A free, local-first desktop dictation workspace for Python, other source languages, and ordinary text. Speak explicit syntax and Relay turns the transcript into editable source. No account, API key, subscription, or inference server. The formatter is usable without installing any speech dependencies.

> Early release (0.1.0). The formatter and core behavior have automated tests. Desktop integration and real microphone recognition require platform testing before relying on this as a daily driver.

## Quick start

Python 3.11 or 3.12 is recommended (3.13 is supported by the project but some native dependency wheels may vary). On macOS and Windows, install Python from [python.org](https://www.python.org/downloads/) or use your preferred package manager.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install '.[desktop]'
syntax-relay app
```

Windows PowerShell: use `py -3.12 -m venv .venv`, then `.\.venv\Scripts\Activate.ps1` (or invoke `.venv\Scripts\python.exe` directly if execution policy prevents activation).

Linux: install the system PortAudio library (e.g. `sudo apt install libportaudio2` on Debian/Ubuntu) and the Qt platform libraries for your desktop. Global hotkeys may work under X11, but Wayland usually restricts them. Manual capture remains available.

Choose **base.en** and click **Install model**. This explicit action downloads the English speech weights (roughly 148 MB for base.en). Tiny is lighter, small/medium trade speed and memory for recognition quality. After installation, recognition runs on the CPU from local files. The desktop starts with optional global keyboard monitoring and automatic insertion disabled on a fresh installation.

1. Select **Python**, **Generic code**, or **Plain dictation**.
2. Click **Start recording**, speak, then stop. Alternatively, enable the global shortcut and hold **Control + Option/Alt + Space** in your editor. Release to transcribe.
3. Review the editable transcript and formatted output. Correct recognition mistakes and choose **Format transcript** again. Copy the result into your editor.
4. For a faster workflow, opt into copying output after a global shortcut, or opt into guarded single-line paste. Multiline output is never automatically pasted. All automatic clipboard/paste settings reset on restart.

On macOS, allow microphone access for the Python/terminal process and grant Accessibility and Input Monitoring if you enable the global shortcut. The app cannot bypass permission dialogs. On Windows, check microphone privacy settings. Quit from the tray to end background monitoring. Closing the window hides it when a tray is available.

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

Say `indent` and `dedent` explicitly for predictable structure. Say `string literal … end literal` to protect natural-language contents from syntax replacement. Use `identifier … end literal` for exact capitalization or names that collide with a reserved word. Generic mode supplies symbols and basic common keywords; it is not a JavaScript/Rust/C++ semantic compiler. Plain dictation does not reinterpret spoken programming commands.

See [spoken language reference](docs/COMMANDS.md) for the full grammar, examples and limitations.

## Command line

```sh
# No speech packages required for this command.
python -m pip install .
syntax-relay format 'x equals minus five' --check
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

CI runs the core tests on Python 3.11 and 3.12 on Linux, macOS and Windows. The desktop smoke test is separate because native packages, permission prompts and physical microphones need additional coverage. See [release checklist](docs/RELEASE.md).

## Credits and license

MIT-licensed original project code. The speech backend uses [faster-whisper](https://github.com/SYSTRAN/faster-whisper), [CTranslate2](https://github.com/OpenNMT/CTranslate2), Whisper model weights, PortAudio, and the libraries listed in `pyproject.toml`. Qt for Python is available under its applicable LGPL/GPL/commercial licenses. Dependencies retain their own licenses. Source installation does not redistribute their binaries or model weights. [Handy](https://github.com/cjpais/Handy) and the [Talon community voice coding](https://talon.wiki/Voice%20Coding/voice-coding-overview/) documentation informed the interaction design; this is an independent implementation, not a fork or affiliated product.
