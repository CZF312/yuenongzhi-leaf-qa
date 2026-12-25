@echo off
cd /d "%~dp0"
py -3 -X utf8 -B server.py --open
if errorlevel 1 pause
