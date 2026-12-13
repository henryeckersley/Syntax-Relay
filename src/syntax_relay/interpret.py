"""Candidate-based spoken Python interpretation, separate from audio recognition."""
from __future__ import annotations
import ast
import difflib
import re
import keyword
from .grammar import Result,check_python_module,MAX_INPUT
from .natural import format_natural,_protect,_depth
from .context import extract_corrections,rename_identifiers,semantic_warnings,contextualize_names,apply_structure_corrections,preserves_evidence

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
    # A punctuation mark at a spoken statement boundary is not attribute
    # access. Require a subsequent explicit assignment or statement.
    edit(r"(?<=[\w)\]])\.[ \t]*(?:\r?\n[ \t]*|[ \t]+)(?=[A-Za-z_]\w*\s+(?:equals\b|assign\b|=(?!=)))", "\n", "Recovered a sentence boundary before an assignment.")
    # Recover a number fused to a subsequent assignment, not scientific notation or hex.
    edit(r"(?<=\d)([A-Za-z_]\w*)\s*(?=(?:equals\b|=(?!=)))",r"\n\1 ","Recovered a fused assignment boundary.")
    edit(r"\b(?:is)\s+(?=(?:greater than|less than|not equal|at least|at most)\b)","","Removed redundant spoken comparison word.")
    edit(r"(?i:\bcolon|:)\s+(?:4|four)\s+([A-Za-z_]\w*)\s+in\s+range\b",lambda m:"colon\nfor "+m[1].lower()+" in range","Recovered a loop keyword after a block header.")
    edit(r"^\s*[,\.]\s*[,\.]+\s*(?=\w)","", "Removed stray sentence punctuation.")
    edit(r"(?<=\))\s*[,.]+\s*(?=$|\n)", "", "Removed punctuation after a completed call.")
    if re.search(r"\breturn\b",protected,re.I):
        edit(r"^(\s*)(?:death|deaf|depth|deff)\s+([A-Za-z_]\w*(?:\s+[A-Za-z_]\w*)*?)(?=\s*(?:\(|open parenthesis\b))",
             lambda m:m[1]+"def "+("_".join(m[2].split()).lower()),
             "Interpreted a spoken function signature; verify its identifier.")
    # The acoustic contraction of a loop variable followed by "in" can
    # become a single word ending in -ing. Only split when the shorter name
    # recurs as a later identifier and the iterable already occurs in context.
    def fused_loop(m):
        var,iterable=m[1],m[2]
        if not re.search(r"(?<!\w)"+re.escape(var)+r"(?!\w)",protected[m.end():],re.I):return m[0]
        if not re.search(r"(?<!\w)"+re.escape(iterable)+r"(?!\w)",protected[:m.start()],re.I):return m[0]
        changes.append("Recovered a fused loop variable and in; review its name.")
        return "for "+var+" in "+iterable+" "+m[3]
    protected=re.sub(r"\bfor\s+([A-Za-z_]\w*?)ing\s+([A-Za-z_]\w*)\s+(colon\b|:)",fused_loop,protected,flags=re.I)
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
                lines.append((prefix+" " if prefix else "")+"comment text "+match[1]+" end literal")
                changes.append("Interpreted an explicit spoken comment marker.")
            else:lines.append(line)
        protected="\n".join(lines)
    for key,value in values.items():protected=protected.replace(key,value)
    return protected,changes

