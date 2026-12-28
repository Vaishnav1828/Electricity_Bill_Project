@echo off
rem Double-click this file to start Bill Ahead. The first start takes a minute or two.
setlocal
title Bill Ahead
cd /d "%~dp0"

set "PY="
py -3 -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>&1 && set "PY=py -3"
if not defined PY python -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>&1 && set "PY=python"
if not defined PY goto nopython

if not exist ".venv\Scripts\python.exe" (
  echo Setting up Bill Ahead for the first time...
  %PY% -m venv .venv || goto failed
)
fc /b requirements.txt .venv\installed.txt >nul 2>&1
if errorlevel 1 (
  echo Installing what the app needs. This takes a minute...
  .venv\Scripts\python.exe -m pip install --quiet --disable-pip-version-check -r requirements.txt || goto failed
  copy /y requirements.txt .venv\installed.txt >nul
)

.venv\Scripts\python.exe app.py %*
if errorlevel 1 goto failed
exit /b 0

:nopython
echo.
echo Bill Ahead needs Python 3.10 or newer, which isn't on this computer yet.
echo Get it from https://www.python.org/downloads/ and tick "Add python.exe to PATH".
echo Then double-click start.bat again.
pause
exit /b 1

:failed
echo.
echo Bill Ahead couldn't start. The lines above say why.
pause
exit /b 1
