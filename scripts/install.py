#!/usr/bin/env python3
"""Install and launch Relay without relying on the active shell environment.

This bootstrap intentionally runs on older Python versions (3.8+).
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
ENV = ROOT / ".venv-relay"
SUPPORTED = {(3, 11), (3, 12)}
PROBE = "import json,sys,platform; print(json.dumps([list(sys.version_info[:2]),platform.machine(),sys.executable]))"
SMOKE = "import numpy, av, ctranslate2, onnxruntime, faster_whisper, sherpa_onnx; from PySide6.QtWidgets import QApplication; from syntax_relay.grammar import transform; assert transform('x equals one','python').text == 'x = 1'"

def candidates():
    yield [sys.executable]
    if sys.platform == "win32":
        yield ["py", "-3.12"]
        yield ["py", "-3.11"]
    for name in ("python3.12", "python3.11"):
        for location in ("/opt/homebrew/bin", "/usr/local/bin", "/Library/Frameworks/Python.framework/Versions/" + name[6:] + "/bin"):
            p = Path(location) / name
            if p.is_file():
                yield [str(p)]
        if shutil.which(name):
            yield [name]

def inspect(command):
    try:
        output = subprocess.check_output(command + ["-c", PROBE], text=True, timeout=10, stderr=subprocess.DEVNULL)
        version, machine, executable = json.loads(output)
        if tuple(version) in SUPPORTED:
            return executable, machine
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return None

def find_python():
    for command in candidates():
        result = inspect(command)
        if result:
            return result[0]
    return None

def run(command, timeout=1200, **kwargs):
    subprocess.run([str(x) for x in command], cwd=str(ROOT), check=True, timeout=timeout, **kwargs)

def install(bootstrap=False, core=False):
    if sys.platform == "darwin" and not core:
        import platform
        version = platform.mac_ver()[0]
        if version and int(version.split(".")[0]) < 13:
            raise RuntimeError("Desktop installation requires macOS 13 or newer.")
    print("\nRelay setup · no system changes, no administrator access.", flush=True)
    print("[1/5] Find the application runtime", flush=True)
    python = find_python()
    if not python and bootstrap:
        print("Preparing a private Python 3.12 runtime...", flush=True)
        if sys.platform in ("darwin", "linux"):
            command=["sh",str(ROOT/"scripts"/"install.sh"),"--runtime-only"]
        elif sys.platform=="win32":
            command=["powershell","-NoProfile","-File",str(ROOT/"scripts"/"install.ps1"),"-RuntimeOnly"]
        else:
            raise RuntimeError("No private runtime is available for this platform.")
        candidate=subprocess.check_output(command,cwd=str(ROOT),text=True,timeout=1200).strip()
        result=inspect([candidate])
        if result: python=result[0]
    if not python:
        raise RuntimeError("A supported Python 3.12 or 3.11 was not found. Run scripts/install.sh (macOS/Linux) or scripts/install.ps1 (Windows) to provision a private runtime.")
    env = ROOT / ".venv-relay-core" if core else ENV
    binary = env / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    if env.exists() and (not (env / "pyvenv.cfg").is_file() or not inspect([str(binary)])):
        raise RuntimeError("Existing .venv-relay is incomplete or incompatible. Rename that folder to preserve it, then rerun.")
    if not env.exists():
        print("Creating isolated environment with " + python, flush=True)
        run([python, "-m", "venv", env])
    print("[2/5] Prepare installation tools", flush=True)
    pip = [binary, "-m", "pip", "--disable-pip-version-check"]
    run(pip + ["install", "--upgrade", "--only-binary=:all:", "pip>=25", "setuptools>=77", "wheel"])
    print("[3/5] Install application components (network and disk speed determine duration)", flush=True)
    if core:
        run(pip + ["install", "--only-binary=:all:", "."])
        print("[4/5] Check installed dependencies", flush=True)
        run(pip + ["check"], timeout=60)
        run([binary, "-m", "syntax_relay.cli", "format", "x equals one", "--check-module"], timeout=60)
        print("[5/5] Formatter ready.", flush=True)
        return binary
    print("Downloads are standard Python packages, not your microphone recordings.", flush=True)
    run(pip + ["install", "--only-binary=:all:", ".[desktop]"])
    print("[4/5] Verify installed dependencies and application imports", flush=True)
    run(pip + ["check"], timeout=60)
    run([binary, "-c", SMOKE], timeout=60)
    try:
        run([binary, "-c", "import sounddevice as sd; print(sd.query_devices())"], timeout=30)
    except (OSError, subprocess.SubprocessError):
        print("Microphone backend unavailable. Text formatting and audio-file transcription remain available. Check system audio services and permissions.", file=sys.stderr, flush=True)
    print("[5/5] Installation checks passed. Relay is ready to open.", flush=True)
    return binary

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bootstrap", action="store_true", help="Provision a private Python 3.12 runtime if necessary")
    parser.add_argument("--launch", action="store_true", help="Launch the app only after installation passes")
    parser.add_argument("--check", action="store_true", help="Find a supported Python without installing anything")
    parser.add_argument("--core", action="store_true", help="Install the dependency-free command-line formatter only")
    args = parser.parse_args(argv)
    try:
        if args.check:
            found = find_python()
            print(found or "No supported Python 3.11 or 3.12 found.")
            return 0 if found else 1
        if args.core and args.launch:
            raise RuntimeError("--core installs the formatter, not the desktop application; omit --launch.")
        binary = install(args.bootstrap, core=args.core)
        if args.launch:
            return subprocess.call([str(binary), "-m", "syntax_relay.cli", "app"], cwd=str(ROOT))
        print("Launch using: " + str(binary) + (" -m syntax_relay.cli format --help" if args.core else " -m syntax_relay.cli app"))
        return 0
    except KeyboardInterrupt:
        print("\nCancelled. No existing environment was deleted.", file=sys.stderr)
        return 130
    except (OSError, RuntimeError, subprocess.SubprocessError, ValueError) as exc:
        print("Installation stopped: " + str(exc), file=sys.stderr)
        print("Setup did not finish; no app was launched and existing files were preserved. Rerun the same command after fixing the error. If you need help, share the last error lines (remove any private paths or credentials).", file=sys.stderr)
        return 1

if __name__ == "__main__":
    raise SystemExit(main())
