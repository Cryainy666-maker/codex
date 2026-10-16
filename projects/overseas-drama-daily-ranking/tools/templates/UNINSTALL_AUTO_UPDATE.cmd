@echo off
rem 卸载「每日自动更新」
chcp 65001 >nul
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\uninstall-auto-update.ps1"
echo.
pause
