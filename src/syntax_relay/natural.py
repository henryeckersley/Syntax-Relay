"""Contextual spoken Python. Never executes or invents program behavior."""
from __future__ import annotations

import ast
import re
import json
from .grammar import Result, format_code, check_python, MAX_INPUT, SCOPES, NUMBERS

ALIASES = (
    (r"\b(?:open|left|opening)\s+(?:round\s+)?(?:parentheses|parenthesis|paren|bracket parenthesis)\b", "open parenthesis"),
    (r"\b(?:close|right|closing|end)\s+(?:round\s+)?(?:parentheses|parenthesis|paren)\b", "close parenthesis"),
    (r"\b(?:left|opening)\s+square brackets?\b", "open bracket"),
    (r"\b(?:right|closing)\s+square brackets?\b", "close bracket"),
    (r"\b(?:left|opening)\s+curly brackets?\b", "open brace"),
    (r"\b(?:right|closing)\s+curly brackets?\b", "close brace"),
    (r"\b(?:open|close)\s+brackets\b", lambda m:m[0].lower()[:-1]),
    (r"\b(?:is)\s+(?=(?:greater than|less than|at least|at most)\b)", ""),
    (r"\b(?:is not the same as|does not equal|isn't equal to)\b", "not equals"),
    (r"\b(?:less than or equal to|at most|no more than)\b", "less than or equal to"),
    (r"\b(?:greater than or equal to|at least|no less than)\b", "greater than or equal to"),
    (r"\b(?:multiplied by|multiply by)\b", "times"),
    (r"\b(?:divided by|divide by|over)\b", "divided by"),
    (r"\b(?:to the power of|raised to the power of)\b", "power"),
    (r"\b(?:squared)\b", "power two"),
    (r"\b(?:cubed)\b", "power three"),
    (r"\b(?:plus plus)\b", "plus equals one"),
    (r"\b(?:minus minus)\b", "minus equals one"),
    (r"\b(?:is not equal to|is not equal|not equal to)\b", "not equals"),
    (r"\b(?:is equal to|is exactly)\b", "double equals"),
    (r"(?<!or )(?<!not )\b(?:equals to|equal to|equal sign|equal)\b", "equals"),
    (r"\b(?:logical and)\b", "and"),
    (r"\b(?:logical or)\b", "or"),
    (r"\b(?:for each)\b", "for"),
    (r"\b(?:define (?:a|the) function(?: called| named)?|define function(?: called| named)?|function named|function called)\b", "def"),
    (r"\b(?:otherwise|elsewise)\b", "else"),
    (r"\b(?:else if)\b", "elif"),
    (r"\b(?:new paragraph|blank line)\b", "\nRELAYBLANK\n"),
    (r"\b(?:new line|newline|line break|next line|press enter|hit enter|carriage return|enter|back\s*slash\s*(?:n|en)|slash\s*(?:n|en)|(?:n|en)\s*slash)\b|\\n", "\n"),
    (r"\b(?:back (?:at|to) function level|back to the function body|return to function level)\b", "\nRELAYFUNCTION\n"),
    (r"\b(?:reset indent|unindent all)\b", "\nRELAYRESET\n"),
    (r"\b(?:end (?:if|for|while|function|class|try|with)|unindent|outdent|dedent)\b", "\nRELAYDEDENT\n"),
    (r"\b(?:indent|tab in)\b", "\nRELAYINDENT\n"),
)
HEADER = re.compile(r"^(?:async\s+)?(?:def|class|if|elif|else|for|while|try|except|finally|with|match|case)\b", re.I)
STMT = re.compile(r"^(?:async\s+def|def|class|return|print|if|elif|else|for|while|try|except|finally|with|raise|assert|pass|break|continue|import|from|yield|set|let|increase|decrease)\b", re.I)
TOKEN = re.compile(r"[A-Za-z_]\w*|\d+(?:\.\d+)?|==|!=|<=|>=|\+=|-=|\*=|/=|//|\*\*|:=|->|[^\s]")
OP_END = re.compile(r"(?:[=+\-*/%.,]|(?:\b(?:and|or|not|in|is|equals|plus|minus|times|by|to|dot|comma|open parenthesis|open bracket|open brace)))$",re.I)
KEYWORDS = {"if","elif","else","for","while","def","class","try","except","finally","with","match","case","return","yield","print","import","from","raise","assert","pass","break","continue","set","let","increase","decrease"}
BRACKETS = {"(":")","[":"]","{":"}"}

