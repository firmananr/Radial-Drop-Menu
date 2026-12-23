@echo off
REM Membuat virtualenv dan memasang dependensi Python.
cd /d "%~dp0"
where py >nul 2>nul || (echo Python launcher "py" tidak ditemukan. Install Python 3.10+ dari python.org ^(centang "Add to PATH"^). & pause & exit /b 1)
if not exist .venv ( py -3 -m venv .venv || (echo Gagal membuat venv & pause & exit /b 1) )
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt || (echo Gagal install dependensi & pause & exit /b 1)
echo.
echo Selesai. Jalankan dengan run.bat
pause
