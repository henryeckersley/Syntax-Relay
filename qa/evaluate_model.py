"""Evaluate additional local models without changing desktop defaults."""
import sys
from syntax_relay import speech

models={
    "turbo":("dropbox-dash/faster-whisper-large-v3-turbo","0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf"),
    "distil":("Systran/faster-distil-whisper-large-v3","c3058b475261292e64a0412df1d2681c06260fab"),
}
model=sys.argv[sys.argv.index("--model")+1]
speech.MODELS[model],speech.REVISIONS[model]=models[model]
speech.MODEL_FILES=("config.json","model.bin","tokenizer.json","vocabulary.json")
from voice_quality import main
raise SystemExit(main())
