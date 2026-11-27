# 剪映操作

本目录作为现行 jy-sound-workflow 的集成插件随包分发。它补充字幕证据与通用草稿文件操作，现行 11.7 粗剪、声音写回、画面交接和保存重开验收仍由包根目录的剪辑技能负责。

本地插件 `jianying-operations`，版本 `0.3.1`。包含三个独立 Skill：

1. [剪映草稿操作](skills/jianying-draft-editor/SKILL.md)：通过文件剪辑视频、写入字幕、应用样式、保留人工调整并备份恢复。
2. [Subtitle Studio 字幕制作与复核](skills/subtitle-studio/SKILL.md)：根据音频和当前剧本识别、校对与导出英文对白字幕，检查名称、换人和气口。
3. [剪映分集操作](skills/jianying-episode-packager/SKILL.md)：用户先在工程中分好候选区，再按一段一复合片段一集封装和核对，不自动更改剧情切点或合并相邻候选区。

后续功能可继续加入 `skills/<新名称>/SKILL.md`，保留各模块边界。

分集 Skill 已记录用户确认的规则、候选区识别及验收流程，并提供真实复合草稿结构说明。本版没有新增一键复合封装写入脚本；实际自动分集需先在副本完成该写入适配的验证。仅新增或更新 Skill 不会操作现有工程。

## 使用

在 Codex 中选择“剪映操作”，说明工程路径与修改要求。例如：“将核对后的 SRT 写入指定工程，沿用参考工程的字幕样式，保留其他轨道。”具体文件操作入口、参数与已验证边界见 [Skill](skills/jianying-draft-editor/SKILL.md)。

默认通过草稿文件操作；不依赖屏幕控制。需要制作字幕时，由同插件内的 Subtitle Studio 使用本地工具服务 `jianying-subtitles`；导出本次 SRT 后，由草稿 Skill 写入指定工程并应用样式。已有字幕可直接输入，不启动识别服务。

字幕模块从原 Subtitle Studio `0.2.3` 移植，包含其 Skill、本地服务、复核页面、规则和回归测试，不依赖原插件目录。原独立 Subtitle Studio 保留且未改动；本插件使用不同的服务标识，避免同名服务冲突。后续使用时选择“剪映操作”即可，不必同时选择原字幕插件。新工具若未出现在当前聊天中，在插件启用后重新载入聊天或开启新聊天。

## 本机配置

复用 `~/.codex/config/jianying-draft-editor.json` 中已验证的运行库、字体和默认样式。本插件包含操作脚本、原生结构模板、字幕样式与解码适配代码，不捆绑剪映 DLL、字体、视频、工程或个人配置。迁移到其他电脑时，先按 [运行说明](skills/jianying-draft-editor/references/runtime.md) 配置并自检。

字幕服务使用 Python 和 `server/requirements.txt` 中的依赖。本机已安装；迁移到其他电脑后可运行 `python -m pip install -r server/requirements.txt`。识别默认使用 `small.en`，首次使用未缓存模型时需下载；已有 SRT 或逐词识别结果可复用，不重复识别。字幕复核页面仅绑定本机回环地址，是否打开由当前任务决定。字幕规则见 [review-rules.md](references/review-rules.md)。

0.2.1 修正实际识别结果中的 NumPy 数值/布尔类型导致证据文件无法保存的问题；支持对省略帧率字段的草稿显式指定已核实的 `--fps`，保留原文件字段。`tests/test_runtime_compatibility.py` 覆盖这两类实际兼容问题。

0.3.1 扩展省略帧率字段的处理：只读检查可直接执行并报告候选值，纯文字与样式修改不要求帧率；涉及帧边界的编辑仍须提供已核实的 `--fps`。支持分数帧率，拒绝与已存帧率或足够明确的视频时间网格冲突的值，不向原草稿写入猜测值。保留插件内 Subtitle Studio 与分集 Skill 的关联。

工程路径、素材、字幕和样式均是可替换参数。草稿操作包含自动备份、写前指纹检查、原生回读与有条件恢复；后续人工修改不会被旧任务直接覆盖。插件本身不负责剪映内播放检查或自动导出。

## 维护与安装

本目录是插件维护源；不要修改 Codex 安装缓存。原独立 Skill 保留，本次没有删除它；后续插件更新在本目录维护。若要让独立 Skill 也获得新行为，应明确同步对应文件。

在包含本目录的 integrations/jianying-local 下有本地市场配置 `.agents/plugins/marketplace.json`。使用 Codex CLI 注册和安装：

```powershell
codex plugin marketplace add <包根目录>/integrations/jianying-local --json
codex plugin add jianying-operations@jianying-local --json
codex plugin list --marketplace jianying-local --json
```

发布更新时同时修改本文件与 `plugin.json` 的版本号，再使用支持的安装流程刷新。不要在运行库配置中写入版本化缓存路径。
