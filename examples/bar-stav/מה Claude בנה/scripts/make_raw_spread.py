"""Raw spread sequence: every raw file on the timeline at its recording time, one camera per track."""
import json, sys, datetime as dt
from pathlib import Path
M = json.load(open('projects/bar-stav/plans/bar_media.json'))
def t0(k, v):
    c = v.get('ctime') or ''
    if k.endswith('.WAV'):
        h, m, s = map(int, c.split(':')); return h*3600+m*60+s
    c = c.split(';')[0]
    d = dt.datetime.fromisoformat(c.replace('Z', ''))
    sec = d.hour*3600+d.minute*60+d.second
    if 'DRONE' in k: sec += 3*3600          # DJI writes real UTC; Israel summer = UTC+3
    return sec
items = {k: (t0(k, v), v['dur']) for k, v in M.items() if v.get('dur') and (k.endswith(('.MP4', '.WAV')))}
start = min(s for s, d in items.values()) - 10
lanes = {'A CAM': 0, 'B CAM': 1, 'C CAM': 2, 'DRONE': 3}
V = [[] for _ in lanes]; A = [[] for _ in range(len(lanes) + 1)]
markers = []
last_end = {}
for k, (s, d) in sorted(items.items(), key=lambda x: x[1][0]):
    at = s - start
    if k.endswith('.WAV'):
        A[4].append({'src': f'raw/{k}', 'in': 0, 'out': d, 'at': at, 'name': 'ZOOM ' + k}); continue
    cam = k.split('/')[0]; L = lanes[cam]
    at = max(at, last_end.get(cam, 0))   # never overlap on the same track
    last_end[cam] = at + d
    V[L].append({'src': f'raw/{k}', 'in': 0, 'out': d, 'at': at, 'name': k.split('/')[-1]})
    if cam != 'DRONE':
        A[L].append({'src': f'raw/{k}', 'in': 0, 'out': d, 'at': at, 'name': k.split('/')[-1], 'level': -6})
for h in range(14, 25):
    t = h*3600 - start
    if t > 0: markers.append({'t': t, 'name': f'{h:02d}:00', 'comment': 'שעת צילום'})
end = max(i['at'] + i['out'] for tr in V for i in tr)
film = 'raw/סרט חתונה בר וסתיו - סופי הסופיים.mp4'
V[3].append({'src': film, 'in': 0, 'out': 281.5, 'at': end + 60, 'name': 'סרט הזוג (מיקום לא ידוע)'})
seq = {'name': '5 - גלם פרוש לפי שעה', 'w': 3840, 'h': 2160, 'video': V, 'audio': A, 'markers': markers}
json.dump(seq, open('projects/bar-stav/plans/seq_raw.json', 'w'), ensure_ascii=False, indent=1)
print('start', str(dt.timedelta(seconds=start)), 'len', round(end/3600, 2), 'h', [len(t) for t in V], [len(t) for t in A])
