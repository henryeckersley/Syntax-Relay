import sys
import pytest
pytestmark=pytest.mark.skipif(sys.platform!="darwin",reason="AppKit is macOS-only")

def test_native_workspace(tmp_path,monkeypatch):
    pytest.importorskip('AppKit')
    from syntax_relay import mac_native as m
    monkeypatch.setenv("SYNTAX_RELAY_MODELS",str(tmp_path/"models"))
    app=m.A.NSApplication.sharedApplication()
    relay=m.Relay.alloc().init().setup(tmp_path/"settings.json")
    try:
        assert relay.window.contentView().isKindOfClass_(m.A.NSVisualEffectView)
        assert isinstance(relay.record,m.ActionButton)
        relay.sampleAction_(None)
        relay.highlight_code()
        assert str(relay.editor.string())=="def square(x):\n    return x * x"
        relay.sourceAction_(None);assert relay.raw_view
        relay.sourceAction_(None);assert not relay.raw_view
        assert str(relay.editor.string())=="def square(x):\n    return x * x"
        relay.simpleSettingsAction_(None);assert relay.simple_preferences is not None
        relay.simple_preferences.orderOut_(None)
        relay.settingsAction_(None);assert relay.preferences is not None
        relay.chord.selectItemAtIndex_(1);relay.saveAction_(None)
        assert relay.settings.shortcut=='ctrl-shift-space'
        assert m.Settings.load(tmp_path/'settings.json').shortcut=='ctrl-shift-space'
        relay.show_hud("Listening")
        assert relay.hud.isVisible()
        assert not relay.hud.isOpaque()
        assert relay.hud.ignoresMouseEvents()
        assert relay.hud.contentView().bounds().size.height==48
        assert relay.island.content.message=="Listening"
        relay.show_hud("Not copied · review",3)
        assert not relay.hud.ignoresMouseEvents()
        relay.show_hud("Listening")
        assert relay.hud.ignoresMouseEvents()
        assert relay.island.content.superview() is not None or relay.hud.contentView()==relay.island.content
    finally:relay.shutdown()
