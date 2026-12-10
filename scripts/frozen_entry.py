"""Standalone application entry point and packaged smoke check."""
import sys
import tempfile
from pathlib import Path

def main():
    if "--self-test" in sys.argv:
        import os
        os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
        import av, numpy, ctranslate2, onnxruntime, faster_whisper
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
                return 0
            finally:
                win.quit()
                win.close()
    from syntax_relay.desktop import run
    return run()

if __name__=="__main__":
    raise SystemExit(main())