def _protect(text):
    values={}; warnings=[]
    prefix="RelayOpaque"
    while prefix.lower() in text.lower(): prefix+="X"
    def stash(value):
        key=f"{prefix}{len(values)}Z"
        values[key]=value
        return key
    scope_pattern=r"\b(?:"+"|".join(re.escape(x) for x in sorted(SCOPES,key=len,reverse=True))+r")\b[\s\S]*?(?:\bend literal\b|$)"
    quote_pattern=r"""(?:"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*')"""
    spoken_pattern=r"\b(?:open quote|double quote|single quote|quote|quotation mark)\b[\s\S]*?\b(?:close quote|end quote|unquote|double quote|single quote|quote|quotation mark)\b"
    pattern=re.compile(scope_pattern+"|"+quote_pattern+"|"+spoken_pattern,re.I)
    def replace(m):
        value=m[0]
        if value[0] in "\"'": return stash(value)
        if re.match(r"(?:"+"|".join(re.escape(x) for x in SCOPES)+r")\b",value,re.I):
            parsed=format_code(value); warnings.extend(parsed.warnings); return stash(parsed.text)
        body=re.sub(r"^(?:open quote|double quote|single quote|quote|quotation mark)\s*","",value,flags=re.I)
        body=re.sub(r"\s*(?:close quote|end quote|unquote|double quote|single quote|quote|quotation mark)$","",body,flags=re.I)
        body=re.sub(r"[ \t]*\b(?:back\s*slash\s*n|slash\s*n|n\s*slash)\b[ \t]*|\\n","\n",body,flags=re.I)
        body=re.sub(r"[ \t]*\b(?:back\s*slash\s*t|slash\s*t)\b[ \t]*|\\t","\t",body,flags=re.I)
        # Explicit spoken control escapes, not arbitrary English words.
        escapes={"r":"\r","b":"\b","f":"\f","v":"\v","a":"\a","zero":"\0","0":"\0","backslash":"\\"}
        body=re.sub(r"[ \t]*\bback\s*slash\s+(r|b|f|v|a|zero|0|backslash)\b[ \t]*",lambda m:escapes[m[1].lower()],body,flags=re.I)
        return stash(json.dumps(body,ensure_ascii=False))
    return pattern.sub(replace,text),values,warnings

def _spoken_punctuation(text):
    """Remove ASR separator commas immediately around explicit spoken punctuation.

    This runs only after string/literal protection, before statement splitting.
    Ordinary commas (tuple/list/function separators) remain intact.
    """
    # Some recognizers insert a comma between the two words of a command.
    text=re.sub(r"\b(open|close|left|right)\s*,\s*(?=(?:parenthesis|parentheses|bracket|brackets|brace)\b)",r"\1 ",text,flags=re.I)
    text=re.sub(r"\s*,\s*(?=(?:open (?:parenthesis|bracket|brace)|close (?:parenthesis|bracket|brace)|colon|comma|equals?)\b)"," ",text,flags=re.I)
    text=re.sub(r"\b(open (?:parenthesis|bracket|brace)|close (?:parenthesis|bracket|brace)|colon|comma|equals?)\s*,\s*",r"\1 ",text,flags=re.I)
    text=re.sub(r"(?m)^(\s*(?:return|yield|raise|print|assert))\s*,\s*",r"\1 ",text,flags=re.I)
    text=re.sub(r"\b(colon|comma)\s*,?\s*(?=(?:return|yield|raise|print|assert|for|if|while|else|elif)\s*,)",r"\1 ",text,flags=re.I)
    text=re.sub(r"\b(return|yield|raise|print|assert)\s*,\s*(?=\w)",r"\1 ",text,flags=re.I)
    return text

