@echo off
setlocal
cd /d "%~dp0"
if exist "%USERPROFILE%\AppData\Local\Programs\Python\Python312\python.exe" (
  "%USERPROFILE%\AppData\Local\Programs\Python\Python312\python.exe" -B app.py
) else (
  where py >nul 2>nul
  if errorlevel 1 (python -B app.py) else (py -3 -B app.py)
)
if errorlevel 1 pause
