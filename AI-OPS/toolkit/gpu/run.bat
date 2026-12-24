@echo off
rem run.bat <script.py> [args...]  -- runs a GPU toolkit script in C:\claude-gpu\venv with CUDA DLLs and the model cache set.
set "V=C:\claude-gpu\venv"
set "PATH=%V%\Lib\site-packages\nvidia\cublas\bin;%V%\Lib\site-packages\nvidia\cudnn\bin;%PATH%"
set "HF_HOME=D:\AI\LLMs"
"%V%\Scripts\python" -u "%~dp0%~1" %2 %3 %4 %5 %6 %7 %8 %9
