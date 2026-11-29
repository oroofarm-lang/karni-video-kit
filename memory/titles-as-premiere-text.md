---
name: titles-as-premiere-text
description: "Titles (names, date, Thank You) must be live Premiere text the user can edit, not PNG images; logos/hearts may stay images"
metadata:
  node_type: memory
  type: feedback
  originSessionId: 932fbee8-06bd-4eaa-ba6c-9185bad1f46d
  modified: 2026-11-15T10:24:09.207Z
---

Wedding titles must be **editable text inside Premiere**, made with Premiere's own text tool (Essential Graphics / Type tool), never baked into PNGs. This covers names, the "&", the date, "Thank You" and similar text.

**Why:** On 2026-11-15 the user found that `tools/wedding_titles.py` renders the titles as transparent PNGs. They can't change the colour, size or wording in Premiere, which kills fine-tuning.

**How to apply:**
- Text must be live text. The logo and the outline heart are artwork and may stay as image files.
- Build the text so it is native to Premiere. Test these routes in order, at the next wedding before the first export:
  1. An FCP7 XML text `<generatoritem>`. Check whether Premiere 2026 imports it as editable text.
  2. Otherwise, place a .mogrt or a Premiere text graphic with ExtendScript (`sequence.importMGT`, then set the text, font, size and colour through the clip's component properties). Use the Sound Cleaner panel's debug port, as in [[premiere-xml-import]].
- Keep the style from `docs/weddings/סגנון_חתונות.md`: Larken Bold, palette colour, no shadow, smaller "&", date at half size. Check the font is installed for Premiere.
- Put titles in the **Logos** bin ([[wedding-project-bins]]).
- Verify in the saved .prproj that the titles are text graphics, not stills.
- Apply the same rule to any project with on-screen text, chef videos included.

Related: [[weddings-channel]].

**Status (2026-11-15, later):** Route 1 is written but NOT yet tested in Premiere. `tools/wedding_xml.py` accepts a text item on a video track (`{"text", "at", "dur", "font", "size", "color", "pos", "align"}`) and writes an FCP7 "Text" `<generatoritem>`. The test project `examples/wedding-rules-test` has three: names in Larken, "&" and the date in Baskerville. First test on Karni's computer: open its XML in Premiere 2026 and check whether the titles come in as editable text (Essential Graphics). If they don't, go to route 2 (`Basic Title.mogrt` in the Premiere app bundle, `importMGT`, set Source Text). `tools/wedding_titles.py` (PNG) is still in place. Use it only for the logo and the heart. Larken DEMO font names: family "Larken DEMO", full "Larken DEMO Bold".

**Update (2026-11-21, Keren & Or):** Route 1 works. Premiere 2026 imported the FCP7 Text `<generatoritem>` as a text graphic (it raised Resolve Fonts for it). The font must be given by its PostScript name, `LarkenDEMO-Bold`. "Larken DEMO Bold" came in as unresolvable "LarkenDEMOBoldd". Still to confirm visually: size, position and colour after the font fix.
