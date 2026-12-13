"""Whole-utterance evidence and explicit corrections. No execution, no model calls.

A correction must name both the old and new identifier. Never turn arbitrary
conversation into code edits. Quoted strings and comments are not identifiers.
"""
from __future__ import annotations
import ast
import io
import keyword
import re
import tokenize
from dataclasses import dataclass

@dataclass(frozen=True)
class Correction:
    old: str
    new: str

# Require a sentence boundary and explicit identifier language, rather than
# interpreting any occurrence of "replace" in a program as a command.
_RENAME=re.compile(r"(?:^|(?<=[.\n;])|(?<=,)[ \t]*(?=actually\b))[ \t]*(?:actually[ ,]+)?(?:rename|change)\s+(?:the\s+)?(?:variable|identifier|function)\s+([A-Za-z_]\w*)\s+to\s+([A-Za-z_]\w*)[ \t]*(?=$|[.;\n)])",re.I)
_QUOTED=re.compile(r'''(?:"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\b(?:open quote|double quote|single quote|quote|quotation mark)\b[\s\S]*?\b(?:close quote|end quote|unquote|double quote|single quote|quote|quotation mark)\b|#[^\n]*)''',re.I)

def extract_corrections(raw):
    """Extract explicit, retroactive identifier changes from the whole capture."""
    protected=list(raw)
    opaque=list(_QUOTED.finditer(raw))
    opaque.extend(re.finditer(r"\b(?:hashtag|hash tag|inline comment|comment text)\b[^\n]*",raw,re.I))
    for m in opaque:
        for j in range(m.start(),m.end()):
            if protected[j]!="\n":protected[j]=" "
    masked="".join(protected)
    edits=[]; spans=[]
    for m in _RENAME.finditer(masked):
        old,new=m[1],m[2]
        # Recognizers may place an explicit correction inside a preceding call.
        # A closing parenthesis is allowed only after a comma + actually directive.
        if m.end()<len(masked) and masked[m.end()]==")" and not (m.start()>0 and masked[m.start()-1]=="," and re.match(r"\s*actually\b",m[0],re.I)):continue
        if keyword.iskeyword(old) or keyword.iskeyword(new) or old==new:continue
        # The match must not extend across an opaque span.
        if masked[m.start():m.end()].strip()!=raw[m.start():m.end()].strip():continue
        edits.append(Correction(old,new));spans.append((m.start(),m.end()))
    for start,end in reversed(spans):
        if start>0 and raw[start-1]==",":start-=1
        if end<len(raw) and raw[end] in ".;":end+=1
        raw=raw[:start]+raw[end:]
    return raw,tuple(edits)

def _tokens(code):
    return list(tokenize.generate_tokens(io.StringIO(code).readline))

def _offsets(code):
    starts=[0]
    for line in code.splitlines(keepends=True):starts.append(starts[-1]+len(line))
    return starts

def rename_identifiers(code,edits):
    """Apply ordered corrections to lexical NAME tokens, not strings or prose.

    Reject collisions: a rename must not merge two different existing names.
    Attribute access and keyword argument labels aren't rewritten implicitly.
    """
    warnings=[]
    for edit in edits:
        try:tokens=_tokens(code)
        except (tokenize.TokenError,IndentationError,SyntaxError):return code,tuple(warnings+["Could not apply identifier correction to incomplete code."])
        names={t.string for t in tokens if t.type==tokenize.NAME}
        if edit.old not in names:
            warnings.append(f"Correction target {edit.old} was not found; review.");continue
        if edit.new in names:
            warnings.append(f"Rename {edit.old} to {edit.new} would merge existing identifiers; review.");continue
        # A global lexical rename cannot resolve shadowed bindings safely.
        try:
            import symtable
            root=symtable.symtable(code,"<relay>","exec")
            def scopes(table):
                local=0
                if edit.old in table.get_identifiers():
                    symbol=table.lookup(edit.old)
                    local=int(symbol.is_local() and (symbol.is_assigned() or symbol.is_parameter() or symbol.is_imported()))
                return local+sum(scopes(child) for child in table.get_children())
            if scopes(root)>1:
                warnings.append(f"Multiple bindings of {edit.old}; choose the scope before renaming.");continue
        except (SyntaxError,ValueError):
            warnings.append("Could not determine identifier scope; review.");continue
        starts=_offsets(code);replacements=[]
        for i,t in enumerate(tokens):
            if t.type!=tokenize.NAME or t.string!=edit.old:continue
            if i and tokens[i-1].string==".":
                warnings.append(f"Attribute {edit.old} was left unchanged.");continue
            if i+1<len(tokens) and tokens[i+1].string=="=" and any(p.string=="(" for p in tokens[max(0,i-3):i]):
                # Could be a keyword argument or default parameter. Do not guess.
                warnings.append(f"Potential keyword argument {edit.old} was left unchanged.");continue
            a=starts[t.start[0]-1]+t.start[1];b=starts[t.end[0]-1]+t.end[1]
            replacements.append((a,b))
        candidate=code
        for a,b in reversed(replacements):candidate=candidate[:a]+edit.new+candidate[b:]
        try:compile(candidate,"<relay>","exec",ast.PyCF_ONLY_AST)
        except (SyntaxError,ValueError):warnings.append("Identifier correction would produce invalid syntax; review.");continue
        code=candidate
    return code,tuple(dict.fromkeys(warnings))

