from syntax_relay.speech import select_compute_type
import pytest

@pytest.mark.parametrize("supported,expected", [
    ({"int8","float32"},"int8"),
    ({"int8_float32","float32"},"int8_float32"),
    ({"float32"},"float32"),
    ({"auto"},"auto"),
    (set(),"auto"),
])
def test_cpu_precision_fallback(supported,expected):
    assert select_compute_type(supported)==expected
