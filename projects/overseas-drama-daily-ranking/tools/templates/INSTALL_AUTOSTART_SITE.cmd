@echo off
rem 安装「登录时自动启动网站」（可选）
chcp 65001 >nul
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\install-autostart-site.ps1"
echo.
pause
