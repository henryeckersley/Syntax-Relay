"""Qt desktop workspace; all widgets are accessed on the main thread."""
from __future__ import annotations
import time
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from PySide6.QtCore import Qt, Signal, QObject, QTimer
from PySide6.QtGui import QFont, QIcon, QPixmap, QPainter, QColor, QPen
from PySide6.QtWidgets import (QApplication,QMainWindow,QWidget,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QComboBox,QPlainTextEdit,QCheckBox,QLineEdit,QSpinBox,QProgressBar,QSystemTrayIcon,QMenu,QFileDialog,QMessageBox)
from .grammar import transform,check_python,MAX_INPUT
from .natural import format_natural
from .speech import Recorder,Recognizer,MODELS,installed,install_model,MAX_SECONDS
from .settings import Settings,settings_path
from .hotkey import listen
from .target import foreground,external_target,allowed_editor,send_paste

STYLE='''QWidget {background:#171b20;color:#e9eae7;font-size:13px;} QLabel#brand{font-size:28px;font-weight:700;color:#f4f3ed;} QLabel#eyebrow{font-size:11px;font-weight:700;color:#a4b1a8;} QLabel#status{font-size:14px;color:#b9e3bb;} QLabel#muted{color:#a6aeb3;} QPushButton,QComboBox,QSpinBox,QLineEdit{background:#252c33;border:1px solid #414b53;border-radius:7px;padding:9px;} QPushButton:hover{background:#353f47;} QPushButton:disabled{color:#778188;} QPushButton#record{background:#b9e3bb;color:#16251b;font-weight:700;padding:13px;} QPushButton#record:disabled{background:#485b4b;color:#a9b7aa;} QPlainTextEdit{background:#111519;border:1px solid #38434b;border-radius:8px;padding:10px;selection-background-color:#426c52;} QProgressBar{background:#252c33;border:0;border-radius:3px;min-height:5px;max-height:5px;} QProgressBar::chunk{background:#b9e3bb;border-radius:3px;} QCheckBox{spacing:8px;}'''

class Events(QObject):
    start=Signal(); stop=Signal(); done=Signal(int,str,object,object)


