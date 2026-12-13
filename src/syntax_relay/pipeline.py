"""Single speech-to-code path shared by desktop and CLI.

Never executes user code. Timings are kept in memory for diagnostics, not
reported as time saved. The original transcript is retained for review.
"""
from __future__ import annotations
from dataclasses import dataclass
from time import monotonic
from .grammar import Result,transform
from .interpret import interpret

@dataclass(frozen=True)
class Dictation:
    transcript: str
    result: Result
    recognition_seconds: float
    interpretation_seconds: float

def dictate(recognizer,audio,model,mode="python",vocabulary="",indent_width=4,allow_ai=True,dual=True):
    start=monotonic()
    raw=(recognizer.transcribe_best if dual else recognizer.transcribe)(audio,model,mode,vocabulary)
    end=monotonic()
    try:
        if not raw.strip():result=Result("")
        elif mode=="python":
            result=interpret(raw,speech=True,indent_width=indent_width,vocabulary=vocabulary,allow_ai=allow_ai)
        else:result=transform(raw,"python" if mode=="python-strict" else mode,indent_width=indent_width)
    except Exception:
        # A parser error must not erase successful speech recognition.
        result=Result("",("Interpretation failed. The original transcript is available; edit and rebuild it.",))
    notes=tuple(dict.fromkeys((*result.warnings,*recognizer.last_diagnostics)))
    return Dictation(raw,Result(result.text,notes),end-start,monotonic()-end)
