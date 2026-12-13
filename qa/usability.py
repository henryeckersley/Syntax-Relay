"""Local, consent-based paired timing test. No network, telemetry or execution.

Run each arm in randomized order. Time starts before entry and ends only after
the participant has corrected the text. The resulting code is never executed.
This measures actual time rather than extrapolating speech speed.
"""
import argparse
import ast
import csv
import io
import json
import random
import time
import tokenize
from pathlib import Path

def signature(code):
    try:
        tree=ast.dump(ast.parse(code),include_attributes=False)
        comments=tuple(t.string for t in tokenize.generate_tokens(io.StringIO(code).readline) if t.type==tokenize.COMMENT)
        compile(code,"<benchmark>","exec")
        return tree,comments
    except (SyntaxError,ValueError,tokenize.TokenError,IndentationError):return None

def score(reference,answer):
    a,b=signature(reference),signature(answer)
    return a is not None and a==b

TASKS=(
    ("loop", "total = 0\nfor n in numbers:\n    total += n\nprint(total)"),
    ("function", "def discount(price, rate):\n    if rate < 0:\n        return price\n    return price * (1 - rate)"),
    ("literal", 'message = "a,b: [ok]"\nprint(message) # preserve punctuation'),
    ("nested", "def count_items(items):\n    counts = {}\n    for item in items:\n        counts[item] = counts.get(item, 0) + 1\n    return counts"),
)
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",default="relay-timing.json")
    parser.add_argument("--seed",type=int,default=27)
    args=parser.parse_args()
    print("Use a separate plain-text editor (not the terminal). Never execute the examples.")
    print("For each task, enter and correct the code using only the assigned method, then paste it below.")
    results=[]
    tasks=list(TASKS);random.Random(args.seed).shuffle(tasks)
    for i,(label,reference) in enumerate(tasks):
        methods=("typing","relay") if i%2==0 else ("relay","typing")
        for method in methods:
            print("\nMethod:",method,"\nTarget:\n"+reference)
            input("Press Enter when ready to start.")
            start=time.monotonic()
            input("Press Enter after the code is fully entered and reviewed.")
            elapsed=time.monotonic()-start
            print("Paste your completed code, then type RELAY_END on a separate line:")
            lines=[]
            while True:
                line=input()
                if line=="RELAY_END":break
                lines.append(line)
            correct=score(reference,"\n".join(lines))
            results.append({"task":label,"method":method,"seconds":round(elapsed,3),"correct":correct})
            print("Exact structure and comments:",correct)
    # Save only timing and correctness, not any actual transcribed code.
    Path(args.output).write_text(json.dumps({"results":results},indent=2),encoding="utf-8")
    valid=[x for x in results if x["correct"]]
    if len(valid)!=len(results):print("At least one incorrect task. Do not treat elapsed time as productivity evidence.")
    else:
        typing=sum(x["seconds"] for x in valid if x["method"]=="typing")
        relay=sum(x["seconds"] for x in valid if x["method"]=="relay")
        print(f"Total typing: {typing:.1f}s; Relay: {relay:.1f}s; difference: {typing-relay:.1f}s")
if __name__=="__main__":main()
