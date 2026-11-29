import sys, time
from pathlib import Path
sys.path.insert(0,'tools')
from transcribe import transcribe, compact
from common import MODEL_HE, save_json
from faster_whisper import WhisperModel
P=Path('projects/bar-stav/work'); T=P/'transcripts'; T.mkdir(exist_ok=True)
m=WhisperModel(str(MODEL_HE),device='cpu',compute_type='int8',cpu_threads=8)
for fid in ['260615_001','260615_002','260615_003']:
    if (T/f'{fid}.json').exists(): continue
    t=time.time(); d=transcribe(m,P/'audio'/f'{fid}.wav','he'); save_json(T/f'{fid}.json',d); (T/f'{fid}.txt').write_text(compact(fid,d),encoding='utf-8'); print(fid,round(time.time()-t),flush=True)
