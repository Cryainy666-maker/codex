$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms
[System.Windows.Forms.Application]::EnableVisualStyles()
function ShowInfo([string]$message) {
    [void][System.Windows.Forms.MessageBox]::Show($message, '剪映11.7副本检测')
}
try {
    $root = Split-Path -Parent $PSScriptRoot
    $manifestPath = Join-Path $root '分享清单.json'
    $manifest = Get-Content -LiteralPath $manifestPath -Raw -Encoding UTF8 | ConvertFrom-Json
    foreach ($key in @('runtime/python/python.exe','runtime/jy-native-codec/v1/draft_crypto.py','tools/draft_copy_check.py','tools/recover_codec.py','tools/codec_116_manifest.json')) {
        $path = Join-Path $root $key
        $entry = $manifest.files_sha256.PSObject.Properties[$key]
        if (-not $entry -or -not (Test-Path -LiteralPath $path -PathType Leaf)) { throw "分享包缺少必要文件：$key" }
        $hash = (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant()
        if ($hash -ne "$($entry.Value)".ToLowerInvariant()) { throw "文件校验失败：$key。请重新解压分享包。" }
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