def _depth(text):
    text=re.sub(r"\b(?:open parenthesis|open bracket|open brace)\b","(",text,flags=re.I)
    text=re.sub(r"\b(?:close parenthesis|close bracket|close brace)\b",")",text,flags=re.I)
    n=0
    for ch in text:
        if ch in "([{": n+=1
        elif ch in ")]}": n-=1
    return n

def _complete(text):
    return bool(text.strip()) and _depth(text)<=0 and not OP_END.search(text.rstrip())

def _split(line):
    # Statement boundaries may be spoken as a pause, a colon, or a new statement.
    # Do not split inside delimiters, after operators, or at a conditional expression.
    parts=[]; start=0
    for m in re.finditer(r"\b(?:async\s+def|def|class|return|print|if|elif|else|for|while|try|except|finally|with|raise|assert|pass|break|continue|import|from|yield|set|let|increase|decrease)\b",line,re.I):
        if m.start()==start: continue
        left=line[start:m.start()].strip(); right=line[m.start():].strip(); word=m[0].lower()
        if HEADER.match(left): left=re.sub(r"\s+then$","",left.rstrip(",.").rstrip(),flags=re.I)
        elif left.endswith("."): left=left[:-1].rstrip()
        if word=="for" and re.match(r"^(?:set|let)\s+\w+\s+(?:to|equals)\s+(?:\d+|zero|one|two|three|four|five|six|seven|eight|nine|ten)$",left,re.I) and re.match(r"^for\s+\w+\s+in\s+",right,re.I):
            parts.append(left);start=m.start();continue
        if word=="print" and left.endswith(",") and re.search(r"(?:=|\bequals\b)",left,re.I) and _depth(left)==0 and not re.match(r"^print\s*\(",right,re.I):
            parts.append(left[:-1].rstrip());start=m.start();continue
        if word=="print" and re.search(r"(?:=|\bequals\b)",left,re.I) and re.search(r"\d\s*[-–—]\s*$",left) and not re.match(r"^print\s*\(",right,re.I):
            left=re.sub(r"\s*[-–—]\s*$","",left)
            parts.append(left);start=m.start();continue
        # ASR inserts sentence commas after a spoken quoted argument.
        # A following explicit else/elif/except/finally header cannot be a
        # continuation of a bare print call. Keep actual comma lists intact.
        if word in {"else","elif","except","finally"} and left.endswith(",") and _depth(left)==0 and re.match(r"^print\s+RelayOpaque\w+$",left[:-1].strip()) and re.search(r"(?:colon|:)",right,re.I):
            parts.append(left[:-1].strip());start=m.start();continue
        if not left or _depth(left)>0 or not _complete(left): continue
        # "return print(...)", "from x import y", and comprehension/ternary syntax.
        if re.fullmatch(r"(?:return|yield|raise|assert|from|import|for|if|while|with|async)",left,re.I): continue
        if word=="import" and re.match(r"^from\b",left,re.I): continue
        if word=="from" and re.match(r"^(?:raise|yield)\b",left,re.I): continue
        if word in {"if","else","for"} and not re.search(r"(?:colon|:)\s*$",left,re.I) and not (word=="for" and HEADER.match(left) and re.match(r"^(?:async\s+)?(?:def|for|while)\b",left,re.I)):
            if word=="if" and re.search(r"\b(?:equals|=|return|yield)\b",left,re.I): continue
            if word=="else" and re.search(r"\bif\b",left,re.I) and not HEADER.match(left): continue
            if word=="for" and re.search(r"\b(?:equals|=|return)\b",left,re.I): continue
        if word in {"return","print","pass","break","continue","raise","assert","yield"} and re.search(r"\b(?:def|class|if|elif|else|for|while|try|except|finally|with)\b",left,re.I):
            parts.append(left);start=m.start()
        elif word in {"def","class","elif","else","except","finally","return","print","set","let","increase","decrease"} or re.search(r"(?:colon|:)\s*$",left,re.I) or (word=="for" and re.match(r"^(?:async\s+)?(?:def|for|while)\b",left,re.I)):
            parts.append(left);start=m.start()
    tail=line[start:].strip()
    if tail: parts.append(tail)
    result=[]
    for part in parts:
        if HEADER.match(part) or re.match(r"^(?:return|yield|assert|raise|print)\b",part,re.I):
            result.append(part);continue
        marks=list(re.finditer(r"\b([A-Za-z_]\w*)\s*(?:(?:equals|equal sign|assign)\b|(?<![!<>=+*/-])=(?!=))",part,re.I))
        offset=0
        for mark in marks[1:]:
            if mark[1].lower() in {"double","not","plus","minus","times","divide","is"}:continue
            before=part[offset:mark.start()].strip().rstrip(".").rstrip()
            if _depth(before)==0 and _complete(before):
                result.append(before);offset=mark.start()
        result.append(part[offset:].strip())
    return result

