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


def test_asr_case_is_not_applied_to_manual_code():
    assert interpret("X equals 5 print X",speech=True).text=="x = 5\nprint(x)"
    assert interpret("X = 5").text=="X = 5"
    assert interpret("capital X equals five",speech=True).text=="X = 5"
    assert interpret("message equals quote X unquote",speech=True).text=='message = "X"'

def test_second_engine_never_substitutes_unrelated_code():
    from syntax_relay.interpret import choose_transcript
    raw,notes=choose_transcript("def square open parenthesis x return x times x","print hello")
    assert raw.startswith("def square")
    assert notes

def test_second_engine_disagreement_requires_review():
    from syntax_relay.interpret import choose_transcript
    raw,notes=choose_transcript("x equals five print x","x equals six print x")
    assert raw=="x equals five print x"
    assert notes


def test_title_cased_loop_is_not_an_undefined_name():
    raw="F Find Underscore Letter Open Parenthesis Letter Close Parenthesis Colon\n4 Row In Range 5 Colon\nFor column in range 5 colon If CIPHER index row index column equals equals letter colon\nReturn row comma column"
    assert interpret(raw,speech=True).text=="def find_letter(letter):\n    for row in range(5):\n        for column in range(5):\n            if CIPHER[row][column] == letter:\n                return row, column"

def test_explicit_inline_comment():
    result=interpret("x equals five hashtag keep the original value",speech=True)
    assert check_python_module(result.text) is None
    assert "# keep the original value" in result.text.lower()
