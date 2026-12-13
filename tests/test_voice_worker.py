import sys
import pytest
from syntax_relay.voice_worker import VoiceWorker,read_json
import io

def test_worker_crash_restarts_and_does_not_hang():
    worker=VoiceWorker([sys.executable,"-c","import os;os._exit(9)"],timeout=3)
    try:
        for _ in range(2):
            with pytest.raises(RuntimeError,match="stopped unexpectedly"):worker.load("parakeet")
            assert worker.proc is None
    finally:worker.close()

def test_worker_timeout_terminates_child():
    worker=VoiceWorker([sys.executable,"-c","import time;time.sleep(20)"],timeout=.2)
    try:
        with pytest.raises(RuntimeError,match="timed out"):worker.load("parakeet")
        assert worker.proc is None
    finally:worker.close()

def test_worker_keeps_process_warm():
    script="import sys,json,os\nfor line in sys.stdin:\n print(json.dumps({'ok':True,'pid':os.getpid()}),flush=True)"
    worker=VoiceWorker([sys.executable,"-u","-c",script],timeout=3)
    try:
        first=worker._request({"op":"load"})
        second=worker._request({"op":"load"})
        assert first["pid"]==second["pid"]
    finally:worker.close()

def test_protocol_rejects_incomplete_and_oversized_reply():
    with pytest.raises(ValueError):read_json(io.BytesIO(b'{"ok":true}'),100)
    with pytest.raises(ValueError):read_json(io.BytesIO(b'{"ok":true}\n'),5)
