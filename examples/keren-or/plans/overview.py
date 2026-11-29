"""Day overview: the middle frame of each file's longest moment, in true-time order, 8 per row."""
import json, cv2, numpy as np
from pathlib import Path
P = Path("projects/keren-or"); media = json.load(open(P/"work/media.json"))
m = json.load(open(P/"pipeline/catalog.json"))["moments"]
best = {}
for r in m:
    if r["fid"] not in best or r["out"]-r["in"] > best[r["fid"]]["out"]-best[r["fid"]]["in"]: best[r["fid"]] = r
first = {}
for r in m: first.setdefault(r["fid"], r)
order = sorted(best, key=lambda f: first[f]["clock"])
tiles = []
for f in order:
    r = best[f]; cap = cv2.VideoCapture(media[f]["proxy"]); cap.set(cv2.CAP_PROP_POS_MSEC, (r["in"]+r["out"])/2*1000)
    ok, img = cap.read(); cap.release()
    img = cv2.resize(img, (240, 135)) if ok else np.zeros((135,240,3),np.uint8)
    lab = f'{first[f]["time"][:5]} {f.split("__")[0][0]}{f.split("_")[-3][-6:] if "CANON" in f else f.split("__")[1][-10:]}'
    cv2.rectangle(img,(0,0),(240,18),(0,0,0),-1); cv2.putText(img, lab, (3,13), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (0,230,255), 1, cv2.LINE_AA)
    tiles.append(img)
out = P/"work/overview"; out.mkdir(parents=True, exist_ok=True)
for k in range(0, len(tiles), 64):
    chunk = tiles[k:k+64]; chunk += [np.zeros_like(tiles[0])]*((-len(chunk))%8)
    rows = [np.hstack(chunk[i:i+8]) for i in range(0, len(chunk), 8)]
    cv2.imwrite(str(out/f"day_{k//64+1}.jpg"), np.vstack(rows), [cv2.IMWRITE_JPEG_QUALITY, 80])
print(len(tiles))
