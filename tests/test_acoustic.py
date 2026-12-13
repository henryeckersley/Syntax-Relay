from syntax_relay.acoustic import escape_recovery
from syntax_relay.interpret import interpret

def test_recover_explicit_escape_from_audio_hypothesis():
    primary="message equals quote hello backslash and world unquote"
    alt="Message equals quote hello backslash n world unquote."
    assert escape_recovery(primary,alt)==alt

def test_do_not_guess_changed_identifier_or_literal():
    primary="message equals quote hello backslash and world unquote"
    assert escape_recovery(primary,"other equals quote hello backslash n world unquote") is None
    assert escape_recovery(primary,"message equals quote goodbye backslash n world unquote") is None

def test_do_not_rewrite_other_statements():
    primary="message equals quote hello backslash and world unquote. x equals 2"
    assert escape_recovery(primary,"message equals quote hello backslash n world unquote. x equals 3") is None

def test_no_recovery_for_missing_letter_without_evidence():
    assert escape_recovery("print quote unquote","print quote A unquote") is None

def test_normal_valid_escape_is_not_replaced():
    assert escape_recovery("s equals quote one backslash n two unquote","s equals quote one backslash t two unquote") is None


def test_control_escape_directives_are_real_python_values():
    import ast
    for name,value in {"r":"\r","b":"\b","f":"\f","v":"\v","a":"\a","zero":"\0","0":"\0","backslash":"\\"}.items():
        r=interpret(f"message equals quote left backslash {name} right unquote",speech=True)
        assert ast.parse(r.text).body[0].value.value=="left"+value+"right"
        assert not any("Unresolved spoken backslash" in w for w in r.warnings)
