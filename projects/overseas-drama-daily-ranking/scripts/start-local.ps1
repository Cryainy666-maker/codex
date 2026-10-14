$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
try {
  $taskNode = Get-Command node -ErrorAction Stop
  $taskNpm = Get-Command npm.cmd -ErrorAction Stop
  $taskMajor = [int]((& $taskNode.Source --version).TrimStart('v').Split('.')[0])
  if ($taskMajor -lt 24) { throw '请先安装 Node.js 24 或更新版本。' }
  $taskLockHash = (Get-FileHash -LiteralPath 'package-lock.json' -Algorithm SHA256).Hash
  $taskReadyPath = 'node_modules/.dramapulse-ready.json'
  $taskReady = $null
  if (Test-Path -LiteralPath $taskReadyPath) { try { $taskReady = Get-Content -LiteralPath $taskReadyPath -Raw | ConvertFrom-Json } catch {} }
  if ($taskReady.lock_hash -ne $taskLockHash -or -not (Test-Path -LiteralPath 'node_modules/vite/bin/vite.js') -or -not (Test-Path -LiteralPath 'node_modules/react/package.json')) {
    $env:npm_config_cache = Join-Path (Get-Location) '.sites-runtime/npm-cache'
    & $taskNpm.Source ci
    if ($LASTEXITCODE -ne 0) { throw '依赖安装未完成。窗口保留错误信息；再次启动会重新安装，不会把半成品当作成功。' }
    @{lock_hash=$taskLockHash; completed_at=(Get-Date).ToUniversalTime().ToString('o')} | ConvertTo-Json | Set-Content -LiteralPath $taskReadyPath -Encoding utf8
  }
  & $taskNpm.Source run build:local
  if ($LASTEXITCODE -ne 0) { throw '本地构建未完成。' }
  Write-Host '服务启动后，请在浏览器打开 http://127.0.0.1:5173。关闭本窗口即可停止。'
  & $taskNpm.Source run start:local
} catch { Write-Host $_.Exception.Message -ForegroundColor Red; Read-Host '按回车关闭' }
