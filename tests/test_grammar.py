import pytest
from syntax_relay.grammar import format_code,transform,check_python

@pytest.mark.parametrize('spoken,expected',[
 ('define function square open parenthesis x close parenthesis colon new line indent return x times x.', 'def square(x):\n    return x * x'),
 ('snake case user name end literal equals string literal Ada Lovelace end literal','user_name = "Ada Lovelace"'),
 ('for i in range open paren ten close paren colon indent print open paren i close paren dedent','for i in range(10):\n    print(i)'),
 ('if x greater than or equal to three colon indent return true dedent new line else colon indent return false','if x >= 3:\n    return True\nelse:\n    return False'),
 ('items open bracket zero close bracket dot append open paren none close paren','items[0].append(None)'),
 ('x equals minus five','x = -5'),
 ('x equals number literal twenty three end literal','x = 23'),
 ('x equals number literal one zero five end literal','x = 105'),
 ('constant case max retries end literal equals three','MAX_RETRIES = 3'),
 ('camel case user name end literal','userName'),
 ('pascal case user name end literal','UserName'),
 ('identifier NumPy end literal dot array open paren open bracket one comma two close bracket close paren','NumPy.array([1, 2])'),
 ('string literal new line indent true equals end literal','"new line indent true equals"'),
 ('string literal a "quote" and \\ end literal','"a \\"quote\\" and \\\\"'),
 ('single quoted string don\'t end literal',"'don\\'t'"),
 ('comment text keep this colon end literal newline x equals one','# keep this colon\nx = 1'),
 ('raw text x==y end literal','x==y'),
 ('x equals open brace string literal a end literal colon one close brace','x = {"a": 1}'),
 ('x equals x floor divide two','x = x // 2'),
 ('x equals two power three','x = 2 ** 3'),
 ('return open bracket one comma two close bracket','return [1, 2]'),
 ('x equals one blank line y equals two','x = 1\n\ny = 2'),
 ('x dot','x.'),
 ('x equals one.','x = 1'),
 ('from os import path','from os import path'),
])
def test_cases(spoken,expected): assert format_code(spoken).text==expected

def test_generic(): assert format_code('const x equals true semicolon',language='generic').text=='const x = true;'
def test_text(): assert transform('  New line, indent.  ','text').text=='New line, indent.'
def test_unclosed(): assert format_code('string literal x').warnings
def test_dedent(): assert format_code('dedent x').warnings
def test_bad_identifier(): assert format_code('snake case 123 end literal').warnings
def test_empty(): assert format_code('').text==''
def test_invalid_bounds():
    for value in (0,9):
        with pytest.raises(ValueError): format_code('x',indent_width=value)
def test_length():
    with pytest.raises(ValueError): format_code('a'*50001)
def test_initial_indent(): assert format_code('return x',initial_indent=1,indent_width=2).text=='  return x'
def test_ast_only(tmp_path):
    p=tmp_path/'not-created'; assert check_python(f'open({str(p)!r}, "w").write("oops")') is None; assert not p.exists()
def test_invalid_ast(): assert check_python('def foo(')
def test_valid_ast(): assert check_python('def f(x):\n    return x') is None
