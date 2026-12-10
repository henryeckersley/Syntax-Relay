"""Deterministic, non-executing spoken-code formatter.

Reserved phrases are matched longest-first. Literal scopes bypass all commands.
Unknown tokens are preserved, not guessed into arbitrary code.
"""
from __future__ import annotations

import ast
import json
import keyword
import re
from dataclasses import dataclass

WORD = re.compile(r"[\w]+(?:['’][\w]+)?|[^\w\s]", re.UNICODE)
NUMBERS = dict(zip('zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen'.split(), map(str, range(20))))
NUMBERS.update(dict(zip('twenty thirty forty fifty sixty seventy eighty ninety'.split(), map(str, range(20,100,10)))))
SYMBOLS = {
    'open parenthesis':'(', 'close parenthesis':')', 'left paren':'(', 'right paren':')',
    'open paren':'(', 'close paren':')', 'open parentheses':'(', 'close parentheses':')',
    'open bracket':'[', 'close bracket':']', 'open square bracket':'[', 'close square bracket':']',
    'open brace':'{', 'close brace':'}', 'open curly brace':'{', 'close curly brace':'}',
    'comma':',', 'colon':':', 'semicolon':';', 'dot':'.', 'period':'.', 'underscore':'_',
    'plus equals':'+=', 'minus equals':'-=', 'times equals':'*=', 'divide equals':'/=',
    'double equals':'==', 'not equal to':'!=', 'not equals':'!=', 'not equal':'!=',
    'greater than or equal to':'>=', 'less than or equal to':'<=',
    'greater than or equal':'>=', 'less than or equal':'<=', 'greater than':'>', 'less than':'<',
    'is equal to':'==', 'equals equals':'==', 'equal sign':'=', 'equals':'=', 'assign':'=',
    'floor divide':'//', 'double slash':'//', 'double star':'**', 'power':'**',
    'plus':'+', 'minus':'-', 'times':'*', 'asterisk':'*', 'multiply':'*', 'divided by':'/',
    'slash':'/', 'modulo':'%', 'percent':'%', 'arrow':'->', 'fat arrow':'=>', 'walrus':':=',
    'at sign':'@', 'ampersand':'&', 'pipe':'|', 'caret':'^', 'tilde':'~', 'bang':'!',
    'backslash':'\\', 'hash sign':'#', 'question mark':'?', 'double colon':'::',
    'left shift':'<<', 'right shift':'>>', 'increment':'++', 'decrement':'--',
    'logical and':'&&', 'logical or':'||', 'strict equals':'===', 'strict not equals':'!==',
}
KEYWORDS = {'define function':'def', 'else if':'elif', 'is not':'is not', 'not in':'not in',
            'true':'True', 'false':'False', 'none':'None', 'null':'None'}
DIRECTIVES = {'new line':'newline', 'newline':'newline', 'blank line':'blank', 'indent':'indent',
              'dedent':'dedent', 'outdent':'dedent', 'reset indent':'reset'}
SCOPES = {'snake case':'snake', 'camel case':'camel', 'pascal case':'pascal', 'constant case':'constant',
          'string literal':'string', 'single quoted string':'single', 'raw text':'raw', 'comment text':'comment',
          'number literal':'number', 'identifier':'identifier'}
END = ('end','literal')
COMMANDS = {**{k:('symbol',v) for k,v in SYMBOLS.items()}, **{k:('keyword',v) for k,v in KEYWORDS.items()},
            **{k:('directive',v) for k,v in DIRECTIVES.items()}, **{k:('scope',v) for k,v in SCOPES.items()}}
PHRASES: dict[str, list] = {}
for phrase, command in COMMANDS.items():
    parts=tuple(phrase.split())
    PHRASES.setdefault(parts[0],[]).append((parts,command))
for candidates in PHRASES.values(): candidates.sort(key=lambda x:-len(x[0]))
OPERATORS = set('= == != >= <= > < + - * / // ** % += -= *= /= -> => := & | ^ << >> && || === !=='.split())
OPEN = {'(', '[', '{'}
CLOSE = {')', ']', '}'}
MAX_INPUT = 50_000

@dataclass(frozen=True)
class Result:
    text: str
    warnings: tuple[str, ...] = ()


def _literal_source(source: str, tokens: list[re.Match], start: int, end: int) -> str:
    return source[tokens[start].start():tokens[end-1].end()] if start < end else ''


def _name(value: str, style: str) -> str:
    if style == 'identifier':
        return value.strip()
    pieces = re.findall(r'[^\W_]+', value, re.UNICODE)
    if not pieces:
        return ''
    lower = [x.lower() for x in pieces]
    if style == 'snake': return '_'.join(lower)
    if style == 'constant': return '_'.join(lower).upper()
    if style == 'pascal': return ''.join(x.capitalize() for x in lower)
    return lower[0] + ''.join(x.capitalize() for x in lower[1:])


def _number(value: str) -> str:
    """Digit sequences and simple English integers; complex numbers stay explicit."""
    parts = value.lower().split()
    if len(parts) == 2 and NUMBERS.get(parts[0], '').endswith('0') and len(NUMBERS.get(parts[0], '')) == 2 and parts[1] in NUMBERS and int(NUMBERS[parts[1]]) < 10:
        return str(int(NUMBERS[parts[0]])+int(NUMBERS[parts[1]]))
    if parts and all(p in NUMBERS and len(NUMBERS[p])==1 for p in parts):
        return ''.join(NUMBERS[p] for p in parts)
    if len(parts)==1 and parts[0] in NUMBERS: return NUMBERS[parts[0]]
    return value


