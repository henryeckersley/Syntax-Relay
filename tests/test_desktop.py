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
