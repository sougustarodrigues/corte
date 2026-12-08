@echo off
title Corte. - preparando
cd /d "%~dp0"
where py >nul 2>nul && (set PY=py -3) || (set PY=python)
if not exist ".venv\Scripts\pythonw.exe" (
  echo Primeira vez: preparando o Corte. (leva alguns minutos^)...
  %PY% -m venv .venv || (echo. & echo Instale o Python 3.10 ou mais novo em python.org e marque "Add python.exe to PATH". & pause & exit /b 1)
  ".venv\Scripts\python.exe" -m pip install --upgrade pip
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt || (echo Falhou a instalacao. & pause & exit /b 1)
)
start "" ".venv\Scripts\pythonw.exe" app\corte.pyw
