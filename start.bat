@echo off
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (
  py -3 offline_server.py
  goto :eof
)
where python >nul 2>nul
if %errorlevel%==0 (
  python offline_server.py
  goto :eof
)
echo Python 3 was not found. Install Python 3.9 or newer and try again.
pause
exit /b 1
