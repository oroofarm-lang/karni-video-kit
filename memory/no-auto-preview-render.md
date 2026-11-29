---
name: no-auto-preview-render
description: Don't render an MP4 preview after every version; Karni watches in Premiere
metadata:
  type: feedback
---
Do not render a preview MP4 (plan_preview.py) after each build. The deliverable is the sequence in Premiere: import it, save the project, and say where it is. Render a preview only when asked.

**Why:** Karni asked "why do you render every time?" (21.11.2026). She watches the sequence in Premiere, and each render costs about 10 minutes.
**How to apply:** for weddings and other Premiere jobs, end the build at the Premiere import plus the mix check. Related: [[wedding-staged-workflow]]
