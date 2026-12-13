"""Opt-in direct selected-text insertion, never a keyboard or shell command.

Only a known editor's unchanged focused AXTextArea is eligible. Clipboard
remains the fallback; arbitrary applications and terminal controls are excluded.
"""
from __future__ import annotations
from .target import foreground,external_target

EDITOR_IDS={"com.apple.TextEdit","com.apple.Notes","com.barebones.bbedit","com.sublimetext.4","com.sublimetext.3"}

def permission(prompt=False):
    import Quartz as Q
    return bool(Q.AXIsProcessTrustedWithOptions({Q.kAXTrustedCheckOptionPrompt:bool(prompt)}))

def _attribute(Q,element,name):
    status,value=Q.AXUIElementCopyAttributeValue(element,name,None)
    return value if status==0 else None

def focused_target():
    try:
        import Quartz as Q
        from AppKit import NSRunningApplication
        origin=foreground()
        if not external_target(origin) or not permission():return None
        app=NSRunningApplication.runningApplicationWithProcessIdentifier_(origin[1])
        if not app or app.bundleIdentifier() not in EDITOR_IDS:return None
        element=_attribute(Q,Q.AXUIElementCreateApplication(origin[1]),Q.kAXFocusedUIElementAttribute)
        if element is None:return None
        role=_attribute(Q,element,Q.kAXRoleAttribute)
        subrole=_attribute(Q,element,Q.kAXSubroleAttribute)
        if role!="AXTextArea" or subrole in ("AXSecureTextField","AXTerminal"):return None
        status,settable=Q.AXUIElementIsAttributeSettable(element,Q.kAXSelectedTextAttribute,None)
        if status or not settable:return None
        selection=_attribute(Q,element,Q.kAXSelectedTextRangeAttribute)
        if selection is None:return None
        ok,span=Q.AXValueGetValue(selection,Q.kAXValueCFRangeType,None)
        if not ok:return None
        selected=_attribute(Q,element,Q.kAXSelectedTextAttribute)
        # Check the exact selection, not just the field identity. Avoid replacing
        # text or a cursor position the user moved during recognition.
        return origin,element,(int(span.location),int(span.length)),selected
    except (ImportError,OSError,AttributeError,TypeError,ValueError):return None

def insert(target,code):
    if not target or not code or len(code)>12000 or "\x00" in code:return False
    try:
        import Quartz as Q
        from CoreFoundation import CFEqual
        current=focused_target()
        if not current or current[0]!=target[0] or not CFEqual(current[1],target[1]) or current[2:]!=target[2:]:return False
        # Write selected text only. This cannot dispatch Return or execute code.
        return Q.AXUIElementSetAttributeValue(current[1],Q.kAXSelectedTextAttribute,code)==0
    except (ImportError,OSError,AttributeError,TypeError,ValueError):return False
