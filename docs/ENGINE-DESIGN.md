# Relay architecture notes

Research references: [Handy](https://github.com/cjpais/Handy) (separate cross-platform recognition and interaction), [Cursorless](https://github.com/cursorless-dev/cursorless) (structural editing), [Serenade](https://github.com/serenadeai/serenade) (separate speech/code engines), [Apple NSGlassEffectView](https://developer.apple.com/documentation/appkit/nsglasseffectview) (actual macOS material). No source code copied from those apps.

The Mac utility opens only the floating island when voice and shortcut are configured. F8 is the new default; previous custom shortcuts are preserved; system hotkey conflicts can use the original chord. macOS 26 uses NSGlassEffectView when the runtime provides it. Older systems use a genuinely transparent painted capsule. Windows and Linux keep the portable implementation.

Speech engines: Whisper via faster-whisper, English Parakeet TDT v2 via sherpa-onnx, and Whisper Large v3 Turbo. Every model download pins the upstream revision. Parakeet weights: NVIDIA, CC BY 4.0, exported by sherpa-onnx (Apache 2.0). Turbo conversion: deepdml, MIT. The engine comparison reports real synthetic-audio accuracy; it does not guarantee human speech accuracy.

The optional local interpreter uses the official Qwen2.5-Coder-1.5B-Instruct GGUF (Apache 2.0) and llama.cpp (MIT), pinned to a known release and checksums. Explicit setup only, no API account, no sending transcripts to cloud. AI output is a review candidate, never executed; deterministic formatting remains available without the AI download.

The main goal is faithful transcription, not arbitrary code generation. Incorrect or ambiguous code must never be described as verified merely because it parses.
