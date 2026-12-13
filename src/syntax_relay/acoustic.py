"""Bounded recovery of an explicitly spoken escape using acoustic evidence.

General majority voting on speed-perturbed audio did not improve the benchmark.
Do not use it for ordinary dictation or assume consensus establishes correctness.
"""
from __future__ import annotations
import ast
import re

_QUOTE=re.compile(r"\b(?:open quote|double quote|single quote|quote|quotation mark)\s+([\s\S]*?)\b(?:close quote|end quote|unquote|double quote|single quote|quote|quotation mark)\b",re.I)
_ESCAPE=re.compile(r"\bback\s*slash\s+(?:n|t|r|b|f|v|a|zero|0|backslash)\b",re.I)

def _normalized(text):
    return re.sub(r"\s+"," ",text.strip().rstrip(".").casefold())

def _replace_strings_with_markers(tree):
    class Mark(ast.NodeTransformer):
        def visit_Constant(self,node):
            if isinstance(node.value,str):return ast.Constant(value="<literal>")
            return node
    return ast.dump(Mark().visit(tree),include_attributes=False)

def escape_recovery(primary,secondary,*,vocabulary=""):
    """Return a distinct acoustic hypothesis only for a verified local repair.

    Require identical surrounding utterance, exactly one changed spoken literal,
    and identical Python AST apart from that string. A candidate is reviewable,
    not safe for unattended insertion.
    """
    a=list(_QUOTE.finditer(primary));b=list(_QUOTE.finditer(secondary))
    if len(a)!=len(b) or not a:return None
    diffs=[]
    for i,(x,y) in enumerate(zip(a,b)):
        if _normalized(x[1])!=_normalized(y[1]):diffs.append(i)
    if len(diffs)!=1:return None
    x,y=a[diffs[0]],b[diffs[0]]
    if not re.search(r"\bback\s*slash\b",x[1],re.I) or _ESCAPE.search(x[1]) or not _ESCAPE.search(y[1]):return None
    # Match all non-escape text within the literal. Do not accept a rewrite
    # of the user's string in exchange for recovering one escape.
    old=re.sub(r"\bback\s*slash\s+\w+","<escape>",x[1],count=1,flags=re.I)
    new=_ESCAPE.sub("<escape>",y[1],count=1)
    if _normalized(old)!=_normalized(new):return None
    if _normalized(primary[:x.start()])!=_normalized(secondary[:y.start()]):return None
    if _normalized(primary[x.end():])!=_normalized(secondary[y.end():]):return None
    from .interpret import interpret
    first=interpret(primary,speech=True,vocabulary=vocabulary)
    second=interpret(secondary,speech=True,vocabulary=vocabulary)
    try:
        before=ast.parse(first.text);after=ast.parse(second.text)
        compile(second.text,"<relay>","exec")
        if _replace_strings_with_markers(before)!=_replace_strings_with_markers(after):return None
        old_strings=[n.value for n in ast.walk(ast.parse(first.text)) if isinstance(n,ast.Constant) and isinstance(n.value,str)]
        new_strings=[n.value for n in ast.walk(ast.parse(second.text)) if isinstance(n,ast.Constant) and isinstance(n.value,str)]
        if len(old_strings)!=len(new_strings) or sum(a!=b for a,b in zip(old_strings,new_strings))!=1:return None
    except (SyntaxError,ValueError,RecursionError):return None
    return secondary

def respeed(audio,factor):
    import numpy as np
    return np.interp(np.arange(0,len(audio),factor),np.arange(len(audio)),audio).astype(np.float32)
