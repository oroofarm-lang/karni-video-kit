"""Export an EDL as a Premiere-importable timeline (FCP7 XML) + SRT captions.

usage: uv run tools/to_premiere.py <project> [edl.json]

Writes out/<name>.xml referencing the ORIGINAL raw files, so the user can
refine the cut in Premiere (File > Import). Reframing, zooms, speed and
burned captions are not carried over; captions come as out/<name>.srt.
"""
import argparse
from pathlib import Path

import opentimelineio as otio

from common import load_json, project_dir


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project")
    ap.add_argument("edl", nargs="?", default="edl.json")
    a = ap.parse_args()
    proj = project_dir(a.project)
    edl_path = Path(a.edl) if Path(a.edl).is_absolute() else proj / a.edl
    edl = load_json(edl_path)
    name = edl.get("name", edl_path.stem)
    fps = edl.get("format", {}).get("fps", 30)
    media = load_json(proj / "work" / "media.json", {})
    rate_of = {str(Path(v["path"]).resolve()): (v.get("avg_fps") or fps, v.get("duration") or 0) for v in media.values()}

    tl = otio.schema.Timeline(name=name)
    vtrack = otio.schema.Track(name="V1", kind=otio.schema.TrackKind.Video)
    atrack = otio.schema.Track(name="A1", kind=otio.schema.TrackKind.Audio)
    for i, c in enumerate(edl["clips"]):
        src = (proj / c["src"]).resolve()
        rate, dur = rate_of.get(str(src), (fps, 0))
        rate = round(rate, 3)
        ref = otio.schema.ExternalReference(
            target_url=src.as_uri(),
            available_range=otio.opentime.TimeRange(otio.opentime.RationalTime(0, rate),
                                                    otio.opentime.RationalTime(round(dur * rate), rate)))
        rng = otio.opentime.TimeRange(otio.opentime.RationalTime(round(c["in"] * rate), rate),
                                      otio.opentime.RationalTime(round((c["out"] - c["in"]) * rate), rate))
        for tr in (vtrack, atrack):
            tr.append(otio.schema.Clip(name=f"{i + 1:02d} {src.name}", media_reference=ref.clone() if tr is atrack else ref,
                                       source_range=rng, metadata={"why": c.get("why", "")}))
    tl.tracks.append(vtrack)
    tl.tracks.append(atrack)
    music = edl.get("music")
    if music:
        msrc = (proj / music["src"]).resolve()
        total = sum((c["out"] - c["in"]) / c.get("speed", 1.0) for c in edl["clips"])
        mtrack = otio.schema.Track(name="A2 music", kind=otio.schema.TrackKind.Audio)
        import av
        with av.open(str(msrc)) as mc:
            mdur = float(mc.duration / av.time_base)
        mref = otio.schema.ExternalReference(
            target_url=msrc.as_uri(),
            available_range=otio.opentime.TimeRange(otio.opentime.RationalTime(0, fps),
                                                    otio.opentime.RationalTime(round(mdur * fps), fps)))
        mtrack.append(otio.schema.Clip(
            name=msrc.name, media_reference=mref,
            source_range=otio.opentime.TimeRange(otio.opentime.RationalTime(round(music.get("start", 0) * fps), fps),
                                                 otio.opentime.RationalTime(round(total * fps), fps))))
        tl.tracks.append(mtrack)
    out = proj / "out" / f"{name}.xml"
    out.parent.mkdir(exist_ok=True)
    otio.adapters.write_to_file(tl, str(out), adapter_name="fcp_xml")
    print(out)


if __name__ == "__main__":
    main()
