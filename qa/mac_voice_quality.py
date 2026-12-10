"""Independent macOS system-voice benchmark; no user microphone required."""
import json
import subprocess
import tempfile
import time
from pathlib import Path
from syntax_relay.speech import Recognizer, install_model, RATE
from syntax_relay.file_audio import read_audio
from syntax_relay.natural import format_natural
from voice_quality import SAMPLES, equivalent

def main():
    model="small.en"
    install_model(model);r=Recognizer();r.load(model);results=[]
    with tempfile.TemporaryDirectory() as d:
        for name,phrases,expected in SAMPLES:
            for kind in ("literal","natural"):
                spoken=". ".join(phrases)
                if kind=="natural":spoken=spoken.replace("def ","define function ",1)
                aiff=Path(d)/"voice.aiff";wav=Path(d)/"voice.wav"
                subprocess.run(["say","-r","145","-o",str(aiff),spoken],check=True)
                subprocess.run(["afconvert","-f","WAVE","-d","LEI16",str(aiff),str(wav)],check=True)
                audio=read_audio(wav);start=time.monotonic()
                raw=r.transcribe(audio,model,"python");formatted=format_natural(raw)
                result={"case":name,"variant":kind,"raw":raw,"code":formatted.text,"expected":expected,"exact_ast":equivalent(formatted.text,expected),"warnings":list(formatted.warnings),"seconds":round(time.monotonic()-start,2)}
                results.append(result);print(json.dumps(result),flush=True)
    Path("mac-voice-quality.json").write_text(json.dumps(results,indent=2))
    return int(not all(x["exact_ast"] for x in results))
if __name__=="__main__":raise SystemExit(main())
