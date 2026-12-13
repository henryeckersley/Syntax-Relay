"""Offline recognition. Network access occurs only in the explicit install command."""
from __future__ import annotations

import os
import threading
import re
from pathlib import Path

MODELS = {'tiny.en':'Systran/faster-whisper-tiny.en','base.en':'Systran/faster-whisper-base.en','small.en':'Systran/faster-whisper-small.en','medium.en':'Systran/faster-whisper-medium.en',
          'parakeet':'csukuangfj/sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8',
          'turbo':'deepdml/faster-whisper-large-v3-turbo-ct2'}
REVISIONS = {
    'tiny.en':'0d3d19a32d3338f10357c0889762bd8d64bbdeba',
    'base.en':'3d3d5dee26484f91867d81cb899cfcf72b96be6c',
    'small.en':'d1d751a5f8271d482d14ca55d9e2deeebbae577f',
    'medium.en':'a29b04bd15381511a9af671baec01072039215e3',
    'parakeet':'84b478d541cdbf0c296a7ab5f1e20a6f8f998114',
    'turbo':'4df90f75321148c3a29a9e2351b7ddf8f5b115a8',
}
MODEL_FILES = ('config.json','model.bin','tokenizer.json','vocabulary.txt')
PARAKEET_FILES=('encoder.int8.onnx','decoder.int8.onnx','joiner.int8.onnx','tokens.txt')

def model_files(name):
    if name=='parakeet':return PARAKEET_FILES
    if name=='turbo':return ('config.json','model.bin','tokenizer.json','vocabulary.json','preprocessor_config.json')
    return MODEL_FILES

def model_size(name):
    return {'tiny.en':'75 MB','base.en':'150 MB','small.en':'470 MB','medium.en':'1.5 GB','parakeet':'about 700 MB','turbo':'about 1.6 GB'}.get(name,'several hundred MB')

def recommended_model():
    """Choose a viable initial download. Never silently download another model."""
    import importlib.util
    try:
        if os.name=='posix':
            if hasattr(os,'sysconf') and 'SC_PHYS_PAGES' in os.sysconf_names:
                ram=os.sysconf('SC_PHYS_PAGES')*os.sysconf('SC_PAGE_SIZE')
            else:
                import subprocess
                ram=int(subprocess.check_output(['/usr/sbin/sysctl','-n','hw.memsize'],timeout=2))
        elif os.name=='nt':
            import ctypes
            ram=ctypes.c_ulonglong()
            if not ctypes.windll.kernel32.GetPhysicallyInstalledSystemMemory(ctypes.byref(ram)):raise OSError()
            ram=ram.value*1024
        else:ram=0
    except (OSError,ValueError,KeyError,AttributeError):ram=0
    if ram>=8*1024**3 and importlib.util.find_spec('sherpa_onnx') is not None:return 'parakeet'
    return 'small.en' if ram>=4*1024**3 or not ram else 'base.en'

RATE=16000
MAX_SECONDS=300


def model_root() -> Path:
    return Path(os.environ.get('SYNTAX_RELAY_MODELS',str(Path.home()/'.syntax-relay'/'models'))).expanduser()


def model_path(name: str) -> Path:
    if not isinstance(name,str) or name not in MODELS: raise ValueError('Unknown model')
    return model_root()/name


def installed(name: str) -> bool:
    root=model_path(name)
    try: return all((root/f).is_file() and (root/f).stat().st_size>0 for f in model_files(name))
    except OSError: return False


def install_model(name: str, progress=None) -> Path:
    os.environ['HF_HUB_DISABLE_TELEMETRY']='1'
    from huggingface_hub import snapshot_download
    root=model_path(name)
    root.mkdir(parents=True,exist_ok=True)
    extra={}
    if progress is not None:
        from tqdm.auto import tqdm
        class FileProgress(tqdm):
            def __init__(self,*args,**kwargs):
                super().__init__(*args,**kwargs)
                self.report()
            def report(self):
                progress(int(self.n or 0),int(self.total or 0))
            def update(self,n=1):
                result=super().update(n);self.report();return result
        extra["tqdm_class"]=FileProgress
    snapshot_download(repo_id=MODELS[name],revision=REVISIONS[name],local_dir=str(root),allow_patterns=list(model_files(name))+['preprocessor_config.json','README.md'],token=False,endpoint='https://huggingface.co',**extra)
    if not installed(name): raise RuntimeError('Model files are incomplete. Retry installation.')
    return root


