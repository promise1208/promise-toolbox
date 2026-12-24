@echo off
setlocal DisableDelayedExpansion
"%~dp0..\src\serial-share\.venv\Scripts\python.exe" -B "%~dp0..\src\serial-share\start_serial_share.py" %*
exit /b %errorlevel%
