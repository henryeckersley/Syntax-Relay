"""Regression matrix for the spoken syntax contract."""
from itertools import product

import pytest

from syntax_relay.grammar import check_python_module, format_code


OPERATORS = [
    ("plus", "+"), ("minus", "-"), ("times", "*"), ("divided by", "/"),
    ("floor divide", "//"), ("modulo", "%"), ("power", "**"),
    ("double equals", "=="), ("greater than or equal to", ">="),
]
NUMBERS = list(enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve".split()
))
FORMS = [
    ("x equals {n} {op} two", "x = {v} {symbol} 2"),
    ("return {n} {op} two", "return {v} {symbol} 2"),
    ("print open paren {n} {op} two close paren", "print({v} {symbol} 2)"),
    ("snake case item count end literal equals {n} {op} two",
     "item_count = {v} {symbol} 2"),
    ("define function test open paren close paren colon indent return {n} {op} two",
     "def test():\n    return {v} {symbol} 2"),
]


@pytest.mark.parametrize("operator,number,form", list(product(OPERATORS, NUMBERS, FORMS)))
def test_spoken_code_matrix(operator, number, form):
    op, symbol = operator
    value, spoken_number = number
    phrase, expected = form
    result = format_code(phrase.format(n=spoken_number, op=op))
    want = expected.format(v=value, symbol=symbol)
    assert result.text == want
    assert not result.warnings
    if not want.startswith("return "):
        assert check_python_module(result.text) is None
