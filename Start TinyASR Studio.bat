@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
set "STT_PORT=8765"

set "PY=python"
if exist ".\python\python.exe" set "PY=.\python\python.exe"

powershell -NoProfile -Command "try { $r = Invoke-WebRequest -Uri 'http://127.0.0.1:%STT_PORT%/api/health' -UseBasicParsing -TimeoutSec 1; if ($r.StatusCode -eq 200) { exit 0 } else { exit 1 } } catch { exit 1 }"
if not errorlevel 1 (
  start "" "http://127.0.0.1:%STT_PORT%/"
  exit /b 0
)

start "TinyASR Studio Server" /min "%PY%" ".\server.py"

powershell -NoProfile -Command "for ($i = 0; $i -lt 40; $i++) { try { $r = Invoke-WebRequest -Uri 'http://127.0.0.1:%STT_PORT%/api/health' -UseBasicParsing -TimeoutSec 1; if ($r.StatusCode -eq 200) { exit 0 } } catch { }; Start-Sleep -Milliseconds 300 }; exit 1"
if errorlevel 1 (
  echo.
  echo The local server did not start. Run this to see the error:
  echo   python .\server.py
  echo.
  pause
  exit /b 1
)

start "" "http://127.0.0.1:%STT_PORT%/"
exit /b 0
