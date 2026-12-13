# Product acceptance: useful dictation, not decorative AI

Baseline audited: 62928fd1db199d1e83cbb53c0222d1adfe5c6f4e. Core and native visual checks passed, but the three voice suites failed. Both macOS standalone packages timed out in packaged inference; Linux and Windows succeeded. Parakeet expanded benchmark produced exact ASTs for 10 of 20 synthetic utterances. This is not a human accuracy estimate.

## Priorities
1. Preserve what the person said. Never invent missing constants, comments or identifiers.
2. Assess the whole utterance before committing. Explicit late corrections are applied to earlier references using lexical tokens, not string substitutions. Quoted text stays opaque.
3. Do not use model inference when the deterministic result is already valid. A syntactic pass is necessary but not sufficient; uncertain output is reviewable.
4. Minimize interruption. Hold/release, visible immediate recording state, one result, no feature dashboard. Never insert into a changed selection.
5. Keep private audio in memory and make model downloads explicit. No automatic code execution.

Research: Handy (github.com/cjpais/Handy) demonstrates local capture/recognition separation; Cursorless shows structural editing is a distinct problem from dictation. CB-Whisper (https://aclanthology.org/2024.lrec-main.262/) demonstrates rare-name recognition benefits from contextual biasing. Careless Whisper (https://doi.org/10.1145/3630106.3658996) documents hallucination risk. METR's 2025 developer study (https://arxiv.org/abs/2507.09089) demonstrates why perceived productivity cannot replace measured task completion.

Attached design guidance applied: Apple-design response/predictability, interrupt-ui state before animation, Impeccable Operate-mode restraint, frontend-app-builder actual rendering and functional gates. Web marketing, decorative assets and scroll animation are not appropriate for an overlay utility.

## Acceptance gates
- Exact Python AST and separately exact literal/comment contents on held-out human recordings, including later corrections, nested blocks, unfamiliar symbols, noise and silence.
- End-to-end elapsed time including speaking, decode, insertion, correction, and verification versus typing the same task. Do not estimate time saved from speech WPM.
- Never silently insert uncertain output or into a different selection.
- Test release binary, not only imports or source. Test Intel and Apple Silicon separately.
- Real hardware measurements and user studies are required before claiming a final production-grade or time-saving product. Synthetic tests are regression evidence only.

## Context strategy
Use explicit vocabulary from a selected Python file (names only, bounded to 500 characters, no paths or literal contents retained). Match unbound references conservatively and mark every uncertain replacement. Never rename bound symbols or attributes based on spelling similarity. Parakeet's greedy decoder stays the default; reported NeMo beam-search/hotword failure modes (sherpa-onnx issue #3267) make unconditional biasing a poor tradeoff. Whisper supports explicit vocabulary, not generic prompts. The desktop and CLI now use a single pipeline with separate recognition and interpretation timings.

Retroactive structure: explicit correction sentences may place a newline, colon or dedent at a unique earlier spoken phrase. Ambiguous references are not guessed. Literal/operator/comment evidence from partial tokenization is a hard gate on generative candidates. The island is non-interactive during recording and becomes actionable only when review is required; the old output is not silently inserted a second time on retry. The release workflow now requires exact end-to-end voice acceptance in addition to packaging success.

## Follow-up experiments (Dec 13)
Qwen3-ASR 0.6B INT8, pinned official archive: 4/18 exact on the common synthetic suite with generic code hotwords, 4/18 without. Parakeet scored 9/18 on the same audio before the fused-loop recovery. Generic hotwords appeared verbatim in Qwen output; the alternative is not promoted. Acoustic speed perturbations (0.88 and 1.12) produced 10/18 primary, 10/18 majority selection and 11/18 oracle. Blanket retry is rejected. The additional exact hypothesis was a missing spoken escape, for which a selective acoustic retry now requires unchanged context and an otherwise identical AST. It is still a review candidate. All five standalone desktop packages at 7a1c5f8 passed actual packaged speech inference. The subsequent compatibility matrix at 0ff4e6d passed 22/22 jobs. No claim of 100% voice accuracy or human productivity is warranted.
