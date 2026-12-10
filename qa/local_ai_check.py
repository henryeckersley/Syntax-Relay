import ast
import tempfile
import os
from syntax_relay import local_ai
from syntax_relay.interpret import interpret
from syntax_relay.grammar import check_python_module

def main():
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["SYNTAX_RELAY_MODELS"]=tmp
        local_ai.install(lambda n,t:print("Verified downloads",n,t,flush=True))
        assert local_ai.ready()
        raw="death calculate area open parenthesis length comma width close parenthesis colon return length times width"
        expected="def calculate_area(length, width):\n    return length * width"
        from syntax_relay.interpret import _normalize
        normalized,_=_normalize(raw)
        rough=interpret(raw,speech=True)
        assert ast.dump(ast.parse(rough.text))==ast.dump(ast.parse(expected)),repr(rough.text)
        candidate=local_ai.suggest(normalized,rough.text)
        print("Local model candidate:",repr(candidate),flush=True)
        assert candidate and check_python_module(candidate) is None
        assert ast.dump(ast.parse(candidate))==ast.dump(ast.parse(expected)),repr(candidate)
if __name__=="__main__":main()