def _names(expr,known):
    for label,name in sorted(known.items(),key=lambda x:-len(x[0])):
        if label!=name: expr=re.sub(r"(?<!\w)"+re.escape(label)+r"(?!\w)",lambda _:name,expr,flags=re.I)
    return expr

def _render(line,known,values):
    warnings=[]
    # Recover common speech substitutions only in grammatical contexts.
    line=re.sub(r"^(for\s+\w+\s+in)\s+Range\b",r"\1 range",line,flags=re.I)
    line=re.sub(r"^(for\s+.+?)\s+(?:and|inn)\s+(?=range\b)",r"\1 in ",line,flags=re.I)
    line=re.sub(r"\b[A-Z](?:\s*[-–—]\s*[A-Z]){2,}\b",lambda m:re.sub(r"[^A-Z]","",m[0]),line)
    line=re.sub(r"\b[A-Z](?:\s+[A-Z]){2,}(?=\s+(?:index|subscript|at index)\b)",lambda m:re.sub(r"\s+","",m[0]),line)
    line=re.sub(r"^((?:async\s+)?def)\s+([A-Za-z_]\w*(?:\s+[A-Za-z_]\w*)+)\s*(?=\(|open parenthesis\b)",lambda m:m[1]+" "+re.sub(r"_+","_","_".join(m[2].lower().split()).replace("_underscore_","_"))+" ",line,flags=re.I)
    line=re.sub(r"\b(?:equals?\s+){2,}","double equals ",line,flags=re.I)
    line=re.sub(r"\b(?:double equals\s+)+equals\b","double equals",line,flags=re.I)
    # A sequence of spoken subscripts attaches to the preceding expression.
    line=re.sub(r"\b(?:index|subscript|at index)\s+([A-Za-z_]\w*|\d+)\b",r"open bracket \1 close bracket",line,flags=re.I)
    if re.match(r"^return\b",line,re.I) and re.search(r"(?:comma|,)\s*(?:colon|:)[.!?]?$",line,re.I):
        line=re.sub(r"\s*(?:colon|:)[.!?]?$","",line,flags=re.I)
        warnings.append("Return tuple may be incomplete: the transcript ends after a comma.")
    sig=re.match(r"^((?:async\s+)?def)\s+(.+?)\s+(?:of|takes|with parameters)\s+(.+)$",line,re.I)
    if sig and re.fullmatch(r"[A-Za-z_]\w*(?:\s+[A-Za-z_]\w*)*",sig[2]):
        name="_".join(sig[2].lower().split())
        line=sig[1]+" "+name+" open parenthesis "+sig[3].rstrip(":").removesuffix(" colon")+" close parenthesis colon"
        warnings.append("Inferred function name "+name+".")
    # Already-written punctuation, multi-character operators and strings stay intact.
    line=re.sub(r"^(?:set|let)\s+(.+?)\s+(?:equals\s+to|equals|to)\s+","\\1 equals ",line,flags=re.I)
    line=re.sub(r"^((?:return\s+)?(?:print|len|int|float|str|list|tuple|set|sum|max|min|abs|input|range))\b",lambda m:m[0].lower(),line,flags=re.I)
    line=re.sub(r"^(if|elif|while|assert)(\s+.+?)\s+is\s+(?=\d|zero\b|one\b|two\b|three\b|four\b|five\b|six\b|seven\b|eight\b|nine\b|ten\b)",r"\1\2 double equals ",line,flags=re.I)
    line=re.sub(r"^(?:increase|increment)\s+(.+?)\s+by\s+","\\1 plus equals ",line,flags=re.I)
    line=re.sub(r"^(?:decrease|decrement)\s+(.+?)\s+by\s+","\\1 minus equals ",line,flags=re.I)
    line=re.sub(r"^function\s+","def ",line,flags=re.I)
    line=re.sub(r"^(?:async\s+)?(?:def|class|if|elif|else|for|while|try|except|finally|with|match|case|return|yield|import|from|raise|assert|pass|break|continue)\b",lambda m:m[0].lower(),line,flags=re.I)
    if HEADER.match(line): line=re.sub(r"\s+then[,.]?$","",line,flags=re.I)
    assign=re.match(r"^([A-Za-z_]\w*(?:\s+[A-Za-z_]\w*){0,4})\s+(?:equals|assign|equal sign|=)\s*(.*)$",line,re.I)
    if assign and not HEADER.match(line) and assign[1].lower().split()[0] not in KEYWORDS and assign[1].lower().split()[-1] not in {"plus","minus","times","divide","double","not"}:
        label=assign[1];name="_".join(label.split()) if " " in label else label
        if " " in label: name=name.lower();warnings.append("Inferred variable name "+name+".")
        known[label.lower()]=name;line=name+" equals "+_names(assign[2],known)
    else: line=_names(line,known)
    line=re.sub(r"\b(?:is equal to|is exactly)\b","double equals",line,flags=re.I)
    if re.match(r"^(?:if|elif|while|assert)\b",line,re.I):
        line=re.sub(r"(?<!double )(?<!not )(?<!plus )(?<!minus )(?<!or )\b(?:equals|equal to)\b","double equals",line,flags=re.I)
    # Protect actual compound operators from the strict formatter's tokenization.
    rawops={"==":"double equals","!=":"not equals","<=":"less than or equal to",">=":"greater than or equal to","+=":"plus equals","-=":"minus equals","*=":"times equals","/=":"divide equals","//":"floor divide","**":"power",":=":"walrus","->":"arrow"}
    line=re.sub(r"==|!=|<=|>=|\+=|-=|\*=|/=|//|\*\*|:=|->",lambda m:" "+rawops[m[0]]+" ",line)
    # Numbers expressed as a single phrase, e.g. twenty three, or three point five.
    def numeral(m):
        a,b=m[1].lower(),m[2].lower()
        return str(int(NUMBERS[a])+int(NUMBERS[b]))
    line=re.sub(r"\b(twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)\s+(one|two|three|four|five|six|seven|eight|nine)\b",numeral,line,flags=re.I)
    line=re.sub(r"\b(\d+|zero|one|two|three|four|five|six|seven|eight|nine)\s+point\s+(\d+|zero|one|two|three|four|five|six|seven|eight|nine)\b",lambda m:NUMBERS.get(m[1].lower(),m[1])+"."+NUMBERS.get(m[2].lower(),m[2]),line,flags=re.I)
    parsed=format_code(line); warnings.extend(parsed.warnings);code=parsed.text.strip()
    # Function signature inferred from "def square x" / "function square takes x".
    m=re.match(r"^(async\s+)?def\s+(\w+)(.*)$",code,re.I)
    if m:
        rest=m[3].strip().rstrip(":").strip()
        if not rest.startswith("("):
            rest=re.sub(r"^(?:takes|with parameters|with|of|parameters)\s*","",rest,flags=re.I)
            rest=re.sub(r"\s+and\s+",", ",rest)
            if rest and "," not in rest and len(rest.split())>1 and all(x.isidentifier() for x in rest.split()):
                rest=", ".join(rest.split());warnings.append("Inferred function parameter boundaries.")
            code=(m[1] or "")+"def "+m[2]+"("+rest+"):"
    # Range shorthand and simple calls, not arbitrary code generation.
    code=re.sub(r"\brange\s+(-?[\w.]+(?:,\s*-?[\w.]+){1,2})",r"range(\1)",code)
    code=re.sub(r"\brange\s+from\s+([-\w.]+)\s+to\s+([-\w.]+)",r"range(\1, \2)",code)
    code=re.sub(r"\brange\s+([-\w.]+)(?![\w.(])",r"range(\1)",code)
    m=re.match(r"^((?:return\s+)?(?:print|len|int|float|str|list|tuple|set|sum|max|min|abs|input))\s+(.+)$",code)
    if m and not m[2].startswith(("(","=","+=","-=","*=","/=",":=")):
        expr=m[2]
        try: ast.parse(expr,mode="eval")
        except (SyntaxError,ValueError):
            if all(x.isalpha() for x in expr.split()):
                expr=json.dumps(expr,ensure_ascii=False);warnings.append("Inferred a string argument; use quotes or a variable name to clarify.")
        code=m[1]+"("+expr+")"
    if HEADER.match(code) and not code.endswith(":"): code=code+":"
    for key,value in values.items(): code=code.replace(key,value)
    return code,warnings

