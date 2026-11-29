---
name: premiere-xml-import
description: "Which Premiere version imports our FCP7 XML, and the path/position gotchas found 2026-11-14"
metadata:
  node_type: memory
  type: reference
  originSessionId: 769bb4d7-9faa-4f0b-94e8-5cbc9aec5f19
  modified: 2026-11-14T20:57:30.354Z
---

The Mac has Premiere Pro 2023, 2026 and 2027. Tested 2026-11-14 with `tools/wedding_xml.py` output:
- **Premiere 2026 imports it correctly** (`open -a "Adobe Premiere Pro 2026" file.xml`): tracks, audio-level keyframes, cross dissolves, opacity + Screen blend mode, markers.
- **Karni prefers Premiere 2023** (said 2026-11-21). Our XML imports fine in 2023 (tested 2026-11-21 with `out/test2023/`). The old "empty project" was likely an invalid XML: a bare `&` anywhere in the file makes Premiere drop the import silently.
- Live text (FCP7 Text generator) works in 2023 and 2026 as a real Graphics text layer. Gotchas, now handled in `tools/wedding_xml.py`: the font must be the PostScript name (`LarkenDEMO-Bold`); Premiere multiplies the size by frame height/480; the text value is read raw (no entity decoding), so `&` is written as `﹠` (U+FE60); the origin is the baseline.
- Opening a second XML while a project is open imports it INTO that project. Open the real XML only with no project open.
- A media path containing "&" (the drive folder `בר&סתיו`) comes in as Media Offline. Reference media through the project's `raw/` symlinks instead (no "&").
- FCP7 `<center>` offsets are read in units of the SOURCE clip's width/height, not the sequence's.

The import dialog (Open panel) can't be driven in the background; opening the XML with `open -a` avoids it. Related: [[weddings-channel]].

**Save location:** a project imported from XML via `open -a` is saved with File > Save to Premiere's last-used folder, not next to the XML. On 2026-11-15 it landed in `examples/bar-stav/out`. After saving, find it with `mdfind -name <name>.prproj`, close the project, and move the .prproj and .prin to where they belong. Clean up only the cache folders that the save created.

**CEP panel keys (2026-11-16, Premiere 26.5.3):** Premiere passes digits, space and ⌘+arrows to a panel's keydown handler. It does NOT pass plain arrows, Shift/Option+arrows, or letters, not even with a text field focused; only the key release arrives. The fix is a keyboard layout with the plain ←/→ unbound: `tools/wedding_panel/install/Frame Picker.kys`, selected in prefs as `FE.Prefs.Shortcuts.Filename` while Premiere is closed. `qe player.play(speed)` does nothing. `qe.startPlayback()` only plays while Premiere is the front app. Synthetic tests through the debug port can't show any of this, so always test with real key presses and Premiere in front.

**Background save (2026-11-25, Emek):** with Premiere 2023 in the background, clicks on its Home screen do nothing, but `app_menu` File > Save and File > Close Project work. This time the save landed in `~/Sound Cleaner/tests/premiere`. Rotation -90, Time Remap, zoom keyframes and FCP7 text in one XML: `examples/emek-nov-2026/work/premiere_xml.py`.
