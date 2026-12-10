from syntax_relay.natural import format_natural

def test_uncertain_def_recovery_is_explicit():
    r=format_natural("F calculate open parenthesis value close parenthesis colon return value")
    assert r.text=="def calculate(value):\n    return value"
    assert any("uncertain function-header" in w for w in r.warnings)

def test_lowercase_spelling_requires_review():
    r=format_natural("if a -b -c -d index item equals equals five colon print item")
    assert r.text=="if ABCD[item] == 5:\n    print(item)"
    assert any("verify its case" in w for w in r.warnings)

def test_valid_python_subtraction_remains_unchanged():
    source="x = a - b - c - d[e]"
    assert format_natural(source).text==source
