"""Persistent isolated voice process. Audio travels only through anonymous pipes.

Native recognition libraries can terminate a Python process. Keep them out of
the Mac GUI process; the parent retains the recording and can retry after a
crash or timeout. Never execute recognized code. No transcript or audio files.
"""
from __future__ import annotations
import json
import os
import queue
import subprocess
import sys
import threading
from .speech import RATE, MAX_SECONDS
from .grammar import Result
from .pipeline import Dictation

MAX_AUDIO=RATE*MAX_SECONDS*4
MAX_HEADER=16384
MAX_REPLY=1024*1024

def read_exact(stream,n):
    data=bytearray()
    while len(data)<n:
        chunk=stream.read(n-len(data))
        if not chunk:raise EOFError("Voice process disconnected.")
        data.extend(chunk)
    return bytes(data)

def read_json(stream,limit):
    line=stream.readline(limit+1)
    if not line:raise EOFError("Voice process disconnected.")
    if len(line)>limit or not line.endswith(b"\n"):raise ValueError("Invalid voice process message.")
    value=json.loads(line)
    if not isinstance(value,dict):raise ValueError("Invalid voice process response.")
    return value

def write_json(stream,value):
    stream.write(json.dumps(value,ensure_ascii=True,separators=(",",":")).encode("ascii")+b"\n")
    stream.flush()

class VoiceWorker:
    def __init__(self,command=None,timeout=120):
        self.command=command or ([sys.executable,"--voice-worker"] if getattr(sys,"frozen",False) else [sys.executable,"-m","syntax_relay.voice_worker"])
        self.timeout=timeout;self.proc=None;self.closed=False;self.lock=threading.Lock();self.last_diagnostics=()
    def _start(self):
        with self.lock:
            if self.closed:raise RuntimeError("Voice process closed.")
            if self.proc is None or self.proc.poll() is not None:
                self.proc=subprocess.Popen(self.command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,bufsize=-1,env=dict(os.environ,PYTHONUNBUFFERED="1"))
            return self.proc
    def _stop(self,proc):
        with self.lock:
            if self.proc is proc:self.proc=None
        if proc is None:return
        try:
            if proc.poll() is None:proc.kill()
            proc.wait(timeout=3)
        except (OSError,subprocess.SubprocessError):pass
        for stream in (proc.stdin,proc.stdout):
            if stream:
                try:stream.close()
                except (OSError,ValueError):pass
    def close(self):
        with self.lock:self.closed=True;proc=self.proc
        self._stop(proc)
    def _request(self,header,audio=b"",timeout=None):
        proc=self._start();out=queue.Queue(maxsize=1)
        def exchange():
            try:
                write_json(proc.stdin,header)
                if audio:proc.stdin.write(audio);proc.stdin.flush()
                out.put((read_json(proc.stdout,MAX_REPLY),None))
            except (OSError,ValueError,EOFError,TypeError) as exc:out.put((None,exc))
        thread=threading.Thread(target=exchange,daemon=True,name="relay-voice-ipc");thread.start()
        try:reply,error=out.get(timeout=self.timeout if timeout is None else timeout)
        except queue.Empty:
            self._stop(proc)
            raise RuntimeError("Voice processing timed out. Your recording is retained; select Retry recording.") from None
        if error:
            self._stop(proc)
            raise RuntimeError("Voice process stopped unexpectedly. Your recording is retained; select Retry recording.") from error
        if not reply.get("ok"):
            raise RuntimeError(str(reply.get("error","Voice processing failed."))[:220])
        return reply
    def load(self,name):
        self._request({"op":"load","model":name})
    def dictate(self,audio,name,mode,vocabulary,indent_width):
        import numpy as np
        data=np.asarray(audio,dtype="<f4")
        if data.ndim!=1 or data.nbytes>MAX_AUDIO:raise ValueError("Recording exceeds the permitted size.")
        reply=self._request({"op":"dictate","model":name,"mode":mode,"vocabulary":vocabulary[:500],"indent":indent_width,"bytes":data.nbytes},data.tobytes(),timeout=max(self.timeout,min(900,60+3*len(data)/RATE)))
        warnings=tuple(str(w) for w in reply.get("warnings",()))
        self.last_diagnostics=warnings
        return Dictation(str(reply["raw"]),Result(str(reply["code"]),warnings),float(reply["recognition"]),float(reply["interpretation"]))

def serve():
    # Reserve a private copy of the original stdout pipe for the protocol.
    # Native libraries can print to fd 1, so redirect that descriptor away.
    protocol=os.fdopen(os.dup(1),"wb")
    os.dup2(2,1)
    source=sys.stdin.buffer if sys.stdin is not None else os.fdopen(os.dup(0),"rb")
    import numpy as np
    from .speech import Recognizer,MODELS
    from .pipeline import dictate
    recognizer=Recognizer()
    try:
        while True:
            try:request=read_json(source,MAX_HEADER)
            except EOFError:return 0
            op=request.get("op");name=request.get("model")
            if name not in MODELS:raise ValueError("Unknown voice model.")
            if op=="load":
                try:recognizer.load(name);reply={"ok":True}
                except Exception as exc:reply={"ok":False,"error":str(exc)[:220]}
            elif op=="dictate":
                n=request.get("bytes")
                if type(n) is not int or not 0<=n<=MAX_AUDIO or n%4:raise ValueError("Invalid audio size.")
                data=np.frombuffer(read_exact(source,n),dtype="<f4").copy()
                try:
                    outcome=dictate(recognizer,data,name,request["mode"],request["vocabulary"],request["indent"])
                    reply={"ok":True,"raw":outcome.transcript,"code":outcome.result.text,"warnings":list(outcome.result.warnings),"recognition":outcome.recognition_seconds,"interpretation":outcome.interpretation_seconds}
                except Exception as exc:reply={"ok":False,"error":str(exc)[:220]}
            else:raise ValueError("Unknown voice operation.")
            write_json(protocol,reply)
    finally:protocol.close()

if __name__=="__main__":raise SystemExit(serve())
