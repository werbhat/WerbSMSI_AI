@echo off
rem WerbSMSI.AI - Developpe par @WerbHat
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (echo Kit non installe : lancer install.cmd & pause & exit /b 1)
.venv\Scripts\python.exe outils\service.py status %*
set CODE=%ERRORLEVEL%
if "%~1"=="" pause
exit /b %CODE%
