# Codex 短剧制作技能库

面向 Codex 的短剧制作工作流与专项技能，覆盖小说或已有剧本接入、人物与场景资产、分镜、剧梦交接、剪映后期和交付。可以从工作流总入口开始，也可以直接使用一个专项技能。

## 从这里开始

| 你现在要做什么 | 入口 | 会接到哪里 |
| --- | --- | --- |
| 拿一本中文小说，做一集真人首测 | [中国真人首集工作流](skills/中国真人首集/README.md) | 标准内部剧本、导演和资产、真人十栏、三岗审阅、原片与后期 |
| 已有采用台本，写首集真人分镜 | [中国真人提示词](skills/中国真人首集/chinese-live-action-prompts/SKILL.md) | 逐场拆镜、对白和心声、跨镜承接、可复制十栏 |
| 做通用短剧，从小说、台本或原片开始 | [小说直出视频总控](skills/短剧制作/drama-novel-video-controller/SKILL.md) | 选择制作入口，分阶段组织专业技能和版本 |
| 按已有原片做复刻或改编 | [原片复刻与改编](skills/短剧制作/drama-remake-adaptation-pipeline/SKILL.md) | 原片、小说和专用台本对照接续 |
| 已有通过的提示词，准备填到剧梦 | [剧梦分镜操作](skills/短剧制作/jumeng-storyboard-operator/SKILL.md) | 按采用稿填写、绑定素材、授权生成和下载 |
| 手里已有片段，开始剪映后期 | [剪映声音与精剪总入口](skills/剪映后期/jy-sound-workflow/SKILL.md) | 粗剪、字幕、完整精剪、配乐和声音调整 |

## 仓库目录

| 目录 | 放什么 |
| --- | --- |
| [中国真人首集](skills/中国真人首集/README.md) | 独立的中国真人首测工作流和真人提示词，附标准剧本模板与三岗配置 |
| [短剧制作](skills/短剧制作) | 通用总控、剧本改编、资产、分镜、剧梦、内容预审和成片交付 |
| [剪映后期](skills/剪映后期) | 剪映粗剪、字幕、精剪与声音相关技能 |
| [通用工具](skills/通用工具) | 翻译、HTML 说明、CLI、FFmpeg、整理、标签与技能体检 |
| [项目](projects) | 独立项目源码，例如 [海外短剧日榜](projects/overseas-drama-daily-ranking) |
| [研究](research) | 专题研究笔记、方案和验证记录 |

[查看完整技能索引](SKILLS.md)，按环节查每个技能负责什么。

## 安装

查看所选工作流的安装说明，并把所需技能完整目录放进同一个项目技能根。中国真人首集的两个技能要与通用分镜技能并列安装，导演、剧梦、剪映等工具按实际阶段配置。

- [从仓库安装中国真人首集的三个文字技能](skills/中国真人首集/README.md#从-git-源码安装首集文字工作流)
- [通用短剧工作流安装和更新](skills/短剧制作/novel-video-workflow-setup/SKILL.md)
- [剪映环境和入口说明](skills/剪映后期/jy-sound-workflow/README-集成说明.md)

技能目录保存规则、源码、模板和参考资料。平台账户、运行环境及本机媒体按各技能说明自行配置。

## 下载后填写自己的配置

文档里的 `<占位符>` 由下载者填写。把真实凭据放在本机环境变量、CLI 官方登录配置或项目自己的密钥存储中。项目资料放在你有权访问的目录和表里。

| 占位符或环境变量 | 填写内容 |
| --- | --- |
| `<FEISHU_BOOK_VIEW_URL>`、`<FEISHU_PPT_TOPIC_TABLE_URL>`、`<FEISHU_MATERIAL_REQUEST_URL>` | 自己有权访问的选书视图、PPT 首测选题表和前贴需求表，按实际用到的环节填写 |
| `<FEISHU_LANGUAGE_REFERENCE_URL>` | 小语种推文参考文档使用的飞书链接。修改 Word 附件中的链接目标 |
| `CHINA_LIVE_ACTION_TESTER` | 当前项目获准填写的测试人，可设为进程环境变量供状态命令读取 |
| `<FEISHU_APP_ID>`、`<FEISHU_APP_SECRET>` | 仅在外部飞书 CLI 或应用要求时，在该工具的本机配置中填自己的应用凭据。首集工作流 CLI 不连接飞书 |
| `<CHARACTER_LIBRARY_DIR>`、`CHINA_LIVE_ACTION_VOICE_INDEX` | 自己的人设素材目录和共享音色 CSV，后者可设为进程环境变量 |
| `CHINA_LIVE_ACTION_DIRECTOR_ROOT`、`FFPROBE` | 导演检出目录和选用的 ffprobe 可执行文件，可按需设置 |

其他工具按各自说明安装和登录。研究记录中的示例路径、链接和资源标识用于说明字段。项目本机的 `.env.local`、`*.local.json` 等配置由下载者自行保存。
