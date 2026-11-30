@echo off
rem Astelemetria: liga tudo. De dois cliques neste arquivo e deixe a janela aberta.
setlocal
cd /d "%~dp0"
title Astelemetria
echo.
echo === Astelemetria: ligando ===
echo.

rem 1) Python 3.10 ou mais novo
set "PYEXE="
where py >nul 2>nul && py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)" >nul 2>nul && set "PYEXE=py -3"
if not defined PYEXE where python >nul 2>nul && python -c "import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)" >nul 2>nul && set "PYEXE=python"
if not defined PYEXE goto sempython

rem 2) Python proprio do Astelemetria, na pasta .venv (so na primeira vez)
if exist ".venv\Scripts\python.exe" goto temvenv
echo Preparando o Python do Astelemetria. So na primeira vez, pode levar 1 minuto...
%PYEXE% -m venv .venv
if errorlevel 1 goto erro
:temvenv
".venv\Scripts\python.exe" -m pip install -q --disable-pip-version-check -r servidor\requirements.txt
if errorlevel 1 echo Aviso: nao consegui instalar o pacote do QR code. Sem internet? O servidor liga mesmo assim.

rem 3) Atualiza o app do jogo se o codigo mudou (so com o jogo fechado)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0ferramentas\instalar.ps1" -Atualizar

rem 4) Servidor (fica rodando nesta janela)
set "PYTHONPATH=%~dp0servidor"
".venv\Scripts\python.exe" -m astelemetria %*
echo.
echo O servidor desligou. Se foi erro, mande o arquivo logs\servidor.log que fica em
echo Documentos\Assetto Corsa\Astelemetria\logs para o Claude.
pause
exit /b 0

:sempython
echo NAO ACHEI O PYTHON 3.10 OU MAIS NOVO.
echo   1. Abra https://www.python.org/downloads/ e baixe o Python.
echo   2. Na primeira tela do instalador, MARQUE a opcao "Add python.exe to PATH".
echo   3. Termine a instalacao e de dois cliques no iniciar.bat de novo.
echo.
pause
exit /b 1

:erro
echo.
echo Deu erro preparando o Python. Tire um print desta janela e mande para o Claude.
pause
exit /b 1
