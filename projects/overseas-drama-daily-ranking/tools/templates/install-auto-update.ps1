# 安装「每日自动更新」计划任务（在部署包内运行）
# 作用：每天定时自动抓取当天榜单并补齐原片入口，无需人工点击
param(
  [string]$Time = '22:30',
  [string]$TaskName = 'DramaPulseAutoUpdate'
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot          # 包根目录
$runner = Join-Path $root 'tools\unattended-update.cmd'
if (-not (Test-Path $runner)) { throw "未找到 $runner，请确认在完整解压的部署包内运行" }

if ($Time -notmatch '^\d{1,2}:\d{2}$') { throw "时间格式应为 HH:mm，例如 22:30" }

$existing = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
if ($existing) { Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false }

$action = New-ScheduledTaskAction -Execute 'cmd.exe' -Argument ('/c "' + $runner + '"')
$trigger = New-ScheduledTaskTrigger -Daily -At $Time
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -DontStopOnIdleEnd -ExecutionTimeLimit (New-TimeSpan -Minutes 30) -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Settings $settings `
  -Description 'DramaPulse 本地版：每天自动抓取榜单并补齐原片入口' | Out-Null

Write-Host ''
Write-Host '✅ 已安装每日自动更新任务' -ForegroundColor Green
Write-Host ("   任务名：{0}" -f $TaskName)
Write-Host ("   执行时间：每天 {0}（本机时间；源端当天榜通常在北京时间晚上发布，建议 22:00 之后）" -f $Time)
Write-Host ("   执行内容：{0}" -f $runner)
Write-Host ("   运行日志：{0}\data\logs\" -f $root)
Write-Host ''
Write-Host '常用操作：'
Write-Host ("   查看：schtasks /query /tn {0} /v /fo LIST" -f $TaskName)
Write-Host ("   立即跑一次：schtasks /run /tn {0}" -f $TaskName)
Write-Host ("   卸载：双击 UNINSTALL_AUTO_UPDATE.cmd（或 schtasks /delete /tn {0} /f）" -f $TaskName)
Write-Host ''
Write-Host '注意：安装后请勿移动或改名本文件夹，否则任务会找不到程序。' -ForegroundColor Yellow
