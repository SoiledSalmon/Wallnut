@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  python -m venv .venv || goto failed
)
if not exist ".venv\wallnut-transactions-installed" (
  .venv\Scripts\python.exe -m pip install -r requirements.txt || goto failed
  echo ready > .venv\wallnut-transactions-installed
)
.venv\Scripts\python.exe dev.py %*
if errorlevel 1 goto failed
exit /b 0
:failed
echo Wallnut could not finish. See the message above.
if "%~1"=="" pause
exit /b 1
