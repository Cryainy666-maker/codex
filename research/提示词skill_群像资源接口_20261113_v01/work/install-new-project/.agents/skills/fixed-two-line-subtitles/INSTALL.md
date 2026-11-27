# 安装与使用

本包是供支持SKILL.md的AI助手使用的技能，不是剪映插件。解压后保留整个`fixed-two-line-subtitles`目录。

若由小说直出视频整包管理，先按发行包根目录安装器及其安装说明安装技能；再按说明使用 Python 3.10–3.13 在项目配置的 `cache_root` 建立字幕虚拟环境、安装本技能 `requirements.txt`，把环境 Python 的实际路径填入 `tools.subtitle_python`，并通过工作流 `run` 入口调用。技能目录受清单管理，不在其中写入 `.venv`。字幕脚本声明支持 Python >=3.10、<3.14，不能默认使用 Python 3.14 的主环境；安装依赖后仍须核实际环境。

以下步骤仅用于单独安装本字幕技能。先准备 Python 3.10–3.13、可写的技能目录和环境目录；替换命令中的占位符。已有同名技能或环境时先保留原目录并选择新位置，不覆盖。

## Windows 手工安装

在 PowerShell 中，将以下路径替换为实际路径：

```powershell
$sourceSkill = '<解压后的 fixed-two-line-subtitles 目录>'
$skillsDirectory = '<接收方已有的 skills 目录>'
$python = '<Python 3.10–3.13 的 python.exe>'
$venv = '<新建字幕虚拟环境的完整路径>'
$installedSkill = Join-Path $skillsDirectory 'fixed-two-line-subtitles'
if ((Test-Path -LiteralPath $installedSkill) -or (Test-Path -LiteralPath $venv)) { throw '技能或环境目录已存在，请选择新位置' }
& $python -c "import sys; print(sys.version); sys.exit(0 if (3, 10) <= sys.version_info[:2] < (3, 14) else 1)"
if ($LASTEXITCODE -ne 0) { throw '请先选择 Python 3.10–3.13' }
Copy-Item -LiteralPath $sourceSkill -Destination $installedSkill -Recurse
& $python -m venv $venv
if ($LASTEXITCODE -ne 0) { throw '创建虚拟环境失败' }
$subtitlePython = Join-Path $venv 'Scripts\python.exe'
& $subtitlePython -m pip install -r (Join-Path $installedSkill 'requirements.txt')
if ($LASTEXITCODE -ne 0) { throw '安装字幕依赖失败' }
& $subtitlePython (Join-Path $installedSkill 'scripts\subtitles.py') --help
```

若选择的解释器不存在或版本不符，先改为本机可用的受支持版本。使用时以 `$subtitlePython` 运行安装后的 `scripts/subtitles.py`。安装后在新对话中说：“使用 fixed-two-line-subtitles，把这个 MP3 做成我的两行字幕。”只有提示词时可要求先做时间待定的排版稿。

## macOS/Linux 手工安装

确保目标 skills 目录和虚拟环境的父目录已存在，替换以下占位路径，并使用实际可用的 Python 3.10–3.13（示例为 Python 3.12）：

```sh
source_skill='<解压后的 fixed-two-line-subtitles 目录>'
skills_directory='<接收方已有的 skills 目录>'
venv='<新建字幕虚拟环境的完整路径>'
installed_skill="$skills_directory/fixed-two-line-subtitles"
test ! -e "$installed_skill" && test ! -e "$venv" || { echo '技能或环境目录已存在，请选择新位置'; exit 1; }
python3.12 -c 'import sys; print(sys.version); sys.exit(0 if (3, 10) <= sys.version_info[:2] < (3, 14) else 1)' || exit 1
cp -R "$source_skill" "$installed_skill"
python3.12 -m venv "$venv"
"$venv/bin/python" -m pip install -r "$installed_skill/requirements.txt"
"$venv/bin/python" "$installed_skill/scripts/subtitles.py" --help
```

执行失败时停止并检查相应解释器、路径和依赖；不要求访问作者电脑。

## 首次联网与字体

首次初始化需要联网安装依赖，首次音频识别还会下载指定识别模型。之后使用已下载的模型目录，可离线识别。默认CPU运行，速度取决于机器与音频；本包没有收费服务或API Key配置。

字体和许可证随包及字幕输出附带。ASS渲染器须加载`fonts`目录；例如使用支持ASS的渲染工具指定其字体目录，或在接收者电脑一次安装对应字体。没有字体/不支持ASS样式的编辑器无法保证相同显示。上述步骤不会自动将字体安装到系统。

默认画幅1080×1920，字体、两行宽度和位置由`style.json`控制。保存客户核准的配置，后续通过`--profile`复用，不必逐条调样式。

SRT是通用时间字幕，v1.0.1起每条正文为完整一段，不插手动换行；导入编辑器后按实际模板自动折行，未核模板时不保证显示两行。ASS保留独立的最多两行固定布局，与SRT正文导出策略分别处理。本包不生成或修改剪映原生工程。只有提示词而没有音频时，结果是待对齐稿，不是已同步字幕。
