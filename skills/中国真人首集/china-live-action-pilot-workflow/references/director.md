# 固定版本的老李导演入口

本工作流的导演取自作者的 **V8.2.0-SLIM rev23**。实际来源是 `5b7befe9d5ecde9ee4e624adf4456d4fe89aca2f`，上游功能提交是 `826764bb5a2ce5f7759e3c46cd4ab7272e708a58`。本机独立检出位于 `D:/ai/chatgpt/CodexData/tools/manju-laoli-5b7befe9`。老李两处 LICENSE 均随检出保留。[固定提交](https://github.com/lixiaoxiao9888-create/manju-laoli-skill/tree/5b7befe9d5ecde9ee4e624adf4456d4fe89aca2f) · [rev23 功能更新](https://github.com/lixiaoxiao9888-create/manju-laoli-skill/commit/826764bb5a2ce5f7759e3c46cd4ab7272e708a58) · [MIT 许可](https://github.com/lixiaoxiao9888-create/manju-laoli-skill/blob/5b7befe9d5ecde9ee4e624adf4456d4fe89aca2f/LICENSE)

## 查找与首次安装

在专属技能根目录运行。默认使用本机目录，其他机器用 `--root` 指定本次目录，或为当前进程设置环境变量 `CHINA_LIVE_ACTION_DIRECTOR_ROOT`。

```powershell
python -B -X utf8 scripts/director.py doctor --self-test
python -B -X utf8 scripts/director.py doctor --root 'D:/工具/老李导演专用' --self-test
```

收到 `ready` 后，按返回的 `entries` 实读本专线固定导演和分镜模块。该检查验证固定版本全部 173 个文件的内容指纹，允许 Windows 换行不同；上游自检另核六个阶段脚本。导演负责分析站位、视线、表演、切点与揭示次序，专项补有具体困难的一拍；分析留在写稿侧。向当前正式真人十栏入口交采用的分析结果、同版剧本、原话、整集及分段估时。最终仅向每段真人十栏写回这些决定，详见[专业交接](production.md)。原项目按其原有固定版本续做。

如需安装到另一台机器，显式在新的工具目录检出。把下例的 `D:/工具/老李导演专用` 替换为本机独立目录。

```powershell
git clone --no-checkout https://github.com/lixiaoxiao9888-create/manju-laoli-skill.git 'D:/工具/老李导演专用'
git -C 'D:/工具/老李导演专用' -c core.autocrlf=false checkout --detach 5b7befe9d5ecde9ee4e624adf4456d4fe89aca2f
python -B -X utf8 scripts/director.py doctor --root 'D:/工具/老李导演专用' --self-test
```

## 首集怎样走

派给老李时带上本书当前的整集时长要求。新项目默认允许 60–90 秒，先试演定自然收尾。试演 73 秒能把戏演清，就按 73 秒走。只给上限时确认自然落点在上限内。先逐场核采用剧本和原著中人物冲撞、动作结果和章末追看点，普通话用每秒 5.5 个发音单位估纸面净台词，按角色采用的实际语言和语气试读，留气口、语义重音和完整句尾，再按表演与反应拆镜。话轮、信息到达和反应承接原著，原有情节和起作用的动作全入镜，细节尽量装进说话语气，非必要附带动作合进有话的表演。逐镜接现场对白或有原文依据的角色当下独白，原句自然跨切，纯反应镜默认最多 0.8 秒，普通镜默认最多 2 秒。需要再留一拍时，指出观众要等到哪个可见变化，由执笔按[留镜写法](production.md#按表演选切点)落实。严格转写时，逐镜无可接原话或完整演出和实际时长要求冲突，按[剧本转换规则](production.md)报出具体冲突。段数和每段估时由这集决定。

| 要做的事 | 本次打开哪些 `entries` | 交回什么 |
|---|---|---|
| 确定是一集剧情还是真人演绎简介 | `director`、`script`。先接已定分集或用户指定范围；只有按章小说时，标出第1章开头、章末及下一章起点。 | 剧情第一集在确定边界内完整转写，按原有顺序提速表达，时长有冲突就标出具体场次。若采用真人演绎简介，逐场注明原章及因果。固定开场、原对白、代价和悬念。 |
| 排戏与分镜 | `blocking`、`scene_type`、`storyboard`。对手反应看 `acting`；跨段用 `spatial_handoff`。 | 依[按表演选切点](production.md#按表演选切点)定留镜或换角。原位、道具归属、出入画写「场景与站位」「画面」。切点和声桥写「衔接」「转场」。对手反应落「画面」，说话人、对白、独白与具体演法各归其栏。每镜和相邻镜能照原词、同一音色和镜末状态接戏。 |
| 接现有人设和新资产 | `assets`，按具体缺口回到本剧的人物图或场景记录。 | 记哪张真实图管脸和主衣装，哪些是尚待做的素材。复杂场景按本场需要选独立场景与站位两图，或一张合一图。先复用已够用的原图。 |
| 正式投喂或后期交接 | 需要实际平台稿时打开 `model_input`、`quality`。给剪辑交接时用 `editorial_continuity` 和实际视频。 | 记本项目已定模型/画幅、素材身份、各段真实首末状态。剪辑收到现场对白、关键声响、故意留白、揭示顺序和原片版本，再用剪映按实际时间线落字幕、配乐和剪口。 |

正式使用老李某个阶段检查前，先读对应输入格式，按项目实际资料生成该阶段所需文件。上游 `stage_check` 接受 `P0` 立项、`P2` 资产块、`P4` 模型输入稿、`P45` 预演故事板。P4 显式传项目实际采用的 `--model` 和 `--aspect`（该命令支持模型 2.5 或 2.0）。只有文字导演试样时，按本工作流的文字审查验收。阶段脚本的接线检查、静态文本结果、生成后实际看听与剪映导出分别记证据。出现上游更新时，先另设目录做同场对照再换锁。当前已采用稿保留原指纹。
