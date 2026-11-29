@echo off
rem WerbSMSI.AI - Developpe par @WerbHat
chcp 65001 >nul
cd /d "%~dp0"
rem Console de gestion : lanceur local + page console.html (docs/installation.md)
where py >nul 2>nul
if %ERRORLEVEL%==0 (py -3 outils\console.py %*) else (python outils\console.py %*)
set CODE=%ERRORLEVEL%
if "%~1"=="" pause
exit /b %CODE%
