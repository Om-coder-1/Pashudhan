@echo off
setlocal
cd /d "%~dp0"
title Pashudhan local server
if exist .venv\Scripts\python.exe goto ready
where py >nul 2>&1
if errorlevel 1 (
  python -m venv .venv
) else (
  py -3 -m venv .venv
)
if errorlevel 1 goto fail
:ready
set "PY=.venv\Scripts\python.exe"
"%PY%" -m pip install -r requirements.txt
if errorlevel 1 goto fail
"%PY%" manage.py migrate
if errorlevel 1 goto fail
"%PY%" manage.py check
if errorlevel 1 goto fail
"%PY%" manage.py shell -c "from shop.models import User;import sys;sys.exit(0 if User.objects.exists() else 1)"
if not errorlevel 1 goto launch
echo.
echo [1] Local demo with sample products and four random passwords
echo [2] Blank marketplace with your own administrator
choice /C 12 /N /M "Select 1 or 2: "
if errorlevel 2 goto admin
"%PY%" manage.py demo
if errorlevel 1 goto fail
echo Copy the passwords above now. They are shown only once.
pause
goto launch
:admin
"%PY%" manage.py bootstrap_admin
if errorlevel 1 goto fail
:launch
echo.
echo Open http://127.0.0.1:8000/ in your browser.
echo Keep this window open. Local email codes appear here by default.
"%PY%" manage.py runserver 127.0.0.1:8000 --noreload
goto end
:fail
echo Setup failed. Check the error above, your internet access and Python installation.
:end
pause
