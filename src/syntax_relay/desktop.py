"""Qt desktop workspace; all widgets are accessed on the main thread."""
from __future__ import annotations
import time
import sys
import re
import keyword
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from PySide6.QtCore import Qt, Signal, QObject, QTimer, QSize
from PySide6.QtGui import QFont, QIcon, QPixmap, QPainter, QColor, QPen, QPainterPath, QCursor, QShortcut, QKeySequence, QSyntaxHighlighter, QTextCharFormat, QPalette, QFontDatabase
from PySide6.QtWidgets import (QApplication,QMainWindow,QWidget,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QComboBox,QPlainTextEdit,QCheckBox,QLineEdit,QSpinBox,QProgressBar,QSystemTrayIcon,QMenu,QFileDialog,QMessageBox,QSplitter,QFrame)
from .grammar import transform,check_python,MAX_INPUT
from .natural import format_natural
from .speech import Recorder,Recognizer,MODELS,installed,install_model,MAX_SECONDS
from .settings import Settings,settings_path
from .hotkey import listen
from .target import foreground,external_target,allowed_editor,send_paste

def workspace_style(app):
    dark=app.palette().color(QPalette.ColorRole.Window).lightness()<128
    bg,editor,line,ink,muted,accent,selection=("#202124","#191a1d","#393b40","#ececf0","#a2a5ad","#88b8ff","#344864") if dark else ("#f5f5f7","#ffffff","#d8d9de","#202126","#686b73","#1766cc","#dce9ff")
    return f"""QMainWindow, QWidget#workspace {{background:{bg};color:{ink};}}
    QLabel#brand {{font-size:24px;font-weight:650;color:{ink};}}
    QLabel#eyebrow {{font-size:12px;font-weight:600;color:{muted};}}
    QLabel#status {{font-size:13px;font-weight:500;color:{ink};}}
    QLabel#muted {{color:{muted};}}
    QPlainTextEdit {{background:{editor};color:{ink};border:1px solid {line};border-radius:7px;padding:12px;selection-background-color:{selection};}}
    QPushButton#record {{background:{accent};color:{"#182235" if dark else "#ffffff"};border:0;border-radius:7px;padding:10px 18px;font-weight:600;}}
    QPushButton#record:disabled {{background:{line};color:{muted};}}
    QProgressBar {{background:{line};border:0;border-radius:2px;min-height:4px;max-height:4px;}}
    QProgressBar::chunk {{background:{accent};border-radius:2px;}}
    QSplitter::handle {{background:transparent;width:10px;}}
    QWidget#hud {{background:{bg};border:1px solid {line};border-radius:14px;}}"""

class PythonHighlighter(QSyntaxHighlighter):
    """Local, non-executing lexical highlighting; editor text remains unchanged."""
    def __init__(self,document,dark):
        super().__init__(document)
        self.active=True
        palette=("#c5a4ff","#a7d6a3","#f4c18c","#9aa0aa","#8cc6ff") if dark else ("#8644a6","#2b7b37","#a24f0b","#777b85","#1456a3")
        self.rules=[]
        for pattern,color in [(r"\b(?:"+"|".join(keyword.kwlist)+r")\b",palette[0]),(r"\b(?:True|False|None|print|range|len|enumerate|zip|sum|int|str|list|dict)\b",palette[4]),(r"\b\d+(?:\.\d+)?\b",palette[2]),(r"""(?:"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*')""",palette[1]),(r"#.*$",palette[3])]:
            fmt=QTextCharFormat();fmt.setForeground(QColor(color));self.rules.append((re.compile(pattern),fmt))
    def highlightBlock(self,text):
        if not self.active:return
        for pattern,fmt in self.rules:
            for m in pattern.finditer(text):self.setFormat(m.start(),m.end()-m.start(),fmt)


class Events(QObject):
    start=Signal(); stop=Signal(); done=Signal(int,str,object,object)


