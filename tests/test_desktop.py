"""Optional offscreen smoke test; never opens a microphone or downloads a model."""
import os
import pytest
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
pytest.importorskip('PySide6')
from PySide6.QtWidgets import QApplication
from syntax_relay import desktop


def test_workspace(monkeypatch,tmp_path):
    monkeypatch.setattr(desktop,'settings_path',lambda:tmp_path/'settings.json')
    monkeypatch.setenv('SYNTAX_RELAY_MODELS',str(tmp_path/'models'))
    app=QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    win=desktop.Window()
    try:
        assert not win.hotkey.isChecked() and not win.auto.isChecked() and not win.auto_copy.isChecked()
        assert win.settings.hotkey_behavior=='hold'
        win.hotkey_behavior.setCurrentIndex(win.hotkey_behavior.findData('toggle'))
        assert win.settings.hotkey_behavior=='toggle'
        win.show_settings(); assert win.preferences.isVisible(); win.preferences.close()
        win.hud.display('Listening'); assert win.hud.isVisible(); win.hud.hide()
        assert win.record.isEnabled() and win.record.text()=='Set up voice'
        win.raw.setPlainText('def square x, return x times x')
        assert win.reformat().text=='def square(x):\n    return x * x'
        win.raw.setPlainText('x equals one')
        assert win.reformat().text=='x = 1'
        assert win.output.toPlainText()=='x = 1'
        win.mode.setCurrentIndex(win.mode.findData('text'))
        assert win.reformat().text=='x equals one'
        win.clear_text(); assert not win.output.toPlainText()
    finally: win.quit(); win.close()


def test_interrupted_recording_review(monkeypatch,tmp_path):
    monkeypatch.setattr(desktop,'settings_path',lambda:tmp_path/'settings.json')
    monkeypatch.setenv('SYNTAX_RELAY_MODELS',str(tmp_path/'models'))
    app=QApplication.instance() or QApplication([])
    win=desktop.Window()
    try:
        win.mode.setCurrentIndex(win.mode.findData('text'))
        win.auto_copy.setChecked(True)
        win.settings.auto_paste=True
        win.from_hotkey=True
        win.state='recording'
        win.origin='editor'
        for name in ('external_target','allowed_editor'):
            monkeypatch.setattr(desktop,name,lambda target:True)
        monkeypatch.setattr(desktop,'foreground',lambda:'editor')
        monkeypatch.setattr(desktop,'send_paste',lambda:pytest.fail('unexpected paste'))
        monkeypatch.setattr(win.recorder,'stop',lambda:([0.1],True))
        monkeypatch.setattr(win,'submit',lambda kind,task:win.completed(win.generation,kind,'partial words',None))
        win.clipboard_at_start=win.clipboard_generation
        win.finish()
        assert win.retry_audio==[0.1]
        assert win.output.toPlainText()=='partial words'
        assert 'partial transcript' in win.status.text()
        assert win.clipboard_generation==win.clipboard_at_start
        win.overflow=False
        win.clipboard_changed()
        generation=win.clipboard_generation
        win.completed(win.generation,'processing','new words',None)
        assert win.clipboard_generation==generation
    finally: win.quit(); win.close()
