# Release checklist

The source release is suitable for evaluation, not a claim of production-grade native integration. Before tagging a stable release:

- Run CI on all supported operating systems and Python versions.
- Install the desktop dependencies on macOS (Apple Silicon and Intel where available), Windows, and Linux; run the offscreen desktop smoke test.
- Download each supported model, disconnect networking, and run a known speech recording against it.
- Test a real microphone at each supported OS, with default input absent, permissions denied/revoked, cancellation and device unplug.
- Test shortcut press/release, repeat and rapid transitions, focus changes, app restart and sleep/wake; verify no unintended recording.
- Test editor paste after switching apps, after selecting a terminal panel, and after changing the clipboard; verify multiline is never automatically pasted.
- Test with an editor's auto-indent, Unicode names and punctuation, long snippets, and noisy speech. Measure latency and recognition accuracy on real hardware before reporting performance.
- Review dependency vulnerabilities, lock a tested dependency set and verify model integrity. If shipping a signed native app, obtain the relevant signing/notarization credentials and review Qt redistribution obligations.

Known gap: no bundled native installer, signed/notarized app, IDE extension, or validated end-to-end microphone tests in the initial source release.
