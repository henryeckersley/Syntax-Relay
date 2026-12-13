"""Evaluate a different ASR architecture before promoting it to Relay.

The upstream model archive is pinned to its published SHA-256. No real user
audio is uploaded, no target code is given to the recognizer, and no code is
executed. The same synthesized recordings are used for both arms.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
import tarfile
import tempfile
import time
import urllib.request
from pathlib import Path

import numpy as np
import sherpa_onnx

from voice_quality import SAMPLES, synthesize, equivalent
from syntax_relay.speech import RATE, code_chunks, pad_capture, Recognizer, install_model
from syntax_relay.interpret import interpret

ARCHIVE = "sherpa-onnx-qwen3-asr-0.6B-int8-2026-03-25.tar.bz2"
SHA256 = "393f8a14e2f5fb96746aaab342997a40641001fbd5bf9592a080a8329178ee96"
URL = "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/" + ARCHIVE
# Generic spoken Python vocabulary. No names, literals or solutions from cases.
HOTWORDS = "def, elif, colon, parenthesis, bracket, brace, underscore, backslash, unquote, subscript, dedent, newline, lambda, yield, enumerate, range, return"

def download(root):
    destination = root / ARCHIVE
    with urllib.request.urlopen(URL,timeout=60) as response, destination.open("wb") as out:
        digest=hashlib.sha256(); count=0
        while True:
            data=response.read(1024*1024)
            if not data: break
            count+=len(data)
            if count>1_100_000_000: raise ValueError("Unexpected model size")
            digest.update(data);out.write(data)
    if digest.hexdigest()!=SHA256: raise ValueError("Model checksum mismatch")
    with tarfile.open(destination,"r:bz2") as archive:
        members=archive.getmembers()
        if sum(m.size for m in members)>3_000_000_000: raise ValueError("Unexpected unpacked model size")
        if any(not (m.isfile() or m.isdir()) or Path(m.name).is_absolute() or ".." in Path(m.name).parts for m in members):raise ValueError("Unexpected archive entry")
        archive.extractall(root, members=members,filter="data")
    destination.unlink()
    return root / ARCHIVE.removesuffix(".tar.bz2")

def make_engine(model,hotwords):
    return sherpa_onnx.OfflineRecognizer.from_qwen3_asr(
        conv_frontend=str(model/"conv_frontend.onnx"),
        encoder=str(model/"encoder.int8.onnx"),
        decoder=str(model/"decoder.int8.onnx"),
        tokenizer=str(model/"tokenizer"),
        num_threads=max(1,min(4,(os.cpu_count() or 2)-1)),
        max_total_len=512,max_new_tokens=256,hotwords=hotwords)

def decode(engine,audio):
    results=[]
    for chunk,pause in code_chunks(audio):
        if not len(chunk):continue
        stream=engine.create_stream()
        stream.accept_waveform(RATE,np.ascontiguousarray(pad_capture(chunk),dtype=np.float32))
        engine.decode_stream(stream)
        result=stream.result.text.strip()
        if result:results.extend((("\n" if pause else " ") if results else "",result))
    return "".join(results)

EXTRA=[
    ("assignment",["x equals five","y equals ten","print x plus y"],"x = 5\ny = 10\nprint(x + y)"),
    ("area",["def calculate area open parenthesis length comma width close parenthesis","return length times width"],"def calculate_area(length, width):\n    return length * width"),
    ("condition",["if score is greater than or equal to ninety colon","print quote A unquote","otherwise colon","print quote B unquote"],'if score >= 90:\n    print("A")\nelse:\n    print("B")'),
    ("list",["numbers equals open bracket one comma two comma three close bracket","print numbers index zero"],"numbers = [1, 2, 3]\nprint(numbers[0])"),
    ("escape",["message equals quote hello backslash n world unquote"],'message = "hello\\nworld"'),
    ("held-out",["def filter records open parenthesis records close parenthesis colon","for record in records colon","if record index zero not equals zero colon","print record"],"def filter_records(records):\n    for record in records:\n        if record[0] != 0:\n            print(record)"),
]
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--arm",choices=["qwen","qwen-context","parakeet"],required=True)
    ap.add_argument("--output",default="engine-report.json")
    args=ap.parse_args()
    reports=[]
    with tempfile.TemporaryDirectory() as tmp:
        directory=Path(tmp)
        if args.arm=="parakeet":
            install_model("parakeet");rec=Recognizer();rec.load("parakeet")
            transcribe=lambda audio:rec.transcribe(audio,"parakeet","python")
        else:
            model=download(directory)
            print("Model checksum verified",flush=True)
            engine=make_engine(model,HOTWORDS if args.arm=="qwen-context" else "")
            transcribe=lambda audio:decode(engine,audio)
        for label,phrases,expected in [*SAMPLES,*EXTRA]:
            for voice,speed,paused in [("en-us",140,False),("en-gb",155,True)]:
                audio=synthesize(directory,phrases,voice,speed,paused)
                start=time.monotonic()
                raw=transcribe(audio)
                result=interpret(raw,speech=True,allow_ai=False)
                row={"case":label,"voice":voice,"raw":raw,"code":result.text,"expected":expected,"seconds":round(time.monotonic()-start,3),"exact":equivalent(result.text,expected),"warnings":list(result.warnings)}
                reports.append(row);print(json.dumps(row),flush=True)
                Path(args.output).write_text(json.dumps({"arm":args.arm,"results":reports,"exact":sum(r["exact"] for r in reports),"total":len(reports)},indent=2))
        # Do not treat experimental model comparison as a release gate.
        print("Exact:",sum(r["exact"] for r in reports),"/",len(reports),flush=True)
if __name__=="__main__":main()
