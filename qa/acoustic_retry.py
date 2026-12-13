"""Test whether fast acoustic diversity recovers uncertain symbols.

The oracle is an upper bound only. Consensus does NOT receive expected code.
No target identifier or expected token is supplied to the recognizer.
"""
import argparse
import ast
import collections
import json
import tempfile
import time
from pathlib import Path

import numpy as np
from compare_qwen import EXTRA
from voice_quality import SAMPLES,synthesize,equivalent
from syntax_relay.speech import Recognizer,install_model,RATE
from syntax_relay.grammar import check_python_module
from syntax_relay.interpret import interpret

def speed(audio,factor):
    return np.interp(np.arange(0,len(audio),factor),np.arange(len(audio)),audio).astype(np.float32)

def canonical(code):
    if check_python_module(code) is not None:return None
    try:return ast.dump(ast.parse(code),include_attributes=False)
    except (SyntaxError,ValueError,RecursionError):return None

def choose(candidates):
    # Never choose merely because an alternative parses; require independent
    # hypotheses with identical AST and exact literal values.
    counts=collections.Counter(canonical(c["code"]) for c in candidates)
    counts.pop(None,None)
    if not counts:return candidates[0],False
    best,n=counts.most_common(1)[0]
    if n<2:return candidates[0],False
    return next(c for c in candidates if canonical(c["code"])==best),True

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--output",default="acoustic-retry.json")
    args=ap.parse_args()
    install_model("parakeet")
    rec=Recognizer();rec.load("parakeet")
    rows=[]
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)
        for name,phrases,expected in [*SAMPLES,*EXTRA]:
            for voice,rate,pauses in [("en-us",140,False),("en-gb",155,True)]:
                audio=synthesize(path,phrases,voice,rate,pauses)
                start=time.monotonic();candidates=[]
                for f in (1.,.88,1.12):
                    raw=rec.transcribe(speed(audio,f),"parakeet","python")
                    result=interpret(raw,speech=True)
                    candidates.append({"factor":f,"raw":raw,"code":result.text,"warnings":list(result.warnings),"exact":equivalent(result.text,expected)})
                chosen,consensus=choose(candidates)
                row={"name":name,"voice":voice,"expected":expected,"primary_exact":candidates[0]["exact"],"selected_exact":chosen["exact"],"oracle_exact":any(c["exact"] for c in candidates),"consensus":consensus,"seconds":round(time.monotonic()-start,3),"candidates":candidates}
                rows.append(row);print(json.dumps(row),flush=True)
    report={"total":len(rows),"primary":sum(x["primary_exact"] for x in rows),"selected":sum(x["selected_exact"] for x in rows),"oracle":sum(x["oracle_exact"] for x in rows),"rows":rows}
    Path(args.output).write_text(json.dumps(report,indent=2))
    print({k:v for k,v in report.items() if k!="rows"},flush=True)
if __name__=="__main__":main()
