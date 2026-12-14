@echo off
setlocal
cd /d "%~dp0"
title JUWAIRIA Accessories Manager - Local
where python >nul 2>nul
if errorlevel 1 (
  echo Python 3.10+ is required. Install from https://www.python.org/downloads/ and enable Add Python to PATH.
  pause
  exit /b 1
)
if not exist .venv (
  echo Creating local Python environment...
  python -m venv .venv
  if errorlevel 1 goto error
)
call .venv\Scripts\activate.bat
python -m pip install -r requirements.txt
if errorlevel 1 goto error
if not exist .env (
  copy .env.example .env >nul
  echo.
  echo A local .env file was created. Enter your Supabase PostgreSQL URI,
  echo then set APP_PASSWORD and APP_SECRET_KEY. Save and close Notepad.
  notepad .env
  echo.
  echo After saving .env, double-click Start_App.bat again.
  pause
  exit /b 0
)
echo.
echo Starting local admin at http://127.0.0.1:5000
python app.py
if errorlevel 1 goto error
pause
exit /b 0
:error
echo.
echo Startup failed. Read the error above. Check Python and the .env settings.
pause
exit /b 1
