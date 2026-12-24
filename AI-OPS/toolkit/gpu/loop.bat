@echo off
set L="D:\AI\AI-OPS\toolkit\gpu\loop.log"
echo ### Dash Cams >> %L%
py -3.14 "D:\AI\AI-OPS\toolkit\edit-pipeline\cut\refine_keep.py" "D:\0ngoing Projects Drive\Current Project Videos\2026-12-11 - Dash Cams\Delete\_claude" >> %L% 2>&1
call "D:\AI\AI-OPS\toolkit\gpu\run.bat" transcribe.py "D:\0ngoing Projects Drive\Current Project Videos\2026-12-11 - Dash Cams\Delete\_claude\cut2.wav" --out "D:\0ngoing Projects Drive\Current Project Videos\2026-12-11 - Dash Cams\Delete\_claude" >> %L% 2>&1
py -3.14 "D:\AI\AI-OPS\toolkit\edit-pipeline\cut\fix_leaks.py" "D:\0ngoing Projects Drive\Current Project Videos\2026-12-11 - Dash Cams\Delete\_claude" >> %L% 2>&1
call "D:\AI\AI-OPS\toolkit\gpu\run.bat" transcribe.py "D:\0ngoing Projects Drive\Current Project Videos\2026-12-11 - Dash Cams\Delete\_claude\cut2.wav" --out "D:\0ngoing Projects Drive\Current Project Videos\2026-12-11 - Dash Cams\Delete\_claude" >> %L% 2>&1
py -3.14 "D:\AI\AI-OPS\toolkit\edit-pipeline\cut\fix_leaks.py" "D:\0ngoing Projects Drive\Current Project Videos\2026-12-11 - Dash Cams\Delete\_claude" >> %L% 2>&1
call "D:\AI\AI-OPS\toolkit\gpu\run.bat" transcribe.py "D:\0ngoing Projects Drive\Current Project Videos\2026-12-11 - Dash Cams\Delete\_claude\cut2.wav" --out "D:\0ngoing Projects Drive\Current Project Videos\2026-12-11 - Dash Cams\Delete\_claude" >> %L% 2>&1
py -3.14 "D:\AI\AI-OPS\toolkit\edit-pipeline\cut\fix_leaks.py" "D:\0ngoing Projects Drive\Current Project Videos\2026-12-11 - Dash Cams\Delete\_claude" >> %L% 2>&1
call "D:\AI\AI-OPS\toolkit\gpu\run.bat" transcribe.py "D:\0ngoing Projects Drive\Current Project Videos\2026-12-11 - Dash Cams\Delete\_claude\cut2.wav" --out "D:\0ngoing Projects Drive\Current Project Videos\2026-12-11 - Dash Cams\Delete\_claude" >> %L% 2>&1
echo ### Air Dusters >> %L%
py -3.14 "D:\AI\AI-OPS\toolkit\edit-pipeline\cut\refine_keep.py" "D:\0ngoing Projects Drive\Current Project Videos\2026-12-11 - Air Dusters\Delete\_claude" >> %L% 2>&1
call "D:\AI\AI-OPS\toolkit\gpu\run.bat" transcribe.py "D:\0ngoing Projects Drive\Current Project Videos\2026-12-11 - Air Dusters\Delete\_claude\cut2.wav" --out "D:\0ngoing Projects Drive\Current Project Videos\2026-12-11 - Air Dusters\Delete\_claude" >> %L% 2>&1
py -3.14 "D:\AI\AI-OPS\toolkit\edit-pipeline\cut\fix_leaks.py" "D:\0ngoing Projects Drive\Current Project Videos\2026-12-11 - Air Dusters\Delete\_claude" >> %L% 2>&1
call "D:\AI\AI-OPS\toolkit\gpu\run.bat" transcribe.py "D:\0ngoing Projects Drive\Current Project Videos\2026-12-11 - Air Dusters\Delete\_claude\cut2.wav" --out "D:\0ngoing Projects Drive\Current Project Videos\2026-12-11 - Air Dusters\Delete\_claude" >> %L% 2>&1
py -3.14 "D:\AI\AI-OPS\toolkit\edit-pipeline\cut\fix_leaks.py" "D:\0ngoing Projects Drive\Current Project Videos\2026-12-11 - Air Dusters\Delete\_claude" >> %L% 2>&1
call "D:\AI\AI-OPS\toolkit\gpu\run.bat" transcribe.py "D:\0ngoing Projects Drive\Current Project Videos\2026-12-11 - Air Dusters\Delete\_claude\cut2.wav" --out "D:\0ngoing Projects Drive\Current Project Videos\2026-12-11 - Air Dusters\Delete\_claude" >> %L% 2>&1
py -3.14 "D:\AI\AI-OPS\toolkit\edit-pipeline\cut\fix_leaks.py" "D:\0ngoing Projects Drive\Current Project Videos\2026-12-11 - Air Dusters\Delete\_claude" >> %L% 2>&1
call "D:\AI\AI-OPS\toolkit\gpu\run.bat" transcribe.py "D:\0ngoing Projects Drive\Current Project Videos\2026-12-11 - Air Dusters\Delete\_claude\cut2.wav" --out "D:\0ngoing Projects Drive\Current Project Videos\2026-12-11 - Air Dusters\Delete\_claude" >> %L% 2>&1
echo ### Air Fryers >> %L%
py -3.14 "D:\AI\AI-OPS\toolkit\edit-pipeline\cut\refine_keep.py" "D:\0ngoing Projects Drive\Current Project Videos\2026-12-11 - Air Fryers\Delete\_claude" >> %L% 2>&1
call "D:\AI\AI-OPS\toolkit\gpu\run.bat" transcribe.py "D:\0ngoing Projects Drive\Current Project Videos\2026-12-11 - Air Fryers\Delete\_claude\cut2.wav" --out "D:\0ngoing Projects Drive\Current Project Videos\2026-12-11 - Air Fryers\Delete\_claude" >> %L% 2>&1
py -3.14 "D:\AI\AI-OPS\toolkit\edit-pipeline\cut\fix_leaks.py" "D:\0ngoing Projects Drive\Current Project Videos\2026-12-11 - Air Fryers\Delete\_claude" >> %L% 2>&1
call "D:\AI\AI-OPS\toolkit\gpu\run.bat" transcribe.py "D:\0ngoing Projects Drive\Current Project Videos\2026-12-11 - Air Fryers\Delete\_claude\cut2.wav" --out "D:\0ngoing Projects Drive\Current Project Videos\2026-12-11 - Air Fryers\Delete\_claude" >> %L% 2>&1
py -3.14 "D:\AI\AI-OPS\toolkit\edit-pipeline\cut\fix_leaks.py" "D:\0ngoing Projects Drive\Current Project Videos\2026-12-11 - Air Fryers\Delete\_claude" >> %L% 2>&1
call "D:\AI\AI-OPS\toolkit\gpu\run.bat" transcribe.py "D:\0ngoing Projects Drive\Current Project Videos\2026-12-11 - Air Fryers\Delete\_claude\cut2.wav" --out "D:\0ngoing Projects Drive\Current Project Videos\2026-12-11 - Air Fryers\Delete\_claude" >> %L% 2>&1
py -3.14 "D:\AI\AI-OPS\toolkit\edit-pipeline\cut\fix_leaks.py" "D:\0ngoing Projects Drive\Current Project Videos\2026-12-11 - Air Fryers\Delete\_claude" >> %L% 2>&1
call "D:\AI\AI-OPS\toolkit\gpu\run.bat" transcribe.py "D:\0ngoing Projects Drive\Current Project Videos\2026-12-11 - Air Fryers\Delete\_claude\cut2.wav" --out "D:\0ngoing Projects Drive\Current Project Videos\2026-12-11 - Air Fryers\Delete\_claude" >> %L% 2>&1
echo ### Jump Starters >> %L%
py -3.14 "D:\AI\AI-OPS\toolkit\edit-pipeline\cut\refine_keep.py" "D:\0ngoing Projects Drive\Current Project Videos\2026-12-11 - Jump Starters\Delete\_claude" >> %L% 2>&1
call "D:\AI\AI-OPS\toolkit\gpu\run.bat" transcribe.py "D:\0ngoing Projects Drive\Current Project Videos\2026-12-11 - Jump Starters\Delete\_claude\cut2.wav" --out "D:\0ngoing Projects Drive\Current Project Videos\2026-12-11 - Jump Starters\Delete\_claude" >> %L% 2>&1
py -3.14 "D:\AI\AI-OPS\toolkit\edit-pipeline\cut\fix_leaks.py" "D:\0ngoing Projects Drive\Current Project Videos\2026-12-11 - Jump Starters\Delete\_claude" >> %L% 2>&1
call "D:\AI\AI-OPS\toolkit\gpu\run.bat" transcribe.py "D:\0ngoing Projects Drive\Current Project Videos\2026-12-11 - Jump Starters\Delete\_claude\cut2.wav" --out "D:\0ngoing Projects Drive\Current Project Videos\2026-12-11 - Jump Starters\Delete\_claude" >> %L% 2>&1
py -3.14 "D:\AI\AI-OPS\toolkit\edit-pipeline\cut\fix_leaks.py" "D:\0ngoing Projects Drive\Current Project Videos\2026-12-11 - Jump Starters\Delete\_claude" >> %L% 2>&1
call "D:\AI\AI-OPS\toolkit\gpu\run.bat" transcribe.py "D:\0ngoing Projects Drive\Current Project Videos\2026-12-11 - Jump Starters\Delete\_claude\cut2.wav" --out "D:\0ngoing Projects Drive\Current Project Videos\2026-12-11 - Jump Starters\Delete\_claude" >> %L% 2>&1
py -3.14 "D:\AI\AI-OPS\toolkit\edit-pipeline\cut\fix_leaks.py" "D:\0ngoing Projects Drive\Current Project Videos\2026-12-11 - Jump Starters\Delete\_claude" >> %L% 2>&1
call "D:\AI\AI-OPS\toolkit\gpu\run.bat" transcribe.py "D:\0ngoing Projects Drive\Current Project Videos\2026-12-11 - Jump Starters\Delete\_claude\cut2.wav" --out "D:\0ngoing Projects Drive\Current Project Videos\2026-12-11 - Jump Starters\Delete\_claude" >> %L% 2>&1
echo ALLDONE >> %L%
