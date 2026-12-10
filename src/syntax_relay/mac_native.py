"""Native Mac interface. The local recognizer and formatter are shared with other platforms."""
from __future__ import annotations
import queue
import time
from concurrent.futures import ThreadPoolExecutor
import objc
import AppKit as A
from Foundation import NSObject, NSTimer, NSMakeRect, NSMakeSize, NSURL
from .speech import Recorder, Recognizer, MODELS, installed, install_model, MAX_SECONDS
from .settings import Settings, settings_path
from .natural import format_natural
from .grammar import transform, check_python_module
from .hotkey import listen, SHORTCUTS, shortcut_label

def rect(x,y,w,h): return NSMakeRect(x,y,w,h)
def label(s,size=13,weight=A.NSFontWeightRegular,secondary=False):
    v=A.NSTextField.labelWithString_(s)
    v.setFont_(A.NSFont.systemFontOfSize_weight_(size,weight))
    v.setTextColor_(A.NSColor.secondaryLabelColor() if secondary else A.NSColor.labelColor())
    v.setLineBreakMode_(A.NSLineBreakByTruncatingTail)
    return v
def button(s,target,action,symbol=None):
    b=A.NSButton.buttonWithTitle_target_action_(s,target,action)
    b.setBezelStyle_(A.NSBezelStyleRounded);b.setControlSize_(A.NSControlSizeLarge)
    if symbol:
        b.setImage_(A.NSImage.imageWithSystemSymbolName_accessibilityDescription_(symbol,s))
        b.setImagePosition_(A.NSImageLeft)
    return b
def put(root,v,x,y,w,h):
    v.setFrame_(rect(x,y,w,h));root.addSubview_(v);return v
def checkbox(s,target,action):
    return A.NSButton.checkboxWithTitle_target_action_(s,target,action)
def brand_image(size=128):
    image=A.NSImage.alloc().initWithSize_(NSMakeSize(size,size));image.lockFocus()
    try:
        s=size/128
        A.NSColor.colorWithSRGBRed_green_blue_alpha_(.078,.106,.125,1.).setFill()
        A.NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(rect(3*s,3*s,122*s,122*s),28*s,28*s).fill()
        A.NSColor.colorWithSRGBRed_green_blue_alpha_(.725,.984,.843,1.).setFill()
        for i,h in enumerate((18,35,58,35,18)):
            A.NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(rect((37+12*i)*s,(128-h)/2*s,7*s,h*s),3.5*s,3.5*s).fill()
        A.NSColor.colorWithSRGBRed_green_blue_alpha_(.93,.96,.95,1.).setStroke()
        p=A.NSBezierPath.bezierPath();p.setLineWidth_(2.5*s);p.setLineCapStyle_(A.NSRoundLineCapStyle);p.setLineJoinStyle_(A.NSRoundLineJoinStyle)
        for x,direction in ((26,-1),(102,1)):
            p.moveToPoint_((x*s,48*s));p.lineToPoint_(((x+8*direction)*s,64*s));p.lineToPoint_((x*s,80*s))
        p.stroke()
    finally:image.unlockFocus()
    return image
def motion():
    try:return not A.NSWorkspace.sharedWorkspace().accessibilityDisplayShouldReduceMotion()
    except Exception:return True

class Wave(A.NSView):
    def initWithFrame_(self,frame):
        self=objc.super(Wave,self).initWithFrame_(frame)
        if self is not None:self.level=0.;self.active=False
        return self
    def drawRect_(self,dirty):
        import math
        A.NSColor.systemMintColor().setFill()
        for i in range(7):
            shape=.5+.5*abs(math.sin(i*.9+time.monotonic()*5)) if self.active and motion() else .75
            h=4+min(1.,self.level)*23*shape
            A.NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(rect(2+i*6,(32-h)/2,3,h),1.5,1.5).fill()

