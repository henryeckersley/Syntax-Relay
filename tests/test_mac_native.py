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
        assert relay.island.deadline==0
        relay.show_hud("Could not finish",3)
        assert relay.island.deadline==0
        assert not relay.hud.ignoresMouseEvents()
        relay.state="processing";relay.show_hud("Transcribing…",2);assert relay.island.deadline==0
        relay.state="idle"
        from syntax_relay.grammar import Result
        relay.remember_result("x equals five",Result("x = 5"))
        relay.remember_result("y equals ten",Result("y = 10"))
        assert len(relay.history)==2
        relay.historyAction_(relay.history_menu.itemAtIndex_(1))
        assert str(relay.editor.string())=="x = 5"
        relay.sourceAction_(None);relay.sourceAction_(None)
        assert str(relay.editor.string())=="x = 5"
        relay.show_hud("Listening")
        assert relay.hud.ignoresMouseEvents()
        assert relay.island.content.superview() is not None or relay.hud.contentView()==relay.island.content
    finally:relay.shutdown()


def test_partial_capture_kept_for_review(tmp_path,monkeypatch):
    pytest.importorskip("AppKit")
    from syntax_relay import mac_native as m
    monkeypatch.setenv("SYNTAX_RELAY_MODELS",str(tmp_path/"models"))
    app=m.A.NSApplication.sharedApplication()
    relay=m.Relay.alloc().init().setup(tmp_path/"settings.json")
    class FakeRecorder:
        def stop(self,**kw):return [0.1,0.2],True
    try:
        relay.recorder=FakeRecorder()
        relay.state="recording"
        # Intercept worker submission, not the stop or recovery logic.
        relay.pool.shutdown(wait=False,cancel_futures=True)
        relay.stop()
        assert relay.retry==[0.1,0.2]
        assert "dropped audio" in relay.capture_warning
    except RuntimeError as exc:
        # Executor is deliberately closed; recording must already be retained.
        assert "schedule new futures" in str(exc)
        assert relay.retry==[0.1,0.2]
        assert "dropped audio" in relay.capture_warning
    finally:
        relay.state="idle";relay.shutdown()
