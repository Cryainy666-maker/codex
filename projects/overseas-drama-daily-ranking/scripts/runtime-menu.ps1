param([ValidateSet('start','status','stop')][string]$Action = 'status')
$ErrorActionPreference = 'Stop'
try {
  $v12Root = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
  $v12Node = if ($env:DRAMAPULSE_NODE) { (Resolve-Path -LiteralPath $env:DRAMAPULSE_NODE).Path } else { (Get-Command node.exe -ErrorAction Stop).Source }
  $v12Data = if ($env:DRAMAPULSE_DATA_DIR) { if ([IO.Path]::IsPathRooted($env:DRAMAPULSE_DATA_DIR)) { [IO.Path]::GetFullPath($env:DRAMAPULSE_DATA_DIR) } else { [IO.Path]::GetFullPath((Join-Path $v12Root $env:DRAMAPULSE_DATA_DIR)) } } else { Join-Path $v12Root 'data' }
  $v12Port = if ($env:DRAMAPULSE_PORT) { $env:DRAMAPULSE_PORT } else { '5173' }
  $v12Manager = Join-Path $PSScriptRoot 'runtime-manager.mjs'
  $v12Arguments = @('--package-root', $v12Root, '--data-dir', $v12Data, '--port', $v12Port)
  $v12Lines = & $v12Node $v12Manager $Action @v12Arguments
  if ($LASTEXITCODE -ne 0) { $v12Lines | Write-Host; throw '操作未完成。请核对 Node.js 24、端口与数据目录，并查看上方错误。' }
  $v12Result = ($v12Lines -join [Environment]::NewLine) | ConvertFrom-Json
  if ($Action -eq 'start') {
    Write-Host ('后台服务：' + $v12Result.status)
    Write-Host ('访问地址：http://127.0.0.1:' + $v12Port + '/')
    Write-Host '关闭本窗口或 Codex 不会主动停止该独立进程。请用“停止后台.cmd”结束服务。'
    Write-Host '自动抓取仅在站内开启并选择平台后运行；电脑休眠、关机或断网时保留实际缺测。'
  } elseif ($Action -eq 'status') {
    Write-Host ('后台状态：' + $v12Result.status)
    if ($v12Result.identity) { Write-Host ('访问地址：http://127.0.0.1:' + $v12Result.identity.port + '/') }
  } else { Write-Host ('停止结果：' + $v12Result.status); Write-Host '成功历史已保留。' }
} catch { Write-Host $_.Exception.Message -ForegroundColor Red; exit 1 }
