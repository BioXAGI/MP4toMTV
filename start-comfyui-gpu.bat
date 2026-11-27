@echo off
rem Start the GPU ComfyUI used by Video Studio (port 8000). Do NOT use the "ComfyUI" desktop shortcut: it is a separate CPU-only install.
cd /d C:\Users\difen\MP4MTV
set PYTHONUTF8=1
python work\start-comfyui-gpu.py --wait
timeout /t 10
