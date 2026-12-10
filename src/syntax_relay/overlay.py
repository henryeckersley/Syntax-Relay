"""Compact, non-activating dictation surface; no simulated desktop blur."""
from __future__ import annotations
import math
import sys
from PySide6.QtCore import Qt, QRectF, QPoint, QTimer, QVariantAnimation, QEasingCurve
from PySide6.QtGui import QColor, QPainter, QPen, QFont, QCursor, QLinearGradient
from PySide6.QtWidgets import QApplication, QWidget

def reduced_motion():
    if sys.platform == "darwin":
        try:
            from AppKit import NSWorkspace
            return bool(NSWorkspace.sharedWorkspace().accessibilityDisplayShouldReduceMotion())
        except Exception:
            pass
    return False

class RecordingHUD(QWidget):
    """Painted capsule. Focus remains in the editor; every state has a text label."""
    def __init__(self):
        super().__init__(None, Qt.WindowType.Tool|Qt.WindowType.FramelessWindowHint|
                         Qt.WindowType.WindowStaysOnTopHint|Qt.WindowType.WindowDoesNotAcceptFocus|
                         Qt.WindowType.WindowTransparentForInput)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating,True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground,True)
        self.setFixedSize(322,76)
        self.setAccessibleName("Dictation status")
        self.message="Listening"; self.level=0.; self.target=0.; self.seconds=0
        self.phase=0.; self.alpha=1.; self.offset=0.; self.motion=not reduced_motion()
        self.animation=QVariantAnimation(self);self.animation.setDuration(190)
        self.animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.animation.valueChanged.connect(self.animate)
        self.pulse=QTimer(self);self.pulse.setInterval(33);self.pulse.timeout.connect(self.advance)
        self.dismiss=QTimer(self);self.dismiss.setSingleShot(True);self.dismiss.timeout.connect(self.hide)
    def animate(self,value):
        self.alpha=float(value); self.offset=7*(1-self.alpha);self.update()
    def advance(self):
        self.level+=(self.target-self.level)*.32;self.phase+=.13;self.update()
    def display(self,message,timeout=0):
        self.dismiss.stop();fresh=not self.isVisible()
        self.message=message;self.setAccessibleDescription(message)
        if message=="Listening" and fresh:self.level=self.target=0.;self.seconds=0
        screen=QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
        if screen:
            area=screen.availableGeometry();self.move(area.center().x()-self.width()//2,area.bottom()-self.height()-16)
        self.show()
        if fresh and self.motion:
            self.animation.stop();self.animation.setStartValue(0.);self.animation.setEndValue(1.);self.animation.start()
        else:self.alpha=1.;self.offset=0.
        if self.motion:self.pulse.start()
        else:self.update()
        if timeout:self.dismiss.start(timeout)
    def hideEvent(self,event):
        self.dismiss.stop();self.pulse.stop();self.animation.stop();super().hideEvent(event)
    def update_level(self,level,seconds):
        self.target=max(0.,min(1.,level/100.));self.seconds=max(0,int(seconds))
        if not self.motion:self.level=self.target;self.update()
    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setOpacity(self.alpha);p.translate(0,self.offset)
        r=QRectF(10,8,302,58)
        # Opaque surface ensures contrast over any editor, with a restrained specular edge.
        p.setPen(Qt.PenStyle.NoPen);p.setBrush(QColor(0,0,0,35));p.drawRoundedRect(r.adjusted(-3,3,3,5),31,31)
        fill=QLinearGradient(r.topLeft(),r.bottomLeft());fill.setColorAt(0,QColor("#30343b"));fill.setColorAt(1,QColor("#1c1f25"))
        p.setBrush(fill);p.setPen(QPen(QColor("#555b65"),1));p.drawRoundedRect(r,29,29)
        listening=self.message=="Listening";processing=self.message.startswith(("Transcribing","Preparing"))
        accent=QColor("#a9e9cf" if listening else "#d8e4ff")
        p.setPen(Qt.PenStyle.NoPen)
        for i in range(7):
            strength=(.45+.55*abs(math.sin(i*.85+self.phase))) if self.motion else .7
            height=5+min(23,self.level*26)*strength if listening else (5+10*strength if processing else 6)
            p.setBrush(accent);p.drawRoundedRect(QRectF(29+i*6,37-height/2,3,height),1.5,1.5)
        p.setPen(QColor("#f7f8fa"));f=QFont();f.setPointSize(12);f.setWeight(QFont.Weight.DemiBold);p.setFont(f)
        p.drawText(QRectF(80,8,191,58),Qt.AlignmentFlag.AlignVCenter|Qt.AlignmentFlag.AlignLeft,self.message)
        if listening:
            p.setPen(QColor("#bfc5cf"));f.setPointSize(10);f.setWeight(QFont.Weight.Normal);p.setFont(f)
            p.drawText(QRectF(258,8,44,58),Qt.AlignmentFlag.AlignVCenter|Qt.AlignmentFlag.AlignRight,f"{self.seconds//60:02d}:{self.seconds%60:02d}")
        p.end()
