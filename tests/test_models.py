from syntax_relay.speech import model_files, model_path, installed, MODELS, REVISIONS

def test_all_model_definitions_have_pinned_revision():
    assert set(MODELS)==set(REVISIONS)
    assert all(len(x)==40 for x in REVISIONS.values())

def test_parakeet_and_turbo_require_different_files(monkeypatch,tmp_path):
    monkeypatch.setenv('SYNTAX_RELAY_MODELS',str(tmp_path))
    for name in ('parakeet','turbo','small.en'):
        folder=model_path(name);folder.mkdir()
        assert not installed(name)
        for f in model_files(name):(folder/f).write_bytes(b'model')
        assert installed(name)
