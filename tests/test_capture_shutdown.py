import pytest
from syntax_relay.speech import Recorder,RATE,MAX_SECONDS

def test_recorded_audio_survives_device_stop_error():
    np=pytest.importorskip("numpy")
    class Broken:
        def stop(self):raise RuntimeError("device disconnected")
        def close(self):pass
    rec=Recorder(max_seconds=1)
    rec._stream=Broken();rec._buffer=np.array([.1,.2,.3],dtype=np.float32)
    rec._length=3
    audio,overflow=rec.stop()
    assert overflow
    assert np.allclose(audio,[.1,.2,.3])
    assert rec._buffer is None

def test_long_capture_capacity_is_bounded():
    assert MAX_SECONDS==300
    assert Recorder().max_samples==RATE*MAX_SECONDS
