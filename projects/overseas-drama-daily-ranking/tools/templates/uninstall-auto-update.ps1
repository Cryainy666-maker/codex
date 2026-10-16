# 卸载「每日自动更新」计划任务
param(
  [string]$TaskName = 'DramaPulseAutoUpdate'
)
$ErrorActionPreference = 'Stop'
$t = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
if ($t) {
  Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
  Write-Host ("✅ 已卸载自动更新任务：{0}" -f $TaskName) -ForegroundColor Green
} else {
  Write-Host ("未找到任务 {0}（可能已卸载）" -f $TaskName) -ForegroundColor Yellow
}
Write-Host '已抓取的数据仍保留在 data 目录，不受影响。'
