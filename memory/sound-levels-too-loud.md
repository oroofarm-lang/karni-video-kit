---
name: sound-levels-too-loud
description: My clip sound / SFX levels are too loud; keep natural sound low and balanced under voice and music
metadata:
  node_type: memory
  type: feedback
  originSessionId: 932fbee8-06bd-4eaa-ba6c-9185bad1f46d
  modified: 2026-11-14T19:21:16.487Z
---

On Tomer Tal v4 (2026-11-14) the user said I overdo the sound effects and natural clip sound: "too many volumes". They want me to learn proper levels.

The setup on v4 was:
- Clip sound at 0.3 on every clip with audio.
- Music at 0.12.
- Voice at -20 LUFS before the final -14 normalize.

**Why:** Natural sound on every cut makes the mix busy and fights the voice and the music.

**How to apply:**
- Keep sync sound much lower by default.
- Bring it up only on a few moments that earn it, such as a sizzle, a flame or a knife hit.
- Keep levels even from clip to clip.
- Check the mix (voice over music over sound) before showing the edit.
- Keep levels on separate tracks in Premiere so the user can adjust them.

The user rated v4 at about 80%. They liked the new shot selection and the hook, after I re-picked shots based on Karni's style.

Related: [[dont-process-speech-audio]], [[music-artlist-workflow]], [[user-karni-editor]].

**Wedding films (2026-11-21):** v1 of Keren & Or used fixed levels (0 dB recorder, -10 songs) and the ceremony was nearly inaudible. Sources differ by ~40 dB: Zoom recorder speech -47 LUFS, songs -6 to -14. Measure every item and set the level from the measurement (`examples/keren-or/plans/levels.py`). Then render and check the mix before showing it (`plans/mix_check.py --fix`). Targets are in the style guide, section 13.
