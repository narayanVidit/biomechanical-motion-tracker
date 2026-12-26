@echo off
python "%~dp0record.py" %*
if errorlevel 1 pause
