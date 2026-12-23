@echo off
REM Jalankan dengan console (untuk debugging). Untuk tanpa console: run_silent.bat
cd /d "%~dp0"
call .venv\Scripts\activate.bat
python main.py
