@echo off
chcp 65001 >nul
cd /d "%~dp0"
if defined DRAMAPULSE_NODE (
  "%DRAMAPULSE_NODE%" scripts\start-runtime.mjs
) else (
  node scripts\start-runtime.mjs
)
if errorlevel 1 echo 启动未完成，请确认已安装 Node.js 24，并查看上方信息。
pause
