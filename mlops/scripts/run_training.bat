@echo off
setlocal
cd /d "%~dp0\..\.."
python -B mlops\scripts\train_all_lite.py
exit /b %ERRORLEVEL%