def semantic_warnings(code):
    """Flag likely ambiguity without treating external names as errors.

    Python fragments are allowed to refer to editor context outside the capture.
    Only report case inconsistencies within the actual utterance and suspicious
    missing literal contents; don't claim compilation proves semantic accuracy.
    """
    try:tree=ast.parse(code)
    except (SyntaxError,ValueError,RecursionError):return ()
    warnings=[]
    definitions={n.id for n in ast.walk(tree) if isinstance(n,ast.Name) and isinstance(n.ctx,ast.Store)}
    definitions.update(n.arg for n in ast.walk(tree) if isinstance(n,ast.arg))
    definitions.update(n.name for n in ast.walk(tree) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)))
    for n in ast.walk(tree):
        if isinstance(n,ast.Name) and isinstance(n.ctx,ast.Load) and n.id not in definitions:
            near=sorted(v for v in definitions if v.casefold()==n.id.casefold())
            if near:warnings.append(f"Identifier {n.id} differs in case from {near[0]}.")
    return tuple(dict.fromkeys(warnings))

def literal_signature(code):
    """Preserve exact constants and operators when considering AI candidates."""
    try:tree=ast.parse(code)
    except (SyntaxError,ValueError,RecursionError):return None
    constants=tuple((type(n.value).__name__,repr(n.value)) for n in ast.walk(tree) if isinstance(n,ast.Constant))
    operators=tuple(type(n).__name__ for n in ast.walk(tree) if isinstance(n,(ast.operator,ast.unaryop,ast.boolop,ast.cmpop)))
    return constants,operators


def vocabulary_from_source(source,limit=500):
    """Extract names only, never comments, string values or the file path."""
    if len(source)>1_000_000:raise ValueError("Choose a Python file smaller than 1 MB.")
    import builtins
    names={}
    try:
        for t in tokenize.generate_tokens(io.StringIO(source).readline):
            if t.type!=tokenize.NAME or keyword.iskeyword(t.string) or t.string in vars(builtins):continue
            if not t.string.isascii() or len(t.string)<3:continue
            names[t.string]=names.get(t.string,0)+1
    except (tokenize.TokenError,IndentationError,SyntaxError):pass
    # Frequently repeated, code-shaped names are most valuable.
    ranked=sorted(names,key=lambda n:(-names[n],-int("_" in n or n.isupper()),-len(n),n))
    out=[]
    for n in ranked:
        if len(", ".join([*out,n]))<=limit:out.append(n)
    return ", ".join(out)

def vocabulary_names(vocabulary):
    return tuple(dict.fromkeys(x for x in re.split(r"[,;\n\s]+",vocabulary[:500]) if x and x.isidentifier() and not keyword.iskeyword(x)))

def _distance(a,b):
    last=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        row=[i]
        for j,y in enumerate(b,1):row.append(min(last[j]+1,row[-1]+1,last[j-1]+(x!=y)))
        last=row
    return last[-1]

def contextualize_names(code,vocabulary):
    """Use explicitly supplied identifiers to recover unbound name references.

    This is conservative evidence, not an unrestricted spelling corrector.
    Local definitions, builtins, comments, string values, and attributes are
    never renamed. Equally plausible names are left alone.
    """
    import builtins
    words=vocabulary_names(vocabulary)
    if not words:return code,()
    try:tree=ast.parse(code);tokens=_tokens(code)
    except (SyntaxError,ValueError,tokenize.TokenError,IndentationError,RecursionError):return code,()
    bound={n.id for n in ast.walk(tree) if isinstance(n,ast.Name) and isinstance(n.ctx,(ast.Store,ast.Del))}
    bound.update(n.arg for n in ast.walk(tree) if isinstance(n,ast.arg))
    bound.update(n.name for n in ast.walk(tree) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)))
    bound.update(n.asname or n.name.split(".")[0] for n in ast.walk(tree) if isinstance(n,ast.alias))
    bound.update(n.name for n in ast.walk(tree) if isinstance(n,ast.ExceptHandler) and n.name)
    bound.update(n.name for n in ast.walk(tree) if isinstance(n,(ast.MatchAs,ast.MatchStar)) and n.name)
    bound.update(n.rest for n in ast.walk(tree) if isinstance(n,ast.MatchMapping) and n.rest)
    bound.update(vars(builtins))
    lines=code.splitlines(keepends=True);starts=_offsets(code)
    replacements=[];warnings=[]
    for node in ast.walk(tree):
        if not isinstance(node,ast.Name) or not isinstance(node.ctx,ast.Load):continue
        name=node.id
        if name in bound or name in words:continue
        exact=[w for w in words if w.casefold()==name.casefold()]
        if exact:
            candidates=exact
        elif len(name)>=5:
            distances=[(_distance(name.casefold(),w.casefold()),w) for w in words if abs(len(w)-len(name))<=2]
            if not distances:continue
            best=min(d for d,_ in distances)
            if best>(2 if len(name)>=9 else 1):continue
            candidates=[w for d,w in distances if d==best]
        else:continue
        if len(candidates)!=1:
            warnings.append(f"Several vocabulary names match {name}; review.");continue
        chosen=candidates[0]
        if chosen in bound:continue
        # AST positions are UTF-8 byte offsets, not Python character offsets.
        line=lines[node.lineno-1]
        a=starts[node.lineno-1]+len(line.encode("utf-8")[:node.col_offset].decode("utf-8"))
        b=starts[node.end_lineno-1]+len(lines[node.end_lineno-1].encode("utf-8")[:node.end_col_offset].decode("utf-8"))
        if code[a:b]!=name:continue
        replacements.append((a,b,chosen));warnings.append(f"Vocabulary match: {name} → {chosen}. Verify this identifier.")
    for a,b,value in sorted(replacements,reverse=True):code=code[:a]+value+code[b:]
    return code,tuple(dict.fromkeys(warnings))