def _speech_boundaries(source):
    """Normalize mixed ASR punctuation and explicit conversational signatures.

    Protect literal values first. Never infer a missing identifier or parameter
    from a test's expected answer.
    """
    protected,values,_=_protect(source)
    notes=[]
    def edit(pattern,replacement,note):
        nonlocal protected
        protected,n=re.subn(pattern,replacement,protected,flags=re.I|re.M)
        if n:notes.append(note)
    # ASR sentence punctuation at line boundaries is not Python punctuation.
    edit(r"^[ \t]*[,.]+[ \t]*(?=(?:set|let|print|def|define|if|for|return)\b|[A-Za-z_]\w*\s*=)","","Recovered leading sentence punctuation.")
    edit(r"(?<=\))\s*[,.]+\s*$","","Removed sentence punctuation after a call.")
    edit(r"(?<=\w)\.(?=(?:if|return|print|for|else)\s)","\n","Recovered a spoken statement boundary.")
    # Explicit function name correction followed by a stated parameter list.
    header=r"^\s*(?:define\s+(?:a|the)\s+function|define\s+function|def)\s+(?:called\s+|named\s+)?([A-Za-z_]\w*(?:[ \t]+[A-Za-z_]\w*)*)[ \t]*[.,\n]+[ \t]*(?:actually[ ,]+(?:call it|name it)\s+([A-Za-z_]\w*)[ \t]*[.,\n]+[ \t]*)?(?:it\s+)?(?:takes|has)\s+(?:(\d+|one|two|three|four|five)\s+)?(?:parameters?|arguments?)\s*[:,]?\s+([A-Za-z_]\w*(?:(?:\s*,\s*|\s+and\s+)[A-Za-z_]\w*)*)\s*(?:[.:;\n]+|$)"
    def signature(m):
        name=m[2] or "_".join(m[1].lower().split()).replace("_underscore_","_")
        names=re.split(r"\s*,\s*|\s+and\s+",m[4],flags=re.I)
        count={"one":1,"two":2,"three":3,"four":4,"five":5}.get((m[3] or "").lower())
        if m[3] and m[3].isdigit():count=int(m[3])
        if (count is not None and count!=len(names)) or len(set(names))!=len(names) or any(keyword.iskeyword(x) or not x.isidentifier() for x in [name,*names]):return m[0]
        return "def "+name+"("+", ".join(names)+"):\n"
    edit(header,signature,"Recovered conversational function declaration.")
    # A conditional comma can serve as the block delimiter only if followed
    # by an explicit statement and an actual comparison.
    edit(r"^([ \t]*(?:if|elif|while)\s+[^,\n]+(?:[<>!=]|\b(?:less than|greater than|equals)\b)[^,\n]*),[ \t]*(?=(?:return|print|raise|pass|break|continue)\b)",r"\1:\n","Interpreted a comma as a block delimiter.")
    # ASR occasionally encloses a spoken comment in the preceding print call.
    # Require an explicit marker and a complete expression preceding it.
    def call_comment(m):
        try:ast.parse(m[1].strip()+")")
        except (SyntaxError,ValueError):return m[0]
        return m[1].rstrip()+")\n"+m[2]+" "+m[3].strip()
    edit(r"^([ \t]*print\s*\([^()\n]+?)\s+(hashtag|hash tag|inline comment)\s+([^()\n]+)\)[ \t]*[,.]*$",call_comment,"Recovered a comment from a punctuated call.")
    # Explicit comments are separate from an immediately preceding bare call.
    edit(r"(?<=\w)[ \t]+(?=(?:hashtag|hash tag|inline comment)\b)","\n","Recovered explicit comment boundary.")
    # In a conversational function declaration, an unconditional return is
    # the end of that conditional branch. Infer a function-level continuation
    # only when the next line is a distinct assignment, and require review.
    if "Recovered conversational function declaration." in notes and not re.search(r"\b(?:dedent|unindent|outdent|back to function level|end if)\b",protected,re.I):
        edit(r"(^[ \t]*if\b[^\n]*:\n[ \t]*return\b[^\n]*\n)(?=[ \t]*[A-Za-z_]\w*\s*(?:=(?!=)|equals\b))",r"\1back to function level\n","Inferred function-level continuation after a conditional return; verify indentation.")
    for k,v in values.items():protected=protected.replace(k,v)
    return protected,tuple(dict.fromkeys(notes))

def _speech_case(source):
    """Case is not audible unless explicitly spoken.

    Use normal Python lower-case single-letter names; retain multi-letter
    capitals, spelled acronyms, quoted strings and explicit naming scopes.
    Do not apply this to a user's manually typed source.
    """
    protected,values,_=_protect(source)
    # A recognizer sometimes title-cases an entire sentence. Recover the
    # ordinary case for that run, rather than lowercasing arbitrary names.
    protected=re.sub(r"\b(?:[A-Z][a-z]+\s+){3,}[A-Z][a-z]+\b",lambda m:m[0].lower(),protected)
    # Recognizers can title-case a loop phrase after a numeric homophone.
    # Restrict the case repair to the unmistakable spoken 'In Range' pattern.
    protected=re.sub(r"(?m)^(\s*)(4|Four|For)\s+([A-Z][a-z]+)\s+In\s+Range\b",lambda m:m[1]+m[2].lower()+" "+m[3].lower()+" in range",protected)
    spelled={}
    def hold(m):
        key=f"RelaySpelled{len(spelled)}Z";spelled[key]=m[0];return key
    protected=re.sub(r"\b[A-Z](?:[\s-]+[A-Z]){1,}\b",hold,protected)
    def capital(m):
        key=f"RelaySpelled{len(spelled)}Z";spelled[key]=m[1].upper();return key
    protected=re.sub(r"\b(?:capital|uppercase)\s+([A-Za-z])\b",capital,protected,flags=re.I)
    protected=re.sub(r"\b[A-Z]\b",lambda m:m[0].lower(),protected)
    # Sentence-initial ASR capitalization on ordinary assignments. Explicit
    # case directives and all-capital constants remain protected.
    protected=re.sub(r"(?m)(^|(?<=[.!?\n]))([ \t]*)([A-Z][a-z][a-z0-9_]*)\s+(?=equals\b)",lambda m:m[1]+m[2]+m[3].lower()+" ",protected)
    for key,value in spelled.items():protected=protected.replace(key,value)
    for key,value in values.items():protected=protected.replace(key,value)
    return protected

