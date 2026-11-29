"""One frame from the middle of every shot of a draft, labelled: a quick check of framing and text."""
import io, json, subprocess, sys
from PIL import Image, ImageDraw, ImageFont
sys.path.insert(0, '../../tools'); from common import FFMPEG
name = sys.argv[1]; W = int(sys.argv[2]) if len(sys.argv) > 2 else 200
tl = json.load(open(f'out/{name}.timeline.json'))['timeline']
ims = []
for i, s in enumerate(tl):
    t = (s['start'] + s['end']) / 2
    r = subprocess.run([FFMPEG, '-nostdin', '-ss', f'{t:.2f}', '-i', f'out/{name}_draft.mp4', '-frames:v', '1',
                        '-vf', f'scale={W}:-2', '-f', 'image2pipe', '-vcodec', 'png', '-'], capture_output=True)
    ims.append((i + 1, t, Image.open(io.BytesIO(r.stdout)).convert('RGB')))
cols = 8; h = ims[0][2].height
rows = (len(ims) + cols - 1) // cols
sheet = Image.new('RGB', (cols * (W + 4), rows * (h + 4)), (20, 20, 20)); d = ImageDraw.Draw(sheet)
f = ImageFont.truetype('/System/Library/Fonts/Supplemental/Arial Bold.ttf', 20)
for k, (n, t, im) in enumerate(ims):
    x, y = (k % cols) * (W + 4), (k // cols) * (h + 4)
    sheet.paste(im, (x, y)); d.text((x + 4, y + 4), f'{n} {t:.1f}', fill='yellow', font=f, stroke_width=2, stroke_fill='black')
sheet.save(f'work/qa/{name}_cuts.jpg', quality=80); print(f'work/qa/{name}_cuts.jpg')
