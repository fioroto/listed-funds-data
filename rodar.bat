@echo off
rem Cadastro de fundos listados.
rem   rodar.bat            gera as planilhas e o relatorio em saidas\
rem   rodar.bat conferir   testa configuracao, credenciais, proxy e o alcance de cada fonte
setlocal
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
where python >nul 2>nul
if errorlevel 1 (set PY=py -3) else (set PY=python)
if "%~1"=="" (
    %PY% -m cadastro_listados rodar
) else (
    %PY% -m cadastro_listados %*
)
set SAIDA=%ERRORLEVEL%
rem Com duplo clique a janela fecharia antes de dar para ler o resumo.
if "%~1"=="" pause
exit /b %SAIDA%
