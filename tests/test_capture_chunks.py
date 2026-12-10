import numpy as np
from syntax_relay.speech import RATE,code_chunks,pad_capture

def test_short_audio_unchanged():
    a=np.ones(RATE*3,dtype=np.float32)
    assert len(code_chunks(a))==1
    assert code_chunks(a)[0][0] is a

def test_all_samples_retained_and_quiet_boundaries():
    a=np.full(RATE*31,.1,dtype=np.float32)
    a[RATE*8:RATE*9]=0
    a[RATE*17:RATE*18]=0
    a[RATE*26:RATE*27]=0
    chunks=code_chunks(a)
    assert len(chunks)>=3
    assert np.array_equal(np.concatenate([chunk for chunk,_ in chunks]),a)
    assert any(pause for _,pause in chunks[1:])

def test_continuous_audio_not_forced_into_lines():
    a=np.full(RATE*32,.1,dtype=np.float32)
    chunks=code_chunks(a)
    assert all(not pause for _,pause in chunks)
    assert np.array_equal(np.concatenate([chunk for chunk,_ in chunks]),a)

def test_continuous_audio_preserved_in_one_chunk():
    a=np.full(RATE*19,.1,dtype=np.float32)
    assert len(code_chunks(a))==1
    assert code_chunks(a)[0][0] is a or np.array_equal(code_chunks(a)[0][0],a)

def test_padding_retains_all_original_samples():
    a=np.linspace(-.1,.1,RATE,dtype=np.float32)
    p=pad_capture(a)
    assert np.array_equal(p[RATE//4:RATE//4+len(a)],a)
    assert not np.any(p[:RATE//4]) and not np.any(p[-RATE*2//5:])
