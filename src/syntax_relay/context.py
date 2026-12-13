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
_RENAME=re.compile(r"(?:^|(?<=[.\n;]))[ \t]*(?:actually[ ,]+)?(?:rename|change)\s+(?:the\s+)?(?:variable|identifier|function)\s+([A-Za-z_]\w*)\s+to\s+([A-Za-z_]\w*)[ \t]*(?=$|[.;\n])",re.I)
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
        if keyword.iskeyword(old) or keyword.iskeyword(new) or old==new:continue
        # The match must not extend across an opaque span.
        if masked[m.start():m.end()].strip()!=raw[m.start():m.end()].strip():continue
        edits.append(Correction(old,new));spans.append((m.start(),m.end()))
    for start,end in reversed(spans):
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
