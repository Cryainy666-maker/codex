param([switch]$Preflight)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot

function Get-EntryFileHash([string]$path, [switch]$WithLf) {
    $sha = [System.Security.Cryptography.SHA256]::Create()
    try {
        if ($WithLf) {
            # Single-byte encoding round trips every byte, including BOMs. Only CRLF changes.
            $encoding = [Text.Encoding]::GetEncoding(28591)
            $text = $encoding.GetString([IO.File]::ReadAllBytes($path))
            $bytes = $encoding.GetBytes($text.Replace("`r`n", "`n"))
            return [BitConverter]::ToString($sha.ComputeHash($bytes)).Replace('-', '')
        }
        $stream = [System.IO.File]::OpenRead($path)
        try {
            return [BitConverter]::ToString($sha.ComputeHash($stream)).Replace('-', '')
        } finally { $stream.Dispose() }
    } finally { $sha.Dispose() }
}

function Get-EntryPreflight {
    $report = [ordered]@{
        status = 'ENTRY_READY'
        package_root = $root
        checked_files = 0
        missing = @()
        changed = @()
        line_endings = @()
        message = '单文件检测入口的包内依赖已通过 SHA-256 核验。'
    }
    $manifest = Get-Content -LiteralPath (Join-Path $root '分享清单.json') -Raw -Encoding UTF8 | ConvertFrom-Json
    $files = $manifest.files_sha256
    $sourceTools = @('tools/draft_copy_check.py', 'tools/recover_codec.py', 'tools/codec_116_manifest.json')
    $required = @('runtime/python/python.exe', 'runtime/python/python3.dll', 'runtime/python/Lib/os.py',
        'runtime/jy-native-codec/v1/draft_crypto.py') + $sourceTools
    # A lone python.exe cannot run the checker without its libraries.
    $pythonFiles = @($files.PSObject.Properties.Name | Where-Object { $_ -clike 'runtime/python/*' })
    foreach ($key in (($required + $pythonFiles) | Sort-Object -Unique)) {
        if ($key -match '[\\:]|(?:^|/)(?:\.|\.\.)(?:/|$)' -or $key.EndsWith('/')) {
            throw "分享清单路径无效：$key"
        }
        $entry = $files.PSObject.Properties[$key]
        if (-not $entry -or "$($entry.Value)" -notmatch '^[a-fA-F0-9]{64}$') {
            throw "分享清单缺少有效的 SHA-256：$key"
        }
        $path = Join-Path $root $key
        if (-not (Test-Path -LiteralPath $path -PathType Leaf)) {
            $report.missing += $key
            continue
        }
        $report.checked_files++
        if ((Get-EntryFileHash $path) -ne $entry.Value) {
            if ($key -in $sourceTools -and (Get-Item -LiteralPath $path).Length -le 1MB -and
                    (Get-EntryFileHash $path -WithLf) -eq $entry.Value) {
                $report.line_endings += $key
            } else {
                $report.changed += $key
            }
        }
    }
    if ($report.changed.Count) {
        $report.status = 'INTEGRITY_ERROR'
        $report.message = '文件 SHA-256 与分享清单不符。请从同版发行包核对并恢复列出的文件。'
    } elseif (@($report.missing | Where-Object { $_ -notlike 'runtime/*' }).Count) {
        $report.status = 'INCOMPLETE_PACKAGE'
        $report.message = '检测脚本所需文件缺失。请从同版源码或完整分享包恢复列出的文件。'
    } elseif ($report.missing.Count) {
        $report.status = 'MISSING_RUNTIME'
        $report.message = '本机缺少随完整分享包分发的运行组件。请向提供方取得匹配本版本的完整分享包，在该包内启动，或将整份匹配的 runtime 目录放到本技能目录后重试。'
    } elseif ($report.line_endings.Count) {
        $report.status = 'CHECKOUT_LINE_ENDINGS'
        $report.message = '检测工具的内容仅在换行上与发行清单不同。请按先读我.md 从本补丁版本提取一份新的工作目录，再做字节校验。'
    }
    return [pscustomobject]$report
}