class Recorder:
    """Bounded in-memory recording; no temporary microphone files."""
    def __init__(self, max_seconds: int=MAX_SECONDS):
        if not 1<=max_seconds<=MAX_SECONDS: raise ValueError('Invalid duration limit')
        self.max_seconds=max_seconds; self.sample_rate=RATE; self.max_samples=RATE*max_seconds
        self._lock=threading.Lock(); self._stream=None; self._buffer=None; self._length=0; self._accept=False; self._overflow=False

    def start(self, device=None):
        import numpy as np
        import sounddevice as sd
        if self._stream is not None: raise RuntimeError('Already recording')
        rates=[RATE]
        try:
            native=int(sd.query_devices(device,'input')['default_samplerate'])
            if 8000<=native<=96000 and native!=RATE: rates.insert(0,native)
        except Exception: pass
        for rate in rates:
            self.sample_rate=rate; self.max_samples=rate*self.max_seconds
            self._buffer=np.empty(self.max_samples,dtype=np.float32); self._length=0; self._overflow=False; self._accept=True
            stream=None
            try:
                stream=sd.InputStream(samplerate=rate,channels=1,dtype='float32',callback=self._callback,device=device,blocksize=0)
                stream.start(); self._stream=stream; return
            except Exception:
                self._accept=False; self._buffer=None
                if stream is not None:
                    try: stream.close()
                    except Exception: pass
                if rate==rates[-1]: raise

    def _callback(self, indata, frames, _time, status):
        with self._lock:
            if not self._accept: return
            if status: self._overflow=True
            n=min(frames,self.max_samples-self._length)
            if n>0:
                self._buffer[self._length:self._length+n]=indata[:n,0]
                self._length+=n
            if self._length>=self.max_samples: self._accept=False

    def level(self) -> float:
        import numpy as np
        with self._lock:
            if self._buffer is None or not self._length: return 0.
            x=self._buffer[max(0,self._length-self.sample_rate//10):self._length]
            return float(np.sqrt(np.mean(x*x)))

    def stop(self, *, discard=False):
        with self._lock: self._accept=False
        stream,self._stream=self._stream,None
        # Device shutdown errors must not discard samples already captured.
        if stream is not None:
            try:stream.stop()
            except Exception:self._overflow=True
            try:stream.close()
            except Exception:self._overflow=True
        with self._lock:
            data=None if discard or self._buffer is None else self._buffer[:self._length].copy()
            self._buffer=None; self._length=0
        if data is not None and len(data) and self.sample_rate!=RATE:
            from .file_audio import resample_array
            data=resample_array(data,self.sample_rate)
        return data,self._overflow


def select_compute_type(supported):
    """Prefer efficient CPU quantization, then supported floating-point modes."""
    for kind in ("int8", "int8_float32", "float32", "auto"):
        if kind in supported:
            return kind
    return "auto"


def layout_words(segments, mode="python", pause=0.75):
    """Use actual word timing rather than requiring a spoken newline command."""
    if mode in ("text","python-strict"): return "".join(s.text for s in segments).strip()
    parts=[]; previous=None
    for segment in segments:
        words=getattr(segment,"words",None)
        if not words:
            text=segment.text.strip()
            if text:
                if parts: parts.append("\n" if previous is not None and segment.start-previous>=pause else " ")
                parts.append(text);previous=segment.end
            continue
        for word in words:
            text=word.word
            if not text:continue
            if parts and previous is not None and word.start is not None and word.start-previous>=pause:
                parts.append("\n");text=text.lstrip()
            elif parts and not text[0].isspace() and not text[0] in ".,:;!?)]}":
                parts.append(" ")
            parts.append(text)
            if word.end is not None:previous=word.end
    return "".join(parts).strip()


def code_chunks(audio):
    """Split longer code dictation at quiet valleys without losing samples.

    Every sample belongs to exactly one chunk. Only a measured quiet valley
    can create a boundary. If there is no such valley, let Whisper handle the
    continuous audio instead of cutting a word in half.
    """
    import numpy as np
    if len(audio)<=RATE*12:
        return [(audio,False)]
    result=[]; start=0; previous_pause=False; step=RATE//10
    while len(audio)-start>RATE*12:
        lo=start+RATE*6; hi=min(start+RATE*12,len(audio)-RATE*3)
        if hi<=lo: break
        positions=range(lo,hi+1,step)
        # Choose a valley of at least 200 ms, not the quietest individual sample.
        scored=[(float(np.sqrt(np.mean(audio[p-step:p+step]**2))),p) for p in positions]
        level,cut=min(scored,key=lambda pair:pair[0])
        typical=float(np.sqrt(np.mean(audio[start:hi]**2)))
        pause=level<=max(.0025,typical*.12)
        if not pause: break
        result.append((audio[start:cut],previous_pause))
        start=cut;previous_pause=pause
    result.append((audio[start:],previous_pause))
    return result


def pad_capture(audio):
    """Retain all captured samples and give the recognizer boundary context."""
    import numpy as np
    return np.pad(audio,(RATE//4,RATE*2//5),mode="constant").astype(np.float32,copy=False)

class Recognizer:
    def __init__(self): self._model=None; self._name=None; self._secondary=None; self.last_diagnostics=()
    def load(self,name):
        if self._name==name and self._model is not None: return
        if self._name!=name:self._secondary=None
        if not installed(name): raise RuntimeError(f'Model {name} is not installed. Use Install model first.')
        if name=='parakeet':
            import sherpa_onnx
            d=model_path(name)
            self._model=sherpa_onnx.OfflineRecognizer.from_transducer(encoder=str(d/'encoder.int8.onnx'),decoder=str(d/'decoder.int8.onnx'),joiner=str(d/'joiner.int8.onnx'),tokens=str(d/'tokens.txt'),model_type='nemo_transducer',feature_dim=128,num_threads=max(1,min(4,(os.cpu_count() or 2)-1)))
            self._name=name;return
        from faster_whisper import WhisperModel
        from ctranslate2 import get_supported_compute_types
        compute_type=select_compute_type(get_supported_compute_types('cpu'))
        # Avoid monopolizing a small device; leave a core available to the desktop.
        try: available=len(os.sched_getaffinity(0))
        except (AttributeError,OSError): available=os.cpu_count() or 2
        threads=max(1,min(8,available-1))
        self._model=WhisperModel(str(model_path(name)),device='cpu',compute_type=compute_type,local_files_only=True,cpu_threads=threads)
        self._name=name
    def transcribe_best(self,audio,name='small.en',mode='python',vocabulary=''):
        raw=self.transcribe(audio,name,mode,vocabulary)
        if name!='parakeet' or mode!='python' or not raw or len(audio)>RATE*25:return raw
        from .interpret import interpret,choose_transcript
        from .grammar import check_python_module
        from .acoustic import escape_recovery,respeed
        parsed=interpret(raw,speech=True,vocabulary=vocabulary)
        if len(audio)<=RATE*12 and any("Unresolved spoken backslash" in w for w in parsed.warnings):
            diagnostics=self.last_diagnostics
            alternative=self.transcribe(respeed(audio,.88),name,mode,vocabulary)
            recovered=escape_recovery(raw,alternative,vocabulary=vocabulary)
            self.last_diagnostics=diagnostics
            if recovered:
                self.last_diagnostics+=("Recovered a spoken escape from a second acoustic pass; verify the string.",)
                return recovered
        if not installed('turbo'):return raw
        # A second model is used only where structure or technical identifiers
        # suggest uncertainty. It is never downloaded without consent.
        parsed=interpret(raw,speech=True,vocabulary=vocabulary)
        # Simple valid dictation should not incur an expensive second pass.
        # Multiple subscripts or an unfamiliar spelled name are stronger signals.
        complex_index=len(re.findall(r"\b(?:index|subscript)\b",raw,re.I))>=2
        contextual=any("Vocabulary match:" in w for w in parsed.warnings)
        if not (check_python_module(parsed.text) or complex_index or contextual):return raw
        diagnostics=self.last_diagnostics
        try:
            if self._secondary is None:self._secondary=Recognizer()
            secondary=self._secondary.transcribe(audio,'turbo',mode,vocabulary)
            selected,notes=choose_transcript(raw,secondary,vocabulary)
            self.last_diagnostics=tuple(dict.fromkeys((*diagnostics,*notes)))
            return selected
        except (OSError,ValueError,RuntimeError,ImportError):
            self.last_diagnostics=tuple(dict.fromkeys((*diagnostics,"Second voice engine unavailable; review the transcript.")))
            return raw

    def transcribe(self,audio,name='small.en',mode='text',vocabulary=''):
        import numpy as np
        self.last_diagnostics=()
        if not isinstance(audio,np.ndarray): raise ValueError('Expected a decoded audio array')
        if isinstance(audio,np.ndarray):
            if audio.ndim!=1 or len(audio)>RATE*MAX_SECONDS: raise ValueError('Invalid recording')
            if len(audio)<RATE//5 or not np.isfinite(audio).all() or float(np.max(np.abs(audio)))<0.003: return ''
        self.load(name)
        # Normalize quiet capture with capped gain, without clipping speech.
        peak=float(np.max(np.abs(audio)))
        if 0.003<=peak<0.2: audio=np.clip(audio*min(6.0,0.65/peak),-1,1).astype(np.float32,copy=False)
        if name=='parakeet':
            parts=[]
            for chunk,pause in code_chunks(audio):
                if len(chunk)>RATE*25:
                    # Long continuous speech is unreliable with this architecture.
                    # Do not silently truncate or split a word.
                    if installed('small.en'):
                        return self.transcribe(audio,'small.en',mode,vocabulary)
                    self.last_diagnostics=("Long continuous recording: review the transcript carefully.",)
                stream=self._model.create_stream()
                stream.accept_waveform(RATE,np.ascontiguousarray(pad_capture(chunk),dtype=np.float32))
                self._model.decode_stream(stream)
                result=stream.result.text.strip()
                if result:
                    if parts:parts.append("\n" if pause else " ")
                    parts.append(result)
            return "".join(parts).strip()
        # Generic code hints were decoded as hallucinated trailing words on short speech.
        # Only pass vocabulary explicitly entered by the user; never invent a prompt.
        hints=vocabulary[:500].strip()
        options=dict(language="en",beam_size=5,word_timestamps=mode!="text",vad_filter=True,
                     vad_parameters={"threshold":0.35,"min_silence_duration_ms":500,"speech_pad_ms":400},
                     condition_on_previous_text=False,temperature=0.0,hotwords=hints or None)
        # Preserve the entire capture in code modes; VAD can mistake spelled-out
        # letters, short identifiers and quiet first words for non-speech.
        if mode!="text":
            options["vad_filter"]=False
            # Keep code vocabulary in hotwords rather than an artificial preceding sentence.
            # A leading prompt can be repeated as if the user had spoken it.
            options["compression_ratio_threshold"]=2.2
            options["repetition_penalty"]=1.08
        chunks=code_chunks(audio) if mode=="python" else [(audio,False)]
        def decode(config):
            results=[];confidence=[]
            for chunk,pause in chunks:
                if not len(chunk) or float(np.sqrt(np.mean(chunk*chunk)))<.0008:continue
                padded=pad_capture(chunk)
                segments,_=self._model.transcribe(padded,**config)
                segments=list(segments)
                if not segments and len(chunk)>=RATE//3 and float(np.sqrt(np.mean(chunk*chunk)))>=0.004:
                    retry_options=dict(config,vad_filter=False)
                    retry,_=self._model.transcribe(padded,**retry_options)
                    segments=[s for s in retry if getattr(s,"no_speech_prob",1)<0.6 and getattr(s,"avg_logprob",-10)>-1.2]
                result=layout_words(segments,mode)
                if mode!="text" and segments:
                    original=" ".join(s.text.strip() for s in segments).strip()
                    if re.sub(r"\s+","",original).casefold()!=re.sub(r"\s+","",result).casefold():result=original
                if result:
                    if results:results.append("\n" if pause else " ")
                    results.append(result)
                    confidence.extend(float(s.avg_logprob) for s in segments if hasattr(s,"avg_logprob"))
            return "".join(results).strip(),sum(confidence)/len(confidence) if confidence else None
        result,confidence=decode(options)
        if mode=="python" and result and len(audio)<=RATE*25:
            # Only retry syntax failures / low-confidence short recordings. Do not
            # silently replace a complete valid program merely because another parses.
            from .natural import format_natural
            from .grammar import check_python_module
            import difflib
            try:
                initial=format_natural(result)
                invalid=bool(check_python_module(initial.text))
            except (ValueError,RecursionError):invalid=True
            if invalid:
                alt_config=dict(options,beam_size=3,word_timestamps=False,hotwords=None,repetition_penalty=1.0,condition_on_previous_text=False)
                alt,alt_confidence=decode(alt_config)
                try:
                    candidate=format_natural(alt)
                    valid=bool(alt and candidate.text and not check_python_module(candidate.text))
                except (ValueError,RecursionError):valid=False
                before=re.findall(r"\w+|[^\s\w]",result.casefold());after=re.findall(r"\w+|[^\s\w]",alt.casefold())
                agreement=difflib.SequenceMatcher(a=before,b=after,autojunk=False).ratio()
                if valid and len(after)>=.65*len(before) and agreement>=.55 and (confidence is None or alt_confidence is None or alt_confidence>=confidence-.25):
                    result,confidence=alt,alt_confidence
                    self.last_diagnostics=("Recognition retried to recover a syntax error; review the result.",)
        if confidence is not None and confidence<-.9:
            self.last_diagnostics+=("Speech recognition was uncertain; check identifiers and missing words.",)
        return result
