@echo off

echo start %time% > "D:\AI\AI-OPS\docs\guides\GPU Tests\imggen.log"

"C:\claude-gpu\venv\Scripts\python" -m pip install diffusers sentencepiece protobuf >> "D:\AI\AI-OPS\docs\guides\GPU Tests\imggen.log" 2>&1

call "D:\AI\AI-OPS\toolkit\gpu\run.bat" gen_bg.py --out "D:\AI\AI-OPS\docs\guides\GPU Tests\backgrounds" --n 2 >> "D:\AI\AI-OPS\docs\guides\GPU Tests\imggen.log" 2>&1

echo ALLDONE %time% >> "D:\AI\AI-OPS\docs\guides\GPU Tests\imggen.log"

