import sys,subprocess,numpy as np
sys.path.insert(0,'../../tools'); from common import FFMPEG
for f in sys.argv[1:]:
    r=subprocess.run([FFMPEG,'-nostdin','-i',f,'-ac','1','-ar','8000','-f','s16le','-'],capture_output=True)
    a=np.frombuffer(r.stdout,np.int16).astype(float)/32768
    w=8000*2; n=len(a)//w
    e=[20*np.log10(np.sqrt(np.mean(a[i*w:(i+1)*w]**2))+1e-9) for i in range(n)]
    print(f.split('/')[-1], f'{len(a)/8000:.1f}s')
    print(' '.join(f'{i*2}:{v:.0f}' for i,v in enumerate(e)))
