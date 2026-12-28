@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"

if "%~1"=="" (
  echo.
  echo Portable speech-to-text - TinyASR (37 packs, 75 languages, CPU or CUDA)
  echo.
  echo Drag and drop audio or video files onto this Transcribe.bat
  echo or run: Transcribe.bat "C:\path\to\file.mp4"
  echo.
  echo Results are written next to each source file as .txt and .srt
  echo Run Transcribe.bat --help for all options.
  echo.
  echo For the full waveform/translation UI, run Start TinyASR Studio.bat
  echo.
  pause
  exit /b 1
)

set "PY=python"
if exist ".\python\python.exe" set "PY=.\python\python.exe"
"%PY%" ".\transcribe.py" %*
set "RC=%ERRORLEVEL%"
echo.
pause
exit /b %RC%
