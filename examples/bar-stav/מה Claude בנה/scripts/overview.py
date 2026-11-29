"""Overview sheets: one row per clip (3 frames + label), chronological, from proxies."""
import sys, json, subprocess, datetime as dt
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
sys.path.insert(0, 'tools')
from common import FFMPEG
P = Path('projects/bar-stav'); W = P/'work'
M = json.load(open(P/'plans/bar_media.json'))
cam = sys.argv[1]; per = int(sys.argv[2]) if len(sys.argv) > 2 else 16
font = ImageFont.truetype('/System/Library/Fonts/Supplemental/Arial.ttf', 22)
def clock(k, v):
    c = (v.get('ctime') or '').split(';')[0]
    d = dt.datetime.fromisoformat(c.replace('Z', '')) + (dt.timedelta(hours=3) if 'DRONE' in k else dt.timedelta())
    return d.strftime('%H:%M:%S')
rows = []
for k, v in sorted(M.items(), key=lambda x: x[1].get('ctime') or ''):
    if not k.startswith(cam) or not k.upper().endswith('.MP4'): continue
    fid = k.replace('/', '__')[:-4]
    px = W/'proxies'/f'{fid}.mp4'
    if not px.exists(): continue
    rows.append((k, v, px))
th = 150; tw = 267
out = W/'overview'; out.mkdir(exist_ok=True)
for s in range(0, len(rows), per):
    chunk = rows[s:s+per]
    sheet = Image.new('RGB', (tw*3 + 360, th*len(chunk)), (20, 20, 20)); d = ImageDraw.Draw(sheet)
    for i, (k, v, px) in enumerate(chunk):
        for j, f in enumerate((0.15, 0.5, 0.85)):
            t = v['dur']*f
            r = subprocess.run([FFMPEG, '-hide_banner', '-nostdin', '-ss', f'{t:.2f}', '-i', str(px), '-frames:v', '1', '-vf', f'scale={tw}:{th}', '-f', 'image2pipe', '-vcodec', 'png', '-'], capture_output=True)
            try:
                import io; sheet.paste(Image.open(io.BytesIO(r.stdout)), (j*tw, i*th))
            except Exception: pass
        d.text((tw*3+10, i*th+20), k.split('/')[-1][:30], fill=(255, 255, 0), font=font)
        d.text((tw*3+10, i*th+55), f"{clock(k, v)}  {v['dur']:.0f}s", fill=(255, 255, 255), font=font)
    p = out/f"{cam.replace(' ', '')}_{s//per+1:02d}.jpg"; sheet.save(p, quality=80); print(p)
