"""Native Mac interface. The local recognizer and formatter are shared with other platforms."""
from __future__ import annotations
import queue
import time
import io
import keyword
import tokenize
from concurrent.futures import ThreadPoolExecutor
import objc
import AppKit as A
from Foundation import NSObject, NSTimer, NSMakeRect, NSMakeSize, NSURL, NSAttributedString
from .speech import Recorder, Recognizer, MODELS, installed, install_model, RATE, MAX_SECONDS, recommended_model, model_size
from .settings import Settings, settings_path
from .natural import format_natural
from .interpret import interpret
from .voice_worker import VoiceWorker
from .context import vocabulary_from_source
from .grammar import transform, check_python_module
from .hotkey import SHORTCUTS, shortcut_label
from .mac_hotkey import listen
from .mac_island import Island
from .target import foreground, external_target
from .mac_insert import focused_target, insert, permission

def rect(x,y,w,h): return NSMakeRect(x,y,w,h)
def label(s,size=13,weight=A.NSFontWeightRegular,secondary=False):
    v=A.NSTextField.labelWithString_(s)
    v.setFont_(A.NSFont.systemFontOfSize_weight_(size,weight))
    v.setTextColor_(A.NSColor.secondaryLabelColor() if secondary else A.NSColor.labelColor())
    v.setLineBreakMode_(A.NSLineBreakByTruncatingTail)
    return v
def color(hex_value):
    rgb=int(hex_value.lstrip("#"),16)
    return A.NSColor.colorWithSRGBRed_green_blue_alpha_(((rgb>>16)&255)/255,((rgb>>8)&255)/255,(rgb&255)/255,1.)

def dark(view):
    return view.effectiveAppearance().bestMatchFromAppearancesWithNames_([A.NSAppearanceNameAqua,A.NSAppearanceNameDarkAqua])==A.NSAppearanceNameDarkAqua

class Surface(A.NSView):
    """Native drawing for editorial surfaces, respecting light/dark appearance."""
    def drawRect_(self,dirty):
        is_dark=dark(self);bounds=self.bounds()
        path=A.NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(rect(.5,.5,bounds.size.width-1,bounds.size.height-1),13,13)
        color("#22272e" if is_dark else "#ffffff").setFill();path.fill()
        color("#383f48" if is_dark else "#dce1e5").setStroke();path.setLineWidth_(1);path.stroke()

class ActionButton(A.NSButton):
    def drawRect_(self,dirty):
        is_dark=dark(self);enabled=self.isEnabled();pressed=self.cell().isHighlighted();primary=getattr(self,"primary",False)
        if primary:
            bg=("#b9fbd7" if is_dark else "#12694c") if enabled else ("#373f43" if is_dark else "#e2e8e5")
            ink=("#12291f" if is_dark else "#ffffff") if enabled else ("#87918b" if is_dark else "#78867f")
        else:
            bg=("#30373f" if is_dark else "#eaf0f2") if enabled else ("#2a2e34" if is_dark else "#f2f4f5")
            ink=("#edf2f6" if is_dark else "#26333a") if enabled else ("#79828d" if is_dark else "#9aa3a9")
        bounds=self.bounds()
        path=A.NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(rect(1,1,bounds.size.width-2,bounds.size.height-2),9,9)
        color(bg).setFill();path.fill()
        if pressed and enabled:
            A.NSColor.colorWithWhite_alpha_(0,.12).setFill();path.fill()
        if self.window() and self.window().firstResponder()==self:
            A.NSColor.keyboardFocusIndicatorColor().setStroke();path.setLineWidth_(2);path.stroke()
        attrs={A.NSFontAttributeName:A.NSFont.systemFontOfSize_weight_(13,A.NSFontWeightSemibold if primary else A.NSFontWeightMedium),A.NSForegroundColorAttributeName:color(ink)}
        text=NSAttributedString.alloc().initWithString_attributes_(self.title(),attrs);size=text.size()
        text.drawInRect_(rect(max(4,(bounds.size.width-size.width)/2),(bounds.size.height-size.height)/2,min(size.width,bounds.size.width-8),size.height))

