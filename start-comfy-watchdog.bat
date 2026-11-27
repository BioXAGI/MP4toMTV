@echo off
rem Keeps the GPU ComfyUI (port 8000) alive during long unattended Studio runs. Close this window to stop watching.
cd /d C:\Users\difen\MP4MTV
set PYTHONUTF8=1
title ComfyUI watchdog
python work\comfy-watchdog.py
pause
