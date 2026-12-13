from syntax_relay.pipeline import dictate
from syntax_relay.grammar import Result

class Fake:
    last_diagnostics=("Review audio confidence.",)
    def transcribe(self,*args):return "x equals five print x"
    def transcribe_best(self,*args):return self.transcribe(*args)

def test_shared_pipeline_returns_exact_source_and_diagnostics():
    r=dictate(Fake(),None,"parakeet",allow_ai=False)
    assert r.result.text=="x = 5\nprint(x)"
    assert r.transcript=="x equals five print x"
    assert r.result.warnings==("Review audio confidence.",)
    assert r.recognition_seconds>=0 and r.interpretation_seconds>=0

def test_empty_speech_never_generates_code():
    class Silent(Fake):
        def transcribe(self,*args):return ""
    r=dictate(Silent(),None,"parakeet",allow_ai=True)
    assert not r.result.text

def test_pipeline_uses_explicit_code_vocabulary():
    class Engine(Fake):
        def transcribe(self,*args):return "print CIPER index zero"
    r=dictate(Engine(),None,"parakeet",vocabulary="CIPHER",allow_ai=False)
    assert r.result.text=="print(CIPHER[0])"
    assert any("Vocabulary match" in n for n in r.result.warnings)


def test_interpretation_failure_preserves_transcript(monkeypatch):
    import syntax_relay.pipeline as pipeline
    def fail(*args,**kw):raise RuntimeError("formatter crashed")
    monkeypatch.setattr(pipeline,"interpret",fail)
    outcome=pipeline.dictate(Fake(),None,"parakeet",allow_ai=False)
    assert outcome.transcript=="x equals five print x"
    assert not outcome.result.text
    assert "original transcript" in outcome.result.warnings[0]
