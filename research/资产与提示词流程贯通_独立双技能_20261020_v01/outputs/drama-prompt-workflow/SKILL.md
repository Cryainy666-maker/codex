---
name: drama-prompt-workflow
description: 将当前短剧剧本或原片及已有素材组织为可追溯的逐段视频提示词、可复制页面和每段素材包；固定核源、采用交接、批量覆盖、同源导出和真实阶段检查。可独立接用户已有素材；只讨论时不自动生成或操作平台。
metadata:
  version: "1.0.2"
---

# 短剧提示词固定流程

把当前剧事实放任务目录，技能目录只读。同一固定检查链跨剧复用；换剧只换项目配置、真实源、资源表、任务范围与授权，不继承上一剧姓名、地点、开场、镜长、模型或采用状态。

## 开始与按需读取

先确认本轮是讨论、写稿、优化、交付还是当前已授权的后续操作。读取实际源和项目配置，文件能回答的先查；缺项只暂停依赖动作，不自动加戏、造图、借别剧声音或改现有正确稿。

- 首次编写/复刻/优化：读[现行执行方法](references/prompt-engine/SKILL.md)及其`references/01_硬性规范定稿.md`，再读本剧源稿、保护项和最新用户决定。原片只在实际提供/适用时核，不要求原创伪造原片。
- 段首/逐镜/尾约束：用引擎内`references/07_通用段首模板.md`、`02_硬性参考模板.md`；骨架只有07一处维护。摄影/转场/分段按实际需要读03/04/05，不另造模板。
- 图片与Audio接入：读引擎内08/09及[固定执行与接口](references/workflow.md)。接受当前已有素材或资产技能交接，保留原源ID与本任务文字码；文字码不等平台原生码。
- 检查和交付：读引擎内06与`scripts/CHECKER_INTERFACE.md`；专业结构、时码、延续/声音和复制检查都调用同一包内真实引擎。
- 西语：读引擎内`references/localization/SKILL.md`。语言为国际化西班牙语，兼顾西班牙本土及拉美；已锁地域/年代保持，声音实际口音另试听。

包内引擎的R13/R21等宿主引用表示原宿主治理职责；有这些要求时继续满足。接收环境没有宿主规则树/门禁时，不虚构已运行，执行包内专业检查并报告该覆盖边界。独审要求按当前宿主/用户保留；没有强制独审且确无独审能力时，才按引擎已有best_available分支如实记录，不冒充两个人。

## 固定生产顺序

1. 锁真实源、优先级、集段范围、原句/发声者/声型、动作和允许改项。整理原片/剧本对应关系，不从剧名或角色表编剧情。
2. 接收版本化资源快照。核本人身份、状态/用途、真实文件指纹与候选/采用/保留；实际看图/听样另记。声音先在`settings.voice_code_policy`冻结本次模式和必需的身份/通道/Audio码，再登记声音表。用户要求先编号时，无样本仍预留本人码、填写段首和每句发声者后；文件标pending_sample，不得自动改为无代号。临时人物文字声色或明确采用自然声色另登记理由。待立、HOLD和缺图保持真实分支。
3. 先组织连续剧情与完整声音，再比较合并/移界，形成段清单。制作时码只有一份生效来源；源片历史时码另外保护。镜长、段长与真正当前例外沿引擎，不为新协议新增数值或配额。
4. 按当前段首与完整八栏编写每段正文，逐段判定尾帧用/不用及来源，声音按真实身份/声型路由。长句跨画面切点续读，不重读词、不把VO引号擅改多人对白。
5. 正片初稿完成后首检；修正后二检重开真实稿/源/素材；交付前终查。每阶段调用实际必检，未触发平台/生成/媒体不强求；必需项缺失如实阻断。保持现行检查轮次，不另起一套分数或门禁。
6. 从同一份当前TXT及任务清单导出逐段/整集复制页面和本段实际素材。每集每段另有HTML及UTF-8 TXT素材代号对应表，唯一要求见引擎08第八节；JSON仅作程序内部数据，不作用户对应表或主入口。回读可见行、集段覆盖、文本/引用/指纹与实际相对路径；实际按钮另核。变更只撤销受影响旧结论及必要后继。

## 程序入口

所有项目文件放任务目录，按[协议与模板](references/drama-flow-protocol.md)填写`project.json/resources.json/batch.json`；保留新项目真实待定，不把模板样例当生产数据。

```text
python scripts/prompt_flow.py check --project 任务/project.json --mode plan --stage text_draft --pipeline-manifest 任务/text_draft_manifest.json --report 任务/检查.json
python scripts/prompt_flow.py check --project 任务/project.json --mode trial --stage text_final --pipeline-manifest 任务/text_final_manifest.json --task-id 本次任务ID --report 任务/检查.json
python scripts/prompt_flow.py export --project 任务/project.json --mode trial --out 任务/逐段交付 --report 任务/导出检查.json
python scripts/prompt_flow.py status --project 任务/project.json --state 任务/状态.json
```

`check`先核共用项目/资源/覆盖，再真实调用包内`check_pipeline`；`text_final`补现有text_only延续/Audio分支，`pre_generation`补现有pre_generation分支。人工阶段记录仍需真实证据，程序不自动填PASS。单任务报告可交共用`record_result`记录当前状态，不能用仅共用结构通过冒充提示词任务完成。

`export`只从已冻结段清单和实际TXT复制，不重写正文或同一资源换码；不覆盖现有目录。文字试跑允许交付已登记的待补Audio码，逐段清单和总表都保留pending_audio；不存在的文件不复制。有本人样本则同层提供并核身份/哈希/时长。待补声音的文字复制检查不冒充完整handoff；production导出及正片pre_generation仍拦未补样本。试声设计是产出样本的上游阶段，不要求已有未来样本。文字、文件、原生绑定、持久保存、实图/视频、试听和用户接受分别报告。
