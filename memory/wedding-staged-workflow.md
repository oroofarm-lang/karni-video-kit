---
name: wedding-staged-workflow
description: Weddings are now edited in stages with a Premiere frame-picker plugin between my rough cut-down and the long film; one clip can yield many moments
metadata:
  node_type: memory
  type: project
  originSessionId: 769bb4d7-9faa-4f0b-94e8-5cbc9aec5f19
  modified: 2026-11-16T10:15:37.724Z
---

Decided 2026-11-16, after Karni tried editing from the Bar & Stav overnight build. Weddings are no longer built end-to-end by me in one go. Stages:

1. I ingest the raw folder, cut every file into **moments** (several per file, because Roi shoots continuously and one file holds different events), drop unusable parts, keep speech audio, and deliver a sorted Premiere project ([[wedding-project-bins]]) with an "all moments" sequence.
2. Karni picks moments fast with a Premiere plugin ("בוחר פריימים").
3. Karni gives songs, their order, and free-text notes.
4. I build the **long film only** from the picked moments, cut to the beats.
5. Karni polishes and closes it.
6. She sends me her final sequence; I compare it with mine and learn.

**Why:** the one-shot build missed too much: one cut per file, weak frame judgment, cuts that only sat on the beat without movement, flat sound transitions, dances cut too tight.

**How to apply:**
- Architecture doc: `docs/weddings/ארכיטקטורה.md`. Read it before any wedding work.
- Plugin is planned as a CEP panel, copying the working Sound Cleaner panel (`~/Sound Cleaner/panel`), not UXP.
- Improve next time: use the whole length of each file; cuts with movement on the beat; creative sound joins between music, natural sound and speech; existing effects and movement-based transitions; longer dance sections with more air.
- One photographer (Roi) for now. A second photographer gets a separate style guide.
- Conversations are the documentation: write each new rule into `סגנון_חתונות.md`.

Related: [[weddings-channel]], [[titles-as-premiere-text]].
