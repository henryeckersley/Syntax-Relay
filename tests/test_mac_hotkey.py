import sys
import pytest
pytestmark=pytest.mark.skipif(sys.platform!="darwin",reason="macOS-only hotkey")

def test_register_and_unregister():
    pytest.importorskip("AppKit")
    import AppKit
    from syntax_relay.mac_hotkey import listen
    app=AppKit.NSApplication.sharedApplication()
    seen=[]
    first=listen(lambda:seen.append("press"),lambda:seen.append("release"),"ctrl-alt-r")
    try:
        assert first.ref.value
        assert first.handler.value
        assert not seen
    finally:first.stop()
    assert first.closed and not first.ref.value
    first.stop()
    other=listen(lambda:None,lambda:None,"ctrl-alt-r")
    other.stop()
