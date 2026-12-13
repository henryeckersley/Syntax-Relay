"""Transparent AppKit island. Uses actual macOS Liquid Glass when available."""
from __future__ import annotations
import math
import time
import objc
import AppKit as A
from Foundation import NSMakeRect, NSAttributedString

WIDTH=264
HEIGHT=48

def rect(x,y,w,h):return NSMakeRect(x,y,w,h)

def reduced_motion():
    try:return bool(A.NSWorkspace.sharedWorkspace().accessibilityDisplayShouldReduceMotion())
    except Exception:return False

class Capsule(A.NSView):
    def initWithFrame_(self,frame):
        self=objc.super(Capsule,self).initWithFrame_(frame)
        if self is not None:self.glass=False;self.message="Listening";self.level=0.;self.elapsed="";self.phase=0.;self.active=False;self.on_review=None
        return self
    def isOpaque(self):return False
    def mouseDown_(self,event):
        if self.on_review:self.on_review()
    def accessibilityPerformPress(self):
        if self.on_review:self.on_review();return True
        return False
    def drawRect_(self,dirty):
        bounds=self.bounds();w=bounds.size.width;h=bounds.size.height
        # The tint preserves legibility on light backgrounds while allowing
        # the real system glass and desktop refraction underneath to show.
        path=A.NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(rect(1,1,w-2,h-2),h/2-1,h/2-1)
        A.NSColor.colorWithSRGBRed_green_blue_alpha_(.045,.06,.08,.83 if self.glass else .94).setFill();path.fill()
        A.NSColor.colorWithWhite_alpha_(1,.16).setStroke();path.setLineWidth_(.8);path.stroke()
        ink=A.NSColor.whiteColor()
        accent=A.NSColor.colorWithSRGBRed_green_blue_alpha_(.72,.97,.83,1)
        accent.setFill()
        processing=self.message in ("Transcribing…","Interpreting…","Preparing…","Preparing voice…")
        for i in range(7):
            shape=.48+.52*abs(math.sin(i*.87+self.phase)) if not reduced_motion() else .65
            amount=min(1.,max(0.,self.level))*23*shape if self.active else (9*shape if processing else 3)
            bh=4+amount
            A.NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(rect(19+i*5.5,(h-bh)/2,3,bh),1.5,1.5).fill()
        text=self.message
        if self.on_review:
            if text.startswith("Not copied"):text="Review · not copied ›"
            elif text.startswith("Copied"):text="Copied · review ›"
            elif text.startswith(("No speech","Could not finish","Microphone unavailable","Recording interrupted")):text=text.split(" · ")[0]+" ›"
            else:text="Open result ›"
        self.draw_text(text,68,WIDTH-80-(43 if self.elapsed else 0),13,A.NSFontWeightMedium,ink)
        if self.elapsed:
            tone=A.NSColor.colorWithWhite_alpha_(1,.68)
            self.draw_text(self.elapsed,WIDTH-49,40,11,A.NSFontWeightRegular,tone)
    @objc.python_method
    def draw_text(self,text,x,w,size,weight,color):
        attrs={A.NSFontAttributeName:A.NSFont.systemFontOfSize_weight_(size,weight),A.NSForegroundColorAttributeName:color}
        s=NSAttributedString.alloc().initWithString_attributes_(text,attrs);height=s.size().height
        s.drawInRect_(rect(x,(HEIGHT-height)/2,w,height))
    @objc.python_method
    def update_state(self,message,level=0.,elapsed=""):
        self.message=message;self.level=level;self.elapsed=elapsed;self.active=message=="Listening"
        if not reduced_motion():self.phase+=.24
        self.setAccessibilityLabel_(message+(" "+elapsed if elapsed else ""))
        self.setNeedsDisplay_(True)

