"""Regression tests for installation; never download packages or alter the host."""
import importlib.util
import subprocess
from pathlib import Path
import pytest

spec = importlib.util.spec_from_file_location("relay_installer", Path(__file__).resolve().parents[1] / "scripts" / "install.py")
installer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(installer)

@pytest.mark.parametrize("version,expected", [([3,9],False),([3,10],False),([3,11],True),([3,12],True),([3,13],False)])
def test_interpreter_version(monkeypatch,version,expected):
    import json
    monkeypatch.setattr(installer.subprocess,"check_output",lambda *a,**k:json.dumps([version,"arm64","python"]))
    assert bool(installer.inspect(["python"])) == expected

def test_missing_python_is_non_destructive(monkeypatch,tmp_path):
    monkeypatch.setattr(installer,"ENV",tmp_path/"env")
    monkeypatch.setattr(installer,"find_python",lambda:None)
    with pytest.raises(RuntimeError,match="Python 3.12"):
        installer.install()
    assert not installer.ENV.exists()

def test_failed_install_never_launches(monkeypatch):
    def fail(*a,**k):
        raise subprocess.CalledProcessError(1,["pip"])
    monkeypatch.setattr(installer,"install",fail)
    monkeypatch.setattr(installer.subprocess,"call",lambda *a,**k:pytest.fail("Unexpected app launch"))
    assert installer.main(["--launch"]) == 1

def test_incompatible_environment_is_preserved(monkeypatch,tmp_path):
    env=tmp_path/"env"
    env.mkdir()
    sentinel=env/"important"
    sentinel.write_text("preserve")
    monkeypatch.setattr(installer,"ENV",env)
    monkeypatch.setattr(installer,"find_python",lambda:"python")
    with pytest.raises(RuntimeError,match="incomplete or incompatible"):
        installer.install()
    assert sentinel.read_text()=="preserve"

def test_install_steps_use_binary_dependencies(monkeypatch,tmp_path):
    env=tmp_path/"env"
    monkeypatch.setattr(installer,"ENV",env)
    monkeypatch.setattr(installer,"find_python",lambda:"python")
    calls=[]
    monkeypatch.setattr(installer,"run",lambda command,**kwargs:calls.append([str(x) for x in command]))
    binary=installer.install()
    assert str(binary).startswith(str(env))
    installs=[call for call in calls if "install" in call]
    assert len(installs)==2
    assert all("--only-binary=:all:" in call for call in installs)
    assert any(call[-1]=="check" for call in calls)
    assert any("sounddevice" in call[-1] for call in calls)


def test_unavailable_audio_does_not_block_install(monkeypatch,tmp_path):
    monkeypatch.setattr(installer,"ENV",tmp_path/"env")
    monkeypatch.setattr(installer,"find_python",lambda:"python")
    def run(command,**kwargs):
        if "sounddevice" in str(command[-1]):
            raise subprocess.CalledProcessError(1,command)
    monkeypatch.setattr(installer,"run",run)
    assert installer.install() == installer.ENV / ("Scripts/python.exe" if installer.sys.platform=="win32" else "bin/python")

def test_bootstrap_uses_private_runtime(monkeypatch,tmp_path):
    monkeypatch.setattr(installer,"ENV",tmp_path/"env")
    monkeypatch.setattr(installer,"find_python",lambda:None)
    monkeypatch.setattr(installer,"inspect",lambda command:("private-python","arm64"))
    commands=[]
    def provision(command,**kwargs):
        commands.append(command)
        return "private-python\n"
    monkeypatch.setattr(installer.subprocess,"check_output",provision)
    monkeypatch.setattr(installer,"run",lambda *a,**k:None)
    installer.install(bootstrap=True)
    assert len(commands)==1
    assert "--runtime-only" in commands[0] or "-RuntimeOnly" in commands[0]


def test_mac_launcher_is_source_backed_and_preserves_other_apps(tmp_path):
    import plistlib
    binary=tmp_path/"folder with spaces"/"python"
    applications=tmp_path/"Applications"
    app=installer.install_mac_launcher(binary,applications)
    assert app.is_dir()
    info=plistlib.loads((app/"Contents"/"Info.plist").read_bytes())
    assert info["CFBundleIdentifier"]=="org.syntaxrelay.source"
    assert "folder with spaces" in (app/"Contents"/"MacOS"/"Relay").read_text()
    assert installer.install_mac_launcher(binary,applications)==app
    info["CFBundleIdentifier"]="other.app"
    (app/"Contents"/"Info.plist").write_bytes(plistlib.dumps(info))
    with pytest.raises(RuntimeError,match="Another"):
        installer.install_mac_launcher(binary,applications)


def test_mac_install_launches_directly_and_reports_failure(monkeypatch,tmp_path):
    monkeypatch.setattr(installer.sys,"platform","darwin")
    binary=tmp_path/"runtime"/"python"
    monkeypatch.setattr(installer,"install",lambda *a,**kw:binary)
    monkeypatch.setattr(installer,"install_mac_launcher",lambda b:tmp_path/"Relay.app")
    calls=[]
    def launch(command,**kw):calls.append(command);return 7
    monkeypatch.setattr(installer.subprocess,"call",launch)
    assert installer.main(["--launch"])==7
    assert calls==[[str(binary),"-m","syntax_relay.cli","app","--show"]]
