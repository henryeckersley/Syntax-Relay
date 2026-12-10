# Spoken syntax reference

A transcript is a sequence of reserved phrases, literal scopes, symbols, and ordinary tokens. Longest phrases win. Keywords are recognized case-insensitively; unrecognized words retain their original spelling. A final automatically added sentence period, question mark or exclamation mark is ignored outside a literal scope. Say the symbol by name if you intend it.

## Structure

| Say | Result |
|---|---|
| new line / newline | End current line |
| blank line | End current line, add an empty line |
| indent | End current line, increase indentation |
| dedent / outdent | End current line, decrease indentation |
| reset indent | Return to indentation zero |
| define function | `def` (Python), `function` (generic) |
| else if | `elif` (Python), `else if` (generic) |
| true / false / none | `True` / `False` / `None` in Python |

No automatic indentation based on a colon: a dict, slice, annotation or header can all contain colons. Use explicit indentation instead. Default is four spaces. Each utterance starts at indentation zero unless the formatter API specifies otherwise. For insertion within an existing block, adjust the output or use your editor's indentation tools.

## Symbols

| Say | Output |
|---|---|
| open / close parenthesis (or paren) | `(` / `)` |
| open / close bracket | `[` / `]` |
| open / close brace | `{` / `}` |
| comma / colon / semicolon / dot / underscore | `,` / `:` / `;` / `.` / `_` |
| equals / assign / double equals / not equals | `=` / `=` / `==` / `!=` |
| greater than / less than / greater than or equal to / less than or equal to | `>` / `<` / `>=` / `<=` |
| plus / minus / times / divided by / floor divide / power / modulo | `+` / `-` / `*` / `/` / `//` / `**` / `%` |
| plus equals / minus equals / times equals / divide equals | `+=` / `-=` / `*=` / `/=` |
| arrow / fat arrow / walrus / double colon | `->` / `=>` / `:=` / `::` |
| ampersand / pipe / caret / tilde / bang / at sign | `&` / `\|` / `^` / `~` / `!` / `@` |
| left shift / right shift / increment / decrement | `<<` / `>>` / `++` / `--` |
| logical and / logical or / strict equals / strict not equals | `&&` / `\|\|` / `===` / `!==` |

Generic symbols may be illegal in Python. Use Python `and`, `or`, `not`, and `is` normally. Spacing is heuristic, not a language-aware formatter. Use your editor formatter for final styling.

## Literal scopes

All scopes end with `end literal`. Reserved words inside them are not interpreted. Unclosed scopes and invalid identifiers produce a warning and are not automatically pasted.

| Say | Output |
|---|---|
| snake case user name end literal | `user_name` |
| camel case user name end literal | `userName` |
| pascal case user name end literal | `UserName` |
| constant case max retries end literal | `MAX_RETRIES` |
| identifier NumPy end literal | `NumPy` |
| string literal new line end literal | `"new line"` |
| single quoted string hello end literal | `'hello'` |
| number literal twenty three end literal | `23` |
| number literal one zero five end literal | `105` |
| comment text this is a note end literal | `# this is a note` |
| raw text x==y end literal | `x==y` |

Strings escape quotes, control characters, and backslashes. To include the delimiter phrase `end literal` inside a string, edit the raw transcript or output manually. Complex numbers and punctuation not recognized reliably should be corrected in the editable transcript. Bare single-word English numbers are translated to digits in code mode; protect identifiers with literal scopes.

## Example: a loop

> for i in range open paren ten close paren colon indent print open paren i close paren dedent

```python
for i in range(10):
    print(i)
```

## Limitations

The recognizer may mishear technical words, add punctuation or collapse spoken phrases; the original transcript remains editable. Generic code is deliberately not a language-specific semantic parser. There is no natural-language-to-program generator, automatic editor context reading, or code execution. For ambiguous spellings, use the editable transcript and vocabulary hints.
