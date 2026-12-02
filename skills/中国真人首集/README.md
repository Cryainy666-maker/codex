# 中国真人首集工作流

| 技能 | 版本 |
| --- | --- |
| [中国真人首集工作流](china-live-action-pilot-workflow/SKILL.md) | v1.3.0-rc.8 |
| [真人提示词](chinese-live-action-prompts/SKILL.md) | v1.3.23 |

两份技能一起装入同一个技能目录，与[通用短剧分镜技能](../短剧制作/drama-prompt-generator/SKILL.md)并列。小说转内部台本时使用本机正式的 `short-drama-write`。已有剧本按本包的已定剧本入口接入。导演依赖见[固定版导演安装说明](china-live-action-pilot-workflow/references/director.md)。

本版本随附首集工作流 v1.3.0-rc.8 和真人提示词 v1.3.23。新小说使用本包标准演员正文。项目命名审阅者随包更新；桌面按正式 brief 得到三个岗位的当前提示。每个生成段最多 30 秒。连续默戏最多 2.000 秒，整集独白最多 20%。转场按整集相邻镜头逐一检查，覆盖跨段。原片按现有素材和实看实听分级。确认空镜的旧片经用户批准后重写对应剧本与提示词，独立审查通过后重生。付费返跑还需当前报价及批准。新提交先读高风险段实际看听回执。批次放行需要接收者自己机器当前剪映的分轨和保存重开回执。已有的普通话试听索引由实际使用机器提供，共享包不含本机索引或试听样本。真人执笔还会读取已安装的 `drama-prompt-generator` 正文和对应的写稿、摄影、声音与交付参考。

## 手里有什么，从哪开始

| 手头材料和目标 | 起步方式 | 到哪一步 |
| --- | --- | --- |
| 只想看文字规则或示例 | 直接读[演员剧本模板](china-live-action-pilot-workflow/templates/首集内部剧本.md)和[真人分镜十栏](chinese-live-action-prompts/SKILL.md#真人复制块)。 | 可以直接对照台本和分镜的写法。 |
| 有采用台本，要交首集文字稿 | 按下节安装三个技能，用 `--entry script --goal text` 建档。 | 沿用该版台词，完成导演和资产交接后拆镜。交各段分镜、整集连读稿和缺图清单，由故事岗、连续性岗审阅。 |
| 只有小说原文 | 建档时用 `--entry novel --goal text`，用 `--source` 指向原文或阅读记录。小说改编阶段需本机的 `short-drama-write`。 | 先锁定取材范围、写内部台本并过故事审，再接上面的导演和分镜流程。 |
| 已有实拍或生成的视频 | 用 `--entry footage` 登记片段。目标选 `--goal draft`（可编辑草稿）或 `--goal final`（成片）。每个视频各传一次 `--source`。 | 登记片段后直接接剪映。检查实片时需 FFmpeg、FFprobe，写回原生草稿时需匹配的剪映运行组件。 |
| 已拿到完整制作发行包 | 从下方[发行包安装步骤](#从完整制作发行包安装)进入，在发行包根目录运行安装脚本，再放入两个真人技能。 | 按手头的小说、台本或实片选择上述入口。已有项目先用 `status` 查到当前阶段。 |

已有台本可先建档、查状态。进入导演阶段时配置[固定版导演](china-live-action-pilot-workflow/references/director.md)。文字交付到审稿结束，后续需要生成原片时再接剧梦。各起点的完整命令见[项目指令](china-live-action-pilot-workflow/references/commands.md)。

## 从 Git 源码安装首集文字工作流

准备 Python 3.11 或更新版。在仓库根目录执行以下命令，把这三个技能并列安装到目标项目的 `.agents/skills`。重复运行可以核对当前版本。目标已有本地修改时，命令会提示具体目录，供你备份后升级。

```powershell
python -B -X utf8 ".\skills\中国真人首集\install.py" --project "D:\我的真人剧项目"
```

如果在已有 Windows 工作区应用了补丁，Git 可能保留旧检出的换行格式。通用分镜校验报 `BYTES_CHANGED` 时，在仓库根目录运行以下命令核对 Git 暂存区与清单，并恢复仅换行有差异的文件，再重试安装。补丁需要已经提交或暂存。

```powershell
python -B -X utf8 ".\skills\短剧制作\drama-prompt-generator\scripts\refresh_bundle_manifest.py" --repair-checkout-eol
```

重新打开目标项目即可使用技能。已有采用台本时，可以在该项目根目录建档。将台本路径和书名替换为实际值。

```powershell
$ctl = ".\.agents\skills\china-live-action-pilot-workflow\scripts\pilot.py"
python -B -X utf8 $ctl init --project ".\首集" --workspace-root "." --title "示例剧名" --entry script --goal text --source ".\采用台本.md"
python -B -X utf8 $ctl status --project ".\首集"
```

从小说改编还需安装 `short-drama-write`，导演环节按[固定版导演说明](china-live-action-pilot-workflow/references/director.md)配置。实片检查需要 FFmpeg、FFprobe，剪映原生写回另需[剪映运行组件](../剪映后期/jy-sound-workflow/先读我.md)。

## 从完整制作发行包安装

1. 已取得配套的《AI短剧制作工作流包 v1.3.92》或本项目核验的后续版本时，解压发行包，在**发行包根目录**运行安装命令。已有通用安装的项目依该包的更新说明操作。

   ```powershell
   .\安装.ps1 -Project 'D:\我的真人剧项目'
   ```

2. 把专包的 `china-live-action-pilot-workflow` 和 `chinese-live-action-prompts` 两个完整目录放进上述项目的 `.agents\skills`，与通用包安装的 `drama-prompt-generator` 并列。升级前保留原有两个技能目录的备份，采用同一份新版。全局安装沿本机实际使用的 Codex skills 目录放置这三个技能。项目工作流其他环节的专用工具和授权按首集技能的安装与版本记录办理。
3. 在 Codex 重新打开该项目或重新加载技能。已有审核通过的剧本、导演稿和资产时，可在项目根运行下面的命令读取执笔派工单。把 `-Project` 示例及下方状态目录换成自己的实际路径。

   ```powershell
   python .\.agents\skills\china-live-action-pilot-workflow\scripts\pilot.py prompt-job --project 'D:\本书的首集状态目录'
   ```

   局部修订可加 `--segment 已登记段号`。核对派工单的剧本路径、正式真人提示词及通用专业源后开始写稿。尚缺依赖时，根据提示补齐相应技能的整个目录。只有小说时，先由真人首集工作流完成内部台本、导演和资产交接。

本次验证所用通用安装包为 `AI短剧制作工作流包_v1.3.92.zip`，SHA-256 为 `ade95391e3f81f7fbdf3276720b6562391d15fb0a4267157aa70c5c4eb370f4a`。专包可与这份既有通用包一起交给接收者。