def icon():
    p=QPixmap(64,64); p.fill(Qt.GlobalColor.transparent)
    painter=QPainter(p); painter.setRenderHint(QPainter.RenderHint.Antialiasing); painter.setBrush(QColor('#b9e3bb')); painter.setPen(Qt.PenStyle.NoPen); painter.drawRoundedRect(3,3,58,58,14,14)
    pen=QPen(QColor('#17251b'),4); pen.setCapStyle(Qt.PenCapStyle.RoundCap); painter.setPen(pen)
    for x,y in [(16,9),(24,17),(32,23),(40,15),(48,8)]: painter.drawLine(x,32-y//2,x,32+y//2)
    painter.end(); return QIcon(p)

class Window(QMainWindow):
    def __init__(self):
        super().__init__(); self.setWindowTitle('Syntax Relay'); self.setWindowIcon(icon()); self.resize(900,720); self.setMinimumSize(680,650)
        self.settings=Settings.load(settings_path()); self.recorder=Recorder(); self.recognizer=Recognizer(); self.pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='relay'); self.events=Events(); self.events.start.connect(self.global_start); self.events.stop.connect(self.global_stop); self.events.done.connect(self.completed)
        self.state='idle'; self.generation=0; self.listener=None; self.origin=None; self.from_hotkey=False; self.overflow=False; self.closing=False; self.seconds=0
        root=QWidget(); self.setCentralWidget(root); layout=QVBoxLayout(root); layout.setContentsMargins(26,22,26,22); layout.setSpacing(12)
        top=QHBoxLayout(); title=QLabel('Syntax Relay'); title.setObjectName('brand'); top.addWidget(title); top.addStretch(); local=QLabel('LOCAL  /  NO ACCOUNT'); local.setObjectName('eyebrow'); top.addWidget(local); layout.addLayout(top)
        sub=QLabel('Speak in code. Keep control of what gets inserted.'); sub.setObjectName('muted'); layout.addWidget(sub)
        controls=QHBoxLayout(); self.mode=QComboBox(); self.mode.addItem('Python · natural','python'); self.mode.addItem('Python · exact commands','python-strict'); self.mode.addItem('Generic code','generic'); self.mode.addItem('Plain dictation','text'); self.mode.setCurrentIndex(self.mode.findData(self.settings.mode)); controls.addWidget(self.mode,1)
        self.model=QComboBox(); self.model.addItems(list(MODELS)); self.model.setCurrentText(self.settings.model); controls.addWidget(self.model,1)
        self.install=QPushButton('Install model'); self.install.clicked.connect(self.download); controls.addWidget(self.install); layout.addLayout(controls)
        recrow=QHBoxLayout(); self.record=QPushButton('Start recording'); self.record.setObjectName('record'); self.record.clicked.connect(self.toggle); recrow.addWidget(self.record,2); self.cancel=QPushButton('Cancel'); self.cancel.clicked.connect(self.abort); recrow.addWidget(self.cancel); self.file=QPushButton('Audio file…'); self.file.clicked.connect(self.open_file); recrow.addWidget(self.file); layout.addLayout(recrow)
        self.meter=QProgressBar(); self.meter.setRange(0,100); self.meter.setTextVisible(False); layout.addWidget(self.meter); self.status=QLabel(); self.status.setObjectName('status'); self.status.setWordWrap(True); layout.addWidget(self.status)
        split=QHBoxLayout(); left=QVBoxLayout(); right=QVBoxLayout(); a=QLabel('01  /  SPOKEN TRANSCRIPT'); a.setObjectName('eyebrow'); left.addWidget(a); self.raw=QPlainTextEdit(); self.raw.setUndoRedoEnabled(True); self.raw.setPlaceholderText('def square x, return x times x'); left.addWidget(self.raw); b=QLabel('02  /  EDITABLE OUTPUT'); b.setObjectName('eyebrow'); right.addWidget(b); self.output=QPlainTextEdit(); mono=QFont('Menlo' if sys.platform=='darwin' else 'Consolas' if sys.platform=='win32' else 'monospace',13); mono.setStyleHint(QFont.StyleHint.Monospace); self.output.setFont(mono); self.output.setPlaceholderText('Your formatted code appears here.'); right.addWidget(self.output); split.addLayout(left,1); split.addLayout(right,1); layout.addLayout(split,1)
        actions=QHBoxLayout(); self.format=QPushButton('Format transcript'); self.format.clicked.connect(self.reformat); actions.addWidget(self.format); self.copy=QPushButton('Copy output'); self.copy.clicked.connect(self.copy_output); actions.addWidget(self.copy); self.clear=QPushButton('Clear'); self.clear.clicked.connect(self.clear_text); actions.addWidget(self.clear); actions.addStretch(); self.validation=QLabel(''); self.validation.setWordWrap(True); actions.addWidget(self.validation,1); layout.addLayout(actions)
        prefs=QHBoxLayout(); self.hotkey=QCheckBox('Global hold shortcut'); self.hotkey.setToolTip('Control + Option/Alt + Space. Requires system keyboard permissions.'); self.hotkey.toggled.connect(self.hotkey_changed); prefs.addWidget(self.hotkey); self.auto=QCheckBox('Auto-paste single line'); self.auto.setToolTip('Only after global dictation, in TextEdit or Notepad. Multiline code is copied only if enabled.'); self.auto.setEnabled(sys.platform in ('darwin','win32')); self.auto.toggled.connect(self.auto_changed); prefs.addWidget(self.auto); self.auto_copy=QCheckBox('Copy after shortcut'); self.auto_copy.setToolTip('Replace clipboard with successful output after global dictation. Off by default each session.'); prefs.addWidget(self.auto_copy); prefs.addStretch(); prefs.addWidget(QLabel('Indent')); self.indent=QSpinBox(); self.indent.setRange(1,8); self.indent.setValue(self.settings.indent); prefs.addWidget(self.indent); layout.addLayout(prefs)
        self.vocab=QLineEdit(self.settings.vocabulary); self.vocab.setMaxLength(500); self.vocab.setPlaceholderText('Vocabulary hints (optional): pandas, HTTP, myVariable'); layout.addWidget(self.vocab)
        footer=QLabel('Hold Ctrl + Alt/Option + Space  ·  Release to transcribe  ·  90-second limit  ·  No audio history'); footer.setObjectName('muted'); footer.setWordWrap(True); layout.addWidget(footer)
        self.tray=None
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray=QSystemTrayIcon(icon(),self); menu=QMenu(); menu.addAction('Open Syntax Relay',self.show_window); menu.addAction('Start / stop recording',self.toggle); menu.addAction('Cancel recording',self.abort); menu.addSeparator(); menu.addAction('Quit',self.quit); self.tray.setContextMenu(menu); self.tray.activated.connect(lambda why:self.show_window() if why==QSystemTrayIcon.ActivationReason.DoubleClick else None); self.tray.show()
        self.timer=QTimer(self); self.timer.setInterval(100); self.timer.timeout.connect(self.tick)
        self.mode.currentIndexChanged.connect(self.preference_changed); self.model.currentTextChanged.connect(self.model_changed); self.indent.valueChanged.connect(self.preference_changed); self.vocab.editingFinished.connect(self.preference_changed); self.output.textChanged.connect(self.validate)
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
        for w in (self.mode,self.model,self.install,self.file,self.format,self.clear,self.indent,self.vocab): w.setEnabled(idle)
        self.record.setEnabled(recording or (idle and installed(self.model.currentText())))
        self.record.setText('Stop recording' if recording else 'Start recording')
        self.cancel.setEnabled(recording or self.state=='processing'); self.install.setText('Installed' if installed(self.model.currentText()) else 'Install model'); self.install.setEnabled(idle and not installed(self.model.currentText()))
    def model_changed(self,*_):
        self.preference_changed()
        if self.state=='idle' and installed(self.model.currentText()): self.preload()
    def preference_changed(self,*_):
        self.settings.mode=self.mode.currentData(); self.settings.model=self.model.currentText(); self.settings.indent=self.indent.value(); self.settings.vocabulary=self.vocab.text(); self.save(); self.update_controls(); self.validate()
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
            except Exception as exc: value=None; error=type(exc).__name__
            if not self.closing: self.events.done.emit(generation,kind,value,error)
        future.add_done_callback(complete)
    def preload(self):
        name=self.model.currentText(); self.message('Loading local speech model…'); self.submit('loading',lambda:self.recognizer.load(name))
    def download(self):
        name=self.model.currentText(); self.message('Downloading model from Hugging Face…'); self.submit('installing',lambda:install_model(name))
    def global_start(self):
        if not self.closing and self.state=='idle': self.begin(True)
    def global_stop(self):
        if self.state=='recording' and self.from_hotkey: self.finish()
    def toggle(self):
        if self.state=='recording': self.finish()
        elif self.state=='idle': self.begin(False)
    def begin(self,hotkey):
        if not installed(self.model.currentText()): self.message('Install a speech model first.'); return
        self.origin=None
        if hotkey:
            try: self.origin=foreground()
            except Exception: pass
        self.from_hotkey=hotkey; self.overflow=False
        try: self.recorder.start()
        except Exception: self.message('Microphone unavailable. Check permissions and the default input device.'); return
        self.state='recording'; self.record_started=time.monotonic(); self.seconds=0; self.update_controls(); self.timer.start(); self.message('Listening · pause between statements; say return when you mean return.')
    def tick(self):
        self.seconds=time.monotonic()-self.record_started; self.meter.setValue(min(100,int(self.recorder.level()*350)))
        if self.seconds>=MAX_SECONDS: self.finish()
    def finish(self):
        self.timer.stop(); self.meter.setValue(0)
        try: audio,self.overflow=self.recorder.stop()
        except Exception: self.state='idle'; self.update_controls(); self.message('Recording could not be finalized. Try again.'); return
        if audio is None or self.overflow: self.state='idle'; self.update_controls(); self.message('Audio capture was interrupted. Please record again.'); return
        name=self.model.currentText(); mode=self.mode.currentData(); vocab=self.vocab.text(); self.message('Transcribing on this device…'); self.submit('processing',lambda:self.recognizer.transcribe(audio,name,mode,vocab))
    def open_file(self):
        if not installed(self.model.currentText()): self.message('Install a speech model first.'); return
        path,_=QFileDialog.getOpenFileName(self,'Open local audio',filter='Audio (*.wav *.mp3 *.m4a *.flac *.ogg *.opus *.aac);;All files (*)')
        if not path: return
        self.origin=None; self.from_hotkey=False; name=self.model.currentText(); mode=self.mode.currentData(); vocab=self.vocab.text()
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
            self.state='idle'; self.origin=None; self.update_controls(); self.message('Recording discarded.')
        elif self.state=='processing':
            self.state='discarding'; self.origin=None; self.update_controls(); self.message('Discarding result when recognition finishes…')
    def completed(self,generation,kind,value,error):
        if generation!=self.generation or self.closing: return
        discarded=self.state=='discarding'; self.state='idle'; self.update_controls()
        if discarded: self.message('Result discarded.'); return
        if error: self.message(f'{kind.capitalize()} failed ({error}). Check model files, microphone permissions, and setup instructions.'); return
        if kind=='installing': self.message('Model installed.'); self.preload(); return
        if kind=='loading': self.ready_message(); return
        if not value: self.message('No speech detected.'); return
        self.raw.setPlainText(value); result=self.reformat()
        if result is not None and self.settings.auto_paste and self.mode.currentData()!='python' and self.from_hotkey and not result.warnings and (self.mode.currentData() not in ('python','python-strict') or check_python(result.text) is None) and result.text and all(c.isprintable() for c in result.text) and len(result.text)<=2000:
            try:
                if external_target(self.origin) and allowed_editor(self.origin) and foreground()==self.origin:
                    QApplication.clipboard().setText(result.text)
                    if foreground()==self.origin: send_paste(); self.message('Paste shortcut sent; verify the result in your editor.'); return
            except Exception: pass
        if result is not None and self.from_hotkey and self.auto_copy.isChecked() and result.text and not result.warnings:
            QApplication.clipboard().setText(result.text); self.message('Output copied. Review before pasting.'); return
        if not result or not result.warnings: self.message('Transcription ready. Review or copy the output.')
    def reformat(self):
        try: result=(format_natural(self.raw.toPlainText(),indent_width=self.indent.value()) if self.mode.currentData()=='python' else transform(self.raw.toPlainText(),'python' if self.mode.currentData()=='python-strict' else self.mode.currentData(),indent_width=self.indent.value()))
        except ValueError as exc: self.message(str(exc)); return None
        self.output.setPlainText(result.text); self.validate()
        self.message(' · '.join(result.warnings) if result.warnings else 'Output ready.'); return result
    def validate(self):
        text=self.output.toPlainText()
        error=check_python(text) if self.mode.currentData() in ('python','python-strict') else None
        self.validation.setText(error or ('Parses as Python' if text and self.mode.currentData() in ('python','python-strict') else ''))
    def copy_output(self):
        text=self.output.toPlainText()
        if text: QApplication.clipboard().setText(text); self.message('Copied to clipboard.')
    def clear_text(self): self.raw.clear(); self.output.clear(); self.message('Workspace cleared.')
    def closeEvent(self,event):
        if self.tray and not self.closing: self.hide(); event.ignore()
        else: self.quit(); event.accept()
    def quit(self):
        if self.closing: return
        self.closing=True; self.timer.stop()
        if self.listener: self.listener.stop()
        if self.state=='recording':
            try: self.recorder.stop(discard=True)
            except Exception: pass
        self.pool.shutdown(wait=False,cancel_futures=True)
        if self.tray: self.tray.hide()
        QApplication.quit()


def run():
    app=QApplication(sys.argv[:1]); app.setApplicationName('Syntax Relay'); app.setStyle('Fusion'); app.setStyleSheet(STYLE); app.setQuitOnLastWindowClosed(False); win=Window(); win.show(); return app.exec()
