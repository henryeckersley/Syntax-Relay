"""Best-effort foreground application identity. Never reads focused text."""
from __future__ import annotations
import sys
import os


def foreground():
    if sys.platform=='darwin':
        from AppKit import NSWorkspace
        app=NSWorkspace.sharedWorkspace().frontmostApplication()
        return ('mac',int(app.processIdentifier())) if app is not None else None
    if sys.platform=='win32':
        import ctypes
        from ctypes import wintypes
        get=ctypes.windll.user32.GetForegroundWindow
        get.restype=wintypes.HWND
        hwnd=get()
        if not hwnd: return None
        pid=wintypes.DWORD()
        ctypes.windll.user32.GetWindowThreadProcessId(wintypes.HWND(hwnd),ctypes.byref(pid))
        return ('win',int(hwnd),pid.value)
    return None


def external_target(value):
    return bool(value and value[-1]!=os.getpid())


def send_paste():
    """Only emits the standard paste shortcut, never Enter or shell commands."""
    from pynput.keyboard import Controller,Key
    keyboard=Controller()
    modifier=Key.cmd if sys.platform=='darwin' else Key.ctrl
    with keyboard.pressed(modifier): keyboard.press('v'); keyboard.release('v')


def allowed_editor(value):
    """Restrict optional automatic paste to known text editors, not shells.

    A known editor may still contain a terminal or other sensitive control;
    the user's per-session opt-in and manual verification remain essential.
    """
    if not value: return False
    if value[0]=='mac':
        from AppKit import NSRunningApplication
        app=NSRunningApplication.runningApplicationWithProcessIdentifier_(value[1])
        return bool(app and app.bundleIdentifier() in {'com.apple.TextEdit'})
    if value[0]=='win':
        import ctypes
        from ctypes import wintypes
        kernel=ctypes.windll.kernel32
        kernel.OpenProcess.argtypes=[wintypes.DWORD,wintypes.BOOL,wintypes.DWORD]
        kernel.OpenProcess.restype=wintypes.HANDLE
        kernel.QueryFullProcessImageNameW.argtypes=[wintypes.HANDLE,wintypes.DWORD,wintypes.LPWSTR,ctypes.POINTER(wintypes.DWORD)]
        kernel.QueryFullProcessImageNameW.restype=wintypes.BOOL
        kernel.CloseHandle.argtypes=[wintypes.HANDLE]
        handle=kernel.OpenProcess(0x1000,False,value[-1])
        if not handle: return False
        try:
            buffer=ctypes.create_unicode_buffer(32768); length=wintypes.DWORD(len(buffer))
            if not kernel.QueryFullProcessImageNameW(handle,0,buffer,ctypes.byref(length)): return False
            return os.path.basename(buffer.value).lower() in {'notepad.exe'}
        finally: kernel.CloseHandle(handle)
    return False
