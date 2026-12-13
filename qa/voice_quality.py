"""Actual speech-to-source benchmark. Synthetic voices, not human accuracy claims."""
from __future__ import annotations
import ast
import argparse
import json
import subprocess
import tempfile
import time
from pathlib import Path

import numpy as np
from syntax_relay.speech import RATE,Recognizer,install_model
from syntax_relay.file_audio import read_audio
from syntax_relay.interpret import interpret
from syntax_relay.pipeline import dictate

SAMPLES = [
    ("two statements", ["x equals five", "print x"], "x = 5\nprint(x)"),
    ("function", ["def square open parenthesis x close parenthesis colon", "return x times x"],
     "def square(x):\n    return x * x"),
    ("nested lookup", [
        "def find underscore letter open parenthesis letter close parenthesis colon",
        "for row in range five colon",
        "for column in range five colon",
        "if C I P H E R index row index column equals equals letter colon",
        "return row comma column",
    ], "def find_letter(letter):\n    for row in range(5):\n        for column in range(5):\n            if CIPHER[row][column] == letter:\n                return row, column"),
]

def synthesize(directory, phrases, voice, speed, pauses):
    if not pauses:
        phrases=[". ".join(phrases)]
    arrays=[]
    for i,phrase in enumerate(phrases):
        wav=directory/f"voice-{i}.wav"
        subprocess.run(["espeak-ng","-v",voice,"-s",str(speed),"-w",str(wav),phrase],check=True)
        arrays.append(read_audio(wav))
        if pauses and i<len(phrases)-1:arrays.append(np.zeros(int(.85*RATE),dtype=np.float32))
    return np.concatenate(arrays)

def equivalent(actual,expected):
    try:
        return ast.dump(ast.parse(actual),include_attributes=False)==ast.dump(ast.parse(expected),include_attributes=False)
    except (SyntaxError,ValueError):return False

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--model",default="small.en")
    parser.add_argument("--output",default="voice-quality.json")
    parser.add_argument("--expanded",action="store_true",help="Also test user-requested comments, lists, arithmetic and branches")
    parser.add_argument("--dual",action="store_true",help="Test the actual desktop two-engine pipeline")
    parser.add_argument("--production",action="store_true",help="Use production retry policy without automatically installing Turbo")
    parser.add_argument("--context-suite",action="store_true",help="Test longer complete utterances and late corrections")
    args=parser.parse_args()
    install_model(args.model)
    if args.dual and args.model=="parakeet":install_model("turbo")
    rec=Recognizer()
    rec.load(args.model)
    samples=list(SAMPLES)
    if args.expanded:
        samples.extend([
            ("assignments",["x equals five","y equals ten","print x plus y"],"x = 5\ny = 10\nprint(x + y)"),
            ("increment",["set total to zero","increase total by five","print total"],"total = 0\ntotal += 5\nprint(total)"),
            ("area",["def calculate area open parenthesis length comma width close parenthesis","return length times width"],"def calculate_area(length, width):\n    return length * width"),
            ("condition",["if score is greater than or equal to ninety colon","print quote A unquote","otherwise colon","print quote B unquote"],'if score >= 90:\n    print("A")\nelse:\n    print("B")'),
            ("list",["numbers equals open bracket one comma two comma three close bracket","print numbers index zero"],"numbers = [1, 2, 3]\nprint(numbers[0])"),
            ("string",["message equals quote hello backslash n world unquote"],'message = "hello\\nworld"'),
            ("comment",["x equals five hashtag keep the original value"],"x = 5 # keep the original value"),
        ])
    if args.context_suite:
        samples.extend([
            ("late rename",["count equals zero","increase count by five","print count","correction rename variable count to total"],"total = 0\ntotal += 5\nprint(total)"),
            ("late dedent",["def f open parenthesis x close parenthesis colon","for i in range five colon","print i","return x","correction back to function level before return x"],"def f(x):\n    for i in range(5):\n        print(i)\n    return x"),
        ])
    reports=[]
    with tempfile.TemporaryDirectory() as tmp:
        directory=Path(tmp)
        for label,phrases,expected in samples:
            for voice,speed,paused in [("en-us",140,False),("en-gb",155,True)]:
                audio=synthesize(directory,phrases,voice,speed,paused)
                start=time.monotonic()
                outcome=dictate(rec,audio,args.model,"python",allow_ai=False,dual=args.dual or args.production)
                raw=outcome.transcript;result=outcome.result
                ok=equivalent(result.text,expected)
                if label=='comment':ok=ok and '# keep the original value' in result.text.lower()
                entry={"case":label,"voice":voice,"pauses":paused,"audio_seconds":round(len(audio)/RATE,2),"inference_seconds":round(time.monotonic()-start,2),"recognition_seconds":round(outcome.recognition_seconds,3),"interpretation_seconds":round(outcome.interpretation_seconds,3),"raw":raw,"code":result.text,"expected":expected,"warnings":list(result.warnings),"exact_ast":ok}
                reports.append(entry)
                print(json.dumps(entry,ensure_ascii=False),flush=True)
    Path(args.output).write_text(json.dumps({"model":args.model,"synthetic_voice_only":True,"passes":sum(r["exact_ast"] for r in reports),"total":len(reports),"results":reports},indent=2),encoding="utf-8")
    return 0 if all(r["exact_ast"] for r in reports) else 1

if __name__=="__main__":raise SystemExit(main())
