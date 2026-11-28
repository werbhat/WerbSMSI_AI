@echo off
rem WerbSMSI.AI - Developpe par @WerbHat
chcp 65001 >nul
cd /d "%~dp0"
rem Installation et mise en service (docs/installation.md). Options : installer.cmd --help
where py >nul 2>nul
if %ERRORLEVEL%==0 (py -3 outils\installer.py %*) else (python outils\installer.py %*)
set CODE=%ERRORLEVEL%
if "%~1"=="" pause
exit /b %CODE%