def _join_line(items: list[tuple[str,str]]) -> str:
    line = ''; prev = ''; prev_kind = ''; unary = False
    for kind, token in items:
        if not token: continue
        # Raw scopes intentionally retain their interior whitespace and punctuation.
        if not line: line = token
        elif token in CLOSE or token in {',',';',':','.','_','::'}: line = line.rstrip()+token
        elif prev in OPEN or prev in {'.','_','::','@','~'} or unary: line += token
        elif token == '(' and (prev_kind in {'word','literal'} or prev in CLOSE) and prev not in {'if','elif','while','for','return','assert','with','yield','except','match','case','and','or','not','in','is'}: line += token
        elif token == '[' and (prev_kind in {'word','literal'} or prev in CLOSE) and prev not in {'return','yield','in','is','not'}: line += token
        elif token in {'++','--'}: line += token
        else: line += ' '+token
        unary = token in {'-','+','~','!'} and (not prev or prev in OPERATORS or prev in OPEN or prev in {',',':','return','yield'})
        prev, prev_kind = token, kind
    return line


def format_code(source: str, *, language: str = 'python', indent_width: int = 4, initial_indent: int = 0) -> Result:
    if language not in {'python','generic'}: raise ValueError('Unsupported language')
    if not 1 <= indent_width <= 8 or not 0 <= initial_indent <= 32: raise ValueError('Invalid indentation')
    if len(source)>MAX_INPUT: raise ValueError('Transcript too long')
    tokens = list(WORD.finditer(source)); words = [x.group().lower() for x in tokens]
    i=0; level=initial_indent; lines: list[str]=[]; items: list[tuple[str,str]]=[]; warnings=[]
    def flush():
        if items:
            lines.append(' '*(level*indent_width)+_join_line(items)); items.clear()
    while i < len(words):
        # Whisper often adds a final sentence period, not a spoken period. Raw
        # punctuation elsewhere is kept; users can say "dot" for a trailing dot.
        if i == len(words)-1 and words[i] in {'.','?','!'}: break
        match = next(((p,c) for p,c in PHRASES.get(words[i],()) if tuple(words[i:i+len(p)])==p), None)
        if match:
            p,(kind,value)=match; i+=len(p)
            if kind=='directive':
                if i<len(words) and words[i] in {',','.'}: i+=1
                if value=='newline': flush()
                elif value=='blank': flush(); lines.append('')
                elif value=='indent':
                    flush()
                    if level==32: warnings.append('Indentation limit reached.')
                    else: level+=1
                elif value=='dedent':
                    flush()
                    if level==0: warnings.append('Cannot dedent below zero.')
                    else: level-=1
                else: flush(); level=0
                continue
            if kind=='scope':
                start=i
                while i<len(words) and tuple(words[i:i+2])!=END: i+=1
                body=_literal_source(source,tokens,start,i)
                if i==len(words): warnings.append(f'Unclosed {value} literal; close it with “end literal”.')
                else: i+=2
                if value=='string': output=json.dumps(body,ensure_ascii=False)
                elif value=='single':
                    escaped = json.dumps(body, ensure_ascii=False)[1:-1].replace('\\"', '"').replace("'", "\\'")
                    output = "'" + escaped + "'"
                elif value=='raw': output=body
                elif value=='comment': output=('# ' if language=='python' else '// ')+body.replace('\n',' ').replace('\r',' ')
                elif value=='number':
                    output=_number(body)
                    if not output or not re.fullmatch(r'[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?', output):
                        warnings.append('Invalid or unsupported number literal.')
                else:
                    output=_name(body,value)
                    if not output.isidentifier() or (language=='python' and keyword.iskeyword(output)):
                        warnings.append(f'Invalid identifier: {output!r}.')
                items.append(('literal',output)); continue
            if kind=='keyword' and language=='generic':
                value={'True':'true','False':'false','None':'null','elif':'else if','def':'function'}.get(value,value)
            items.append((kind,value)); continue
        if tuple(words[i:i+2])==END:
            warnings.append('Unexpected end literal.'); i+=2; continue
        original=tokens[i].group(); low=words[i]; i+=1
        if low in NUMBERS: items.append(('word',NUMBERS[low]))
        elif original in OPEN|CLOSE|OPERATORS|{',',':',';','.','_','@','!','~'}: items.append(('symbol',original))
        elif language=='python' and keyword.iskeyword(low): items.append(('word',low))
        else: items.append(('word',original))
    flush()
    text='\n'.join(lines)
    return Result(text,tuple(warnings))


def check_python(text: str) -> str | None:
    """Parse only; never import, evaluate, or execute dictated content."""
    if not text.strip(): return None
    if len(text)>MAX_INPUT: return 'Snippet too long to check.'
    try: ast.parse(text,mode='exec')
    except (SyntaxError, ValueError, RecursionError) as exc:
        return f'Line {getattr(exc,"lineno",None) or "?"}: {getattr(exc,"msg",str(exc))}'
    return None


def transform(source: str, mode: str, *, indent_width: int=4, initial_indent: int=0) -> Result:
    if len(source)>MAX_INPUT: raise ValueError('Transcript too long')
    if mode=='text': return Result(source.strip())
    return format_code(source,language=mode,indent_width=indent_width,initial_indent=initial_indent)


def check_python_module(text: str) -> str | None:
    """Compile without execution to catch module-level contextual errors."""
    if not text.strip(): return None
    if len(text) > MAX_INPUT: return "Snippet too long to check."
    try: compile(text, "<relay>", "exec", dont_inherit=True)
    except (SyntaxError, ValueError, RecursionError) as exc:
        return f'Line {getattr(exc, "lineno", None) or "?"}: {getattr(exc, "msg", str(exc))}'
    return None
