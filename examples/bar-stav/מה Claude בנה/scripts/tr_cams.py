"""Transcribe camera audio (A and B cams) as their wavs appear; skips the ceremony files the recorder covers."""
import sys, time, json
from pathlib import Path
sys.path.insert(0, 'tools')
from transcribe import transcribe, compact
from common import MODEL_HE, save_json
from faster_whisper import WhisperModel
P = Path('projects/bar-stav/work'); T = P/'transcripts'
SKIP = {'A CAM__A_0213C544A260615_204224EJ_CANON', 'B CAM__PIC_0001', 'C CAM__MVI_9540'}
m = WhisperModel(str(MODEL_HE), device='cpu', compute_type='int8', cpu_threads=6)
idle = 0
while True:
    todo = [w for w in sorted((P/'audio').glob('*CAM__*.wav')) if w.stem not in SKIP and not (T/f'{w.stem}.json').exists() and time.time() - w.stat().st_mtime > 90]
    if not todo:
        if idle > 40: break
        idle += 1; time.sleep(30); continue
    idle = 0
    for w in todo:
        t = time.time()
        try:
            d = transcribe(m, w, 'he')
        except Exception as e:
            print('fail', w.stem, e, flush=True); d = {'segments': []}
        save_json(T/f'{w.stem}.json', d); (T/f'{w.stem}.txt').write_text(compact(w.stem, d), encoding='utf-8')
        print(w.stem, len(d.get('segments', [])), round(time.time()-t), flush=True)
