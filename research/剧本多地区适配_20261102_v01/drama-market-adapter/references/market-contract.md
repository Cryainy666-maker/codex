# 地区配置与文档合同

本页是 `drama-market-adapter 1.0.0` 新增字段与目标语交付的唯一接口；未覆盖的来源、事件、人物、审阅、文件隔离及失败规则继续按[原程序合同](program-contract.md)。旧 `es/zh` 和 `spanish/bilingual` 接口仅兼容旧结构测试/显式旧数据；新项目不自动迁移旧稿。

## 项目配置

`skill_family="drama-market-adapter"`，`created_with_skill_version="1.0.0"`。新完整项目同样触发原有客户采用和独立小剧场要求，不因改号豁免。

唯一配置位于 `design.locale`，保留原 `decision/reason/adaptation_ids[]`。示例是字段用法，不代表客户实际采用：

```json
{
  "market": "china",
  "audience": "面向简体中文观众的当代家庭短剧",
  "language": "zh-CN",
  "setting": {"region": "本剧已采用的中国城市", "era": "当代"},
  "mode": "cultural_adaptation",
  "setting_policy": "adapt",
  "culture_plan": "在既有小店冲突中用熟人称呼、推让与朋友打圆场形成互动；幽默来自当场误会与人物目的，具体落点并入采用事件和正文。",
  "decision": "采用本项目已确认地区与语言",
  "reason": "对应真实受众和来源取舍",
  "adaptation_ids": ["A1"]
}
```

`market` 支持 `china/western/spanish/custom`；`language` 支持 `zh-CN/en-US/en-GB/en-001/es-neutral`。两者独立，不能由market推断故事国籍。欧美未选语言时留未定，不默认美国英语。`custom`仅表示自定受众或交叉地区，本版不声称支持未列语言。`setting.region/era`为本剧设定；架空世界可直接说明，不能混入不相容的现实制度。

`mode` 为 `cultural_adaptation` 或 `faithful_translation`；`setting_policy` 为 `retain/adapt`，保真翻译必须retain。文化改编在design及以后必须有具体 `culture_plan`；需要引用研究证据时，可用 `culture_evidence_ids[]`指向现有 evidence ID，资料仍登记sources/evidence，不另建重复研究台账。程序仅核结构与引用，文化是否实际进正文必须人工审。

分析冻结前明确市场、语言、故事地区/时代、模式与迁移选择；这些字段进入plan/analysis及后续指纹。`culture_plan`及整个design从design阶段进入指纹。修改相关配置会使相关旧审阅失效；上游未受影响的源文件读取可按原规则复用，不刷新SHA冒充重审。

`scope.mode`仍是 `planning/text_only/paired`，不能用来表示本地化程度；改编尺度仍由原采用记录与 `retention_assessment`管理。

## 同源稿

结构沿原episodes/scenes/beats和cast，技术ID、action/vo/os/dialogue及speaker不变。新字段统一用 `target`（目标语）与 `zh`（中文审阅），标题用 `title_target/title_zh`，角色说明 `role_target/role_zh`，表演提示 `delivery_target/delivery_zh`。不能混入旧 `es/title_es/role_es/delivery_es`。

非中文目标：target/zh必须同时非空；可选标题、角色说明、表演提示按原规则成对。审阅版场景/动作用中文，署名为中文名-目标语名，每句目标语后附 `中文：` 译文，VO/OS与说话人保持。

中文目标：只需target，省略重复zh；如同时提供zh，必须与target一致。标题/动作/姓名均中文，不制造中文-中文署名或重复译文。正剧可多集，不借单集小剧场检查放行。

制作版集标题：中文 `第01集`，英语 `Episode 01`，西语 `EPISODIO 01`；有标题时中文用全角冒号，英西用 `: `。审阅版 `第01集`；DOC_TITLE、CAST_、场标题、逐beat完整段落书签沿原合同。

## Word检查和交付

新项目 `delivery_contract.format="market_documents"`，沿用 `word_pair`容器的源引用以保持人物采用目标稳定；字段改为 `script/cast/production/report/report_sha256`，非中文再加 `review`。中文不填review。每文档登记到outputs（production_version/review_version）并覆盖当前采用事件，保留真实重开、编辑性和逐页回执。custom只用于确有用户特殊格式决定，不拿它绕开中文文档检查。

新CLI（所有路径为项目相对路径，报告必须新路径）：

```text
python scripts/check_word_pair.py --root <项目目录> --project project.json --script work/script.json --cast work/cast.json --production outputs/制作版.docx --review outputs/中文审阅版.docx --report work/doc-check.json
```

中文目标省略 `--review`。Python入口为 `check_market_documents(root,script,cast,production,review,locale=design_locale,content_kind="main-script")`。报告绑定目标配置和实际源/文档字节；workflow会重算并比较报告，配置改动后旧报告无效。非中文制作版保留原防混入中文检查；中文制作版沿同一OOXML引擎核映射、段落、书签、署名与声源，不检测“有汉字就失败”。结构通过不等于文稿语言正确。

## 小剧场和宣传稿

仍保留独立script/cast/main_cast（宣传稿另main_script）、单文档/报告/重开逐页回执。为兼容原节点，文档引用字段仍名 `bilingual`，在中文目标实际是一份中文独立稿。非中文只交目标语+中文审阅的一份短稿。

用同一新CLI加 `--content-kind independent-opening-skit` 或 `main-story-promo`。非中文短稿仅传 `--review`；中文短稿仅传 `--production`。外显标题仍“独立小剧场”或“主线宣传钩子”，内部恰好episode=1，不冒充正剧。正剧main-script没有此单集限制。角色子集从同一目标语主cast派生，原文档隔离与当前采用依据继续核验。

独立保真翻译可以复用新Word结构检查，但不因此伪造完整改编项目、客户采用或十份审阅；该CLI文档检查与adaptation_workflow改编放行分开。