# Late structural instructions are deliberately explicit and refer to unique
# verbatim speech. Ambiguous anchors are not silently resolved.
_STRUCTURE=re.compile(r"(?:^|(?<=[.\n;]))[ \t]*(?:correction|actually)[,:]?\s+(?:put\s+|insert\s+)?(new line|colon|dedent|back to function level)\s+(before|after)\s+([^.;\n]+)[ \t]*(?=$|[.;\n])",re.I)

def apply_structure_corrections(raw):
    masked=list(raw)
    opaque=list(_QUOTED.finditer(raw))
    opaque.extend(re.finditer(r"\b(?:hashtag|hash tag|inline comment|comment text)\b[^\n]*",raw,re.I))
    for m in opaque:
        for j in range(m.start(),m.end()):
            if masked[j]!="\n":masked[j]=" "
    masked="".join(masked)
    directives=list(_STRUCTURE.finditer(masked))
    if not directives:return raw,()
    edits=[];warnings=[]
    for m in directives:
        # Reject any anchor crossing an opaque region.
        anchor=m[3].strip()
        if not anchor or masked[m.start():m.end()].strip()!=raw[m.start():m.end()].strip():continue
        end=m.end()+int(m.end()<len(raw) and raw[m.end()] in ".;")
        edits.append((m.start(),end,""))
        pattern=r"(?<!\w)"+r"\s+".join(re.escape(w) for w in anchor.split())+r"(?!\w)"
        occurrences=list(re.finditer(pattern,masked[:m.start()],re.I))
        if len(occurrences)!=1:
            warnings.append(f"Could not identify one earlier occurrence of {anchor!r}; review the requested {m[1].lower()}.");continue
        hit=occurrences[0];point=hit.start() if m[2].lower()=="before" else hit.end()
        # A correction must not target another correction instruction.
        if any(other.start()<=point<=other.end() for other in directives):
            warnings.append("Structural correction targeted another correction; review.");continue
        insertion={"new line":"\n","colon":" colon ","dedent":" dedent ","back to function level":" back to function level "}[m[1].lower()]
        if m[1].lower()=="colon" and re.match(r"\s*(?:colon\b|:)",raw[point:],re.I):continue
        edits.append((point,point,insertion))
    for a,b,value in sorted(edits,key=lambda e:(e[0],e[1]),reverse=True):raw=raw[:a]+value+raw[b:]
    return raw,tuple(dict.fromkeys(warnings))

def observed_tokens(code):
    """A partial token stream still carries evidence even when it won't parse.

    Use literal values and meaning-bearing operators; delimiters and whitespace
    may be repaired. Comments are preserved separately. Do not execute tokens.
    """
    literals=[];ops=[];comments=[]
    operators={"+","-","*","/","//","%","**","<<",">>","&","|","^","~","<",">","<=",">=","==","!=","+=","-=","*=","/=","//=","%=","**=",":="}
    try:
        for t in tokenize.generate_tokens(io.StringIO(code).readline):
            if t.type in (tokenize.NUMBER,tokenize.STRING):
                try:value=ast.literal_eval(t.string);literals.append((type(value).__name__,repr(value)))
                except (ValueError,SyntaxError,TypeError,MemoryError):literals.append(("raw",t.string))
            elif (t.type==tokenize.OP and t.string in operators) or (t.type==tokenize.NAME and t.string in {"and","or","not","in","is"}):ops.append(t.string)
            elif t.type==tokenize.COMMENT:comments.append(t.string)
    except (tokenize.TokenError,IndentationError,SyntaxError):pass
    return tuple(literals),tuple(ops),tuple(comments)

def preserves_evidence(rough,candidate):
    """Never let generative cleanup change observed values/operators/comments."""
    return observed_tokens(rough)==observed_tokens(candidate)
