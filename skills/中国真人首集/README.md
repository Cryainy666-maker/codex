# 中国真人首集工作流

| 技能 | 版本 |
| --- | --- |
| [中国真人首集工作流](china-live-action-pilot-workflow/SKILL.md) | v1.2.31 |
| [真人提示词](chinese-live-action-prompts/SKILL.md) | v1.3.17 |

两份技能一起装入同一个技能目录，与[通用短剧分镜技能](../短剧制作/drama-prompt-generator/SKILL.md)并列。小说转内部台本时使用本机正式的 `short-drama-write`。已有剧本按本包的已定剧本入口接入。导演依赖见[固定版导演安装说明](china-live-action-pilot-workflow/references/director.md)。

本包随附首集工作流 v1.2.31 和真人提示词 v1.3.17。新小说使用本包标准演员正文。项目命名审阅者随包更新；桌面按正式 brief 得到三个岗位的当前提示。每个生成段最多 30 秒。新提交先读高风险段实际看听回执。批次放行需要接收者自己机器当前剪映的分轨和保存重开回执。已有的普通话试听索引由实际使用机器提供，共享包不含本机索引或试听样本。真人执笔还会读取已安装的 `drama-prompt-generator` 正文和对应的写稿、摄影、声音与交付参考。

1. 首次安装请准备 Python 3.11 或更新版，取得配套的《AI短剧制作工作流包 v1.3.92》或通过本项目核验的后续版本。解压通用包，在它的根目录运行下面的命令，将通用技能安装到所选项目。已有通用安装的项目依随该包的更新说明操作。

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
