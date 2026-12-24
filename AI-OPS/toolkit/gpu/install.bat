@echo off
set LOG="D:\AI\AI-OPS\toolkit\gpu\install.log"
echo start %time% > %LOG%
if not exist C:\claude-gpu mkdir C:\claude-gpu
py -3.12 -m venv C:\claude-gpu\venv >> %LOG% 2>&1
C:\claude-gpu\venv\Scripts\python -m pip install -U pip >> %LOG% 2>&1
C:\claude-gpu\venv\Scripts\python -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cu128 >> %LOG% 2>&1
echo torch-done %time% >> %LOG%
C:\claude-gpu\venv\Scripts\python -m pip install faster-whisper transformers timm einops kornia pillow opencv-python accelerate nvidia-cublas-cu12 nvidia-cudnn-cu12==9.* >> %LOG% 2>&1
echo ALLDONE %time% >> %LOG%
