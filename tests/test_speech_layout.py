from types import SimpleNamespace as NS
from syntax_relay.speech import layout_words

def word(text,start,end):
    return NS(word=text,start=start,end=end)

def segment(words,text):
    return NS(words=words,text=text,start=words[0].start,end=words[-1].end)

def test_word_timing_inserts_pause_not_spoken_command():
    words=[word(" x",0,.2),word(" equals",.2,.5),word(" one",.5,.8),
           word(" y",1.8,2),word(" equals",2,2.2),word(" two",2.2,2.5)]
    s=segment(words," x equals one y equals two")
    assert layout_words([s],"python")=="x equals one\ny equals two"
    assert layout_words([s],"text")=="x equals one y equals two"
    assert layout_words([s],"python-strict")=="x equals one y equals two"

def test_punctuation_and_timing():
    words=[word(" x",0,.2),word(" equals",.2,.5),word(" five",.5,.8),word(".",.8,.81)]
    assert layout_words([segment(words," x equals five.")])=="x equals five."
