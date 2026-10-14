$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
try {
  $taskNode = Get-Command node -ErrorAction Stop
  $taskNpm = Get-Command npm.cmd -ErrorAction Stop
  $taskMajor = [int]((& $taskNode.Source --version).TrimStart('v').Split('.')[0])
  if ($taskMajor -lt 24) { throw '请先安装 Node.js 24 或更新版本。' }
  if (-not (Test-Path -LiteralPath 'node_modules/vinext')) { & $taskNpm.Source ci; if ($LASTEXITCODE -ne 0) { throw '依赖安装未完成。' } }
  & $taskNpm.Source run build:local
  if ($LASTEXITCODE -ne 0) { throw '本地构建未完成。' }
  Write-Host '服务启动后，请在浏览器打开 http://127.0.0.1:5173。关闭本窗口即可停止。'
  & $taskNpm.Source run start:local
} catch { Write-Host $_.Exception.Message -ForegroundColor Red; Read-Host '按回车关闭' }
