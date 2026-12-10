import random
import string
from syntax_relay.grammar import format_code,check_python
from syntax_relay.target import allowed_editor,external_target

def test_random_text_robustness():
    rng=random.Random(71)
    alphabet=string.ascii_letters+string.digits+' \t\n.,:()[]{}_=!é'
    for _ in range(300):
        source=''.join(rng.choice(alphabet) for _ in range(rng.randint(0,300)))
        result=format_code(source)
        assert isinstance(result.text,str)
        check_python(result.text)

def test_command_boundary():
    assert format_code('x equals one newline, y equals two').text=='x = 1\ny = 2'
    assert format_code('end literal').warnings

def test_target_fail_closed():
    assert not allowed_editor(None)
    assert not allowed_editor(('unknown',1))
    assert not external_target(None)


def test_number_literal_invalid():
    assert format_code('number literal end literal').warnings
    assert format_code('number literal not a number end literal').warnings
    assert not format_code('number literal 3.14 end literal').warnings


def test_single_quote_control_character():
    import ast
    result=format_code("single quoted string a\x00b end literal")
    assert ast.literal_eval(result.text)=="a\x00b"


def test_module_check_is_nonexecuting(tmp_path):
    from syntax_relay.grammar import check_python_module
    assert check_python_module('return x')
    path=tmp_path/'no-execution'
    assert check_python_module(f'open({str(path)!r}, "w")') is None
    assert not path.exists()


def test_cli_module_check(capsys):
    from syntax_relay.cli import main
    assert main(['format','return x','--check-module'])==2
    assert 'outside function' in capsys.readouterr().err


def test_audio_rejects_untrusted_inputs_before_decoder(tmp_path):
    import pytest
    from syntax_relay.file_audio import read_audio
    for path in (tmp_path, tmp_path/'missing.wav', 'https://example.com/audio.wav'):
        with pytest.raises(ValueError): read_audio(path)
    playlist=tmp_path/'playlist.m3u'; playlist.write_text('https://example.com/audio.wav')
    with pytest.raises(ValueError): read_audio(playlist)
