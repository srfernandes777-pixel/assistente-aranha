@echo off
chcp 65001 >nul
setlocal
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
cd /d "%~dp0"
title Assistente Aranha - gerando o instalador

echo.
echo  === 1/6  Instalando/atualizando as bibliotecas ===
python -m pip install -q -r requirements.txt || goto :erro

echo.
echo  === 2/6  Rodando os testes ===
python -m pytest -q || goto :erro

echo.
echo  === 3/6  Preparando licenca, creditos e versao ===
python preparar_lancamento.py %1 || goto :erro
for /f "delims=" %%v in ('python -c "import aranha_info as i; print(i.VERSAO)"') do set VERSAO=%%v

echo.
echo  === 4/6  Gerando o programa (PyInstaller) ===
python -m PyInstaller AssistenteAranha.spec --noconfirm --clean || goto :erro
dist\AssistenteAranha\aranha.exe --versao || goto :erro

echo.
echo  === 5/6  Gerando o instalador (Inno Setup) ===
if not exist instalador mkdir instalador
set ISCC=
if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
if defined ISCC (
    "%ISCC%" /Q instalador.iss || goto :erro
) else (
    echo  [aviso] Inno Setup 6 nao encontrado: pulei o instalador.
    echo          Baixe em https://jrsoftware.org/isdl.php e rode este arquivo de novo.
)
powershell -NoProfile -Command "Compress-Archive -Force -Path 'dist\AssistenteAranha\*' -DestinationPath 'instalador\AssistenteAranha-Portatil.zip'" || goto :erro

echo.
echo  === 6/6  SHA-256 e pagina de download ===
powershell -NoProfile -Command "Get-ChildItem instalador -File -Include *.exe,*.zip -Recurse | Get-FileHash -Algorithm SHA256 | ForEach-Object { '{0}  {1}' -f $_.Hash.ToLower(), (Split-Path $_.Path -Leaf) } | Set-Content -Encoding utf8 instalador\SHA256.txt"
type instalador\SHA256.txt
python montar_pagina.py || goto :erro

echo.
echo  Pronto! Arquivos gerados na pasta "instalador":
dir /b instalador
echo.
pause
exit /b 0

:erro
echo.
echo  *** Parou por causa de um erro acima. Nada foi publicado. ***
pause
exit /b 1
