# 安装与使用

本包是供支持SKILL.md的AI助手使用的技能，不是剪映插件。解压后保留整个`fixed-two-line-subtitles`目录。

## Windows

在PowerShell运行：

```powershell
& .\fixed-two-line-subtitles\install.ps1
```

安装器优先使用已有uv，也可使用Python3.10–3.13，建立本技能独立的`.venv`并安装`requirements.txt`。它不自行安装uv或更改系统执行策略。若系统阻止运行脚本，可让AI助手按本节手动复制与初始化，不必更改整个系统策略。

只复制技能、暂不下载依赖：`install.ps1 -SkipRuntime`。安装到自定目录：`install.ps1 -SkillsDirectory <actual/skills>`。默认使用当前用户`CODEX_HOME/skills`，未设置时为用户目录`.codex/skills`。已有同名技能拒绝覆盖，请保留旧版本后自行指定新安装目录。

安装后在新的对话中说：“使用fixed-two-line-subtitles，把这个MP3做成我的两行字幕。”只有提示词时说：“从这份提示词提取实际发声原句，先做两行字幕排版稿，时间待定。”

## macOS/Linux或手动安装

把目录复制进接收者自己的skills目录，再执行：

```text
python3 -m venv <installed-skill>/.venv
<installed-skill>/.venv/bin/python -m pip install -r <installed-skill>/requirements.txt
```

也可用已有uv：`uv run --python 3.12 --script <installed-skill>/scripts/subtitles.py --help`。这一入口会初始化隔离依赖；不要求访问作者电脑。

## 首次联网与字体

首次初始化需要联网安装依赖，首次音频识别还会下载指定识别模型。之后使用已下载的模型目录，可离线识别。默认CPU运行，速度取决于机器与音频；本包没有收费服务或API Key配置。

字体和许可证随包及字幕输出附带。ASS渲染器须加载`fonts`目录；例如使用支持ASS的渲染工具指定其字体目录，或在接收者电脑一次安装对应字体。没有字体/不支持ASS样式的编辑器无法保证相同显示。字体不会由安装器偷偷装进系统。

默认画幅1080×1920，字体、两行宽度和位置由`style.json`控制。保存客户核准的配置，后续通过`--profile`复用，不必逐条调样式。

SRT是通用时间字幕，v1.0.1起每条正文为完整一段，不插手动换行；导入编辑器后按实际模板自动折行，未核模板时不保证显示两行。ASS保留独立的最多两行固定布局，与SRT正文导出策略分别处理。本包不生成或修改剪映原生工程。只有提示词而没有音频时，结果是待对齐稿，不是已同步字幕。
