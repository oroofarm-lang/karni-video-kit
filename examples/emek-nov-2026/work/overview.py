import json,subprocess,sys,tempfile
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
sys.path.insert(0,'../../tools')
from common import FFMPEG
import av
P=Path('work/proxies'); out=Path('work/overview')
files=sorted(P.glob('*.mp4'))
N=6; TH=200; ROWS=10
font=ImageFont.truetype('/System/Library/Fonts/Supplemental/Arial.ttf',22)
rows=[]
for f in files:
    with av.open(str(f)) as c: d=float(c.duration/av.time_base)
    ims=[]
    for k in range(N):
        t=d*(k+0.5)/N
        r=subprocess.run([FFMPEG,'-nostdin','-ss',f'{t:.2f}','-i',str(f),'-frames:v','1','-vf',f'scale=-2:{TH}','-f','image2pipe','-vcodec','png','-'],capture_output=True)
        import io; ims.append((t,Image.open(io.BytesIO(r.stdout)).convert('RGB')))
    rows.append((f.stem,d,ims))
for i in range(0,len(rows),ROWS):
    chunk=rows[i:i+ROWS]
    W=max(260+sum(im.width+6 for _,im in r[2]) for r in chunk)
    sheet=Image.new('RGB',(W,len(chunk)*(TH+8)),(20,20,20)); dr=ImageDraw.Draw(sheet)
    for j,(name,d,ims) in enumerate(chunk):
        y=j*(TH+8); dr.text((6,y+60),name.replace('A_0098D410A251229_1855221N_CANON','CANON_D410'),fill='yellow',font=font); dr.text((6,y+95),f'{d:.1f}s',fill='white',font=font)
        x=260
        for t,im in ims:
            sheet.paste(im,(x,y)); dr.text((x+4,y+4),f'{t:.1f}',fill='yellow',font=font); x+=im.width+6
    p=out/f'ov_{i//ROWS+1}.jpg'; sheet.save(p,quality=80); print(p,sheet.size)
