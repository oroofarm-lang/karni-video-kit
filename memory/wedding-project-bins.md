---
name: wedding-project-bins
description: "Every wedding Premiere project must open already sorted into fixed bins: הכנות, קבלת פנים, חופה, ריקודים, Seq, Sync, Sound, Logos"
metadata:
  node_type: memory
  type: feedback
  originSessionId: 932fbee8-06bd-4eaa-ba6c-9185bad1f46d
  modified: 2026-11-15T10:21:41.818Z
---

From 2026-11-15, every wedding project I deliver to Premiere must open with all items already sorted into these bins, and no others:

1. **הכנות** — preparations, **including the outdoor shoot (צילומי חוץ)**. Don't make a separate bin for it.
2. **קבלת פנים** — reception.
3. **חופה** — ceremony.
4. **ריקודים** — dancing / party.
5. **Seq** — all sequences (film, highlights, teaser, selects).
6. **Sync** — synced or multicam clips.
7. **Sound** — music, voice, sound effects, separate audio.
8. **Logos** — logos, titles, film-burn and other graphics.

Nothing may sit loose at the project root.

**Why:** The user opened a project that had a flat list of 100+ items and called it "a crazy mess". They want to open the project and start working right away.

**How to apply:**
- In `tools/wedding_xml.py` output, wrap every file and clip in FCP7 `<bin>` elements with these exact names, and put the sequences in Seq.
- Sort raw clips into an event bin by time of day or content. If a clip is ambiguous, ask the user or flag it.
- After importing, check the bin layout in the saved .prproj.
- I read the English names as written; the user typed "sec/סק/סיקוונס" for Seq.
- If disk folders are also wanted, mirror the same names. Not confirmed yet.

Related: [[weddings-channel]], [[premiere-xml-import]].

**Status (2026-11-15, later):** Implemented in code, NOT yet tested in Premiere. `tools/wedding_xml.py` now writes the 8 bins as FCP7 `<bin>`s, one master clip per file (the full `<file>` lives there, sequences only reference it via `<masterclipid>`), and all sequences go in Seq. Bins come from `plan["bins"]` (src -> bin) or an item's `"bin"`; audio-only files default to Sound, stills and graphics paths to Logos; any other video file without a bin stops the export with a list. The user decided (2026-11-15) that the first Premiere test happens on Karni's computer, with the raw footage connected: open `examples/wedding-rules-test/out/wedding-rules-test.xml` in Premiere 2026 and check the bins in the Project panel, then on the next real wedding.
