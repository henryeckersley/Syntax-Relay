import pytest
from syntax_relay.context import extract_corrections, rename_identifiers, Correction, semantic_warnings
from syntax_relay.interpret import interpret

def test_late_correction_updates_earlier_references_not_strings():
    raw='x equals five. print x.\nmessage equals quote x unquote.\nrename variable x to total.'
    result=interpret(raw,speech=True)
    assert result.text=='total = 5\nprint(total)\nmessage = "x"'

def test_multiple_corrections_keep_order():
    raw='count equals zero. increase count by one. rename variable count to total. rename variable total to sum_count.'
    assert interpret(raw,speech=True).text=='sum_count = 0\nsum_count += 1'

def test_literal_correction_is_not_a_command():
    raw='message equals quote rename variable x to y unquote'
    assert extract_corrections(raw)==(raw,())

def test_rename_collision_is_not_silently_merged():
    code='a = 1\nb = 2\nprint(a + b)'
    actual,notes=rename_identifiers(code,[Correction('a','b')])
    assert actual==code and notes

def test_rename_preserves_attribute_and_strings():
    actual,notes=rename_identifiers('x = obj.x\nprint("x", x)',[Correction('x','value')])
    assert actual=='value = obj.x\nprint("x", value)' and notes

def test_context_case_mismatch_is_visible():
    assert semantic_warnings('def f(Row):\n    return row')
    assert not semantic_warnings('print(external_value)')

@pytest.mark.parametrize("raw,expected",[
    ("x equals 5y equals 10 print x plus y","x = 5\ny = 10\nprint(x + y)"),
    ("If score is greater than or equal to 90 colon print quote A unquote otherwise colon print quote B unquote",'if score >= 90:\n    print("A")\nelse:\n    print("B")'),
    ("Numbers equals open bracket 1, 2, 3 close bracket. Print numbers index 0.","numbers = [1, 2, 3]\nprint(numbers[0])"),
    ("def f open parenthesis x close parenthesis colon for i in range 5 colon print i back to function level return x","def f(x):\n    for i in range(5):\n        print(i)\n    return x"),
])
def test_observed_asr_and_structure(raw,expected):
    assert interpret(raw,speech=True).text==expected

def test_valid_deterministic_code_does_not_call_ai(monkeypatch):
    from syntax_relay import local_ai
    def fail(*args):pytest.fail("unnecessary model invocation")
    monkeypatch.setattr(local_ai,'suggest',fail)
    result=interpret("F square open parenthesis x close parenthesis colon return x times x",speech=True,allow_ai=True)
    assert result.text=="def square(x):\n    return x * x"


def test_shadowed_names_require_scope():
    code="x = 1\ndef f(x):\n    return x\nprint(x)"
    actual,notes=rename_identifiers(code,[Correction("x","value")])
    assert actual==code and notes

def test_spoken_comment_is_not_a_rename_command():
    source="x equals five. hashtag rename variable x to y."
    assert extract_corrections(source)==(source,())

def test_sentence_period_is_not_property_access():
    assert interpret("x equals five. print x.\ny equals ten.",speech=True).text=="x = 5\nprint(x)\ny = 10"

def test_literal_python_preserved():
    code='result = object.name\nprint("rename variable x to y.")'
    assert interpret(code).text==code


def test_contextual_identifier_recovery_requires_evidence():
    from syntax_relay.context import contextualize_names
    code='def f(row):\n    return CIPER[row]'
    assert contextualize_names(code,"")== (code,())
    corrected,notes=contextualize_names(code,"CIPHER")
    assert corrected=='def f(row):\n    return CIPHER[row]' and notes

def test_context_never_rewrites_literals_or_bound_names():
    from syntax_relay.context import contextualize_names
    code='CIPER = "CIPER"\nprint(CIPER)\nprint(obj.CIPER)'
    assert contextualize_names(code,"CIPHER")== (code,())

def test_ambiguous_vocabulary_is_not_guessed():
    from syntax_relay.context import contextualize_names
    code='print(ciphr)'
    actual,notes=contextualize_names(code,"cipher, ciphar")
    assert actual==code and notes

def test_extracts_only_names_from_selected_file():
    from syntax_relay.context import vocabulary_from_source
    vocab=vocabulary_from_source('SECRET_NAME = "my-secret-value"\n# private comment\nprint(SECRET_NAME)')
    assert "SECRET_NAME" in vocab and "my-secret-value" not in vocab and "private" not in vocab


def test_late_structural_instruction_changes_earlier_indentation():
    raw="def f open parenthesis x close parenthesis colon for i in range 5 colon print i return x. Correction: back to function level before return x."
    result=interpret(raw,speech=True)
    assert result.text=="def f(x):\n    for i in range(5):\n        print(i)\n    return x"

def test_ambiguous_structural_instruction_is_reported():
    from syntax_relay.context import apply_structure_corrections
    revised,notes=apply_structure_corrections("print x. print x. Correction: new line before print x.")
    assert notes and "Correction:" not in revised

def test_structural_instruction_inside_literal_preserved():
    from syntax_relay.context import apply_structure_corrections
    text='message equals quote Correction: new line before print x. unquote'
    assert apply_structure_corrections(text)==(text,())

def test_ai_candidate_must_preserve_observed_values_operators_comments():
    from syntax_relay.context import preserves_evidence
    assert preserves_evidence('if score >= 90:\n    print("A"','if score >= 90:\n    print("A")')
    assert not preserves_evidence('if score >= 90:\n    print("A"','if score > 90:\n    print("A")')
    assert not preserves_evidence('if score >= 90:\n    print("A"','if score >= 80:\n    print("A")')
    assert not preserves_evidence('print("A"','print("B")')
    assert not preserves_evidence('print(x) # keep','print(x)')
