@echo off
rem 静默更新（供计划任务调用）：抓当天榜单 + 补齐原片入口，输出写入 data\logs\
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
set "STAMP="
for /f %%i in ('"%NODEEXE%" -e "process.stdout.write(new Date().toISOString().slice(0,10))"') do set "STAMP=%%i"
if "%STAMP%"=="" set "STAMP=unknown"
"%NODEEXE%" tools\update-data-and-links.mjs >> "data\logs\update-%STAMP%.log" 2>&1
exit /b %ERRORLEVEL%
