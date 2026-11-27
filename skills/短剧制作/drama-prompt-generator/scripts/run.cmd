@echo off
rem Windows launcher; argument forwarding is handled by PowerShell.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0run.ps1" %*
exit /b %ERRORLEVEL%
