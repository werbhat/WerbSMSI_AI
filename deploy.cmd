@echo off
rem WerbSMSI.AI - Developpe par @WerbHat
chcp 65001 >nul
cd /d "%~dp0"
rem Assistant de deploiement : lanceur local + page deploiement.html (docs/installation.md)
where py >nul 2>nul
if %ERRORLEVEL%==0 (py -3 outils\deploy_ui.py %*) else (python outils\deploy_ui.py %*)
set CODE=%ERRORLEVEL%
if "%~1"=="" pause
exit /b %CODE%