def _speech_literal_warnings(raw,code):
    # A missing short spoken literal is undetectable from syntax alone. Flag
    # an empty quoted span and an unrecognized escape instead of guessing a value.
    warnings=[]
    for match in re.finditer(r"\b(?:open quote|double quote|single quote|quote|quotation mark)\s+([\s\S]*?)\b(?:close quote|end quote|unquote|double quote|single quote|quote|quotation mark)\b",raw,re.I):
        body=match[1].strip(" ,")
        if not body:
            warnings.append("Empty spoken quote: verify whether a short word or letter was missed.")
        if re.search(r"\bback\s*slash\b",body,re.I) and not re.search(r"\bback\s*slash\s+(?:n|t|r|b|f|v|a|zero|0|backslash)\b",body,re.I):
            warnings.append("Unresolved spoken backslash inside a string; verify the escape sequence.")
    try:
        for node in ast.walk(ast.parse(code)):
            if isinstance(node,ast.Constant) and isinstance(node.value,str) and re.search(r"\bback\s*slash\b",node.value,re.I):
                warnings.append("Unresolved spoken backslash inside a string; verify the escape sequence.")
    except (SyntaxError,ValueError):pass
    return tuple(dict.fromkeys(warnings))

def _valid(value):
    return bool(value.strip()) and check_python_module(value) is None

def interpret(source,*,indent_width=4,allow_ai=False,speech=False,vocabulary=''):
    if len(source)>MAX_INPUT:raise ValueError("Transcript too long")
    original=source
    corrections=();structure_notes=();boundary_notes=()
    if speech:
        source,structure_notes=apply_structure_corrections(source)
        source,corrections=extract_corrections(source)
        source,boundary_notes=_speech_boundaries(source)
        source=_speech_case(source)
    base=format_natural(source,indent_width=indent_width)
    normalized,notes=_normalize(source)
    if notes and normalized!=source:
        alt=format_natural(normalized,indent_width=indent_width)
        if _valid(alt.text) and (not _valid(base.text) or any("comment marker" in note for note in notes)):
            base=Result(alt.text,tuple(dict.fromkeys((*alt.warnings,*notes))))
    if structure_notes or boundary_notes:base=Result(base.text,tuple(dict.fromkeys((*base.warnings,*structure_notes,*boundary_notes))))
    if corrections:
        revised,notes=rename_identifiers(base.text,corrections)
        base=Result(revised,tuple(dict.fromkeys((*base.warnings,*notes))))
    if speech and vocabulary and _valid(base.text):
        contextual,notes=contextualize_names(base.text,vocabulary)
        base=Result(contextual,tuple(dict.fromkeys((*base.warnings,*notes))))
    # Valid deterministic output is not improved by running a slow model and
    # discarding its answer. Reserve inference for structurally incomplete speech.
    if allow_ai and not _valid(base.text) and len(normalized)<=6000 and len(base.text)<=6000 and not corrections and not structure_notes:
        from .local_ai import suggest
        # The structural candidate provides context for likely phonetic code words.
        try:suggestion=suggest(normalized,base.text)
        except (OSError,ValueError,RuntimeError,KeyError):suggestion=None
        if suggestion and _valid(suggestion):
            if _valid(base.text):
                # Do not replace complete valid code with a model guess. Users may
                # edit the transcript to request a different interpretation.
                return base
            a=re.findall(r"[A-Za-z_]\w*|\d+",base.text.casefold())
            b=re.findall(r"[A-Za-z_]\w*|\d+",suggestion.casefold())
            if a and b and difflib.SequenceMatcher(a=a,b=b,autojunk=False).ratio()>=.60 and len(b)<=max(20,int(len(a)*1.5)) and preserves_evidence(base.text,suggestion):
                contextual,notes=contextualize_names(suggestion,vocabulary) if vocabulary else (suggestion,())
                return Result(contextual,("AI-assisted interpretation. Review the identifiers and behavior before copying.",*notes))
    if base.text and not _valid(base.text):
        error=check_python_module(base.text)
        return Result(base.text,tuple(dict.fromkeys((*base.warnings,"Review Python: "+str(error)))))
    return Result(base.text,tuple(dict.fromkeys((*base.warnings,*semantic_warnings(base.text),*(_speech_literal_warnings(original,base.text) if speech else ())))))


def choose_transcript(primary,secondary,vocabulary=''):
    """Compare independent ASR hypotheses; never invent missing words."""
    first=interpret(primary,speech=True,vocabulary=vocabulary)
    second=interpret(secondary,speech=True,vocabulary=vocabulary)
    if not secondary.strip():return primary,()
    if first.text==second.text:return primary,()
    a=re.findall(r"[A-Za-z_]\w*|\d+",primary.casefold())
    b=re.findall(r"[A-Za-z_]\w*|\d+",secondary.casefold())
    if not a or not b:return primary,()
    agreement=difflib.SequenceMatcher(a=a,b=b,autojunk=False).ratio()
    if agreement<.55:return primary,("Speech engines disagreed; review the original transcript.",)
    if not _valid(first.text) and _valid(second.text):
        return secondary,("Second speech engine recovered syntax; verify the recognized identifiers.",)
    if _valid(first.text) and _valid(second.text):
        # A legal AST doesn't prove the words were heard correctly.
        return primary,("Speech engines disagreed on valid code; verify the identifiers.",)
    return primary,("Speech engines disagree; review the transcript.",)
