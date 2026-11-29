"""Stage-1 Premiere plan for Keren & Or: one "all moments" sequence per part, plus the synced ceremony.

usage: uv run python projects/keren-or/plans/build_moments.py   -> pipeline/plan_moments.json
then:  uv run tools/wedding_xml.py keren-or pipeline/plan_moments.json --out out/keren-or_moments.xml

Media point straight at the SSD (no symlinks), so the XML opens on Karni's computer too.
"""
import json
from pathlib import Path

P = Path(__file__).resolve().parents[1]
SSD = "/Volumes/Ohad SSD/קרן ואור 7.7.26"
RAW = f"{SSD}/raw"
MUSIC = f"{SSD}/מוזיקה"
PARTS = ["הכנות", "קבלת פנים", "חופה", "ריקודים"]
GAP = 0.0  # moments butt against each other; the name carries the id

cat = json.load(open(P / "pipeline/catalog.json"))["moments"]
desc = {}
for f in sorted((P / "pipeline/desc").glob("*.json")):
    desc.update(json.load(open(f)))
media = json.load(open(P / "work/media.json"))
sync = json.load(open(P / "work/sync_ceremony.json"))


def src(rel: str) -> str:
    return f"{RAW}/{rel}"


def name_of(r: dict) -> str:
    d = desc.get(r["id"], {})
    q = d.get("quality")
    stars = f" [{q}]" if q else ""
    return f'{r["id"]} {d.get("desc") or r["cam"]}{stars}'


bins = {}
sequences = []
for part in PARTS:
    ms = [r for r in cat if r["part"] == part]
    v, a, markers = [], [], []
    t = 0.0
    last_hour = None
    for r in ms:
        s = src(r["src"])
        bins[s] = part
        ln = r["out"] - r["in"]
        it = {"src": s, "in": r["in"], "out": r["out"], "at": round(t, 3), "name": name_of(r)}
        v.append(it)
        if media[r["fid"]].get("has_audio"):
            a.append({**it})
        hour = r["time"][:5] if r["time"] else None
        if hour and hour[:4] != (last_hour or "")[:4]:  # a marker every 10 minutes of real time
            markers.append({"t": round(t, 3), "name": hour})
            last_hour = hour
        t += ln + GAP
    sequences.append({"name": f"כל הרגעים - {part}", "w": 3840, "h": 2160,
                      "video": [v], "audio": [a], "markers": markers})

# Synced ceremony: recorder 001 is the clock. offset = recorder second at camera t=0.
REC = "260707_001.WAV"
off = {k.split("__")[0]: sum(x[1] for x in v) / len(v) for k, v in sync.items()}
files = {"C CAM": "C CAM/MVI_9552.MP4", "B CAM": "B CAM/PIC_0246.MP4",
         "A CAM": "A CAM/A_0231C561A260707_202933FE_CANON.MP4"}
start = min(off.values()) - 2.0  # sequence starts just before the first camera
dur = {cam: media[f"{cam}__{Path(rel).stem}"]["duration"] for cam, rel in files.items()}
end = max(off[c] + dur[c] for c in files)
vt, at = [], []
for cam in ("C CAM", "B CAM", "A CAM"):  # V1 wide, V2 second angle, V3 close
    s = src(files[cam]); bins[s] = "חופה"
    it = {"src": s, "in": 0, "out": dur[cam], "at": round(off[cam] - start, 3), "name": cam}
    vt.append([it])
    at.append([{**it, "level": -12 if cam == "B CAM" else -96}])
rec = {"src": f"{RAW}/{REC}", "in": round(start, 3), "out": round(end, 3), "at": 0, "name": "רשמקול 001"}
bins[rec["src"]] = "Sound"
CER = [(897, "המנחה"), (971, "מה קרן אמרה על אור"), (1048, "מה אור אמר על קרן"), (1096, "איך הכירו"),
       (1235, "ברכת הדרך"), (1304, "יין"), (1373, "טבעת"), (1475, "הרי את מקודשת"), (1516, "שהחיינו"),
       (1591, "כתובה"), (1681, "שבע ברכות"), (1867, "קרן: טבעת ונדרים"), (2153, "אור: נדרים"),
       (2310, "ירושלים"), (2388, "אם אשכחך, שבירת הכוס"), (2400, "להקה")]
sequences.append({"name": "חופה מסונכרנת", "bin": "Sync", "w": 3840, "h": 2160,
                  "video": vt, "audio": [[rec]] + at,
                  "markers": [{"t": round(t0 - start, 2), "name": n} for t0, n in CER if t0 - start < end - start]})

# Music and the other recorder files go into Sound through a short reference sequence.
snd = []
t = 0.0
for f in sorted(Path(MUSIC).glob("*.mp3")) + [Path(f"{RAW}/260707_002.WAV"), Path(f"{RAW}/260707_003.WAV")]:
    if f.name.startswith("._"):
        continue
    import av
    with av.open(str(f)) as c:
        d = float(c.duration / 1e6)
    snd.append({"src": str(f), "in": 0, "out": round(d, 2), "at": round(t, 2), "name": f.stem})
    bins[str(f)] = "Sound"
    t += d + 2
sequences.append({"name": "סאונד: שירים ורשמקול", "bin": "Sound", "w": 3840, "h": 2160,
                  "video": [], "audio": [snd]})

plan = {"name": "keren-or_moments", "fps": 25, "bins": bins, "sequences": sequences}
json.dump(plan, open(P / "pipeline/plan_moments.json", "w"), ensure_ascii=False, indent=1)
for s in sequences:
    print(s["name"], sum(len(x) for x in s["video"]), "video clips")
