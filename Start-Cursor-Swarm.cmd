@echo off
setlocal
set "PYTHONUTF8=1"
set "PY=%~dp0.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=python"
"%PY%" "%~dp0sci-vector\scripts\sci_vector.py" swarm %*
if errorlevel 1 (
  echo Sci Vector could not finish. Check the message above.
  if "%~1"=="" pause
  exit /b 1
)
