@echo off
set G=%~dp0
"C:\claude-gpu\venv\Scripts\python" -m pip install -q ultralytics >> "%G%blur.log" 2>&1
call "%G%run.bat" privacy_blur.py "D:\0ngoing Projects Drive\Current Project Videos\2026-12-11 - Dash Cams\Delete\_claude\plan\blur_jobs.json" >> "%G%blur.log" 2>&1
