# Architecture

```
Microphone / local file  ->  bounded float32 audio
                              |
                             local speech model (single worker)
                              |
                              v
                        raw editable transcript
                              |
                       deterministic formatter
                              |
                     optional Python AST validation
                              |
                       editable output / clipboard
```

- `grammar.py`: pure longest-phrase matching, explicit literal scopes, layout, AST-only validation. No desktop or speech dependency.
- `speech.py`: allowlisted model locations, explicit download, bounded in-memory capture, local CPU inference with VAD and vocabulary hints. One worker owns the recognition model.
- `file_audio.py`: bounded decoder for local audio; no remote URL entry point.
- `desktop.py`: main-thread widgets; worker tasks communicate by signals. State transitions prevent recording during recognition or installation. Cancellation discards an in-progress result without claiming to interrupt native inference. Closing to the tray retains the app; Quit stops listening.
- `hotkey.py`: small chord state machine. `target.py`: platform foreground identity and guarded paste. No arbitrary shell commands or synthetic Enter events.
- `settings.py`: validated, atomically replaced preferences. No stored transcripts or audio.
- `cli.py`: text formatter, model installer and file transcription.

## Deliberate tradeoffs

A deterministic grammar provides explainable, repeatable output. It does not guess algorithms or implement an arbitrary request. Python is the first-class language. Adding an editor extension for safe context-aware multiline insertion, a Metal-accelerated backend for Apple Silicon, streaming hypotheses, native app packaging, and multilingual models are possible future work; none are claimed as shipped.

The 90-second limit caps microphone memory around 5.76 MB of float32 data at 16 kHz before copying (up to 34.56 MB for the bounded 96 kHz native-rate fallback). The local-file limit is 100 MB and 90 seconds decoded. Model inference uses a single worker with at most eight CPU threads; speed depends on hardware and model. No latency or accuracy benchmark is asserted before hardware testing.
