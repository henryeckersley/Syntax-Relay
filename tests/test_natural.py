import json
from pathlib import Path
import pytest
from syntax_relay.natural import format_natural

CASES=json.loads(Path(__file__).with_name("natural_cases.json").read_text(encoding="utf-8"))
@pytest.mark.parametrize("case",CASES,ids=[c["spoken"] for c in CASES])
def test_spoken_python(case):
    assert format_natural(case["spoken"]).text == case["expected"]

def test_ambiguous_return_visible():
    result=format_natural("x equals one return y equals two")
    assert any("return" in w.lower() for w in result.warnings)

def test_invalid_code_kept_for_review():
    result=format_natural("x equals")
    assert result.text=="x ="
    assert result.warnings
