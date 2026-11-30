@echo off
rem Astelemetria: confere o arquivo de sessao mais recente (ou o que voce arrastar para ca).
rem Precisa do Python instalado (python.org). Nao e obrigatorio para a Fase 1.
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (
  py -3 "%~dp0verificar_sessao.py" %*
) else (
  python "%~dp0verificar_sessao.py" %*
)
echo.
pause
