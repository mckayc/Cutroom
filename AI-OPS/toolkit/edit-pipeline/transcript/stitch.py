import json,subprocess,sys
d=sys.argv[1];K=json.load(open(f'{d}/keep.json'))
f=''.join(f'[0]atrim={a}:{b},asetpts=PTS-STARTPTS[a{i}];' for i,(a,b) in enumerate(K))
f+=''.join(f'[a{i}]' for i in range(len(K)))+f'concat=n={len(K)}:v=0:a=1[o]'
open('/tmp/fc.txt','w').write(f)
subprocess.run(['ffmpeg','-v','error','-y','-i',f'{d}/rv.wav','-filter_complex_script','/tmp/fc.txt','-map','[o]','-ar','16000','-ac','1',f'{d}/cut.wav'],check=True)
