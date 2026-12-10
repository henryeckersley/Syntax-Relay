"""Hold chord detector; ignores all unrelated keys and never logs keystrokes."""
from __future__ import annotations

class Chord:
    def __init__(self, required, start, stop):
        self.required=frozenset(required); self.down=set(); self.active=False; self.start=start; self.stop=stop
    def press(self,key):
        if key not in self.required: return
        self.down.add(key)
        if not self.active and self.required<=self.down:
            self.active=True; self.start()
    def release(self,key):
        self.down.discard(key)
        if self.active and not self.required<=self.down:
            self.active=False; self.stop()
    def reset(self): self.down.clear(); self.active=False


SHORTCUTS=("ctrl-alt-space","ctrl-shift-space","ctrl-alt-r","f8","ctrl-space")
def shortcut_label(name,mac=False):
    return {
        "ctrl-alt-space":"⌃ ⌥ Space" if mac else "Ctrl + Alt + Space",
        "ctrl-shift-space":"⌃ ⇧ Space" if mac else "Ctrl + Shift + Space",
        "ctrl-alt-r":"⌃ ⌥ R" if mac else "Ctrl + Alt + R",
        "f8":"F8",
        "ctrl-space":"⌃ Space" if mac else "Ctrl + Space",
    }.get(name,"Ctrl + Alt + Space")

def listen(start,stop,shortcut="ctrl-alt-space"):
    from pynput import keyboard
    if shortcut not in SHORTCUTS:raise ValueError("Unsupported shortcut.")
    keys={
        "ctrl-alt-space":{keyboard.Key.ctrl,keyboard.Key.alt,keyboard.Key.space},
        "ctrl-shift-space":{keyboard.Key.ctrl,keyboard.Key.shift,keyboard.Key.space},
        "ctrl-alt-r":{keyboard.Key.ctrl,keyboard.Key.alt,keyboard.KeyCode.from_char("r")},
        "f8":{keyboard.Key.f8},
        "ctrl-space":{keyboard.Key.ctrl,keyboard.Key.space},
    }[shortcut]
    chord=Chord(keys,start,stop)
    listener=keyboard.Listener(on_press=lambda k:chord.press(listener.canonical(k)),on_release=lambda k:chord.release(listener.canonical(k)))
    if not listener.IS_TRUSTED: raise PermissionError('Global hotkey needs Accessibility / Input Monitoring permission.')
    listener.start()
    return listener
