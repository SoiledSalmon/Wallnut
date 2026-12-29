@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  python -m venv .venv || goto failed
)
fc /b requirements.txt ".venv\wallnut-requirements.txt" >nul 2>&1
if errorlevel 1 (
  .venv\Scripts\python.exe -m pip install -r requirements.txt || goto failed
  copy /y requirements.txt ".venv\wallnut-requirements.txt" >nul || goto failed
)
.venv\Scripts\python.exe dev.py %*
if errorlevel 1 goto failed
exit /b 0
:failed
echo Wallnut could not finish. See the message above.
if "%~1"=="" pause
exit /b 1
