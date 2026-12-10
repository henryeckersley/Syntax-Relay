import json
from syntax_relay.settings import Settings
from syntax_relay.hotkey import Chord,shortcut_label,SHORTCUTS

def test_shortcut_settings(tmp_path):
    p=tmp_path/"settings.json"
    for shortcut in SHORTCUTS:
        settings=Settings(shortcut=shortcut)
        settings.save(p)
        assert Settings.load(p).shortcut==shortcut
        assert shortcut_label(shortcut)
    p.write_text(json.dumps({"shortcut":"arbitrary untrusted shortcut"}))
    assert Settings.load(p).shortcut=="ctrl-alt-space"

def test_hold_chord_ignores_unrelated_and_repeats():
    events=[]
    chord=Chord({"ctrl","alt","space"},lambda:events.append("start"),lambda:events.append("stop"))
    for key in ["ctrl","a","alt","space","space","z"]:chord.press(key)
    chord.release("z")
    assert events==["start"]
    chord.release("space");chord.release("alt");chord.release("ctrl")
    assert events==["start","stop"]
