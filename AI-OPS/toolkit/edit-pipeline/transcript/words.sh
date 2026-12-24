# words.sh file start dur
ffmpeg -v error -y -ss $2 -t $3 -i "$1.wav" /tmp/ww.wav
/root/whisper.cpp/build/bin/whisper-cli -m /root/models/ggml-base.en.bin -t 2 -np -ml 1 -f /tmp/ww.wav 2>/dev/null | python3 -c "
import sys,re
off=float('$2')
for l in sys.stdin:
  m=re.match(r'\[(\d+):(\d+):([\d.]+) --> (\d+):(\d+):([\d.]+)\]\s*(.*)',l)
  if m and m.group(7).strip():
    a=int(m.group(1))*3600+int(m.group(2))*60+float(m.group(3))+off
    print(f'{a:.2f} {m.group(7).strip()}',end=' | ')
print()"
