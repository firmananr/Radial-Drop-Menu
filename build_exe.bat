@echo off
REM Membuat dist\RadialDrop\RadialDrop.exe memakai PyInstaller.
cd /d "%~dp0"
call .venv\Scripts\activate.bat
pip install pyinstaller || exit /b 1
pyinstaller --noconfirm --clean --windowed --name RadialDrop ^
  --collect-all pymupdf --collect-all pdf2docx --collect-all pptx --collect-all docx ^
  --collect-all py7zr --collect-submodules send2trash ^
  main.py
echo.
echo Hasil: dist\RadialDrop\RadialDrop.exe
pause
