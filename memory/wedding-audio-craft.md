---
name: wedding-audio-craft
description: Karni's audio rules for weddings: DJ-style dance mix on phrase 1s, audio before picture, 2-3 keyframes max, full sentences, sync sequences
metadata:
  type: feedback
---
Karni's corrections, 21.11.2026, after the v4 Keren & Or film:
- Dances: build the audio mix FIRST, then lay the picture over it. Transitions are DJ-style: out at the end of a verse or chorus on the 1, the next song in on the 1 of a verse or chorus, with a crossfade over a few bars. Never a random switch.
- Long faders: song-to-song crossfades of about 4 bars (5-9 s); a song before the ceremony fades out over 15-23 s.
- NO camera sound under music. Tried in v8 (a low bed track), and Karni said it's not good: the camera mic also hears the DJ, so with the recorder it sounds doubled and smeared.
- A dance chunk may run 1-4 minutes across several songs as the DJ mixed them. Don't force one short piece per song.
- Never a black frame: the XML writer rounds frames consistently and refuses films with holes.
- Dances and ceremony: build a separate sync sequence (cameras synced to the recorder) before editing.
- Volume: 2-3 keyframes per clip at most. No dense automation (peak guards, sampled duck curves). Split a long song into pieces instead.
- Speech: never cut mid-sentence. In and out on sentence boundaries, keep the context.
- Speech with music behind it: clean it with Sound Cleaner, and keep a background (the ducked song) under it.

**Why:** she adjusts levels by hand in Premiere. Dense keyframes block her, and a cut mid-phrase or mid-sentence sounds amateur.
**How to apply:** every wedding build. Rules are in docs/weddings/סגנון_חתונות.md, sections 10, 11 and 13. Related: [[sound-levels-too-loud]], [[wedding-staged-workflow]]
