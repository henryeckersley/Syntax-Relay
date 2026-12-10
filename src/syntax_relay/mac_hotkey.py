"""Register one system keyboard shortcut without monitoring other keystrokes.

Uses the macOS HIToolbox event manager on the main thread. No accessibility
permission is needed to register a hotkey. The OS can reject conflicting keys.
"""
import ctypes as C
import threading
from .hotkey import SHORTCUTS

class EventType(C.Structure):
    _fields_=[("eventClass",C.c_uint32),("eventKind",C.c_uint32)]

class HotKeyID(C.Structure):
    _fields_=[("signature",C.c_uint32),("id",C.c_uint32)]

def fourcc(s):return int.from_bytes(s.encode("ascii"),"big")
HANDLER=C.CFUNCTYPE(C.c_int32,C.c_void_p,C.c_void_p,C.c_void_p)
KEYS={
    "ctrl-alt-space":(49,(1<<12)|(1<<11)),
    "ctrl-shift-space":(49,(1<<12)|(1<<9)),
    "ctrl-alt-r":(15,(1<<12)|(1<<11)),
    "f8":(100,0),
    "ctrl-space":(49,1<<12),
}

class Hotkey:
    def __init__(self,start,stop,shortcut):
        if threading.current_thread() is not threading.main_thread():raise RuntimeError("Register the Mac shortcut on the main thread.")
        if shortcut not in SHORTCUTS:raise ValueError("Unsupported shortcut.")
        self.start=start;self.release=stop;self.down=False;self.closed=False
        self.lib=C.CDLL("/System/Library/Frameworks/Carbon.framework/Carbon")
        self.ref=C.c_void_p();self.handler=C.c_void_p();self.identity=HotKeyID(fourcc("Rely"),1)
        lib=self.lib
        lib.GetApplicationEventTarget.argtypes=[];lib.GetApplicationEventTarget.restype=C.c_void_p
        lib.GetEventKind.argtypes=[C.c_void_p];lib.GetEventKind.restype=C.c_uint32
        lib.GetEventParameter.argtypes=[C.c_void_p,C.c_uint32,C.c_uint32,C.c_void_p,C.c_uint32,C.c_void_p,C.c_void_p];lib.GetEventParameter.restype=C.c_int32
        lib.InstallEventHandler.argtypes=[C.c_void_p,HANDLER,C.c_uint32,C.POINTER(EventType),C.c_void_p,C.POINTER(C.c_void_p)];lib.InstallEventHandler.restype=C.c_int32
        lib.RegisterEventHotKey.argtypes=[C.c_uint32,C.c_uint32,HotKeyID,C.c_void_p,C.c_uint32,C.POINTER(C.c_void_p)];lib.RegisterEventHotKey.restype=C.c_int32
        lib.UnregisterEventHotKey.argtypes=[C.c_void_p];lib.UnregisterEventHotKey.restype=C.c_int32
        lib.RemoveEventHandler.argtypes=[C.c_void_p];lib.RemoveEventHandler.restype=C.c_int32
        self.callback=HANDLER(self.handle)
        target=lib.GetApplicationEventTarget()
        if not target:raise RuntimeError("Mac shortcut event target unavailable.")
        events=(EventType*2)(EventType(fourcc("keyb"),5),EventType(fourcc("keyb"),6))
        status=lib.InstallEventHandler(target,self.callback,2,events,None,C.byref(self.handler))
        if status:raise RuntimeError(f"Cannot install Mac shortcut handler ({status}).")
        key,mods=KEYS[shortcut]
        status=lib.RegisterEventHotKey(key,mods,self.identity,target,0,C.byref(self.ref))
        if status:
            self.stop()
            raise RuntimeError(f"Shortcut is unavailable ({status}). Choose another key combination.")
    def handle(self,call,event,user):
        try:
            identity=HotKeyID()
            status=self.lib.GetEventParameter(event,fourcc("----"),fourcc("hkid"),None,C.sizeof(identity),None,C.byref(identity))
            if status or (identity.signature,identity.id)!=(self.identity.signature,self.identity.id):return -9874
            kind=self.lib.GetEventKind(event)
            if self.closed:return -9874
            if kind==5 and not self.down:self.down=True;self.start()
            elif kind==6 and self.down:self.down=False;self.release()
            return 0
        except Exception:return -9874
    def stop(self):
        if self.closed:return
        self.closed=True;self.down=False
        if self.ref:self.lib.UnregisterEventHotKey(self.ref);self.ref=C.c_void_p()
        if self.handler:self.lib.RemoveEventHandler(self.handler);self.handler=C.c_void_p()

def listen(start,stop,shortcut="ctrl-alt-space"):
    return Hotkey(start,stop,shortcut)
