@echo off
rem Gera dist\OsTrolls-LoLRemoto.exe (o mesmo comando roda no GitHub Actions a cada versao).
cd /d "%~dp0"
python -m pip install --upgrade -r requirements.txt pyinstaller || exit /b 1
python -m PyInstaller --noconfirm --clean --onefile --windowed ^
  --name OsTrolls-LoLRemoto ^
  --icon ostrolls\web\icones\icone.ico ^
  --add-data "ostrolls\web;web" ^
  --collect-all webview ^
  --version-file versao.txt ^
  executar.pyw || exit /b 1
echo.
echo Pronto: dist\OsTrolls-LoLRemoto.exe
