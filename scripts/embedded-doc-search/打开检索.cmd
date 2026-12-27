@echo off
setlocal
py -3 -B -X utf8 "%~dp0search.py"
if errorlevel 1 pause
