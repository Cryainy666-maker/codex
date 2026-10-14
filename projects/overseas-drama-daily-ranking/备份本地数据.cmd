@echo off
chcp 65001 >nul
cd /d "%~dp0"
if defined DRAMAPULSE_NODE (
  "%DRAMAPULSE_NODE%" scripts\data-backup.mjs backup
) else (
  node scripts\data-backup.mjs backup
)
pause
