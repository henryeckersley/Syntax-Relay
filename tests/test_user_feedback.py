from syntax_relay.interpret import interpret
from syntax_relay.context import extract_corrections
from syntax_relay.grammar import check_python_module

def test_mixed_asr_assignment_separator():
    result=interpret("x = 5, y = 10\nprint(x + y)",speech=True)
    assert result.text=="x = 5\ny = 10\nprint(x + y)"

def test_natural_loop_boundary():
    result=interpret("set total to 0 for number in range(10)\nincrease total by number\ndedent\nprint total",speech=True)
    assert result.text=="total = 0\nfor number in range(10):\n    total += number\nprint(total)"

def test_comma_before_explicit_correction():
    result=interpret("count equals zero. increase count by five. print count, actually rename variable count to total.",speech=True)
    assert result.text=="total = 0\ntotal += 5\nprint(total)"

def test_conversational_function_signature():
    result=interpret("define the function calculate under discount\nactually call it calculate_discount\nIt takes 2 parameters, price and rate.\nif rate < 0, return price\nback to function level\ndiscount = price * rate\nreturn price - discount",speech=True)
    assert result.text=="def calculate_discount(price, rate):\n    if rate < 0:\n        return price\n    discount = price * rate\n    return price - discount"

def test_unresolved_escape_is_not_silently_changed():
    result=interpret('message = "hello backslash and world"',speech=True)
    assert result.text=='message = "hello backslash and world"'
    assert any("Unresolved spoken backslash" in w for w in result.warnings)

def test_manually_written_valid_code_not_reformatted():
    source='x = (5, 10)\nprint(x)'
    assert interpret(source).text==source


def test_explicit_correction_inside_punctuated_call():
    result=interpret("count = 0\ncount += 5\nprint(count, actually rename variable count to total)",speech=True)
    assert result.text=="total = 0\ntotal += 5\nprint(total)"

def test_comment_inside_punctuated_call():
    result=interpret('message = "hello"\nprint(message hashtag display the message on 2 lines)',speech=True)
    assert check_python_module(result.text) is None
    assert 'print(message)' in result.text
    assert '# display the message on 2 lines' in result.text

def test_conversational_return_followed_by_assignment():
    result=interpret("define the function calculate under discount\nactually call it calculate_discount\nIt takes 2 parameters, price and rate.\nif rate < 0, return price\n.discount = price * rate\nreturn price - discount",speech=True)
    assert result.text=="def calculate_discount(price, rate):\n    if rate < 0:\n        return price\n    discount = price * rate\n    return price - discount"
    assert any("verify indentation" in w for w in result.warnings)
