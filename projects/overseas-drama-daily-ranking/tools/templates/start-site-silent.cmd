@echo off
rem 静默启动网站（供登录自启任务调用，不打开浏览器窗口）
chcp 65001 >nul
cd /d "%~dp0.."
set DRAMAPULSE_PORT=5180
set DRAMAPULSE_DATA_DIR=%~dp0..\data
set "NODEEXE=%~dp0..\runtime\node.exe"
if exist "%NODEEXE%" goto hasnode
set "NODEEXE=node"
where node >nul 2>nul || exit /b 3
:hasnode
if not exist "data\logs" mkdir "data\logs"
"%NODEEXE%" scripts\local-server.mjs >> "data\logs\server.log" 2>&1
