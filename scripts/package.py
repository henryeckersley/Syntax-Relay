"""Build a platform-native, self-contained desktop archive."""
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path
import plistlib

ROOT=Path(__file__).resolve().parents[1]
def run(args,**kwargs):
    subprocess.run([str(x) for x in args],cwd=ROOT,check=True,**kwargs)

def main():
    command=[sys.executable,"-m","PyInstaller","--clean","--noconfirm","--onedir","--name","SyntaxRelay","--noupx",
        "--paths",str(ROOT/"src"),"--collect-all","faster_whisper","--collect-all","ctranslate2","--collect-all","onnxruntime",
        "--collect-all","av","--collect-data","_sounddevice_data","--hidden-import","sounddevice"]
    if sys.platform=="darwin":
        command+=["--windowed","--osx-bundle-identifier","org.syntaxrelay.desktop","--hidden-import","pynput.keyboard._darwin","--hidden-import","pynput._util.darwin"]
    elif sys.platform=="win32":
        command+=["--windowed","--hidden-import","pynput.keyboard._win32","--hidden-import","pynput._util.win32"]
    command.append(str(ROOT/"scripts"/"frozen_entry.py"))
    run(command,timeout=900)
    dist=ROOT/"dist"
    if sys.platform=="darwin":
        bundle=dist/"SyntaxRelay.app"
        info=bundle/"Contents"/"Info.plist"
        data=plistlib.loads(info.read_bytes())
        data["NSMicrophoneUsageDescription"]="Syntax Relay records only when you request dictation."
        info.write_bytes(plistlib.dumps(data))
        run(["codesign","--force","--deep","--sign","-",bundle])
        binary=bundle/"Contents"/"MacOS"/"SyntaxRelay"
    else:
        bundle=dist/"SyntaxRelay"
        binary=bundle/("SyntaxRelay.exe" if sys.platform=="win32" else "SyntaxRelay")
    run([binary,"--self-test"],timeout=90,env=dict(os.environ,QT_QPA_PLATFORM="offscreen"))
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