class Relay(NSObject):
    @objc.python_method
    def setup(self,path=None):
        self.path=path or settings_path();self.settings=Settings.load(self.path)
        self.state="idle";self.raw="";self.code="";self.warnings=[];self.raw_view=False
        self.events=queue.Queue();self.pool=ThreadPoolExecutor(max_workers=1)
        self.recorder=Recorder();self.recognizer=Recognizer();self.listener=None
        self.generation=0;self.closing=False;self.started=0.;self.hot=False;self.retry=None
        self.hud_until=0.;self.hud_started=0.;self.preferences=None;self.writing=False;self.edit_snapshot=None;self.device=None;self.pending_raw=None
        self.make_window();self.make_hud();self.make_menu()
        self.timer=NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(.05,self,"tick:",None,True)
        self.refresh()
        if self.settings.global_hotkey:self.enable_shortcut(True)
        if installed(self.settings.model):self.submit("loading",lambda:self.recognizer.load(self.settings.model))
        return self

    @objc.python_method
    def make_window(self):
        self.window=A.NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(rect(0,0,660,480),A.NSWindowStyleMaskTitled|A.NSWindowStyleMaskClosable|A.NSWindowStyleMaskMiniaturizable,A.NSBackingStoreBuffered,False)
        self.window.setTitle_("Relay");self.window.setTitlebarAppearsTransparent_(True)
        self.window.setReleasedWhenClosed_(False);self.window.setDelegate_(self);self.window.center()
        root=A.NSVisualEffectView.alloc().initWithFrame_(rect(0,0,660,480))
        root.setMaterial_(A.NSVisualEffectMaterialWindowBackground);root.setBlendingMode_(A.NSVisualEffectBlendingModeBehindWindow);root.setState_(A.NSVisualEffectStateFollowsWindowActiveState)
        self.window.setContentView_(root)
        mark=A.NSImageView.alloc().initWithFrame_(rect(0,0,40,40))
        mark.setImage_(brand_image());mark.setImageScaling_(A.NSImageScaleProportionallyUpOrDown);put(root,mark,26,408,42,42)
        put(root,label("Relay",27,A.NSFontWeightSemibold),77,416,230,32)
        put(root,label("Local voice coding",12,secondary=True),79,399,240,19)
        put(root,button("Settings",self,"settingsAction:","gearshape"),530,418,106,32)
        self.heading=put(root,label("Speak Python.",24,A.NSFontWeightSemibold),26,347,610,32)
        self.detail=put(root,label("Speak normally. Pause between statements.",13,secondary=True),27,321,610,22)
        self.status=put(root,label("Ready",13,A.NSFontWeightMedium),27,288,610,21)
        self.progress=A.NSProgressIndicator.alloc().initWithFrame_(rect(27,277,610,8))
        self.progress.setStyle_(A.NSProgressIndicatorStyleBar);self.progress.setIndeterminate_(True);self.progress.setDisplayedWhenStopped_(False);root.addSubview_(self.progress)
        self.scroll=A.NSScrollView.alloc().initWithFrame_(rect(26,94,608,176))
        self.scroll.setHasVerticalScroller_(True);self.scroll.setAutohidesScrollers_(True);self.scroll.setBorderType_(A.NSBezelBorder)
        self.editor=A.NSTextView.alloc().initWithFrame_(rect(0,0,608,176))
        self.editor.setRichText_(False);self.editor.setAutomaticQuoteSubstitutionEnabled_(False);self.editor.setAutomaticDashSubstitutionEnabled_(False)
        self.editor.setFont_(A.NSFont.monospacedSystemFontOfSize_weight_(14,A.NSFontWeightRegular))
        self.editor.setTextContainerInset_(NSMakeSize(12,10));self.editor.setVerticallyResizable_(True);self.editor.setHorizontallyResizable_(False)
        self.editor.setAutoresizingMask_(A.NSViewWidthSizable);self.editor.textContainer().setWidthTracksTextView_(True)
        self.scroll.setDocumentView_(self.editor);root.addSubview_(self.scroll)
        self.record=put(root,button("Set up voice",self,"recordAction:","mic.fill"),26,44,164,35)
        self.record.setKeyEquivalent_("")
        self.copy=put(root,button("Copy",self,"copyAction:","doc.on.doc"),198,44,92,35)
        self.source=put(root,button("Transcript",self,"sourceAction:"),298,44,114,35)
        self.sample=put(root,button("Try example",self,"sampleAction:"),420,44,117,35)
        self.cancel=put(root,button("Cancel",self,"cancelAction:"),545,44,89,35)
        self.hint=put(root,label(shortcut_label(self.settings.shortcut,True)+"   ·   Enable the shortcut in Settings",11,secondary=True),27,16,610,19)

    @objc.python_method
    def make_hud(self):
        style=A.NSWindowStyleMaskBorderless|A.NSWindowStyleMaskNonactivatingPanel
        self.hud=A.NSPanel.alloc().initWithContentRect_styleMask_backing_defer_(rect(0,0,300,58),style,A.NSBackingStoreBuffered,False)
        self.hud.setOpaque_(False);self.hud.setBackgroundColor_(A.NSColor.clearColor());self.hud.setHasShadow_(True);self.hud.setHidesOnDeactivate_(False)
        self.hud.setIgnoresMouseEvents_(True);self.hud.setLevel_(A.NSFloatingWindowLevel)
        self.hud.setCollectionBehavior_(A.NSWindowCollectionBehaviorCanJoinAllSpaces|A.NSWindowCollectionBehaviorFullScreenAuxiliary)
        glass=A.NSVisualEffectView.alloc().initWithFrame_(rect(0,0,300,58));glass.setMaterial_(A.NSVisualEffectMaterialHUDWindow)
        glass.setBlendingMode_(A.NSVisualEffectBlendingModeBehindWindow);glass.setState_(A.NSVisualEffectStateActive)
        glass.setWantsLayer_(True);glass.layer().setCornerRadius_(29);glass.layer().setMasksToBounds_(True);self.hud.setContentView_(glass)
        self.wave=put(glass,Wave.alloc().initWithFrame_(rect(0,0,46,32)),18,13,46,32)
        self.hud_label=put(glass,label("Listening",14,A.NSFontWeightSemibold),76,18,165,23)
        self.hud_time=put(glass,label("00:00",12,secondary=True),245,18,45,23)

    @objc.python_method
    def show_hud(self,message,seconds=0):
        self.hud_label.setStringValue_(message);self.hud_time.setStringValue_("00:00" if message=="Listening" else "")
        self.wave.active=message=="Listening";self.wave.level=0.
        self.hud_until=time.monotonic()+seconds if seconds else 0.
        if not self.hud.isVisible():
            point=A.NSEvent.mouseLocation()
            screen=next((s for s in A.NSScreen.screens() if s.frame().origin.x<=point.x<s.frame().origin.x+s.frame().size.width and s.frame().origin.y<=point.y<s.frame().origin.y+s.frame().size.height),A.NSScreen.mainScreen())
            if screen:
                f=screen.visibleFrame();self.hud.setFrameOrigin_((f.origin.x+(f.size.width-300)/2,f.origin.y+22))
            self.hud_started=time.monotonic();self.hud.setAlphaValue_(0. if motion() else 1.);self.hud.orderFrontRegardless()

    @objc.python_method
    def make_menu(self):
        self.item=A.NSStatusBar.systemStatusBar().statusItemWithLength_(A.NSVariableStatusItemLength)
        image=A.NSImage.imageWithSystemSymbolName_accessibilityDescription_("waveform","Relay")
        image.setTemplate_(True);self.item.button().setImage_(image)
        menu=A.NSMenu.alloc().initWithTitle_("Relay")
        for title,sel in [("Open Relay","showAction:"),("Start / stop dictation","recordAction:"),("Cancel","cancelAction:"),("Retry recording","retryAction:"),("Open audio file…","audioAction:"),("Settings…","settingsAction:"),("Quit Relay","quitAction:")]:
            m=menu.addItemWithTitle_action_keyEquivalent_(title,sel,"");m.setTarget_(self)
        self.item.setMenu_(menu)
        main=A.NSMenu.alloc().initWithTitle_("Main");app=A.NSMenuItem.alloc().init();main.addItem_(app)
        am=A.NSMenu.alloc().initWithTitle_("Relay")
        for title,sel,key in [("Settings…","settingsAction:",","),("Open audio file…","audioAction:","o"),("Quit Relay","quitAction:","q")]:
            m=am.addItemWithTitle_action_keyEquivalent_(title,sel,key);m.setTarget_(self)
        app.setSubmenu_(am)
        edit=A.NSMenuItem.alloc().init();main.addItem_(edit);em=A.NSMenu.alloc().initWithTitle_("Edit")
        for title,sel,key in [("Undo","undo:","z"),("Cut","cut:","x"),("Copy","copy:","c"),("Paste","paste:","v"),("Select All","selectAll:","a")]:
            em.addItemWithTitle_action_keyEquivalent_(title,sel,key)
        edit.setSubmenu_(em);A.NSApplication.sharedApplication().setMainMenu_(main)

    @objc.python_method
    def say(self,message):
        self.status.setStringValue_(message);self.status.setToolTip_(message)
    @objc.python_method
    def refresh(self):
        idle=self.state=="idle"
        self.record.setEnabled_(idle or self.state=="recording")
        self.record.setTitle_({"recording":"Stop dictation","installing":"Downloading…","loading":"Preparing…","processing":"Transcribing…","discarding":"Cancelling…"}.get(self.state,"Start dictation" if installed(self.settings.model) else "Set up voice"))
        for v in (self.copy,self.source,self.sample):v.setEnabled_(idle)
        self.editor.setEditable_(idle);self.cancel.setEnabled_(self.state in ("recording","processing"))
        if self.state in ("loading","processing","installing"):self.progress.startAnimation_(None)
        else:self.progress.stopAnimation_(None)
        if idle:self.say("Ready to dictate" if installed(self.settings.model) else "First use: download a private voice model.")
    @objc.python_method
    def save(self):
        try:self.settings.save(self.path)
        except OSError:self.say("Settings could not be saved.")
    @objc.python_method
    def enable_shortcut(self,value):
        if self.listener:self.listener.stop();self.listener=None
        if value:
            try:self.listener=listen(lambda:self.events.put(("start",)),lambda:self.events.put(("stop",)),self.settings.shortcut)
            except Exception:
                self.settings.global_hotkey=False;self.save();self.say("Shortcut needs Accessibility / Input Monitoring permission.");return False
        self.settings.global_hotkey=value;self.save();self.hint.setStringValue_(shortcut_label(self.settings.shortcut,True)+("   ·   Enabled" if value else "   ·   Enable in Settings"));return True

    @objc.python_method
    def submit(self,kind,fn):
        self.generation+=1;g=self.generation;self.state=kind;self.progress.setIndeterminate_(True);self.refresh()
        def done(f):
            try:self.events.put(("done",g,kind,f.result(),None))
            except Exception as e:self.events.put(("done",g,kind,None,str(e)[:220]))
        self.pool.submit(fn).add_done_callback(done)

    @objc.python_method
    def setup_voice(self):
        a=A.NSAlert.alloc().init();a.setMessageText_("Download local voice model?")
        sizes={"tiny.en":"75 MB","base.en":"150 MB","small.en":"470 MB","medium.en":"1.5 GB"}
        a.setInformativeText_(f"Relay will download about {sizes[self.settings.model]} from Hugging Face. Audio stays on this computer. No subscription or account.")
        a.addButtonWithTitle_("Download");a.addButtonWithTitle_("Not now")
        if a.runModal()!=A.NSAlertFirstButtonReturn:return
        name=self.settings.model;g=self.generation+1
        self.submit("installing",lambda:install_model(name,progress=lambda n,t:self.events.put(("progress",g,n,t))))
        self.say("Downloading voice files…")

    @objc.python_method
    def start(self,hot=False):
        if self.state!="idle":return
        if self.preferences and self.preferences.isVisible():return
        if not installed(self.settings.model):
            if hot:self.showAction_(None);self.say("Set up voice before using the shortcut.")
            else:self.setup_voice()
            return
        self.hot=hot;self.retry=None;self.edit_snapshot=str(self.editor.string())
        try:self.recorder.start(self.device)
        except Exception as e:self.say("Microphone unavailable. Check System Settings → Privacy & Security.");self.show_hud("Microphone unavailable",3);return
        self.state="recording";self.started=time.monotonic();self.refresh();self.say("Listening");self.show_hud("Listening")

    @objc.python_method
    def stop(self):
        if self.state!="recording":return
        try:audio,overflow=self.recorder.stop()
        except Exception:audio=None;overflow=True
        if audio is None or overflow:self.state="idle";self.refresh();self.say("Recording interrupted. Try again.");self.hud.orderOut_(None);return
        self.retry=audio;self.state="idle";self.recognize()
    @objc.python_method
    def recognize(self):
        if self.retry is None or self.state!="idle":return
        audio=self.retry;name=self.settings.model;mode=self.settings.mode;vocab=self.settings.vocabulary
        self.submit("processing",lambda:self.recognizer.transcribe(audio,name,mode,vocab))
        self.say("Transcribing locally…");self.show_hud("Transcribing…")

    @objc.python_method
    def format(self,raw):
        mode=self.settings.mode
        r=format_natural(raw,indent_width=self.settings.indent) if mode=="python" else transform(raw,"python" if mode=="python-strict" else mode,indent_width=self.settings.indent)
        self.raw=raw;self.code=r.text;self.warnings=list(r.warnings)
        if mode in ("python","python-strict"):
            error=check_python_module(self.code)
            if error:self.warnings.append(error)
        self.raw_view=False;self.source.setTitle_("Transcript");self.editor.setString_(self.code);self.hint.setStringValue_(shortcut_label(self.settings.shortcut,True)+("   ·   Enabled" if self.settings.global_hotkey else "   ·   Enable in Settings"))
        self.say("Review: "+self.warnings[0] if self.warnings else "Ready to copy")
        return r

    def tick_(self,timer):
        now=time.monotonic()
        if self.hud.isVisible():
            self.hud.setAlphaValue_(min(1.,(now-self.hud_started)/.18) if motion() else 1.)
            if self.hud_until and now>=self.hud_until:self.hud.orderOut_(None)
        if self.state=="recording":
            elapsed=int(now-self.started);self.wave.level=min(1.,self.recorder.level()*5);self.wave.setNeedsDisplay_(True)
            self.hud_time.setStringValue_(f"{elapsed//60:02d}:{elapsed%60:02d}")
            if elapsed>=MAX_SECONDS:self.stop()
        for _ in range(100):
            try:e=self.events.get_nowait()
            except queue.Empty:break
            if e[0]=="start":
                if self.hot and self.state=="recording" and self.settings.hotkey_behavior=="toggle":self.stop()
                elif self.state=="idle":self.start(True)
            elif e[0]=="stop":
                if self.hot and self.settings.hotkey_behavior=="hold":self.stop()
            elif e[0]=="progress" and e[1]==self.generation and self.state=="installing":
                _,_,n,t=e
                if t>0:
                    self.progress.setIndeterminate_(False);self.progress.setMaxValue_(t);self.progress.setDoubleValue_(n)
                    self.say(f"Downloading voice · {n} of {t} files")
            elif e[0]=="done" and e[1]==self.generation:
                _,_,kind,value,error=e;discard=self.state=="discarding";self.state="idle";self.refresh()
                if discard:self.retry=None;self.hud.orderOut_(None);continue
                if error:self.say("Could not finish: "+error);self.show_hud("Could not finish",3);continue
                if kind=="installing":self.submit("loading",lambda:self.recognizer.load(self.settings.model))
                elif kind=="processing":
                    if not value:self.say("No speech detected. Retry from the menu bar.");self.show_hud("No speech detected",3);continue
                    self.retry=None
                    if self.raw_view and self.edit_snapshot is not None and self.edit_snapshot!=self.raw and self.edit_snapshot.strip():
                        self.pending_raw=value;self.source.setTitle_("New transcript");self.say("New transcript saved for review. Your current edits were kept.");self.show_hud("Review in Relay",2);continue
                    if not self.raw_view and self.edit_snapshot is not None and self.edit_snapshot!=self.code and self.edit_snapshot.strip():
                        self.pending_raw=value;self.source.setTitle_("New transcript");self.say("New transcript ready. Your edited code is preserved.");self.show_hud("Review in Relay",2);continue
                    try:self.format(value)
                    except Exception as exc:self.say("Review transcript: "+str(exc));self.raw=value;self.raw_view=True;self.editor.setString_(value);self.show_hud("Review transcript",3);continue
                    if self.hot and self.settings.copy_after and not self.warnings and self.code:
                        self.copyAction_(None);self.show_hud("Copied · paste in editor",2)
                    else:self.show_hud("Review in Relay",2)

    def showAction_(self,sender):
        A.NSApplication.sharedApplication().activateIgnoringOtherApps_(True);self.window.makeKeyAndOrderFront_(None)
    def recordAction_(self,sender):
        if self.state=="recording":self.stop()
        elif self.state=="idle":self.start()
    def retryAction_(self,sender):self.recognize()
    def cancelAction_(self,sender):
        if self.state=="recording":
            try:self.recorder.stop(discard=True)
            except Exception:pass
            self.retry=None;self.state="idle";self.refresh()
        elif self.state=="processing":self.state="discarding";self.refresh()
        self.hud.orderOut_(None)
    def sourceAction_(self,sender):
        if self.state!="idle":return
        if self.pending_raw is not None:
            a=A.NSAlert.alloc().init();a.setMessageText_("Open new transcript?");a.setInformativeText_("Your current editor text will be replaced. Copy your edits first if you need them.");a.addButtonWithTitle_("Open transcript");a.addButtonWithTitle_("Keep editing")
            if a.runModal()!=A.NSAlertFirstButtonReturn:return
            value=self.pending_raw;self.pending_raw=None;self.raw=value;self.raw_view=True;self.editor.setString_(value);self.source.setTitle_("Rebuild code");return
        if self.raw_view:
            self.format(str(self.editor.string()))
        else:
            self.code=str(self.editor.string());self.raw_view=True;self.editor.setString_(self.raw);self.source.setTitle_("Rebuild code")
    def sampleAction_(self,sender):
        if self.state=="idle":self.format("def square x\nreturn x times x")
    def copyAction_(self,sender):
        if self.state!="idle" or self.raw_view:return
        code=str(self.editor.string())
        if code:
            p=A.NSPasteboard.generalPasteboard();p.clearContents();p.setString_forType_(code,A.NSPasteboardTypeString);self.say("Copied. Paste into your editor.")
    def audioAction_(self,sender):
        if self.state!="idle":return
        if not installed(self.settings.model):self.setup_voice();return
        panel=A.NSOpenPanel.openPanel();panel.setAllowsMultipleSelection_(False);panel.setCanChooseDirectories_(False);panel.setCanChooseFiles_(True)
        panel.setAllowedFileTypes_(["wav","mp3","m4a","flac","ogg","opus","aac"])
        if panel.runModal()!=A.NSModalResponseOK:return
        path=str(panel.URL().path());self.hot=False;self.edit_snapshot=str(self.editor.string());self.retry=None
        name=self.settings.model;mode=self.settings.mode;vocab=self.settings.vocabulary
        def task():
            from .file_audio import read_audio
            return self.recognizer.transcribe(read_audio(path),name,mode,vocab)
        self.submit("processing",task);self.say("Transcribing local audio file…")
    def permissionAction_(self,sender):
        A.NSWorkspace.sharedWorkspace().openURL_(NSURL.URLWithString_("x-apple.systempreferences:com.apple.preference.security?Privacy_ListenEvent"))
    def settingsAction_(self,sender):
        if self.state!="idle":self.say("Finish the current operation before changing settings.");return
        if self.preferences is None:
            self.preferences=A.NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(rect(0,0,484,438),A.NSWindowStyleMaskTitled|A.NSWindowStyleMaskClosable,A.NSBackingStoreBuffered,False)
            self.preferences.setTitle_("Relay Settings");self.preferences.setReleasedWhenClosed_(False);self.preferences.center()
            root=self.preferences.contentView()
            put(root,label("Dictation",23,A.NSFontWeightSemibold),24,387,430,31)
            put(root,label("Voice quality",13),24,343,150,22)
            self.models=put(root,A.NSPopUpButton.alloc().initWithFrame_pullsDown_(rect(0,0,1,1),False),178,338,280,28)
            self.models.addItemsWithTitles_(list(MODELS))
            put(root,label("Language",13),24,307,150,22)
            self.modes=put(root,A.NSPopUpButton.alloc().initWithFrame_pullsDown_(rect(0,0,1,1),False),178,302,280,28)
            self.modes.addItemsWithTitles_(["Python (natural)","Python (exact)","Generic code","Plain text"])
            put(root,label("Shortcut",13),24,271,150,22)
            self.chord=put(root,A.NSPopUpButton.alloc().initWithFrame_pullsDown_(rect(0,0,1,1),False),178,266,280,28)
            self.chord.addItemsWithTitles_([shortcut_label(x,True) for x in SHORTCUTS])
            self.shortcut=put(root,checkbox("Enable global dictation",self,"saveAction:"),24,233,434,24)
            put(root,button("Keyboard permissions",self,"permissionAction:"),270,229,188,28)
            self.toggle=put(root,checkbox("Press once to start, again to stop",self,"saveAction:"),24,203,434,24)
            self.autocopy=put(root,checkbox("Copy valid code automatically after shortcut",self,"saveAction:"),24,173,434,24)
            put(root,label("Microphone",13),24,135,150,22)
            self.mic=put(root,A.NSPopUpButton.alloc().initWithFrame_pullsDown_(rect(0,0,1,1),False),178,130,280,28)
            self.vocab=put(root,A.NSTextField.alloc().initWithFrame_(rect(0,0,1,1)),24,89,434,26)
            self.vocab.setPlaceholderString_("Vocabulary hints (optional)")
            put(root,label("Audio stays on this computer. Model downloads are explicit.",11,secondary=True),24,52,434,18)
            put(root,button("Done",self,"saveAction:"),370,9,88,28)
        self.models.selectItemWithTitle_(self.settings.model);self.modes.selectItemAtIndex_(["python","python-strict","generic","text"].index(self.settings.mode))
        self.chord.selectItemAtIndex_(SHORTCUTS.index(self.settings.shortcut));self.mic.removeAllItems();self.mic.addItemWithTitle_("System default");self.devices=[None]
        try:
            import sounddevice as sd
            for i,dev in enumerate(sd.query_devices()):
                if dev["max_input_channels"]>0:self.mic.addItemWithTitle_(str(dev["name"])+" ("+str(i)+")");self.devices.append(i)
        except Exception:pass
        self.mic.selectItemAtIndex_(self.devices.index(self.device) if self.device in self.devices else 0)
        self.shortcut.setState_(int(self.settings.global_hotkey));self.toggle.setState_(int(self.settings.hotkey_behavior=="toggle"));self.autocopy.setState_(int(self.settings.copy_after));self.vocab.setStringValue_(self.settings.vocabulary)
        self.preferences.makeKeyAndOrderFront_(None);A.NSApplication.sharedApplication().activateIgnoringOtherApps_(True)
    def saveAction_(self,sender):
        if self.state!="idle":return
        if sender in (self.shortcut,self.toggle,self.autocopy):return
        old=self.settings.model;old_chord=self.settings.shortcut;self.settings.shortcut=SHORTCUTS[self.chord.indexOfSelectedItem()];self.device=self.devices[self.mic.indexOfSelectedItem()];self.settings.model=str(self.models.titleOfSelectedItem())
        self.settings.mode=["python","python-strict","generic","text"][self.modes.indexOfSelectedItem()]
        self.settings.hotkey_behavior="toggle" if self.toggle.state() else "hold";self.settings.copy_after=bool(self.autocopy.state())
        self.settings.vocabulary=str(self.vocab.stringValue())[:500]
        enabled=bool(self.shortcut.state());self.save();self.preferences.orderOut_(None);self.refresh()
        if enabled!=self.settings.global_hotkey or (enabled and old_chord!=self.settings.shortcut):self.enable_shortcut(enabled)
        self.hint.setStringValue_(shortcut_label(self.settings.shortcut,True)+("   ·   Enabled" if self.settings.global_hotkey else "   ·   Enable in Settings"))
        if old!=self.settings.model and installed(self.settings.model):self.submit("loading",lambda:self.recognizer.load(self.settings.model))
    def windowShouldClose_(self,window):
        window.orderOut_(None);return False
    @objc.python_method
    def shutdown(self):
        self.closing=True
        if self.timer:self.timer.invalidate()
        if self.preferences:self.preferences.orderOut_(None)
        if self.listener:self.listener.stop()
        if self.state=="recording":
            try:self.recorder.stop(discard=True)
            except Exception:pass
        self.pool.shutdown(wait=False,cancel_futures=True);self.hud.orderOut_(None);self.window.orderOut_(None)
        A.NSStatusBar.systemStatusBar().removeStatusItem_(self.item)
    def quitAction_(self,sender):
        self.shutdown();A.NSApplication.sharedApplication().terminate_(None)

def run():
    app=A.NSApplication.sharedApplication();app.setActivationPolicy_(A.NSApplicationActivationPolicyRegular);app.setApplicationIconImage_(brand_image())
    relay=Relay.alloc().init().setup();relay.showAction_(None);app.run();return 0
