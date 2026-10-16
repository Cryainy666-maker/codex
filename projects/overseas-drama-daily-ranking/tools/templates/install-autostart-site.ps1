# 安装「登录时自动启动网站」（可选）
param(
  [string]$TaskName = 'DramaPulseAutoStart'
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$runner = Join-Path $root 'tools\start-site-silent.cmd'
if (-not (Test-Path $runner)) { throw "未找到 $runner" }

$existing = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
if ($existing) { Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false }

$action = New-ScheduledTaskAction -Execute 'cmd.exe' -Argument ('/c "' + $runner + '"')
$trigger = New-ScheduledTaskTrigger -AtLogOn
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Days 3650)
Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Settings $settings `
  -Description 'DramaPulse 本地版：登录时自动启动网站服务（不弹浏览器）' | Out-Null

Write-Host ''
Write-Host '✅ 已安装「登录自动启动网站」' -ForegroundColor Green
Write-Host ("   任务名：{0}；登录后网站自动在后台运行，浏览器打开 http://127.0.0.1:5180 即可" -f $TaskName)
Write-Host ("   卸载：schtasks /delete /tn {0} /f" -f $TaskName)
Write-Host ''
