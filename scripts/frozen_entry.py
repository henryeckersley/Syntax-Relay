"""Standalone application entry point and packaged smoke check."""
import sys
import tempfile
from pathlib import Path

def main():
    if "--voice-worker" in sys.argv:
        from syntax_relay.voice_worker import serve
        return serve()
    if "--speech-test" in sys.argv:
        # Explicit release test; no user audio, no code execution.
        import json
        import os
        from syntax_relay.speech import Recognizer,installed
        from syntax_relay.file_audio import read_audio
        from syntax_relay.natural import format_natural
        fixture=Path(sys.argv[sys.argv.index("--speech-test")+1])
        report=Path(sys.argv[sys.argv.index("--speech-test")+2])
        # The packaging harness downloads the pinned model before invoking the
        # frozen app. Test offline runtime, not Hugging Face transport or workers.
        import faulthandler
        from syntax_relay.interpret import interpret
        faulthandler.enable()
        faulthandler.dump_traceback_later(75,repeat=True)
        try:
            if not installed("parakeet"):raise RuntimeError("Packaged test needs preinstalled Parakeet")
            report.with_suffix(".stage").write_text("decode audio",encoding="utf-8")
            audio=read_audio(fixture)
            report.with_suffix(".stage").write_text("load model",encoding="utf-8")
            from syntax_relay.voice_worker import VoiceWorker
            rec=VoiceWorker(timeout=90)
            try:
                rec.load("parakeet")
                report.with_suffix(".stage").write_text("recognize",encoding="utf-8")
                outcome=rec.dictate(audio,"parakeet","python","",4)
                raw=outcome.transcript;result=outcome.result
            finally:rec.close()
            report.write_text(json.dumps({"raw":raw,"code":result.text,"warnings":list(result.warnings)},ensure_ascii=False),encoding="utf-8")
            report.with_suffix(".stage").write_text("complete",encoding="utf-8")
        finally:faulthandler.cancel_dump_traceback_later()
        return 0
    if "--self-test" in sys.argv:
        import os
        os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
        import av, numpy, ctranslate2, onnxruntime, faster_whisper
        if sys.platform=="darwin":
            from syntax_relay import mac_native as m
            with tempfile.TemporaryDirectory() as tmp:
                os.environ["SYNTAX_RELAY_MODELS"]=str(Path(tmp)/"models")
                app=m.A.NSApplication.sharedApplication()
                relay=m.Relay.alloc().init().setup(Path(tmp)/"settings.json")
                try:
                    relay.sampleAction_(None)
                    if str(relay.editor.string())!="def square(x):\n    return x * x":return 4
                    relay.sourceAction_(None);relay.sourceAction_(None)
                    if str(relay.editor.string())!="def square(x):\n    return x * x":return 5
                    return 0
                finally:relay.shutdown()
        from PySide6.QtWidgets import QApplication
        from syntax_relay import desktop
        from syntax_relay.grammar import transform
        with tempfile.TemporaryDirectory() as tmp:
            desktop.settings_path=lambda:Path(tmp)/"settings.json"
            os.environ["SYNTAX_RELAY_MODELS"]=str(Path(tmp)/"models")
            app=QApplication([])
            win=desktop.Window()
            try:
                win.raw.setPlainText("x equals one")
                if win.reformat().text!="x = 1": return 2
                win.raw.setPlainText("def find underscore letter open parenthesis letter close parenthesis colon for row in range five colon for column in range five colon if C-I-P-H-E-R index row index column equals equals letter colon return row comma column")
                expected="def find_letter(letter):\n    for row in range(5):\n        for column in range(5):\n            if CIPHER[row][column] == letter:\n                return row, column"
                if win.reformat().text!=expected: return 3
                return 0
            finally:
                win.quit()
                win.close()
    if sys.platform=='darwin' and '--classic' not in sys.argv:
        from syntax_relay.mac_native import run
    else:
        from syntax_relay.desktop import run
    return run()

if __name__=="__main__":
    import multiprocessing
    multiprocessing.freeze_support()
    raise SystemExit(main())
