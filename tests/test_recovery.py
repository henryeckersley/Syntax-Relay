from syntax_relay.interpret import interpret

def test_branch_after_spoken_quote_pause():
    raw="If score is greater than or equal to 90, colon print, quote unquote, otherwise colon print quote b unquote."
    r=interpret(raw,speech=True)
    # Missing spoken letter must not be guessed.
    assert r.text=='if score >= 90:\n    print("")\nelse:\n    print("b")'
    assert any("Empty spoken quote" in w for w in r.warnings)

def test_fused_loop_recovers_using_whole_utterance():
    raw="Def filter records open parenthesis records close parenthesis colon. For recording records colon. If record index 0 not equals 0 colon print record."
    r=interpret(raw,speech=True)
    assert r.text=="def filter_records(records):\n    for record in records:\n        if record[0] != 0:\n            print(record)"
    assert r.warnings

def test_unrecognized_escape_is_not_invented():
    raw="message equals quote hello backslash and world unquote"
    r=interpret(raw,speech=True)
    assert r.text=='message = "hello backslash and world"'
    assert any("Unresolved spoken backslash" in w for w in r.warnings)

def test_explicit_escape_keeps_exact_literal():
    r=interpret("message equals quote hello backslash n world unquote",speech=True)
    assert r.text=='message = "hello\\nworld"'
    assert not any("Unresolved" in w for w in r.warnings)

def test_user_written_empty_string_is_not_flagged():
    assert interpret('s = ""').warnings==()