try {
    $report = Get-EntryPreflight
} catch {
    $report = [pscustomobject]@{status = 'PREFLIGHT_ERROR'; package_root = $root; missing = @(); changed = @(); line_endings = @()
        message = "无法完成依赖核验，请检查分享清单及文件可读性。$($_.Exception.Message)"}
}
if ($Preflight) {
    [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
    $report | ConvertTo-Json -Depth 3
    if ($report.status -eq 'ENTRY_READY') { exit 0 }
    exit 1
}

Add-Type -AssemblyName System.Windows.Forms
[System.Windows.Forms.Application]::EnableVisualStyles()
function ShowInfo([string]$message) {
    [void][System.Windows.Forms.MessageBox]::Show($message, '剪映11.7副本检测')
}
try {
    if ($report.status -ne 'ENTRY_READY') {
        $examples = @($report.changed + $report.missing + $report.line_endings | Select-Object -First 4)
        ShowInfo ((@($report.message, $root) + $examples) -join [Environment]::NewLine)
        exit 1
    }
    ShowInfo "请先按先读我说明恢复独立的官方读写组件；此检测入口不会下载或安装组件。随后需要选择真实剪映11.7程序和已恢复的39个DLL所在文件夹。本检测只复制一个草稿文件做技术检查，不修改原稿。请先在剪映中保存并关闭草稿。测试后请只回传 result.json；副本文件可能包含项目内容。"
    $installDialog = New-Object System.Windows.Forms.OpenFileDialog
    $installDialog.Title = '请选择剪映11.7的 JianyingPro.exe'
    $installDialog.Filter = '剪映程序 (JianyingPro.exe)|JianyingPro.exe|程序 (*.exe)|*.exe'
    $appRoot = Join-Path $env:LOCALAPPDATA 'JianyingPro\Apps'
    if (Test-Path -LiteralPath $appRoot -PathType Container) { $installDialog.InitialDirectory = $appRoot }
    if ($installDialog.ShowDialog() -ne [System.Windows.Forms.DialogResult]::OK) { return }
    $installDir = Split-Path -Parent $installDialog.FileName
    if (-not (Test-Path -LiteralPath (Join-Path $installDir 'videoeditor.dll') -PathType Leaf)) {
        throw '所选文件夹里没有 videoeditor.dll，请选择剪映版本文件夹中的 JianyingPro.exe。'
    }
    $codecDialog = New-Object System.Windows.Forms.FolderBrowserDialog
    $codecDialog.Description = '请选择按先读我恢复的独立读写组件目录，内含39个DLL；不是剪映11.7安装目录'
    if ($codecDialog.ShowDialog() -ne [System.Windows.Forms.DialogResult]::OK) { return }
    $codecDir = $codecDialog.SelectedPath
    if (-not (Test-Path -LiteralPath (Join-Path $codecDir 'videoeditor.dll') -PathType Leaf)) {
        throw '所选目录没有 videoeditor.dll，请先按先读我恢复组件，再选择恢复后的目录。'
    }
    $draftDialog = New-Object System.Windows.Forms.OpenFileDialog
    $draftDialog.Title = '请选择要检测的草稿文件 draft_content.json'
    $draftDialog.Filter = '剪映草稿文件 (*.json)|*.json|全部文件 (*.*)|*.*'
    if ($draftDialog.ShowDialog() -ne [System.Windows.Forms.DialogResult]::OK) { return }
    $outputDialog = New-Object System.Windows.Forms.FolderBrowserDialog
    $outputDialog.Description = '请选择保存检测结果的文件夹，必须在剪映草稿文件夹之外'
    if ($outputDialog.ShowDialog() -ne [System.Windows.Forms.DialogResult]::OK) { return }
    $folderName = 'Jianying117-check-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '-' + [guid]::NewGuid().ToString('N').Substring(0, 6)
    $out = Join-Path $outputDialog.SelectedPath $folderName
    $python = Join-Path $root 'runtime\python\python.exe'
    $check = Join-Path $root 'tools\draft_copy_check.py'
    $helper = Join-Path $root 'runtime\jy-native-codec\v1\draft_crypto.py'
    & $python -X utf8 -B $check --install-dir $installDir --codec-dir $codecDir --draft-file $draftDialog.FileName --output-dir $out --helper $helper --expected-version 11.7
    $exitCode = $LASTEXITCODE
    if ($exitCode -eq 0) {
        ShowInfo ("单文件副本技术检测已完成。请把以下 result.json 发给协助你的人员：" + [Environment]::NewLine + "$out\result.json" + [Environment]::NewLine + "这还不是剪映原生打开或完整兼容的证明。")
    } else {
        $reportPath = Join-Path $out 'result.json'
        if (Test-Path -LiteralPath $reportPath -PathType Leaf) {
            ShowInfo ("检测未通过或未完成，原稿未被本工具改写。请只发送此报告：" + [Environment]::NewLine + $reportPath)
        } else {
            ShowInfo '检测未启动或版本不符，未生成报告。请将窗口里的错误发给协助你的人员。'
        }
    }
} catch {
    ShowInfo ("检测未启动或发生错误：" + $_.Exception.Message)
    exit 1
}
