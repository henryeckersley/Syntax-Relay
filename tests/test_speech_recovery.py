from types import SimpleNamespace as NS
import numpy as np
from syntax_relay.speech import Recognizer,RATE

class Model:
    def __init__(self,outputs):self.outputs=iter(outputs);self.options=[]
    def transcribe(self,audio,**kw):
        self.options.append(kw)
        return iter([NS(text=next(self.outputs),words=None,start=0.,end=2.,avg_logprob=-.3)]),None

def rec(outputs):
    r=Recognizer();r._model=Model(outputs);r.load=lambda _:None
    return r

def test_no_generic_prompt():
    r=rec(["x equals five"])
    assert r.transcribe(np.full(RATE,.1,dtype=np.float32),"small.en","python")=="x equals five"
    assert r._model.options[0]["hotwords"] is None
    assert "initial_prompt" not in r._model.options[0]
    assert len(r._model.options)==1

def test_retry_invalid_syntax_preserves_words():
    r=rec(["x equals five print x backslash","x equals five print x"])
    result=r.transcribe(np.full(RATE*2,.1,dtype=np.float32),"small.en","python")
    assert result=="x equals five print x"
    assert r.last_diagnostics
    assert len(r._model.options)==2

def test_retry_rejects_unrelated_valid_text():
    r=rec(["def square open parenthesis x return x times x","pass"])
    result=r.transcribe(np.full(RATE*2,.1,dtype=np.float32),"small.en","python")
    assert result.startswith("def square")