def button(s,target,action,symbol=None,primary=False):
    # Native NSButton handles mouse, keyboard and accessibility. Only its chrome is custom.
    b=ActionButton.alloc().initWithFrame_(rect(0,0,1,1))
    b.setButtonType_(A.NSMomentaryPushInButton);b.setBordered_(False);b.setTitle_(s);b.setTarget_(target);b.setAction_(action)
    b.primary=primary;b.setFocusRingType_(A.NSFocusRingTypeExterior);b.setToolTip_(s)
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
        if not self.path.exists():self.settings.model=recommended_model()
        if not self.settings.mac_island_v2:
            if self.settings.shortcut=="ctrl-alt-space":self.settings.shortcut="f8"
            self.settings.mac_island_v2=True
            try:self.settings.save(self.path)
            except OSError:pass
        self.state="idle";self.raw="";self.code="";self.warnings=[];self.raw_view=False
        self.events=queue.Queue();self.pool=ThreadPoolExecutor(max_workers=1)
        self.recorder=Recorder();self.recognizer=VoiceWorker();self.listener=None
        self.generation=0;self.closing=False;self.started=0.;self.hot=False;self.retry=None;self.origin=None;self.insertion_target=None;self.pending_model=None
        self.preferences=None;self.simple_preferences=None;self.writing=False;self.edit_snapshot=None;self.device=None;self.pending_raw=None;self.previous_edit=None;self.clipboard_at_start=None;self.history=[];self.unreviewed=False;self.transcript_snapshot=None;self.capture_failed=False;self.capture_warning=None;self.last_capture_info={};self.processing_started=0.
        self.make_window();self.make_hud();self.make_menu()
        self.timer=NSTimer.timerWithTimeInterval_target_selector_userInfo_repeats_(.05,self,"tick:",None,True)
        from Foundation import NSRunLoop, NSRunLoopCommonModes
        NSRunLoop.mainRunLoop().addTimer_forMode_(self.timer,NSRunLoopCommonModes)
        self.refresh()
        if self.settings.global_hotkey:
            if not self.enable_shortcut(True) and self.settings.shortcut=="f8":
                self.settings.shortcut="ctrl-alt-space";self.enable_shortcut(True)
        if installed(self.settings.model):self.submit("loading",lambda:self.recognizer.load(self.settings.model))
        return self

    @objc.python_method
    def make_window(self):
        # A review document, not a dashboard. The result is the central content.
        w,h=680,494
        style=A.NSWindowStyleMaskTitled|A.NSWindowStyleMaskClosable|A.NSWindowStyleMaskMiniaturizable|A.NSWindowStyleMaskResizable
        self.window=A.NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(rect(0,0,w,h),style,A.NSBackingStoreBuffered,False)
        self.window.setTitle_("Relay");self.window.setTitleVisibility_(A.NSWindowTitleHidden);self.window.setTitlebarAppearsTransparent_(True)
        self.window.setContentMinSize_(NSMakeSize(620,420));self.window.setReleasedWhenClosed_(False);self.window.setDelegate_(self);self.window.center()
        root=A.NSVisualEffectView.alloc().initWithFrame_(rect(0,0,w,h))
        root.setMaterial_(A.NSVisualEffectMaterialWindowBackground);root.setBlendingMode_(A.NSVisualEffectBlendingModeBehindWindow);root.setState_(A.NSVisualEffectStateFollowsWindowActiveState)
        self.window.setContentView_(root)
        def anchor(v,mask):v.setAutoresizingMask_(mask);return v
        top=A.NSViewMinYMargin;stretch=A.NSViewWidthSizable;right=A.NSViewMinXMargin
        anchor(put(root,label("Latest capture",24,A.NSFontWeightSemibold),26,h-56,w-160,32),top|stretch)
        anchor(put(root,button("Settings",self,"simpleSettingsAction:"),w-112,h-53,86,29),top|right)
        self.status=anchor(put(root,label("Ready",13,A.NSFontWeightMedium),27,h-101,w-54,40),top|stretch)
        self.status.setMaximumNumberOfLines_(2);self.status.setLineBreakMode_(A.NSLineBreakByWordWrapping)
        self.detail=anchor(put(root,label("Use your shortcut in any editor.",11,secondary=True),27,h-119,w-54,17),top|stretch)
        # Keep waveform in the island only; no second animated widget in review.
        self.workspace_wave=Wave.alloc().initWithFrame_(rect(0,0,46,32))
        self.progress=A.NSProgressIndicator.alloc().initWithFrame_(rect(27,h-128,w-54,4))
        self.progress.setStyle_(A.NSProgressIndicatorStyleBar);self.progress.setIndeterminate_(True);self.progress.setDisplayedWhenStopped_(False);root.addSubview_(self.progress);anchor(self.progress,top|stretch)
        surface=anchor(put(root,Surface.alloc().initWithFrame_(rect(0,0,1,1)),26,76,w-52,h-213),stretch|A.NSViewHeightSizable)
        sh=surface.bounds().size.height;sw=surface.bounds().size.width
        self.mode_label=anchor(put(surface,label("PYTHON  /  OUTPUT",11,A.NSFontWeightMedium,True),14,sh-33,300,23),top|stretch)
        self.source=anchor(put(surface,button("Transcript",self,"sourceAction:"),sw-116,sh-36,104,28),top|right)
        self.scroll=A.NSScrollView.alloc().initWithFrame_(rect(8,8,sw-16,sh-48))
        self.scroll.setHasVerticalScroller_(True);self.scroll.setAutohidesScrollers_(True);self.scroll.setBorderType_(A.NSNoBorder);self.scroll.setDrawsBackground_(False)
        self.editor=A.NSTextView.alloc().initWithFrame_(rect(0,0,sw-16,sh-48))
        self.editor.setRichText_(False);self.editor.setAutomaticQuoteSubstitutionEnabled_(False);self.editor.setAutomaticDashSubstitutionEnabled_(False)
        self.editor.setFont_(A.NSFont.monospacedSystemFontOfSize_weight_(14,A.NSFontWeightRegular));self.editor.setDrawsBackground_(False)
        self.editor.setTextContainerInset_(NSMakeSize(12,10));self.editor.setVerticallyResizable_(True);self.editor.setHorizontallyResizable_(False)
        self.editor.setAutoresizingMask_(A.NSViewWidthSizable);self.editor.textContainer().setWidthTracksTextView_(True);self.editor.setDelegate_(self)
        self.scroll.setDocumentView_(self.editor);surface.addSubview_(self.scroll);anchor(self.scroll,stretch|A.NSViewHeightSizable)
        self.record=put(root,button("Set up voice",self,"recordAction:"),26,28,174,36)
        self.record.setKeyEquivalent_("")
        self.copy=anchor(put(root,button("Copy code",self,"copyAction:",primary=True),w-154,28,128,36),right)
        self.cancel=put(root,button("Cancel",self,"cancelAction:"),208,28,96,36);self.cancel.setHidden_(True)
        self.sample=button("Try an example",self,"sampleAction:");self.sample.setHidden_(True)
        self.hint=anchor(put(root,label(shortcut_label(self.settings.shortcut,True)+"   ·   Enable the shortcut in Settings",11,secondary=True),27,8,w-54,16),stretch)

    @objc.python_method
    def highlight_code(self):
        if self.writing:return
        value=str(self.editor.string());storage=self.editor.textStorage()
        if len(value)>50000:return
        self.writing=True;undo=self.editor.undoManager()
        if undo:undo.disableUndoRegistration()
        storage.beginEditing()
        try:
            full=(0,storage.length())
            storage.setAttributes_range_({A.NSFontAttributeName:A.NSFont.monospacedSystemFontOfSize_weight_(14,A.NSFontWeightRegular),A.NSForegroundColorAttributeName:A.NSColor.labelColor()},full)
            if self.raw_view or self.settings.mode not in ("python","python-strict"):return
            lines=value.splitlines(keepends=True) or [""]
            starts=[0]
            for line in lines:starts.append(starts[-1]+len(line.encode("utf-16-le"))//2)
            palette={"keyword":"#c6a5ff" if dark(self.editor) else "#7842a2","string":"#a7e2b5" if dark(self.editor) else "#26713e","number":"#f4ca9b" if dark(self.editor) else "#9e521d","comment":"#9aa8b7" if dark(self.editor) else "#637581","builtin":"#8cc8ff" if dark(self.editor) else "#1762a3"}
            builtins={"print","range","len","enumerate","zip","sum","int","str","list","dict","set","tuple","max","min","abs"}
            try:
                for t in tokenize.generate_tokens(io.StringIO(value).readline):
                    kind=("keyword" if t.type==tokenize.NAME and keyword.iskeyword(t.string) else "builtin" if t.type==tokenize.NAME and t.string in builtins else "string" if t.type==tokenize.STRING else "number" if t.type==tokenize.NUMBER else "comment" if t.type==tokenize.COMMENT else None)
                    if not kind:continue
                    row,col=t.start;erow,ecol=t.end
                    if row>len(lines) or erow>len(lines):continue
                    left=starts[row-1]+len(lines[row-1][:col].encode("utf-16-le"))//2
                    right=starts[erow-1]+len(lines[erow-1][:ecol].encode("utf-16-le"))//2
                    if right>left and right<=storage.length():storage.addAttribute_value_range_(A.NSForegroundColorAttributeName,color(palette[kind]),(left,right-left))
            except (tokenize.TokenError,IndentationError,SyntaxError):pass
        finally:
            storage.endEditing()
            if undo:undo.enableUndoRegistration()
            self.writing=False

    def textDidChange_(self,notification):
        self.highlight_code()

    @objc.python_method
    def make_hud(self):
        self.island=Island();self.hud=self.island.panel
    @objc.python_method
    def show_hud(self,message,seconds=0):
        review=message.startswith(("Not copied","Copied · review","Review in Relay","Review transcript","Code ready","Could not finish","No speech","Microphone unavailable","Recording interrupted"))
        busy=self.state in ("processing","discarding")
        if review:self.unreviewed=True
        self.island.show(message,0 if review or busy else seconds,on_review=self.open_review if review else None)
        if getattr(self,"item",None):
            self.item.button().setTitle_(" •" if self.unreviewed else "")

    @objc.python_method
    def open_review(self):
        self.showAction_(None)

    @objc.python_method
    def remember_result(self,raw,prepared):
        # Keep the last ten completed captures in RAM only. Never save to disk.
        self.history.append((raw,prepared))
        del self.history[:-10]
        self.rebuild_history_menu()

    @objc.python_method
    def rebuild_history_menu(self):
        if not getattr(self,"history_menu",None):return
        self.history_menu.removeAllItems()
        for i in range(len(self.history)-1,-1,-1):
            item=self.history_menu.addItemWithTitle_action_keyEquivalent_(f"Capture {len(self.history)-i} (most recent first)","historyAction:","")
            item.setTarget_(self);item.setTag_(i)
        if not self.history:
            item=self.history_menu.addItemWithTitle_action_keyEquivalent_("No completed captures",None,"")
            item.setEnabled_(False)

    def historyAction_(self,sender):
        if self.state!="idle":return
        i=sender.tag()
        if not 0<=i<len(self.history):return
        raw,result=self.history[i]
        self.previous_edit=(self.raw,self.code,self.raw_view,str(self.editor.string()),list(self.warnings))
        self.capture_failed=False;self.format(raw,result);self.showAction_(None)
        self.say("Recovered capture. Copy when ready.")

    @objc.python_method
    def make_menu(self):
        self.item=A.NSStatusBar.systemStatusBar().statusItemWithLength_(A.NSVariableStatusItemLength)
        image=A.NSImage.imageWithSystemSymbolName_accessibilityDescription_("waveform","Relay")
        image.setTemplate_(True);self.item.button().setImage_(image)
        menu=A.NSMenu.alloc().initWithTitle_("Relay")
        for title,sel in [("Open Relay / latest result","showAction:"),("Copy latest transcript","copyTranscriptAction:"),("Copy capture diagnostics","copyDiagnosticsAction:"),("Start / stop dictation","recordAction:"),("Cancel","cancelAction:"),("Retry recording","retryAction:"),("Improve voice recognition…","upgradeVoiceAction:"),("Improve code understanding…","upgradeAIAction:"),("Learn names from Python file…","learnNamesAction:"),("Copy latest code","copyAction:"),("Restore previous edit","restoreEditAction:"),("Open audio file…","audioAction:"),("Try an example","sampleAction:"),("Settings…","simpleSettingsAction:"),("Advanced settings…","settingsAction:"),("Quit Relay","quitAction:")]:
            m=menu.addItemWithTitle_action_keyEquivalent_(title,sel,"");m.setTarget_(self)
        self.history_menu=A.NSMenu.alloc().initWithTitle_("Recent captures")
        history_item=menu.addItemWithTitle_action_keyEquivalent_("Recent captures",None,"");history_item.setSubmenu_(self.history_menu)
        self.rebuild_history_menu();self.item.setMenu_(menu)
        main=A.NSMenu.alloc().initWithTitle_("Main");app=A.NSMenuItem.alloc().init();main.addItem_(app)
        am=A.NSMenu.alloc().initWithTitle_("Relay")
        for title,sel,key in [("Settings…","simpleSettingsAction:",","),("Open audio file…","audioAction:","o"),("Quit Relay","quitAction:","q")]:
            m=am.addItemWithTitle_action_keyEquivalent_(title,sel,key);m.setTarget_(self)
        app.setSubmenu_(am)
        edit=A.NSMenuItem.alloc().init();main.addItem_(edit);em=A.NSMenu.alloc().initWithTitle_("Edit")
        for title,sel,key in [("Undo","undo:","z"),("Cut","cut:","x"),("Copy","copy:","c"),("Paste","paste:","v"),("Select All","selectAll:","a")]:
            em.addItemWithTitle_action_keyEquivalent_(title,sel,key)
        edit.setSubmenu_(em);A.NSApplication.sharedApplication().setMainMenu_(main)

    @objc.python_method
    def say(self,message):
        self.status.setStringValue_(message);self.status.setToolTip_(message)
        if getattr(self,"simple_preferences",None):self.simple_status.setStringValue_(message);self.simple_status.setToolTip_(message)
    @objc.python_method
    def refresh(self):
        idle=self.state=="idle"
        self.record.setEnabled_(idle or self.state=="recording")
        self.record.setTitle_({"recording":"Stop dictation","installing":"Downloading…","installing-ai":"Downloading…","loading":"Preparing…","processing":"Transcribing…","discarding":"Cancelling…"}.get(self.state,"Start dictation" if installed(self.settings.model) else "Set up voice"))
        for v in (self.copy,self.source,self.sample):v.setEnabled_(idle)
        self.editor.setEditable_(idle);self.cancel.setEnabled_(self.state in ("recording","processing"));self.cancel.setHidden_(self.state not in ("recording","processing"));self.sample.setHidden_(True);self.workspace_wave.active=self.state=="recording";self.workspace_wave.level=0.;self.workspace_wave.setNeedsDisplay_(True)
        self.mode_label.setStringValue_(("PYTHON" if self.settings.mode in ("python","python-strict") else "TEXT" if self.settings.mode=="text" else "CODE")+("  /  TRANSCRIPT" if self.raw_view else "  /  OUTPUT"))
        if self.state in ("loading","processing","installing","installing-ai"):self.progress.startAnimation_(None)
        else:self.progress.stopAnimation_(None)
        if idle:self.say("Ready to dictate" if installed(self.settings.model) else "First use: download a private voice model.")
        if getattr(self,"simple_preferences",None):
            self.simple_voice.setEnabled_(idle);self.simple_done.setEnabled_(idle);self.simple_shortcut.setEnabled_(idle);self.simple_finish.setEnabled_(idle);self.simple_hold.setEnabled_(idle)
            self.simple_voice.setTitle_("Voice ready" if installed(self.settings.model) else "Set up voice")
    @objc.python_method
    def save(self):
        try:self.settings.save(self.path)
        except OSError:self.say("Settings could not be saved.")
    @objc.python_method
    def enable_shortcut(self,value):
        if self.listener:self.listener.stop();self.listener=None
        if value:
            try:self.listener=listen(lambda:self.events.put(("start",)),lambda:self.events.put(("stop",)),self.settings.shortcut)
            except Exception as exc:
                self.settings.global_hotkey=False;self.save();self.say(str(exc));self.hint.setStringValue_("Choose another shortcut in Settings");return False
        self.settings.global_hotkey=value;self.save();self.hint.setStringValue_(shortcut_label(self.settings.shortcut,True)+("   ·   Enabled" if value else "   ·   Enable in Settings"));return True

    @objc.python_method
    def submit(self,kind,fn):
        self.generation+=1;g=self.generation;self.state=kind;self.progress.setIndeterminate_(True);self.refresh()
        def done(f):
            try:self.events.put(("done",g,kind,f.result(),None))
            except Exception as e:self.events.put(("done",g,kind,None,str(e)[:220]))
        self.pool.submit(fn).add_done_callback(done)

    @objc.python_method
    def setup_voice(self,name=None):
        name=name or self.settings.model
        a=A.NSAlert.alloc().init();a.setMessageText_("Set up local voice?")
        size=model_size(name)
        a.setInformativeText_(f"Relay will download {size} from Hugging Face. Audio stays on this computer. No subscription or account.")
        a.addButtonWithTitle_("Download");a.addButtonWithTitle_("Not now")
        if a.runModal()!=A.NSAlertFirstButtonReturn:return
        self.pending_model=name;g=self.generation+1
        self.submit("installing",lambda:install_model(name,progress=lambda n,t:self.events.put(("progress",g,n,t))))
        self.say("Downloading voice files…")

    @objc.python_method
    def start(self,hot=False):
        if self.state!="idle":return
        if (self.preferences and self.preferences.isVisible()) or (getattr(self,"simple_preferences",None) and self.simple_preferences.isVisible()):return
        if not installed(self.settings.model):
            if hot:self.showAction_(None);self.say("Set up voice before using the shortcut.")
            else:self.setup_voice()
            return
        self.capture_failed=False;self.hot=hot;self.edit_snapshot=str(self.editor.string());self.clipboard_at_start=A.NSPasteboard.generalPasteboard().changeCount() if hot else None;self.origin=foreground() if hot else None;self.insertion_target=focused_target() if hot and self.settings.insert_after else None
        try:self.recorder.start(self.device)
        except Exception as e:self.capture_failed=True;self.retry=None;self.say("Microphone unavailable. Check System Settings → Privacy & Security.");self.show_hud("Microphone unavailable",3);return
        self.retry=None;self.capture_warning=None;self.state="recording";self.started=time.monotonic();self.refresh();self.say("Listening");self.show_hud("Listening")

    @objc.python_method
    def stop(self,reason="button"):
        if self.state!="recording":return
        try:audio,overflow=self.recorder.stop()
        except Exception:audio=None;overflow=True
        self.last_capture_info={"stop_reason":reason,"elapsed_seconds":round(time.monotonic()-self.started,2),"audio_seconds":round(len(audio)/RATE,2) if audio is not None else 0,"overflow":bool(overflow),"model":self.settings.model,"mode":self.settings.mode,"shortcut":self.settings.shortcut,"shortcut_behavior":self.settings.hotkey_behavior}
        if audio is None or not len(audio):self.capture_failed=True;self.retry=None;self.state="idle";self.refresh();self.say("Recording interrupted. Try again.");self.show_hud("Recording interrupted");return
        # PortAudio overflow may leave a useful partial recording. Preserve it
        # for review rather than throwing away the entire capture.
        if overflow:self.capture_warning="Microphone reported dropped audio. Verify the result against what you said."
        if reason=="limit":self.capture_warning=f"Recording reached the {MAX_SECONDS}-second limit. Verify the end of the capture."
        self.retry=audio;self.state="idle";self.recognize()
    @objc.python_method
    def recognize(self):
        if self.retry is None or self.state!="idle":return
        audio=self.retry;name=self.settings.model;mode=self.settings.mode;vocab=self.settings.vocabulary
        self.processing_started=time.monotonic()
        self.submit("processing",lambda:self.process_audio(audio,name,mode,vocab))
        self.say("Transcribing locally…");self.show_hud("Transcribing…")

    @objc.python_method
    def process_audio(self,audio,name,mode,vocab):
        outcome=self.recognizer.dictate(audio,name,mode,vocab,self.settings.indent)
        return outcome.transcript,outcome.result

    @objc.python_method
    def format(self,raw,prepared=None):
        mode=self.settings.mode
        r=prepared if prepared is not None else (interpret(raw,indent_width=self.settings.indent) if mode=="python" else transform(raw,"python" if mode=="python-strict" else mode,indent_width=self.settings.indent))
        self.raw=raw;self.code=r.text;self.warnings=list(r.warnings)
        if mode in ("python","python-strict"):
            error=check_python_module(self.code)
            if error:self.warnings.append(error)
        self.raw_view=False;self.source.setTitle_("Transcript");self.editor.setString_(self.code);self.highlight_code();self.mode_label.setStringValue_(("PYTHON" if mode in ("python","python-strict") else "TEXT" if mode=="text" else "CODE")+"  /  OUTPUT");self.hint.setStringValue_(shortcut_label(self.settings.shortcut,True)+("   ·   Enabled" if self.settings.global_hotkey else "   ·   Enable in Settings"))
        self.say("Review: "+self.warnings[0] if self.warnings else "Ready to copy")
        return r

    def tick_(self,timer):
        # A failed UI update must not silently kill the timer or discard audio.
        try:self.tick_impl()
        except Exception as exc:
            if self.state=="processing":return  # worker completion still pending
            self.state="idle"
            try:self.refresh();self.say("Interface error. Open the latest result or retry recording.");self.show_hud("Could not finish")
            except Exception:pass

    @objc.python_method
    def tick_impl(self):
        now=time.monotonic()
        if self.state=="recording":
            elapsed=int(now-self.started);level=min(1.,self.recorder.level()*5)
            self.workspace_wave.level=level;self.workspace_wave.setNeedsDisplay_(True)
            self.island.tick(level,f"{elapsed//60:02d}:{elapsed%60:02d}")
            if elapsed>=MAX_SECONDS:self.stop("limit")
        else:self.island.tick()
        for _ in range(100):
            try:e=self.events.get_nowait()
            except queue.Empty:break
            if e[0]=="start":
                if self.hot and self.state=="recording" and self.settings.hotkey_behavior=="toggle":self.stop("second_press")
                elif self.state=="idle":self.start(True)
                elif self.state=="loading":self.show_hud("Preparing voice…",2)
                elif self.state in ("processing","discarding"):self.show_hud("Transcribing…")
            elif e[0]=="stop":
                if self.hot and self.settings.hotkey_behavior=="hold":self.stop("key_release")
            elif e[0]=="progress" and e[1]==self.generation and self.state in ("installing","installing-ai"):
                _,_,n,t=e
                if t>0:
                    self.progress.setIndeterminate_(False);self.progress.setMaxValue_(t);self.progress.setDoubleValue_(n)
                    self.say(f"Downloading local components · {n} of {t} complete")
            elif e[0]=="done" and e[1]==self.generation:
                _,_,kind,value,error=e;discard=self.state=="discarding";self.state="idle";self.refresh()
                if kind=="processing":self.last_capture_info.update(processing_seconds=round(max(0,time.monotonic()-self.processing_started),2),outcome="cancelled" if discard else "error" if error else "completed")
                if discard:self.retry=None;self.capture_failed=True;self.hud.orderOut_(None);continue
                if error:
                    self.pending_model=None
                    if kind=="processing":self.capture_failed=True
                    self.say("Could not finish: "+error+(" The editor contains the previous result." if kind=="processing" else ""));self.show_hud("Could not finish",3);continue
                if kind=="installing":
                    if self.pending_model:self.settings.model=self.pending_model;self.pending_model=None;self.save()
                    self.submit("loading",lambda:self.recognizer.load(self.settings.model))
                elif kind=="loading":
                    if self.settings.global_hotkey:self.show_hud("Relay ready · "+shortcut_label(self.settings.shortcut,True),2)
                elif kind=="installing-ai":self.say("Local code understanding is ready.");self.show_hud("AI ready",2)
                elif kind=="processing":
                    prepared=None
                    if isinstance(value,tuple):value,prepared=value
                    if not value:self.capture_failed=True;self.say("No speech detected. Previous result unchanged. Retry recording.");self.show_hud("No speech · not copied",3);continue
                    # A completed capture must not be suppressed because the
                    # preceding capture was edited. Keep one prior edit in memory.
                    if self.edit_snapshot is not None and self.edit_snapshot.strip() and self.edit_snapshot!=(self.raw if self.raw_view else self.code):
                        self.previous_edit=(self.raw,self.code,self.raw_view,self.edit_snapshot,list(self.warnings))
                    self.pending_raw=None
                    if self.capture_warning and prepared is not None:
                        from .grammar import Result
                        prepared=Result(prepared.text,tuple(dict.fromkeys((*prepared.warnings,self.capture_warning))))
                    self.remember_result(value,prepared)
                    try:self.format(value,prepared)
                    except Exception as exc:self.say("Review transcript: "+str(exc));self.raw=value;self.raw_view=True;self.editor.setString_(value);self.show_hud("Review transcript",3);continue
                    self.capture_failed=False
                    if prepared is not None and not prepared.text and value:
                        self.raw_view=True;self.transcript_snapshot=None;self.editor.setString_(value);self.source.setTitle_("Rebuild code");self.mode_label.setStringValue_("TRANSCRIPT / EDITABLE");self.highlight_code();self.show_hud("Review transcript");continue
                    self.warnings=list(dict.fromkeys((*self.warnings,*self.recognizer.last_diagnostics)))
                    if self.recognizer.last_diagnostics:self.say("Review: "+self.recognizer.last_diagnostics[0])
                    if self.hot and self.settings.insert_after and not self.warnings and self.code and insert(self.insertion_target,self.code):
                        self.say("Inserted into the original editor.");self.show_hud("Inserted",1.4)
                    elif self.hot and (self.settings.copy_after or self.settings.insert_after) and self.code and (self.settings.mode not in ("python","python-strict") or check_python_module(self.code) is None) and self.clipboard_at_start==A.NSPasteboard.generalPasteboard().changeCount():
                        if self.copy_code():self.show_hud("Copied · review" if self.warnings else "Copied · ⌘ V",2.5)
                        else:self.show_hud("Not copied · review")
                    else:
                        needs_review=bool(self.warnings or (self.hot and (self.settings.copy_after or self.settings.insert_after)))
                        self.show_hud("Not copied · review" if needs_review else "Code ready")

    def showAction_(self,sender):
        app=A.NSApplication.sharedApplication();app.setActivationPolicy_(A.NSApplicationActivationPolicyRegular);app.activateIgnoringOtherApps_(True);self.window.makeKeyAndOrderFront_(None)
        if self.state=="idle":
            self.unreviewed=False;self.item.button().setTitle_("");self.island.hide()
    def recordAction_(self,sender):
        if self.state=="recording":self.stop()
        elif self.state=="idle":self.start()
    def retryAction_(self,sender):
        # Retrying a result must never insert a second copy into an editor.
        if self.state!="idle":return
        if self.retry is None:self.showAction_(None);self.say("No recording is available to retry.");return
        self.hot=False;self.insertion_target=None;self.recognize()
    def learnNamesAction_(self,sender):
        if self.state!="idle":return
        panel=A.NSOpenPanel.openPanel();panel.setAllowsMultipleSelection_(False);panel.setCanChooseDirectories_(False);panel.setAllowedFileTypes_(["py"])
        panel.setMessage_("Choose a Python file. Relay retains only identifier names, not code, strings, comments or the file path.")
        if panel.runModal()!=A.NSModalResponseOK:return
        try:
            from pathlib import Path
            import tokenize
            path=Path(str(panel.URL().path()))
            if path.stat().st_size>1_000_000:raise ValueError("Choose a Python file smaller than 1 MB.")
            with tokenize.open(path) as f:words=vocabulary_from_source(f.read())
            if not words:self.say("No useful identifiers found.");return
            names=list(dict.fromkeys(x.strip() for x in (self.settings.vocabulary+", "+words).split(",") if x.strip()))
            selected=[]
            for name in names:
                if len(", ".join([*selected,name]))<=500:selected.append(name)
            self.settings.vocabulary=", ".join(selected);self.save();self.show_hud("Vocabulary updated",2)
        except (OSError,ValueError,SyntaxError,UnicodeError) as exc:self.showAction_(None);self.say(str(exc))
    def upgradeAIAction_(self,sender):
        if self.state!="idle":return
        from . import local_ai
        self.showAction_(None)
        if local_ai.ready():self.say("Local AI interpretation is already enabled.");return
        if not local_ai.target():self.say("Local AI is unavailable on this architecture.");return
        a=A.NSAlert.alloc().init();a.setMessageText_("Improve spoken-code understanding?")
        a.setInformativeText_("Download the open-source Qwen Coder model (1.12 GB) and llama.cpp runtime. Both downloads are checksum verified. Audio and code stay on this computer. Relay uses the model only when ordinary formatting is uncertain.")
        a.addButtonWithTitle_("Download");a.addButtonWithTitle_("Not now")
        if a.runModal()!=A.NSAlertFirstButtonReturn:return
        generation=self.generation+1
        self.submit("installing-ai",lambda:local_ai.install(lambda n,t:self.events.put(("progress",generation,n,t))));self.say("Downloading local code interpreter…")
    def upgradeVoiceAction_(self,sender):
        if self.state!="idle":return
        self.showAction_(None)
        name=recommended_model()
        if name==self.settings.model:
            if name=="parakeet" and not installed("turbo"):
                alert=A.NSAlert.alloc().init();alert.setMessageText_("Add a second speech engine?");alert.setInformativeText_("Keep fast Parakeet for ordinary speech and use Whisper Turbo for uncertain technical words. Requires an additional local model download. Audio stays on your Mac.");alert.addButtonWithTitle_("Download");alert.addButtonWithTitle_("Not now")
                if alert.runModal()==A.NSAlertFirstButtonReturn:
                    self.pending_model="parakeet";generation=self.generation+1;self.submit("installing",lambda:install_model("turbo",progress=lambda n,t:self.events.put(("progress",generation,n,t))))
                return
            self.say("Already using the recommended voice engine. Advanced alternatives are in Settings.");return
        if installed(name):
            self.settings.model=name;self.save();self.submit("loading",lambda:self.recognizer.load(name))
        else:self.setup_voice(name)
    def cancelAction_(self,sender):
        if self.state=="recording":
            try:self.recorder.stop(discard=True)
            except Exception:pass
            self.retry=None;self.capture_failed=True;self.state="idle";self.refresh()
        elif self.state=="processing":self.state="discarding";self.refresh()
        self.hud.orderOut_(None)
    def restoreEditAction_(self,sender):
        if self.state!="idle":return
        if self.previous_edit is None:self.show_hud("No previous edit",2);return
        # Swap buffers, so neither version disappears when restoring.
        current=(self.raw,self.code,self.raw_view,str(self.editor.string()),list(self.warnings))
        self.raw,self.code,self.raw_view,value,self.warnings=self.previous_edit
        self.previous_edit=current;self.pending_raw=None
        self.editor.setString_(value);self.highlight_code()
        self.source.setTitle_("Rebuild code" if self.raw_view else "Transcript")
        self.showAction_(None);self.say("Previous edit restored. Copy when ready.")
    def sourceAction_(self,sender):
        if self.state!="idle":return
        if self.pending_raw is not None:
            a=A.NSAlert.alloc().init();a.setMessageText_("Open new transcript?");a.setInformativeText_("Your current editor text will be replaced. Copy your edits first if you need them.");a.addButtonWithTitle_("Open transcript");a.addButtonWithTitle_("Keep editing")
            if a.runModal()!=A.NSAlertFirstButtonReturn:return
            value=self.pending_raw;self.pending_raw=None;self.raw=value;self.raw_view=True;self.editor.setString_(value);self.highlight_code();self.mode_label.setStringValue_("TRANSCRIPT  /  EDITABLE");self.source.setTitle_("Rebuild code");return
        if self.raw_view:
            value=str(self.editor.string())
            if value==self.transcript_snapshot:
                self.raw_view=False;self.editor.setString_(self.code);self.highlight_code();self.source.setTitle_("Transcript");self.mode_label.setStringValue_("OUTPUT")
            else:
                self.capture_failed=False
                result=interpret(value,speech=True,vocabulary=self.settings.vocabulary,indent_width=self.settings.indent) if self.settings.mode=="python" else None
                self.format(value,result)
        else:
            self.code=str(self.editor.string());self.transcript_snapshot=self.raw;self.raw_view=True;self.editor.setString_(self.raw);self.highlight_code();self.mode_label.setStringValue_("TRANSCRIPT  /  EDITABLE");self.source.setTitle_("Rebuild code")
    def sampleAction_(self,sender):
        if self.state=="idle":self.capture_failed=False;self.format("def square x\nreturn x times x")
    def copyDiagnosticsAction_(self,sender):
        import json
        data=dict(self.last_capture_info)
        data.update(state=self.state,history_count=len(self.history),retry_available=self.retry is not None,warning_count=len(self.warnings))
        p=A.NSPasteboard.generalPasteboard();p.clearContents()
        if p.setString_forType_(json.dumps(data,indent=2),A.NSPasteboardTypeString):self.say("Capture diagnostics copied. No audio or transcript included.")
    def copyTranscriptAction_(self,sender):
        if self.state!="idle" or not self.raw:return
        p=A.NSPasteboard.generalPasteboard();p.clearContents();p.setString_forType_(self.raw,A.NSPasteboardTypeString);self.say("Transcript copied.");self.unreviewed=False;self.item.button().setTitle_("");self.island.hide()
    def copyAction_(self,sender):self.copy_code()
    @objc.python_method
    def copy_code(self):
        if self.state!="idle" or self.raw_view:return False
        if self.capture_failed:self.say("The latest capture failed. Open Recent captures to copy an earlier result.");return False
        code=str(self.editor.string())
        if not code:return False
        p=A.NSPasteboard.generalPasteboard();p.clearContents()
        if not p.setString_forType_(code,A.NSPasteboardTypeString):self.say("Clipboard unavailable. The result is retained.");return False
        self.say("Copied. Paste into your editor.");self.unreviewed=False;self.item.button().setTitle_("");self.island.hide();return True
    def audioAction_(self,sender):
        if self.state!="idle":return
        if not installed(self.settings.model):self.setup_voice();return
        panel=A.NSOpenPanel.openPanel();panel.setAllowsMultipleSelection_(False);panel.setCanChooseDirectories_(False);panel.setCanChooseFiles_(True)
        panel.setAllowedFileTypes_(["wav","mp3","m4a","flac","ogg","opus","aac"])
        if panel.runModal()!=A.NSModalResponseOK:return
        path=str(panel.URL().path());self.hot=False;self.edit_snapshot=str(self.editor.string());self.retry=None;self.capture_warning=None;self.capture_failed=False
        name=self.settings.model;mode=self.settings.mode;vocab=self.settings.vocabulary
        def task():
            from .file_audio import read_audio
            return self.process_audio(read_audio(path),name,mode,vocab)
        self.submit("processing",task);self.say("Transcribing local audio file…")
    def permissionAction_(self,sender):
        A.NSWorkspace.sharedWorkspace().openURL_(NSURL.URLWithString_("x-apple.systempreferences:com.apple.preference.security?Privacy_ListenEvent"))
    def simpleSettingsAction_(self,sender):
        if self.state!="idle":self.say("Finish the current operation first.");return
        if self.simple_preferences is None:
            self.simple_preferences=A.NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(rect(0,0,430,352),A.NSWindowStyleMaskTitled|A.NSWindowStyleMaskClosable,A.NSBackingStoreBuffered,False)
            self.simple_preferences.setTitle_("Relay");self.simple_preferences.setReleasedWhenClosed_(False);self.simple_preferences.center()
            root=A.NSVisualEffectView.alloc().initWithFrame_(rect(0,0,430,328));root.setMaterial_(A.NSVisualEffectMaterialWindowBackground);root.setBlendingMode_(A.NSVisualEffectBlendingModeBehindWindow);root.setState_(A.NSVisualEffectStateActive);self.simple_preferences.setContentView_(root)
            put(root,label("Make Relay yours.",23,A.NSFontWeightSemibold),22,302,386,33)
            put(root,label("A shortcut, a voice, and nothing in your way.",12,secondary=True),23,279,386,19)
            card=put(root,Surface.alloc().initWithFrame_(rect(0,0,1,1)),22,119,386,149)
            put(card,label("Shortcut",13,A.NSFontWeightMedium),14,108,123,23)
            self.simple_shortcut=put(card,A.NSPopUpButton.alloc().initWithFrame_pullsDown_(rect(0,0,1,1),False),148,105,224,29)
            self.simple_shortcut.addItemsWithTitles_([shortcut_label(x,True) for x in SHORTCUTS])
            put(card,label("After speaking",13,A.NSFontWeightMedium),14,64,132,23)
            self.simple_finish=put(card,A.NSPopUpButton.alloc().initWithFrame_pullsDown_(rect(0,0,1,1),False),148,61,224,29)
            self.simple_finish.addItemsWithTitles_(["Copy to clipboard","Insert when supported","Review first"])
            self.simple_voice=put(card,button("Set up voice",self,"simpleVoiceAction:"),14,13,358,35)
            self.simple_hold=put(root,checkbox("Press shortcut to start / stop",self,"simpleBehaviorAction:"),23,91,384,20)
            self.simple_status=put(root,label("",11,secondary=True),23,67,384,18)
            self.simple_done=put(root,button("Enable Relay",self,"simpleDoneAction:",primary=True),22,18,246,38)
            put(root,button("Advanced",self,"simpleAdvancedAction:"),276,18,132,38)
        self.simple_hold.setState_(int(self.settings.hotkey_behavior=="toggle"))
        self.simple_shortcut.selectItemAtIndex_(SHORTCUTS.index(self.settings.shortcut))
        self.simple_finish.selectItemAtIndex_(1 if self.settings.insert_after else 0 if self.settings.copy_after or not self.settings.global_hotkey else 2)
        self.refresh();self.simple_preferences.makeKeyAndOrderFront_(None);app=A.NSApplication.sharedApplication();app.setActivationPolicy_(A.NSApplicationActivationPolicyRegular);app.activateIgnoringOtherApps_(True)
    def simpleBehaviorAction_(self,sender):pass
    def simpleVoiceAction_(self,sender):
        if self.state=="idle" and not installed(self.settings.model):self.setup_voice()
    def simpleAdvancedAction_(self,sender):
        if self.state=="idle":self.simple_preferences.orderOut_(None);self.settingsAction_(None)
    def simpleDoneAction_(self,sender):
        if self.state!="idle":return
        if not installed(self.settings.model):self.setup_voice();return
        previous=self.settings.shortcut;self.settings.shortcut=SHORTCUTS[self.simple_shortcut.indexOfSelectedItem()]
        self.settings.hotkey_behavior="toggle" if self.simple_hold.state() else "hold"
        choice=self.simple_finish.indexOfSelectedItem()
        self.settings.copy_after=choice in (0,1);self.settings.insert_after=choice==1
        if self.settings.insert_after and not permission(prompt=True):self.settings.insert_after=False
        self.save()
        if previous!=self.settings.shortcut or not self.settings.global_hotkey:
            if not self.enable_shortcut(True):return
        self.simple_preferences.orderOut_(None);self.window.orderOut_(None)
        A.NSApplication.sharedApplication().setActivationPolicy_(A.NSApplicationActivationPolicyAccessory)
        self.show_hud("Relay ready · "+shortcut_label(self.settings.shortcut,True),2.5)
    def settingsAction_(self,sender):
        if self.state!="idle":self.say("Finish the current operation before changing settings.");return
        if self.preferences is None:
            self.preferences=A.NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(rect(0,0,484,476),A.NSWindowStyleMaskTitled|A.NSWindowStyleMaskClosable,A.NSBackingStoreBuffered,False)
            self.preferences.setTitle_("Relay Settings");self.preferences.setReleasedWhenClosed_(False);self.preferences.setTitlebarAppearsTransparent_(True);self.preferences.center()
            root=A.NSVisualEffectView.alloc().initWithFrame_(rect(0,0,484,438));root.setMaterial_(A.NSVisualEffectMaterialWindowBackground);root.setBlendingMode_(A.NSVisualEffectBlendingModeBehindWindow);root.setState_(A.NSVisualEffectStateActive);self.preferences.setContentView_(root)
            put(root,label("Dictation",23,A.NSFontWeightSemibold),24,425,430,31)
            put(root,label("Voice quality",13),24,381,150,22)
            self.models=put(root,A.NSPopUpButton.alloc().initWithFrame_pullsDown_(rect(0,0,1,1),False),178,376,280,28)
            self.models.addItemsWithTitles_(list(MODELS))
            put(root,label("Language",13),24,345,150,22)
            self.modes=put(root,A.NSPopUpButton.alloc().initWithFrame_pullsDown_(rect(0,0,1,1),False),178,340,280,28)
            self.modes.addItemsWithTitles_(["Python (natural)","Python (exact)","Generic code","Plain text"])
            put(root,label("Shortcut",13),24,309,150,22)
            self.chord=put(root,A.NSPopUpButton.alloc().initWithFrame_pullsDown_(rect(0,0,1,1),False),178,304,280,28)
            self.chord.addItemsWithTitles_([shortcut_label(x,True) for x in SHORTCUTS])
            self.shortcut=put(root,checkbox("Enable global dictation",self,"saveAction:"),24,271,434,24)
            put(root,label("No keyboard monitoring",11,secondary=True),278,234,180,20)
            self.toggle=put(root,checkbox("Press once to start, again to stop",self,"saveAction:"),24,241,434,24)
            self.autocopy=put(root,checkbox("Copy valid code automatically after shortcut",self,"saveAction:"),24,211,434,24)
            self.autoinsert=put(root,checkbox("Insert automatically in supported text editors",self,"saveAction:"),24,178,434,24)
            self.autoinsert.setToolTip_("Requires Accessibility permission; uses unchanged selected text in supported editors. No terminal or keyboard paste.")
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
        self.shortcut.setState_(int(self.settings.global_hotkey));self.toggle.setState_(int(self.settings.hotkey_behavior=="toggle"));self.autocopy.setState_(int(self.settings.copy_after));self.autoinsert.setState_(int(self.settings.insert_after));self.vocab.setStringValue_(self.settings.vocabulary)
        self.preferences.makeKeyAndOrderFront_(None);A.NSApplication.sharedApplication().activateIgnoringOtherApps_(True)
    def saveAction_(self,sender):
        if self.state!="idle":return
        if sender in (self.shortcut,self.toggle,self.autocopy,self.autoinsert):return
        old=self.settings.model;old_chord=self.settings.shortcut;self.settings.shortcut=SHORTCUTS[self.chord.indexOfSelectedItem()];self.device=self.devices[self.mic.indexOfSelectedItem()];self.settings.model=str(self.models.titleOfSelectedItem())
        self.settings.mode=["python","python-strict","generic","text"][self.modes.indexOfSelectedItem()]
        self.settings.hotkey_behavior="toggle" if self.toggle.state() else "hold";self.settings.copy_after=bool(self.autocopy.state());want_insert=bool(self.autoinsert.state())
        self.settings.insert_after=want_insert
        if want_insert and not permission(prompt=True):self.say("Grant Accessibility permission for automatic insertion; clipboard remains available.")
        self.settings.vocabulary=str(self.vocab.stringValue())[:500]
        enabled=bool(self.shortcut.state());self.save();self.preferences.orderOut_(None);self.refresh()
        if enabled!=self.settings.global_hotkey or (enabled and old_chord!=self.settings.shortcut):self.enable_shortcut(enabled)
        self.hint.setStringValue_(shortcut_label(self.settings.shortcut,True)+("   ·   Enabled" if self.settings.global_hotkey else "   ·   Enable in Settings"))
        if old!=self.settings.model and installed(self.settings.model):self.submit("loading",lambda:self.recognizer.load(self.settings.model))
    def windowShouldClose_(self,window):
        window.orderOut_(None)
        if self.settings.global_hotkey and installed(self.settings.model):A.NSApplication.sharedApplication().setActivationPolicy_(A.NSApplicationActivationPolicyAccessory)
        return False
    @objc.python_method
    def shutdown(self):
        self.closing=True
        if self.timer:self.timer.invalidate()
        if self.preferences:self.preferences.orderOut_(None)
        if getattr(self,"simple_preferences",None):self.simple_preferences.orderOut_(None)
        if self.listener:self.listener.stop()
        if self.state=="recording":
            try:self.recorder.stop(discard=True)
            except Exception:pass
        self.recognizer.close();self.pool.shutdown(wait=False,cancel_futures=True);self.hud.orderOut_(None);self.window.orderOut_(None)
        A.NSStatusBar.systemStatusBar().removeStatusItem_(self.item)
    def quitAction_(self,sender):
        self.shutdown();A.NSApplication.sharedApplication().terminate_(None)

def run(show=False):
    import fcntl
    lock_path=settings_path().parent/"mac-instance.lock";lock_path.parent.mkdir(parents=True,exist_ok=True)
    lock=lock_path.open("a")
    try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError:
        print("Relay is already running. Use its menu-bar icon.");lock.close();return 0
    app=A.NSApplication.sharedApplication();app.setActivationPolicy_(A.NSApplicationActivationPolicyRegular);app.setApplicationIconImage_(brand_image())
    relay=Relay.alloc().init().setup()
    if show:relay.showAction_(None)
    elif installed(relay.settings.model) and relay.settings.global_hotkey:
        app.setActivationPolicy_(A.NSApplicationActivationPolicyAccessory)
        relay.show_hud("Preparing voice…" if relay.state=="loading" else "Relay ready · "+shortcut_label(relay.settings.shortcut,True),2.5)
    elif relay.state=="idle":relay.simpleSettingsAction_(None)
    else:relay.showAction_(None)
    try:app.run();return 0
    finally:lock.close()
