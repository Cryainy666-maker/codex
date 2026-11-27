param(
    [string]$ProjectRoot = '',
    [string]$ConfigPath = ''
)

$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$skillRoot = Split-Path -Parent $here

if (-not $ConfigPath -and $ProjectRoot) {
    $ConfigPath = Join-Path (Resolve-Path -LiteralPath $ProjectRoot) 'novel-video.config.json'
}
if (-not $ConfigPath -and $env:NOVEL_VIDEO_CONFIG) {
    $ConfigPath = $env:NOVEL_VIDEO_CONFIG
}

$previousEnvironment = @{}
foreach ($name in @('NOVEL_VIDEO_CONFIG', 'NOVEL_VIDEO_SKILLS_ROOT', 'R3_SKILLS_ROOT', 'NOVEL_VIDEO_FFMPEG', 'NOVEL_VIDEO_FFPROBE')) {
    $previousEnvironment[$name] = [Environment]::GetEnvironmentVariable($name)
}
$testRoot = $null
$pushed = $false
$exitCode = 1
try {
    $config = $null
    $dependencyRoot = $null
    if ($ConfigPath) {
        $ConfigPath = (Resolve-Path -LiteralPath $ConfigPath).Path
        $config = Get-Content -LiteralPath $ConfigPath -Raw | ConvertFrom-Json
        if ($config.skills_root) {
            $skillsPath = [string]$config.skills_root
            if (-not [IO.Path]::IsPathRooted($skillsPath)) { $skillsPath = Join-Path (Split-Path -Parent $ConfigPath) $skillsPath }
            if (Test-Path -LiteralPath $skillsPath) { $dependencyRoot = (Resolve-Path -LiteralPath $skillsPath).Path }
        }
        foreach ($name in @('ffmpeg', 'ffprobe')) {
            $envName = 'NOVEL_VIDEO_' + $name.ToUpperInvariant()
            if (-not [Environment]::GetEnvironmentVariable($envName)) {
                $configured = [string]$config.tools.$name
                if ($configured) {
                    $toolPath = if ([IO.Path]::IsPathRooted($configured)) { $configured } else { Join-Path (Split-Path -Parent $ConfigPath) $configured }
                    if (Test-Path -LiteralPath $toolPath) {
                        [Environment]::SetEnvironmentVariable($envName, (Resolve-Path -LiteralPath $toolPath).Path, 'Process')
                    }
                }
            }
        }
    }
    if (-not $dependencyRoot -and $env:NOVEL_VIDEO_SKILLS_ROOT -and (Test-Path -LiteralPath $env:NOVEL_VIDEO_SKILLS_ROOT)) {
        $dependencyRoot = (Resolve-Path -LiteralPath $env:NOVEL_VIDEO_SKILLS_ROOT).Path
    }
    if (-not $dependencyRoot) {
        $codexHome = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $env:USERPROFILE '.codex' }
        $defaultSkills = Join-Path $codexHome 'skills'
        if (Test-Path -LiteralPath $defaultSkills) { $dependencyRoot = (Resolve-Path -LiteralPath $defaultSkills).Path }
    }

    $python = $null
    if ($config -and $config.tools.python) {
        $configured = [string]$config.tools.python
        $python = if ([IO.Path]::IsPathRooted($configured)) { $configured } else { Join-Path (Split-Path -Parent $ConfigPath) $configured }
        if (-not (Test-Path -LiteralPath $python)) { $python = $null }
    }
    if (-not $python) {
        $command = Get-Command python -ErrorAction SilentlyContinue
        if ($command) { $python = $command.Source }
    }
    if (-not $python) {
        $command = Get-Command py -ErrorAction SilentlyContinue
        if ($command) { $python = $command.Source }
    }
    if (-not $python) {
        throw 'No Python 3.9+ interpreter found. Pass -ProjectRoot with a valid novel-video.config.json or set Python on PATH.'
    }

    $testRoot = Join-Path ([IO.Path]::GetTempPath()) ('drama-prompt-generator-tests-' + [guid]::NewGuid().ToString('N'))
    $overlay = Join-Path $testRoot '.agents/skills'
    New-Item -ItemType Directory -Path $overlay -Force | Out-Null
    Copy-Item -LiteralPath $skillRoot -Destination (Join-Path $overlay 'drama-prompt-generator') -Recurse -Force
    if ($dependencyRoot) {
        foreach ($dependency in Get-ChildItem -LiteralPath $dependencyRoot -Directory) {
            if ($dependency.Name -eq 'drama-prompt-generator') { continue }
            $target = Join-Path $overlay $dependency.Name
            New-Item -ItemType Junction -Path $target -Target $dependency.FullName | Out-Null
        }
    }
    $testConfigPath = Join-Path $testRoot 'novel-video.config.json'
    $testConfig = @{schema_version=1; project_root='.'; skills_root='.agents/skills'; temp_root='temp'; cache_root='cache'; tools=@{
        python=$python; ffmpeg=[Environment]::GetEnvironmentVariable('NOVEL_VIDEO_FFMPEG'); ffprobe=[Environment]::GetEnvironmentVariable('NOVEL_VIDEO_FFPROBE')
    }}
    [IO.File]::WriteAllText($testConfigPath, ($testConfig | ConvertTo-Json -Depth 3), [Text.UTF8Encoding]::new($false))
    [Environment]::SetEnvironmentVariable('NOVEL_VIDEO_CONFIG', $testConfigPath, 'Process')
    [Environment]::SetEnvironmentVariable('NOVEL_VIDEO_SKILLS_ROOT', $overlay, 'Process')
    [Environment]::SetEnvironmentVariable('R3_SKILLS_ROOT', $overlay, 'Process')
        Push-Location -LiteralPath $testRoot
        $pushed = $true
        & $python -B -X utf8 -m unittest discover -s (Join-Path $overlay 'drama-prompt-generator/tests') -p 'test*.py'
        $exitCode = $LASTEXITCODE
}
finally {
    if ($pushed) { Pop-Location }
    foreach ($name in $previousEnvironment.Keys) {
        if ($null -eq $previousEnvironment[$name]) {
            Remove-Item -LiteralPath ('Env:' + $name) -ErrorAction SilentlyContinue
        } else {
            [Environment]::SetEnvironmentVariable($name, $previousEnvironment[$name], 'Process')
        }
    }
    if ($testRoot -and (Test-Path -LiteralPath $testRoot)) {
        $tempPrefix = [IO.Path]::GetFullPath([IO.Path]::GetTempPath()).TrimEnd([IO.Path]::DirectorySeparatorChar) + [IO.Path]::DirectorySeparatorChar
        $resolvedTestRoot = [IO.Path]::GetFullPath($testRoot)
        if (-not $resolvedTestRoot.StartsWith($tempPrefix, [StringComparison]::OrdinalIgnoreCase)) { throw 'Test cleanup path is outside the temporary directory.' }
        Remove-Item -LiteralPath $resolvedTestRoot -Recurse -Force
    }
}
exit $exitCode
