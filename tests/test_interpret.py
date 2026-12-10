import zipfile
import pytest
from syntax_relay.interpret import interpret
from syntax_relay.grammar import check_python_module
from syntax_relay.local_ai import safe_unpack

@pytest.mark.parametrize("raw,expected",[
    ("x equals 5, y equals 10. print x plus y","x = 5\ny = 10\nprint(x + y)"),
    ("def square x. return x times x","def square(x):\n    return x * x"),
    ("x = (1, 2)\nprint(x)","x = (1, 2)\nprint(x)"),
    ('message equals quote comma, hashtag hello unquote','message = "comma, hashtag hello"'),
])
def test_interpret(raw,expected):
    assert interpret(raw).text==expected

def test_invalid_code_is_flagged():
    r=interpret("return row comma")
    assert r.warnings
    assert check_python_module(r.text)

def test_archive_traversal_rejected(tmp_path):
    p=tmp_path/"bad.zip"
    with zipfile.ZipFile(p,"w") as z:z.writestr("../outside","bad")
    with pytest.raises(ValueError):safe_unpack(p,tmp_path/"runtime")
