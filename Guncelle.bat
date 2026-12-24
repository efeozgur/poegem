@echo off
rem Oyun guncellemesi var mi bakar; varsa sorarak veriyi yeniler. Cift tikla calistir.
cd /d "%~dp0"
chcp 65001 >nul
python -I tools\guncelleme_kontrol.py
echo.
pause
