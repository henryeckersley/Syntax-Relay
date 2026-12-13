"""Build a platform-native, self-contained desktop archive."""
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path
import plistlib
import json

ROOT=Path(__file__).resolve().parents[1]
def run(args,**kwargs):
    subprocess.run([str(x) for x in args],cwd=ROOT,check=True,**kwargs)

def main():
    command=[sys.executable,"-m","PyInstaller","--clean","--noconfirm","--onedir","--name","SyntaxRelay","--noupx",
        "--paths",str(ROOT/"src"),"--collect-all","faster_whisper","--collect-all","ctranslate2","--collect-all","onnxruntime",
        "--collect-all","sherpa_onnx","--collect-all","av","--collect-data","_sounddevice_data","--hidden-import","sounddevice"]
    if sys.platform=="darwin":
        command+=["--windowed","--osx-bundle-identifier","org.syntaxrelay.desktop","--hidden-import","pynput.keyboard._darwin","--hidden-import","pynput._util.darwin"]
    elif sys.platform=="win32":
        command+=["--windowed","--hidden-import","pynput.keyboard._win32","--hidden-import","pynput._util.win32"]
    if sys.platform=="darwin":
        # Generate the real Finder / Dock icon from the same vector glyph used in the app.
        from PySide6.QtWidgets import QApplication
        from syntax_relay.desktop import icon
        app=QApplication.instance() or QApplication([])
        iconset=ROOT/"build"/"Relay.iconset";iconset.mkdir(parents=True,exist_ok=True)
        for size in (16,32,128,256,512):
            for scale in (1,2):
                suffix="@2x" if scale==2 else ""
                if not icon(size*scale).pixmap(size*scale).save(str(iconset/f"icon_{size}x{size}{suffix}.png")):
                    raise RuntimeError("Could not render application icon")
        icns=ROOT/"build"/"Relay.icns";run(["iconutil","-c","icns",iconset,"-o",icns])
        command+=["--icon",str(icns)]
        app.quit()
    command.append(str(ROOT/"scripts"/"frozen_entry.py"))
    run(command,timeout=900)
    dist=ROOT/"dist"
    if sys.platform=="darwin":
        bundle=dist/"SyntaxRelay.app"
        info=bundle/"Contents"/"Info.plist"
        data=plistlib.loads(info.read_bytes())
        data["NSMicrophoneUsageDescription"]="Syntax Relay records only when you request dictation."
        data["CFBundleDisplayName"]="Syntax Relay"
        data["CFBundleName"]="Syntax Relay"
        data["LSApplicationCategoryType"]="public.app-category.developer-tools"
        data["NSHighResolutionCapable"]=True
        info.write_bytes(plistlib.dumps(data))
        run(["codesign","--force","--deep","--sign","-",bundle])
        run(["codesign","--verify","--deep","--strict",bundle])
        binary=bundle/"Contents"/"MacOS"/"SyntaxRelay"
    else:
        bundle=dist/"SyntaxRelay"
        binary=bundle/("SyntaxRelay.exe" if sys.platform=="win32" else "SyntaxRelay")
    run([binary,"--self-test"],timeout=90,env=dict(os.environ,QT_QPA_PLATFORM="offscreen"))
    # Test actual inference inside the packaged macOS program, not only imports.
    if sys.platform=="darwin" and os.environ.get("RELAY_PACKAGED_SPEECH_TEST")=="1":
        fixture=ROOT/"build"/"relay-fixture.wav";aiff=ROOT/"build"/"relay-fixture.aiff"
        run(["say","-r","145","-o",aiff,"X equals five. Print X."])
        run(["afconvert","-f","WAVE","-d","LEI16",aiff,fixture])
        report=ROOT/"build"/"relay-speech.json"
        model_dir=ROOT/"build"/"packaged-models"
        env=dict(os.environ,SYNTAX_RELAY_MODELS=str(model_dir),PYTHONFAULTHANDLER="1")
        run([sys.executable,"-c","from syntax_relay.speech import install_model; install_model('parakeet')"],timeout=300,env=env)
        try:run([binary,"--speech-test",fixture,report],timeout=180,env=env)
        except subprocess.TimeoutExpired:
            stage=report.with_suffix(".stage")
            print("Packaged inference stopped at:",stage.read_text() if stage.exists() else "before entrypoint",flush=True)
            raise
        data=json.loads(report.read_text(encoding="utf-8"));print("Packaged speech:",data,flush=True)
        if data["code"].strip()!="x = 5\nprint(x)":
            raise RuntimeError("Packaged speech failed exact Python fixture")
    out=ROOT/"release";out.mkdir(exist_ok=True)
    name="Syntax-Relay-"+platform.system().lower()+"-"+platform.machine().lower()
    if sys.platform=="darwin":
        run(["ditto","-c","-k","--sequesterRsrc","--keepParent",bundle,out/(name+".zip")])
    elif sys.platform=="win32":
        shutil.make_archive(str(out/name),"zip",dist,bundle.name)
    else:
        shutil.make_archive(str(out/name),"gztar",dist,bundle.name)
    return 0

if __name__=="__main__":
    raise SystemExit(main())
