---
name: weddings-channel
description: "Wedding-film track lives in library/weddings; every wedding job also delivers a \"selects\" sequence"
metadata:
  node_type: memory
  type: project
  originSessionId: 769bb4d7-9faa-4f0b-94e8-5cbc9aec5f19
  modified: 2026-11-14T20:34:54.441Z
---

> **Partly superseded (2026-11-16):** the one-shot end-to-end build described here was replaced by the staged process in [[wedding-staged-workflow]] and `docs/weddings/ארכיטקטורה.md`. The deliverables, Roi's rules and the endings below still hold.


Karni also edits wedding films. Opened 2026-11-14 as a second track next to the chef/food Instagram work ([[user-karni-editor]]). Learning material went into `library/weddings/` on Ohad's computer (here: `docs/weddings/`, `library/weddings/assets/`, `examples/`) (karni = finished weddings with raw + finals + prproj, references, assets). Read `docs/weddings/סגנון_חתונות.md` before any wedding edit.

Standing request from the user (2026-11-14): every wedding job delivers two things: the film itself, and an extra **selects sequence**: all the footage ordered by event part, cut down to the best moments and events, so Karni can continue in Premiere.

**Why:** the user wants the organized selects as a reusable base, not just a finished cut.
**How to apply:** plan both outputs from the start of any wedding project; the selects sequence goes out via `to_premiere.py` as its own sequence.

Style guide written 2026-11-14 from one wedding (Sapir & Yonatan, photographer Roi.c): `docs/weddings/סגנון_חתונות.md`; research material in `examples/wedding-sapir-yonatan/ (timelines only)`. A Premiere .prproj is gzip XML and can be parsed for exact timelines (titles, logo, burn, music) — do this first for any new reference wedding.

Rules the user stated (2026-11-14): three deliverables per wedding (long film 40–50 min, highlights 4–6 min, teaser 40–50 s, confirmed 2026-11-14 replacing her earlier "1–1.5 min"); she tells me which song goes where; highlights always has two songs, the second enters after the glass break (slightly earlier is fine, my call); title/logo/film-burn placement must match the photographer's fixed layout; speech is edited for content, not just included.

The client is Roi.c (wedding videographer). His explicit rules from the WhatsApp chat (text + transcribed voice notes, the WhatsApp chat on Ohad's computer, not in this kit) are section 0 of the style guide and override what was inferred from timelines. Long-film ending (confirmed by the user): out-of-focus + audio fade, then film burn, then logo on black. Clip ending is different (names, heart, small white logo). WhatsApp export with media + local transcription is the working way to learn from client chats.

Order agreed: first learn from raw-vs-final of past weddings, only then produce a new wedding film.
