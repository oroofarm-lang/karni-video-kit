---
name: dont-process-speech-audio
description: "Never build my own voice cleanup chain; to clean speech use the user's Sound Cleaner (~/Sound Cleaner)"
metadata:
  node_type: memory
  type: feedback
  originSessionId: 932fbee8-06bd-4eaa-ba6c-9185bad1f46d
  modified: 2026-11-14T18:58:05.882Z
---

Do not write my own speech-cleanup chain: no ffmpeg afftdn, EQ or compressor.

To clean speech, use **Sound Cleaner**, the Premiere panel Ohad and Claude built together. It runs locally.

**On Karni's computer:** Sound Cleaner is NOT part of this kit (its engine is 3.5 GB). Check whether it is installed: Premiere > Window > Extensions > Sound Cleaner, or a `~/Sound Cleaner` folder.
- If it is installed, Karni runs it in Premiere herself, or use its CLI from `~/Sound Cleaner/engine`: `PATH=$PWD/bin:$PATH PYTORCH_ENABLE_MPS_FALLBACK=1 PYTHONNOUSERSITE=1 ./.venv-sep/bin/python -B -m soundcleaner.cli SRC OUT.wav --strength gentle|normal|strong --target-lufs -20` (`--music OUT_MUSIC.wav` separates background music).
- If it is not installed, do NOT clean speech yourself. Leave the original speech audio, mark the clips that need cleaning, and tell Karni to ask Ohad for Sound Cleaner.

**Why:** On the Tomer Tal video (Nov 2026) my ffmpeg chain made the voice worse, and it was baked in and couldn't be undone in Premiere. On 2026-11-14 the user pointed me to Sound Cleaner for fixing Tomer's sound.

**How to apply:**
- Keep the original audio on the timeline (disabled), so A/B stays possible.
- Write cleaned files to `assets/`, never over raw.
- Let the user pick the strength by ear. Make an A/B file for them.

Related: [[editing-style-effects]], [[music-artlist-workflow]].