def format_natural(source,*,indent_width=4):
    if len(source)>MAX_INPUT: raise ValueError("Transcript too long")
    if not 1<=indent_width<=8: raise ValueError("Invalid indentation")
    if not source.strip(): return Result("")
    # Preserve literal Python that already parses, including explicit indentation.
    if re.search(r"[=():\[\]{}]",source) and not re.search(r"\b(?:equals|open parenthesis|close parenthesis|new line|end literal|press enter|slash n|backslash n)\b",source,re.I):
        try: ast.parse(source);return Result(source.strip("\n"))
        except (SyntaxError,ValueError,RecursionError): pass
    protected,values,warnings=_protect(source)
    if re.search(r"(?:=|\bequals\b)[^\n]*\d\s*[-–—]\s*print\s+(?!\s*\()",protected,re.I):
        warnings.append("Interpreted a dash before a bare print statement as a line boundary.")
    protected=_spoken_punctuation(protected)
    for pattern,replacement in ALIASES: protected=re.sub(pattern,replacement,protected,flags=re.I)
    protected=_spoken_punctuation(protected)
    protected,numeric_loop=re.subn(r"(?im)^(\s*)(?:4|four)\s+([A-Za-z_]\w*)\s+in\s+range\b",r"\1for \2 in range",protected)
    if numeric_loop:warnings.append("Interpreted an uncertain loop keyword as for; review it.")
    # Recover a common phonetic fragment of "def" only if the remainder is
    # an explicit signature and there is evidence of a function body. Surface
    # the ambiguity rather than silently treating it as a confirmed word.
    signature=r"(?im)^(\s*)(?:f|deaf|left|depth|deff|death|vef)\s+([A-Za-z_]\w*(?:\s+[A-Za-z_]\w*)*?)\s+(?:open parenthesis|\()\s*[^()\n]*?(?:close parenthesis|\))\s*(?:colon|:)"
    if re.search(r"\b(?:return|yield)\b",protected,re.I):
        protected,n=re.subn(signature,lambda m:m[1]+"def "+m[0][len(m[1]):].split(None,1)[1],protected)
        if n:warnings.append("Interpreted an uncertain function-header word as def; review it.")
    # A spelled sequence with an explicit spoken index is very different from
    # ordinary subtraction. Preserve ordinary arithmetic everywhere else.
    spelled=r"\b[a-zA-Z](?:\s*[-–—]\s*[a-zA-Z]){3,}(?=\s+(?:index|subscript|at index)\b)"
    def join_spelled(m):
        if not m[0].isupper():warnings.append("Interpreted spelled letters as an uppercase identifier; verify its case.")
        return re.sub(r"[^A-Za-z]","",m[0]).upper()
    protected=re.sub(spelled,join_spelled,protected)
    # Bare return following a completed line is ambiguous. Preserve the token as a
    # keyword inside a function; treat an explicit trailing keyboard command as
    # a boundary elsewhere and report the choice.
    # A return expression is never discarded globally.
    chunks=[]; pending=""
    for raw in protected.splitlines():
        raw=raw.strip()
        if not raw:
            if pending: continue
            pass
            continue
        if raw in {"RELAYINDENT","RELAYDEDENT","RELAYRESET","RELAYBLANK","RELAYFUNCTION"}:
            if pending:chunks.extend(_split(pending));pending=""
            chunks.append(raw);continue
        # A pause inside an unfinished expression does not force a newline.
        pending=(pending+" "+raw).strip() if pending else raw
        if _complete(pending):chunks.extend(_split(pending));pending=""
    if pending:chunks.extend(_split(pending))
    lines=[]; stack=[]; level=0; auto_indent=False; known={}
    for raw in chunks:
        if not raw:
            if lines and lines[-1]!="":lines.append("")
            continue
        if raw=="RELAYBLANK":
            if lines and lines[-1]!="":lines.append("")
            continue
        if raw=="RELAYRESET":stack.clear();level=0;auto_indent=False;continue
        if raw=="RELAYFUNCTION":
            for j in range(len(stack)-1,-1,-1):
                if stack[j][0]=="def":level=stack[j][1]+1;stack=stack[:j+1];break
            else:warnings.append("No enclosing function found for requested indentation.")
            auto_indent=False;continue
        if raw=="RELAYDEDENT":
            if stack:stack.pop()
            level=max(0,level-1);auto_indent=False;continue
        if raw=="RELAYINDENT":
            if not auto_indent:level=min(32,level+1);stack.append(("explicit",level-1))
            auto_indent=False;continue
        auto_indent=False
        if re.match(r"^return[,.:]?\s+(?=[A-Za-z_]\w*\s+(?:equals|assign|equal sign)\b)",raw,re.I) and lines:
            raw=re.sub(r"^return[,.:]?\s+","",raw,flags=re.I)
            warnings.append("Interpreted return before a new assignment as a line break.")
        if re.match(r"^return\s+(?:print|set|let|def|class|if|for|while)\b",raw,re.I) and lines and not any(k=="def" for k,_ in stack):
            raw=re.sub(r"^return\s+","",raw,flags=re.I)
            warnings.append("Interpreted return between statements as a line break.")
        if re.fullmatch(r"return[.?!]?",raw,re.I) and not any(k=="def" for k,_ in stack) and lines:
            warnings.append("Interpreted standalone return as a line break; review if you meant the Python keyword.")
            continue
        code,notes=_render(raw,known,values);warnings.extend(notes)
        if not code:continue
        branch=re.match(r"^(elif|else|except|finally)\b",code)
        if branch:
            wanted={"elif":{"if","elif"},"else":{"if","elif","for","while","try","except"},"except":{"try","except"},"finally":{"try","except","else"}}[branch[1]]
            for j in range(len(stack)-1,-1,-1):
                if stack[j][0] in wanted:
                    level=stack[j][1];stack=stack[:j];break
            else:warnings.append("No matching block found for "+branch[1]+".")
        lines.append(" "*(level*indent_width)+code)
        if HEADER.match(code) and code.endswith(":"):
            kind=re.match(r"^(?:async\s+)?(\w+)",code)[1];stack.append((kind,level));level=min(32,level+1);auto_indent=True
    output="\n".join(lines).rstrip()
    error=check_python(output)
    if error and output:warnings.append("Review Python syntax: "+error)
    if re.search(r"^\s*return\b",output,re.M) and not re.search(r"^\s*(?:async\s+)?def\b",output,re.M):warnings.append("Return appears without a function header. Check whether the recording omitted earlier speech.")
    return Result(output,tuple(dict.fromkeys(warnings)))
