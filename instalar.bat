@echo off
rem Astelemetria: instala o app no Assetto Corsa. De dois cliques neste arquivo.
setlocal
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0ferramentas\instalar.ps1" %*
echo.
pause
