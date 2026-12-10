# Desktop design direction

The recording surface is a utility, not a dashboard. The main window contains one editable code surface; the transcript is secondary and available on demand. Settings are separate. The Mac edition uses AppKit controls and system NSVisualEffectView materials. These are native visual effects, not a claim of macOS 26 Liquid Glass API adoption. Windows and Linux retain a portable Qt interface with the transcript hidden by default. A shared waveform/brackets mark identifies Relay; a template waveform identifies its menu-bar item.

- Primary action: start/stop recording; direct status and an optional shortcut.
- Focus: overlay does not take key focus. Automatic clipboard replacement is opt-in. No automatic insertion into arbitrary editors.
- Motion: a short entrance for the nonactivating HUD and a real level-driven waveform; reduced motion respected on Mac.
- Setup: download consent, source and rough size; file-count progress; no fake percent or timing.
- Review: preserve missing words as missing, not invented code; distinguish raw speech from interpreted code. Never execute code.

Visual acceptance: inspect actual system rendering in light and dark appearance at standard and Retina scaling, check clipping, compare motion on reduced-motion settings, verify the HUD never captures editor focus and that failed capture has a recovery path. The offscreen tests do not substitute for this real-device audit.
