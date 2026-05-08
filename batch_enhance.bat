@echo off
cd /d "%~dp0"
python "%~dp0batch_enhancing.py"
if errorlevel 1 pause
