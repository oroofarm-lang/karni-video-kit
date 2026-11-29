import sys, subprocess, os
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, 'tools')
from common import media_files, stem_id, FFMPEG
proj = Path('projects/bar-stav'); base = proj/'raw'
files = list(reversed(media_files(base, kinds=('video','audio'))))
def job(f):
    fid = stem_id(f, base)
    proxy = proj/'work/proxies'/f'{fid}.mp4'; wav = proj/'work/audio'/f'{fid}.wav'
    if proxy.exists() or wav.exists(): return
    lock = proxy.with_suffix('.lock')
    try: fd = os.open(lock, os.O_CREAT|os.O_EXCL)
    except FileExistsError: return
    if f.suffix.lower() == '.wav':
        subprocess.run([FFMPEG,'-hide_banner','-nostdin','-y','-i',str(f),'-ac','1','-ar','16000',str(wav)],capture_output=True)
    else:
        tmp = proxy.with_name(proxy.stem+'.part.mp4'); wtmp = wav.with_name(wav.stem+'.part.wav')
        subprocess.run([FFMPEG,'-hide_banner','-nostdin','-y','-i',str(f),'-map','0:v:0','-vf','fps=30,scale=-2:720,format=yuv420p','-c:v','h264_videotoolbox','-b:v','4M','-map','0:a:0?','-c:a','aac','-b:a','128k',str(tmp)],capture_output=True)
        subprocess.run([FFMPEG,'-hide_banner','-nostdin','-y','-i',str(f),'-map','0:a:0','-ac','1','-ar','16000',str(wtmp)],capture_output=True)
        tmp.rename(proxy)
        if wtmp.exists(): wtmp.rename(wav)
    print('done', fid, flush=True)
with ThreadPoolExecutor(4) as ex: list(ex.map(job, files))
