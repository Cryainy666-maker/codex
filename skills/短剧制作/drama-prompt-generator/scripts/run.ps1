# 解释器发现 + 运行包装器（Windows PowerShell）
# 用法：
#   .\run.ps1 doctor
#   .\run.ps1 prompt_workflow.py check --project <p> --stage draft
# 约定：找不到 >=3.9 的解释器时输出 MISSING 并 exit 3；不写 __pycache__（-B）。
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$argv = @($args | ForEach-Object { [string]$_ })
if ($argv.Count -eq 0) { $argv = @('doctor') }

$candidates = New-Object System.Collections.Generic.List[string]
foreach ($name in @('python3', 'python', 'py')) {
    $cmd = Get-Command $name -ErrorAction SilentlyContinue
    if ($cmd) { $candidates.Add($cmd.Source) }
}
foreach ($pattern in @(
        (Join-Path $env:APPDATA 'uv\python\cpython-*\python.exe'),
        (Join-Path $env:USERPROFILE '.local\share\uv\python\*\python3.exe'))) {
    Get-ChildItem -Path $pattern -ErrorAction SilentlyContinue |
        Sort-Object FullName |
        ForEach-Object { $candidates.Add($_.FullName) }
}

foreach ($exe in $candidates) {
    try {
        & $exe -c "import sys;sys.exit(0 if sys.version_info>=(3,9) else 1)" 2>$null
        if ($LASTEXITCODE -ne 0) { continue }
    } catch { continue }

    if ($argv[0] -eq 'doctor') {
        & $exe -B -X utf8 (Join-Path $here 'doctor.py')
        exit $LASTEXITCODE
    }
    $script = Join-Path $here $argv[0]
    if (-not (Test-Path $script)) {
        Write-Output ("{`"status`":`"MISSING`",`"detail`":`"script not found: " + $argv[0] + "`"}")
        exit 2
    }
    $rest = @()
    if ($argv.Count -gt 1) { $rest = $argv[1..($argv.Count - 1)] }
    & $exe -B -X utf8 $script @rest
    exit $LASTEXITCODE
}

Write-Output '{"status":"MISSING","detail":"no python >=3.9 found; install uv or python 3.9+"}'
exit 3
