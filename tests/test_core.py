import json,sys,types
import numpy as np
import pytest
from syntax_relay.hotkey import Chord
from syntax_relay.settings import Settings
from syntax_relay.speech import Recorder,Recognizer,model_path,installed,RATE,MODEL_FILES
from syntax_relay.cli import main

def test_chord():
    events=[]; c=Chord({'a','b'},lambda:events.append('start'),lambda:events.append('stop'))
    for key in ['x','a','a','b','b']: c.press(key)
    c.release('x'); c.release('a'); c.release('b'); assert events==['start','stop']
    c.press('b'); c.press('a'); c.release('b'); assert events==['start','stop','start','stop']
def test_settings(tmp_path):
    p=tmp_path/'settings.json'; s=Settings(mode='text',auto_paste=True,global_hotkey=True); s.save(p); loaded=Settings.load(p)
    assert loaded.mode=='text' and loaded.global_hotkey and not loaded.auto_paste
    p.write_text('{"indent":true,"model":[],"vocabulary":12}'); assert Settings.load(p)==Settings()
    p.write_text('bad'); assert Settings.load(p)==Settings()
def test_model_path(tmp_path,monkeypatch):
    monkeypatch.setenv('SYNTAX_RELAY_MODELS',str(tmp_path)); p=model_path('base.en'); p.mkdir()
    assert not installed('base.en')
    for name in MODEL_FILES: (p/name).write_bytes(b'x')
    assert installed('base.en')
    with pytest.raises(ValueError): model_path('../outside')
def test_silent_audio(): assert Recognizer().transcribe(np.zeros(RATE,dtype=np.float32))==''
def test_invalid_audio():
    with pytest.raises(ValueError): Recognizer().transcribe(np.zeros((3,2)))
def test_recorder_bounded(monkeypatch):
    class Stream:
        def __init__(self,**kwargs): self.callback=kwargs['callback']
        def start(self): pass
        def stop(self): pass
        def close(self): pass
    monkeypatch.setitem(sys.modules,'sounddevice',types.SimpleNamespace(InputStream=Stream))
    r=Recorder(1); r.start(); r._callback(np.ones((RATE+20,1),dtype=np.float32),RATE+20,None,False); r._callback(np.ones((10,1)),10,None,False)
    data,overflow=r.stop(); assert len(data)==RATE and not overflow
    r.start(); r._callback(np.ones((20,1)),20,None,True); data,overflow=r.stop(discard=True); assert data is None and overflow

def test_cli(capsys):
    assert main(['format','x equals one','--check'])==0; assert capsys.readouterr().out=='x = 1\n'
    assert main(['format','def open paren','--check'])==2

def test_explicit_model_install(tmp_path,monkeypatch):
    from syntax_relay.speech import install_model,REVISIONS,MODELS
    monkeypatch.setenv('SYNTAX_RELAY_MODELS',str(tmp_path))
    calls=[]
    def fake(**kw):
        calls.append(kw)
        from pathlib import Path
        for file in MODEL_FILES: (Path(kw['local_dir'])/file).write_bytes(b'x')
    monkeypatch.setitem(sys.modules,'huggingface_hub',types.SimpleNamespace(snapshot_download=fake))
    assert install_model('base.en')==model_path('base.en')
    assert calls[0]['repo_id']==MODELS['base.en'] and calls[0]['revision']==REVISIONS['base.en']
    assert calls[0]['token'] is False and calls[0]['endpoint']=='https://huggingface.co'

def test_recognizer_refuses_non_array():
    with pytest.raises(ValueError): Recognizer().transcribe('https://example.org/audio.wav')