def icon(size=128):
    p=QPixmap(size,size);p.fill(Qt.GlobalColor.transparent)
    painter=QPainter(p);painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.scale(size/512,size/512)
    painter.setPen(Qt.PenStyle.NoPen);painter.setBrush(QColor("#1766cc"));painter.drawRoundedRect(0,0,512,512,112,112)
    path=QPainterPath();path.moveTo(119,119);path.lineTo(277,119);path.cubicTo(343,119,387,160,387,220);path.cubicTo(387,268,357,303,310,315);path.lineTo(392,393);path.lineTo(311,393);path.lineTo(229,312);path.lineTo(195,312);path.lineTo(195,393);path.lineTo(119,393);path.closeSubpath()
    hole=QPainterPath();hole.moveTo(195,185);hole.lineTo(269,185);hole.cubicTo(295,185,310,197,310,216);hole.cubicTo(310,235,294,247,269,247);hole.lineTo(195,247);hole.closeSubpath()
    painter.setBrush(QColor("#ffffff"));painter.drawPath(path.subtracted(hole));painter.end();return QIcon(p)

class RecordingHUD(QWidget):
    """Non-activating indicator for dictation from another application."""
    def __init__(self):
        super().__init__(None,Qt.WindowType.Tool|Qt.WindowType.FramelessWindowHint|Qt.WindowType.WindowStaysOnTopHint|Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating,True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground,True)
        self.setFixedSize(320,92)
        outer=QVBoxLayout(self);outer.setContentsMargins(0,0,0,0)
        panel=QWidget();panel.setObjectName("hud");outer.addWidget(panel)
        box=QVBoxLayout(panel);box.setContentsMargins(16,12,16,12);box.setSpacing(8)
        row=QHBoxLayout();mark=QLabel();mark.setPixmap(icon().pixmap(24,24));row.addWidget(mark)
        self.label=QLabel("Listening");self.label.setObjectName("status");row.addWidget(self.label,1)
        self.clock=QLabel("00:00");self.clock.setObjectName("muted");row.addWidget(self.clock);box.addLayout(row)
        self.level=QProgressBar();self.level.setRange(0,100);self.level.setTextVisible(False);box.addWidget(self.level)
    def display(self,message):
        self.label.setText(message);screen=QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
        if screen:
            area=screen.availableGeometry();self.move(area.center().x()-self.width()//2,area.bottom()-self.height()-24)
        self.show()
    def update_level(self,level,seconds):
        self.level.setValue(level);n=int(seconds);self.clock.setText(f"{n//60:02d}:{n%60:02d}")

class Window(QMainWindow):
    def __init__(self):
        super().__init__(); self.setWindowTitle('Syntax Relay'); self.setWindowIcon(icon()); self.resize(1000,680); self.setMinimumSize(680,520)
        self.settings=Settings.load(settings_path()); self.recorder=Recorder(); self.recognizer=Recognizer(); self.pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='relay'); self.events=Events(); self.events.start.connect(self.global_start); self.events.stop.connect(self.global_stop); self.events.done.connect(self.completed)
        self.state='idle'; self.generation=0; self.listener=None; self.origin=None; self.from_hotkey=False; self.overflow=False; self.closing=False; self.seconds=0; self.hud=RecordingHUD(); self.output_dirty=False; self.writing_output=False; self.retry_audio=None
        root=QWidget(); root.setObjectName('workspace'); self.setCentralWidget(root); layout=QVBoxLayout(root); layout.setContentsMargins(24,20,24,18); layout.setSpacing(11)
        top=QHBoxLayout(); brand_icon=QLabel(); brand_icon.setPixmap(icon().pixmap(38,38)); top.addWidget(brand_icon); title=QLabel('Syntax Relay'); title.setObjectName('brand'); top.addWidget(title); top.addStretch(); local=QLabel('On-device recognition'); local.setObjectName('eyebrow'); top.addWidget(local); layout.addLayout(top)
        sub=QLabel('Dictate code directly. Review the result, then paste into your editor.'); sub.setObjectName('muted'); layout.addWidget(sub)
        controls=QHBoxLayout(); self.mode=QComboBox(); self.mode.addItem('Python · natural','python'); self.mode.addItem('Python · exact commands','python-strict'); self.mode.addItem('Generic code','generic'); self.mode.addItem('Plain dictation','text'); self.mode.setCurrentIndex(self.mode.findData(self.settings.mode)); controls.addWidget(self.mode,1)
        self.model=QComboBox(); self.model.addItems(list(MODELS)); self.model.setToolTip('tiny/base for speed; small or medium for improved recognition. Models run locally.'); self.model.setCurrentText(self.settings.model); controls.addWidget(self.model,1)
        self.install=QPushButton('Install model'); self.install.clicked.connect(self.download); controls.addWidget(self.install); layout.addLayout(controls)
        recrow=QHBoxLayout(); self.record=QPushButton('Start recording'); self.record.setObjectName('record'); self.record.clicked.connect(self.toggle); recrow.addWidget(self.record,2); self.cancel=QPushButton('Cancel'); self.cancel.clicked.connect(self.abort); recrow.addWidget(self.cancel); self.file=QPushButton('Audio file…'); self.file.clicked.connect(self.open_file); recrow.addWidget(self.file); layout.addLayout(recrow)
        self.meter=QProgressBar(); self.meter.setRange(0,100); self.meter.setTextVisible(False); layout.addWidget(self.meter); self.status=QLabel(); self.status.setObjectName('status'); self.status.setWordWrap(True); self.status.setTextFormat(Qt.TextFormat.PlainText); layout.addWidget(self.status)
        split=QSplitter(Qt.Orientation.Horizontal); split.setChildrenCollapsible(False); left_panel=QWidget(); right_panel=QWidget(); left=QVBoxLayout(left_panel); right=QVBoxLayout(right_panel); left.setContentsMargins(0,0,0,0); right.setContentsMargins(0,0,0,0); a=QLabel('Transcript'); a.setObjectName('eyebrow'); left.addWidget(a); self.raw=QPlainTextEdit(); self.raw.setUndoRedoEnabled(True); self.raw.setPlaceholderText('def square x, return x times x'); left.addWidget(self.raw); b=QLabel('Python output'); b.setObjectName('eyebrow'); right.addWidget(b); self.output=QPlainTextEdit(); mono=QFont('Menlo' if sys.platform=='darwin' else 'Consolas' if sys.platform=='win32' else 'monospace',13); mono.setStyleHint(QFont.StyleHint.Monospace); self.output.setFont(mono); self.output.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap); self.output.setTabStopDistance(self.output.fontMetrics().horizontalAdvance(' ')*4); self.highlighter=PythonHighlighter(self.output.document(),QApplication.palette().color(QPalette.ColorRole.Window).lightness()<128); self.output.setPlaceholderText('Your formatted code appears here.'); right.addWidget(self.output); split.addWidget(left_panel); split.addWidget(right_panel); split.setSizes([410,550]); layout.addWidget(split,1)
        actions=QHBoxLayout(); self.format=QPushButton('Rebuild code'); self.format.clicked.connect(self.reformat); actions.addWidget(self.format); self.copy=QPushButton('Copy code'); self.copy.setObjectName('copy'); self.copy.clicked.connect(self.copy_output); actions.addWidget(self.copy); self.clear=QPushButton('Clear'); self.clear.clicked.connect(self.clear_text); actions.addWidget(self.clear); actions.addStretch(); self.validation=QLabel(''); self.validation.setWordWrap(True); self.validation.setTextFormat(Qt.TextFormat.PlainText); actions.addWidget(self.validation,1); layout.addLayout(actions)
        self.advanced_button=QPushButton('Settings…'); self.advanced_button.setCheckable(True); layout.addWidget(self.advanced_button,0,Qt.AlignmentFlag.AlignLeft)
        self.advanced=QWidget(); advanced_layout=QVBoxLayout(self.advanced); advanced_layout.setContentsMargins(0,0,0,0); layout.addWidget(self.advanced); self.advanced.setVisible(False); self.advanced_button.toggled.connect(self.advanced.setVisible)
        prefs=QHBoxLayout(); self.hotkey=QCheckBox('Global hold shortcut'); self.hotkey.setToolTip('Control + Option/Alt + Space. Requires system keyboard permissions.'); self.hotkey.toggled.connect(self.hotkey_changed); prefs.addWidget(self.hotkey); self.auto=QCheckBox('Auto-paste single line'); self.auto.setToolTip('Only after global dictation, in TextEdit or Notepad. Multiline code is copied only if enabled.'); self.auto.setEnabled(sys.platform in ('darwin','win32')); self.auto.toggled.connect(self.auto_changed); prefs.addWidget(self.auto); self.auto_copy=QCheckBox('Copy after shortcut'); self.auto_copy.setToolTip('Replace clipboard with successful output after global dictation. Off by default each session.'); prefs.addWidget(self.auto_copy); prefs.addStretch(); prefs.addWidget(QLabel('Indent')); self.indent=QSpinBox(); self.indent.setRange(1,8); self.indent.setValue(self.settings.indent); prefs.addWidget(self.indent); advanced_layout.addLayout(prefs)
        self.vocab=QLineEdit(self.settings.vocabulary); self.vocab.setMaxLength(500); self.vocab.setPlaceholderText('Vocabulary hints (optional): pandas, HTTP, myVariable'); advanced_layout.addWidget(self.vocab)
        microw=QHBoxLayout(); self.device=QComboBox(); self.device.addItem('System default microphone',None); microw.addWidget(self.device,1); self.refresh_devices=QPushButton('Refresh microphones'); self.refresh_devices.clicked.connect(self.list_devices); microw.addWidget(self.refresh_devices); advanced_layout.addLayout(microw)
        footer=QLabel('Global dictation: Ctrl + Alt/Option + Space (enable in Settings)  ·  Recordings stay in memory'); footer.setObjectName('muted'); footer.setWordWrap(True); layout.addWidget(footer)
        self.tray=None
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray=QSystemTrayIcon(icon(),self); menu=QMenu(); menu.addAction('Open Syntax Relay',self.show_window); menu.addAction('Start / stop recording',self.toggle); menu.addAction('Cancel recording',self.abort); menu.addSeparator(); menu.addAction('Quit',self.quit); self.tray.setContextMenu(menu); self.tray.activated.connect(lambda why:self.show_window() if why==QSystemTrayIcon.ActivationReason.DoubleClick else None); self.tray.show()
        self.local_shortcut=QShortcut(QKeySequence('Ctrl+Shift+Space'),self); self.local_shortcut.activated.connect(self.toggle)
        self.preview_timer=QTimer(self); self.preview_timer.setSingleShot(True); self.preview_timer.setInterval(150); self.preview_timer.timeout.connect(self.preview)
        self.raw.textChanged.connect(self.raw_changed); self.output.textChanged.connect(self.output_changed)
        self.timer=QTimer(self); self.timer.setInterval(100); self.timer.timeout.connect(self.tick)
        self.mode.currentIndexChanged.connect(self.preference_changed); self.model.currentTextChanged.connect(self.model_changed); self.indent.valueChanged.connect(self.preference_changed); self.vocab.editingFinished.connect(self.preference_changed); self.output.textChanged.connect(self.validate)
        file_menu=self.menuBar().addMenu('File'); file_menu.addAction('Open audio…',self.open_file); file_menu.addAction('Clear workspace',self.clear_text); file_menu.addSeparator(); file_menu.addAction('Quit Syntax Relay',self.quit)
        edit_menu=self.menuBar().addMenu('Edit'); edit_menu.addAction('Copy code',self.copy_output); edit_menu.addAction('Rebuild code',self.reformat)
        voice_menu=self.menuBar().addMenu('Dictation'); voice_menu.addAction('Start / stop dictation',self.toggle); voice_menu.addAction('Cancel',self.abort); voice_menu.addAction('Retry last recording',self.retry_transcription); voice_menu.addAction('Settings…',lambda:self.advanced_button.setChecked(not self.advanced_button.isChecked()))
        self.update_controls(); self.ready_message()
        if self.settings.global_hotkey: self.hotkey.setChecked(True)
        if installed(self.model.currentText()): self.preload()

    def show_window(self): self.showNormal(); self.raise_(); self.activateWindow()
    def message(self,text):
        self.status.setText(text)
        if self.tray: self.tray.setToolTip('Syntax Relay · '+text[:100])
    def ready_message(self): self.message('Ready to record.' if installed(self.model.currentText()) else 'Install a speech model to record. Text formatting works immediately.')
    def update_controls(self):
        idle=self.state=='idle'; recording=self.state=='recording'
        for w in (self.mode,self.model,self.install,self.file,self.format,self.clear,self.indent,self.vocab,self.device,self.refresh_devices): w.setEnabled(idle)
        self.record.setEnabled(recording or idle)
        self.record.setText('Stop recording' if recording else 'Start dictation' if installed(self.model.currentText()) else 'Set up voice')
        self.raw.setReadOnly(not idle); self.output.setReadOnly(not idle); self.cancel.setEnabled(recording or self.state=='processing'); self.install.setText('Installed' if installed(self.model.currentText()) else 'Install model'); self.install.setEnabled(idle and not installed(self.model.currentText()))
    def model_changed(self,*_):
        self.preference_changed()
        if self.state=='idle' and installed(self.model.currentText()): self.preload()
    def preference_changed(self,*_):
        self.highlighter.active=self.mode.currentData() in ('python','python-strict'); self.highlighter.rehighlight(); self.settings.mode=self.mode.currentData(); self.settings.model=self.model.currentText(); self.settings.indent=self.indent.value(); self.settings.vocabulary=self.vocab.text(); self.save(); self.update_controls(); self.validate()
        if self.state=='idle': self.ready_message()
    def save(self):
        try: self.settings.save(settings_path())
        except OSError: self.message('Could not save preferences; current session still works.')
    def hotkey_changed(self,enabled):
        if enabled:
            try: self.listener=listen(self.events.start.emit,self.events.stop.emit)
            except Exception:
                self.hotkey.blockSignals(True); self.hotkey.setChecked(False); self.hotkey.blockSignals(False); self.settings.global_hotkey=False; self.save(); self.message('Global shortcut unavailable. Grant keyboard permissions or use the record button.'); return
        elif self.listener:
            self.listener.stop(); self.listener=None
            if self.state=='recording' and self.from_hotkey: self.abort()
        self.settings.global_hotkey=enabled; self.save()
    def auto_changed(self,enabled):
        if enabled:
            choice=QMessageBox.question(self,'Enable automatic paste?','The app will replace your clipboard and paste single-line results into the supported editor application if its identity is unchanged. Focus within an application cannot be guaranteed. Never use this in a terminal or sensitive field. This setting resets on restart.')
            if choice!=QMessageBox.StandardButton.Yes:
                self.auto.blockSignals(True); self.auto.setChecked(False); self.auto.blockSignals(False); enabled=False
        self.settings.auto_paste=enabled
    def submit(self,kind,fn):
        self.generation+=1; generation=self.generation; self.state=kind; self.update_controls()
        future=self.pool.submit(fn)
        def complete(f):
            try: value=f.result(); error=None
            except Exception as exc: value=None; error=type(exc).__name__+': '+str(exc)[:220]
            if not self.closing: self.events.done.emit(generation,kind,value,error)
        future.add_done_callback(complete)
    def preload(self):
        name=self.model.currentText(); self.message('Loading local speech model…'); self.submit('loading',lambda:self.recognizer.load(name))
    def download(self):
        if self.state!='idle': return
        name=self.model.currentText(); self.message('Downloading model from Hugging Face…'); self.submit('installing',lambda:install_model(name))
    def global_start(self):
        if not self.closing and self.state=='idle': self.begin(True)
    def global_stop(self):
        if self.state=='recording' and self.from_hotkey: self.finish()
    def toggle(self):
        if self.state=='recording': self.finish()
        elif self.state=='idle':
            if not installed(self.model.currentText()): self.download()
            else: self.begin(False)
    def begin(self,hotkey):
        if not installed(self.model.currentText()): self.message('Install a speech model first.'); return
        self.origin=None
        if hotkey:
            try: self.origin=foreground()
            except Exception: pass
        self.from_hotkey=hotkey; self.overflow=False; self.retry_audio=None
        try: self.recorder.start(self.device.currentData())
        except Exception: self.message('Microphone unavailable. Check permissions and the default input device.'); return
        self.state='recording'; self.record_started=time.monotonic(); self.seconds=0; self.update_controls(); self.timer.start(); self.message('Listening · pause between statements.');
        if hotkey:self.hud.update_level(0,0);self.hud.display('Listening')
    def tick(self):
        self.seconds=time.monotonic()-self.record_started; self.meter.setValue(min(100,int(self.recorder.level()*350)))
        if self.from_hotkey:self.hud.update_level(self.meter.value(),self.seconds)
        if self.seconds>=MAX_SECONDS: self.finish()
    def finish(self):
        self.timer.stop(); self.meter.setValue(0)
        if self.from_hotkey:self.hud.display('Transcribing…')
        try: audio,self.overflow=self.recorder.stop()
        except Exception: self.state='idle'; self.update_controls(); self.hud.hide(); self.message('Recording could not be finalized. Try again.'); return
        if audio is None or self.overflow: self.state='idle'; self.update_controls(); self.hud.hide(); self.message('Audio capture was interrupted. Please record again.'); return
        self.retry_audio=audio; self.retry_transcription()
    def retry_transcription(self):
        if self.state not in ('idle','recording') or self.retry_audio is None:return
        audio=self.retry_audio; name=self.model.currentText(); mode=self.mode.currentData(); vocab=self.vocab.text()
        self.message('Transcribing on this device…'); self.submit('processing',lambda:self.recognizer.transcribe(audio,name,mode,vocab))
    def open_file(self):
        if self.state!='idle': return
        if not installed(self.model.currentText()): self.message('Install a speech model first.'); return
        path,_=QFileDialog.getOpenFileName(self,'Open local audio',filter='Audio (*.wav *.mp3 *.m4a *.flac *.ogg *.opus *.aac);;All files (*)')
        if not path: return
        self.origin=None; self.from_hotkey=False; self.retry_audio=None; name=self.model.currentText(); mode=self.mode.currentData(); vocab=self.vocab.text()
        def task():
            from .file_audio import read_audio
            p=Path(path)
            if not p.is_file() or p.stat().st_size>100*1024*1024: raise ValueError('Audio file too large')
            return self.recognizer.transcribe(read_audio(p),name,mode,vocab)
        self.message('Transcribing local audio…'); self.submit('processing',task)
    def abort(self):
        if self.state=='recording':
            self.timer.stop(); self.meter.setValue(0)
            try: self.recorder.stop(discard=True)
            except Exception: pass
            self.state='idle'; self.origin=None; self.hud.hide(); self.update_controls(); self.message('Recording discarded.')
        elif self.state=='processing':
            self.state='discarding'; self.origin=None; self.update_controls(); self.message('Discarding result when recognition finishes…')
    def completed(self,generation,kind,value,error):
        if generation!=self.generation or self.closing: return
        discarded=self.state=='discarding'; self.state='idle'; self.hud.hide(); self.update_controls()
        if discarded: self.retry_audio=None; self.message('Result discarded.'); return
        if error: self.message(f'{kind.capitalize()} failed ({error}). Check model files, microphone permissions, and setup instructions.'); return
        if kind=='installing': self.message('Model installed.'); self.preload(); return
        if kind=='loading': self.ready_message(); return
        if not value: self.message('No speech detected. Retry the last recording from Dictation, or check the microphone.'); return
        self.retry_audio=None
        if self.output_dirty:
            self.raw.setPlainText(value); self.message('New transcript ready. Your edited code is preserved; choose Rebuild code to replace it.'); return
        self.raw.setPlainText(value); result=self.reformat()
        if result is not None and self.settings.auto_paste and self.mode.currentData()!='python' and self.from_hotkey and not result.warnings and (self.mode.currentData() not in ('python','python-strict') or check_python(result.text) is None) and result.text and all(c.isprintable() for c in result.text) and len(result.text)<=2000:
            try:
                if external_target(self.origin) and allowed_editor(self.origin) and foreground()==self.origin:
                    QApplication.clipboard().setText(result.text)
                    if foreground()==self.origin: send_paste(); self.message('Paste shortcut sent; verify the result in your editor.'); return
            except Exception: pass
        if result is not None and self.from_hotkey and self.auto_copy.isChecked() and result.text and not result.warnings:
            QApplication.clipboard().setText(result.text); self.message('Output copied. Review before pasting.'); self.hud.display('Copied · ready to paste'); QTimer.singleShot(1600,self.hud.hide); return
        if not result or not result.warnings: self.message('Transcription ready. Review or copy the output.')
        if self.from_hotkey:self.hud.display('Code ready · open Relay'); QTimer.singleShot(1800,self.hud.hide)
    def list_devices(self):
        try:
            import sounddevice as sd
            current=self.device.currentData(); self.device.clear(); self.device.addItem('System default microphone',None)
            for index,dev in enumerate(sd.query_devices()):
                if dev['max_input_channels']>0:self.device.addItem(str(dev['name']),index)
            index=self.device.findData(current)
            if index>=0:self.device.setCurrentIndex(index)
        except Exception:self.message('Microphone list unavailable. Use system audio settings.')
    def raw_changed(self):
        if self.state=='idle':self.preview_timer.start()
    def output_changed(self):
        if not self.writing_output:self.output_dirty=True
    def preview(self):
        if self.state=='idle' and not self.output_dirty:self.reformat()
    def reformat(self):
        if self.state!='idle': return None
        self.preview_timer.stop()
        try: result=(format_natural(self.raw.toPlainText(),indent_width=self.indent.value()) if self.mode.currentData()=='python' else transform(self.raw.toPlainText(),'python' if self.mode.currentData()=='python-strict' else self.mode.currentData(),indent_width=self.indent.value()))
        except ValueError as exc: self.message(str(exc)); return None
        self.writing_output=True; self.output.setPlainText(result.text); self.writing_output=False; self.output_dirty=False; self.validate()
        self.message(' · '.join(result.warnings) if result.warnings else 'Output ready.'); return result
    def validate(self):
        text=self.output.toPlainText()
        error=check_python(text) if self.mode.currentData() in ('python','python-strict') else None
        self.validation.setText(error or ('Parses as Python' if text and self.mode.currentData() in ('python','python-strict') else ''))
    def copy_output(self):
        text=self.output.toPlainText()
        if text: QApplication.clipboard().setText(text); self.message('Copied to clipboard.')
    def clear_text(self):
        if self.state!='idle': return
        self.retry_audio=None; self.raw.clear(); self.writing_output=True; self.output.clear(); self.writing_output=False; self.output_dirty=False; self.message('Workspace cleared.')
    def closeEvent(self,event):
        if self.tray and not self.closing: self.hide(); event.ignore()
        else: self.quit(); event.accept()
    def quit(self):
        if self.closing: return
        self.closing=True; self.timer.stop(); self.preview_timer.stop(); self.hud.close()
        if self.listener: self.listener.stop()
        if self.state=='recording':
            try: self.recorder.stop(discard=True)
            except Exception: pass
        self.pool.shutdown(wait=False,cancel_futures=True)
        if self.tray: self.tray.hide()
        QApplication.quit()


def run():
    app=QApplication(sys.argv[:1]); app.setApplicationName('Syntax Relay'); app.setStyleSheet(workspace_style(app)); app.setQuitOnLastWindowClosed(False); win=Window(); win.show(); return app.exec()
