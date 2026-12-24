# tags_to_mov.py <dir> [<dir>...] : png -> 20 s PNG-in-MOV (alpha) so Resolve can set any length up to 20 s
import sys,os,subprocess,glob
for D in sys.argv[1:]:
    for f in sorted(glob.glob(os.path.join(D,'*.png'))):
        o=f[:-4]+'.mov'; t=17 if 'sensor' in f else 20
        ok=False
        if os.path.exists(o):
            try: ok=float(subprocess.run(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',o],capture_output=True,text=True).stdout)>=t-0.1
            except Exception: ok=False
        if not ok:
            subprocess.run(['ffmpeg','-v','error','-y','-loop','1','-framerate','30','-t',str(t),'-i',f,'-c:v','png','-pix_fmt','rgba',o])
            print('made',o,flush=True)
print('ALLDONE',flush=True)
