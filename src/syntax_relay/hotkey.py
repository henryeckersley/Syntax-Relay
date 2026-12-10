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


def listen(start,stop):
    from pynput import keyboard
    chord=Chord({keyboard.Key.ctrl,keyboard.Key.alt,keyboard.Key.space},start,stop)
    listener=keyboard.Listener(on_press=lambda k:chord.press(listener.canonical(k)),on_release=lambda k:chord.release(listener.canonical(k)))
    if not listener.IS_TRUSTED: raise PermissionError('Global hotkey needs Accessibility / Input Monitoring permission.')
    listener.start()
    return listener
