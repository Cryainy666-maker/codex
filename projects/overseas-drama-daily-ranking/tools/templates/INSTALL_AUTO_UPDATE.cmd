@echo off
rem 安装「每日自动更新」：默认每天 22:30 自动抓榜单并补齐原片入口
chcp 65001 >nul
cd /d "%~dp0"
set "PS=powershell -NoProfile -ExecutionPolicy Bypass -File"
set "TIME=%~1"
if "%TIME%"=="" set "TIME=22:30"
echo 正在安装每日自动更新任务（时间：%TIME%）...
%PS% "%~dp0tools\install-auto-update.ps1" -Time "%TIME%"
echo.
pause
