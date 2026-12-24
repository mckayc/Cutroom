@echo off

echo start %time% > "D:\AI\AI-OPS\docs\guides\GPU Tests\imggen2.log"

call "D:\AI\AI-OPS\toolkit\gpu\run.bat" gen_bg.py --out "D:\AI\AI-OPS\docs\guides\GPU Tests\backgrounds" --n 2 >> "D:\AI\AI-OPS\docs\guides\GPU Tests\imggen2.log" 2>&1

echo ALLDONE %time% >> "D:\AI\AI-OPS\docs\guides\GPU Tests\imggen2.log"

