@echo off

set PATH=C:\claude-gpu\venv\Lib\site-packages\nvidia\cublas\bin;C:\claude-gpu\venv\Lib\site-packages\nvidia\cudnn\bin;%PATH%

set HF_HOME=D:\AI\LLMs

echo start %time% > "D:\AI\AI-OPS\docs\guides\GPU Tests\gpu_tests.log"

"C:\claude-gpu\venv\Scripts\python" -u "D:\AI\AI-OPS\toolkit\gpu\cutout_test.py" "D:\AI\AI-OPS\docs\guides\GPU Tests\frames" "D:\AI\AI-OPS\docs\guides\GPU Tests" >> "D:\AI\AI-OPS\docs\guides\GPU Tests\gpu_tests.log" 2>&1

echo cutout-end %time% >> "D:\AI\AI-OPS\docs\guides\GPU Tests\gpu_tests.log"

"C:\claude-gpu\venv\Scripts\python" -u "D:\AI\AI-OPS\toolkit\gpu\whisper_test.py" "D:\0ngoing Projects Drive\Current Project Videos\2026-12-11 - Air Dusters\Delete\_claude\aud\r4.wav" "D:\AI\AI-OPS\docs\guides\GPU Tests" >> "D:\AI\AI-OPS\docs\guides\GPU Tests\gpu_tests.log" 2>&1

echo whisper-end %time% >> "D:\AI\AI-OPS\docs\guides\GPU Tests\gpu_tests.log"

