"""Candidate-based spoken Python interpretation, separate from audio recognition."""
from __future__ import annotations
import ast
import difflib
import re
from .grammar import Result,check_python_module,MAX_INPUT
from .natural import format_natural,_protect,_depth

def _normalize(source):
    protected,values,_=_protect(source)
    changes=[]
    def edit(pattern,replacement,note,flags=re.I|re.M):
        nonlocal protected
        protected,count=re.subn(pattern,replacement,protected,flags=flags)
        if count:changes.append(note)
    chunks=[]
    for line in protected.splitlines():
        start=0
        for m in re.finditer(r"[,;]\s*(?=[A-Za-z_]\w*\s*(?:=(?!=)|equals\b))",line,re.I):
            prefix=line[start:m.start()]
            if _depth(prefix)==0 and re.search(r"(?<![!<>=])=(?!=)|\bequals\b",prefix,re.I):
                chunks.append(prefix);start=m.end();changes.append("Interpreted a pause between assignments as a line break.")
        chunks.append(line[start:])
    protected="\n".join(chunks)
    edit(r"^\s*[,\.]\s*[,\.]+\s*(?=\w)","", "Removed stray sentence punctuation.")
    edit(r"(?<=\))\s*[,.]+\s*(?=$|\n)", "", "Removed punctuation after a completed call.")
    if re.search(r"\breturn\b",protected,re.I):
        edit(r"^(\s*)(?:death|deaf|depth|deff)\s+([A-Za-z_]\w*(?:\s+[A-Za-z_]\w*)*?)(?=\s*(?:\(|open parenthesis\b))",
             lambda m:m[1]+"def "+("_".join(m[2].split()).lower()),
             "Interpreted a spoken function signature; verify its identifier.")
    fixed=[]
    for line in protected.splitlines():
        if re.match(r"^\s*(?:if|elif|while|for)\b",line,re.I) and _depth(line)<0 and line.rstrip().endswith(")"):
            line=line.rstrip()[:-1].rstrip()+":";changes.append("Recovered a malformed block header.")
        fixed.append(line)
    protected="\n".join(fixed)
    if re.search(r"\b(?:hashtag|hash tag|inline comment)\b",protected,re.I):
        lines=[]
        for line in protected.splitlines():
            match=re.search(r"(?<![.\w])(?:hashtag|hash tag|inline comment)\b\s*:?\s*(.*)$",line,re.I)
            if match:
                prefix=line[:match.start()].rstrip(" ,.")
                if prefix:lines.append(prefix)
                lines.append("comment text "+match[1]+" end literal")
                changes.append("Interpreted an explicit spoken comment marker.")
            else:lines.append(line)
        protected="\n".join(lines)
    for key,value in values.items():protected=protected.replace(key,value)
    return protected,changes

def _valid(value):
    return bool(value.strip()) and check_python_module(value) is None

def interpret(source,*,indent_width=4,allow_ai=False):
    if len(source)>MAX_INPUT:raise ValueError("Transcript too long")
    base=format_natural(source,indent_width=indent_width)
    normalized,notes=_normalize(source)
    if notes and normalized!=source:
        alt=format_natural(normalized,indent_width=indent_width)
        if _valid(alt.text) and (not _valid(base.text) or any("comment marker" in note for note in notes)):
            base=Result(alt.text,tuple(dict.fromkeys((*alt.warnings,*notes))))
    if allow_ai and (not _valid(base.text) or base.warnings):
        from .local_ai import suggest
        try:suggestion=suggest(source,base.text)
        except (OSError,ValueError,RuntimeError,KeyError):suggestion=None
        if suggestion and _valid(suggestion):
            if _valid(base.text):
                try:
                    same=ast.dump(ast.parse(base.text))==ast.dump(ast.parse(suggestion))
                except (SyntaxError,ValueError):same=False
                if same:return base
            a=re.findall(r"[A-Za-z_]\w*|\d+",base.text.casefold())
            b=re.findall(r"[A-Za-z_]\w*|\d+",suggestion.casefold())
            if a and b and difflib.SequenceMatcher(a=a,b=b,autojunk=False).ratio()>=.40 and len(b)<=max(30,len(a)*2):
                return Result(suggestion,("AI-assisted interpretation. Review the identifiers and behavior before copying.",))
    if base.text and not _valid(base.text):
        error=check_python_module(base.text)
        return Result(base.text,tuple(dict.fromkeys((*base.warnings,"Review Python: "+str(error)))))
    return base