class Island:
    def __init__(self):
        style=A.NSWindowStyleMaskBorderless|A.NSWindowStyleMaskNonactivatingPanel
        self.panel=A.NSPanel.alloc().initWithContentRect_styleMask_backing_defer_(rect(0,0,WIDTH,HEIGHT),style,A.NSBackingStoreBuffered,False)
        self.panel.setOpaque_(False);self.panel.setBackgroundColor_(A.NSColor.clearColor());self.panel.setHasShadow_(False)
        self.panel.setHidesOnDeactivate_(False);self.panel.setIgnoresMouseEvents_(True);self.panel.setLevel_(A.NSFloatingWindowLevel)
        self.panel.setCollectionBehavior_(A.NSWindowCollectionBehaviorCanJoinAllSpaces|A.NSWindowCollectionBehaviorFullScreenAuxiliary)
        self.content=Capsule.alloc().initWithFrame_(rect(0,0,WIDTH,HEIGHT))
        self.content.setAccessibilityElement_(True)
        self.material="transparent capsule"
        # Use Apple's actual system-provided adaptive glass, not an imitation.
        # Runtime lookup keeps older macOS and older PyObjC SDKs supported.
        try:
            glass_class=objc.lookUpClass("NSGlassEffectView")
            glass=glass_class.alloc().initWithFrame_(rect(0,0,WIDTH,HEIGHT))
            glass.setCornerRadius_(HEIGHT/2)
            # The glass is a background only. Draw the legible foreground in
            # a separate transparent sibling, so cached view captures and
            # non-key panels do not lose the content in the glass compositor.
            root=A.NSView.alloc().initWithFrame_(rect(0,0,WIDTH,HEIGHT))
            root.setAppearance_(A.NSAppearance.appearanceNamed_(A.NSAppearanceNameDarkAqua))
            bg=A.NSView.alloc().initWithFrame_(rect(0,0,WIDTH,HEIGHT))
            glass.setContentView_(bg)
            if glass.respondsToSelector_("setTintColor:"):
                glass.setTintColor_(A.NSColor.colorWithSRGBRed_green_blue_alpha_(.08,.10,.13,.70))
            self.content.glass=True
            root.addSubview_(glass);root.addSubview_(self.content)
            self.panel.setContentView_(root);self.material="Liquid Glass"
        except (AttributeError,objc.nosuchclass_error,TypeError,ValueError):
            self.content.glass=False;self.panel.setContentView_(self.content)
        self.deadline=0.;self.shown=0.;self.message="Listening"
    def show(self,message,seconds=0,on_review=None):
        self.content.on_review=on_review
        self.panel.setIgnoresMouseEvents_(on_review is None)
        self.message=message;self.content.update_state(message)
        self.deadline=time.monotonic()+seconds if seconds else 0.
        if not self.panel.isVisible():
            point=A.NSEvent.mouseLocation()
            screen=next((s for s in A.NSScreen.screens() if s.frame().origin.x<=point.x<s.frame().origin.x+s.frame().size.width and s.frame().origin.y<=point.y<s.frame().origin.y+s.frame().size.height),A.NSScreen.mainScreen())
            if screen:
                f=screen.visibleFrame();self.panel.setFrameOrigin_((f.origin.x+(f.size.width-WIDTH)/2,f.origin.y+14))
            self.shown=time.monotonic();self.panel.setAlphaValue_(1. if reduced_motion() else 0.)
            self.panel.orderFrontRegardless()
    def tick(self,level=0.,elapsed=""):
        if not self.panel.isVisible():return
        now=time.monotonic()
        if self.deadline and now>=self.deadline:self.hide();return
        self.panel.setAlphaValue_(1. if reduced_motion() else min(1.,(now-self.shown)/.16))
        self.content.update_state(self.message,level,elapsed)
        self.panel.contentView().displayIfNeeded()
    def hide(self):
        self.deadline=0.;self.content.on_review=None;self.panel.setIgnoresMouseEvents_(True);self.panel.orderOut_(None)
