# 统一入口：先选任务，候选在声音精剪之前

用户已指定BGM音频库时，先按[用户曲库协议](user-bgm-library.md)使用显式 user_library 分支；只在该库内筛选，候选/资格核真实索引与录音并冻结输入。下文官网实查及Artlist配额只适用于Artlist分支；每情绪十首、全包排重、真实缺口、逐段分析、时基和11.7保护范围继续适用。已绑定旧项目不自动换源。


一个客户入口是jy-sound-workflow；粗剪实现与通用曲库保留为内部模块，不创建第四个技能，不复制权威曲库。客户不需要记三个名字。模块仍可被明确调用；没有具体任务时先询问，不从剧本附件或旧项目自行假设。

| 客户本次选择 | 执行内容 | 后续边界 |
|---|---|---|
| 粗剪/字幕 | 当前roughcut模块负责删留、节奏、字幕和旁白口型问题的建议 | 不自动加BGM；按客户是否继续进入选曲/声音阶段 |
| BGM候选 | 剧情/提示词分析→按主入口完成官网扩选及排重→项目候选包及主备时间轴 | 不写草稿；研究不要求锁画面 |
| BGM/声音精剪 | 核候选与选择依据→核已保存画面/秒点映射→BGM、音效、换曲衔接、淡化、音量、对白避让 | 不改画面；缺候选/画面/授权不得prepare/commit |

首次可问“本次需要粗剪、BGM候选，还是BGM/声音精剪？”已明确的选择沿用，无需重复询问。客户直接要精剪却没有候选时，先完成候选这一必要前置，不把精剪意图当成已选好曲。已有本批自主选曲权限可沿用，不强制逐首拍板；后续写入授权、许可、下载、真实录音及听审分别核。

粗剪不是所有候选任务的前置，已锁画面不必重新粗剪。研究的source/planned/estimated不直接充当实际剪辑秒点；实际精剪使用当前saved-picture的locked_edit映射。画面变化重映射受影响落点；候选曲目仍合适且身份未变可以复用，不必重新检索整个池。

当前项目禁止留白时全时轴安排可听BGM，关键声句只降密度/音量，换曲无空档；结构连续不证明实际混音可听。候选来源、数量、平台配额和整包排重按[当前主入口](../SKILL.md)及本批最新明确要求执行，不另设一套默认值；不把某剧的人物、集数、曲目或秒点当通用默认。

## 只读分流命令

```text
python -X utf8 -I -B scripts/sound_workflow.py route
python -X utf8 -I -B scripts/sound_workflow.py route --stage roughcut
python -X utf8 -I -B scripts/sound_workflow.py route --stage bgm_candidates
python -X utf8 -I -B scripts/sound_workflow.py route --stage sound_finecut
```

无stage返回ASK_USER_STAGE与问题，执行者向客户询问并等答案。参数只能按客户已明确的选择填写。route不扫描项目、不读其它技能/依赖、不运行doctor/编译器、不代表写入授权，文字路由不自动代办剪辑。

## 声音精剪前了解本地音效库

涉及音效或短音乐选材时，先确认客户是否有可用音效库、所在位置与本次可用范围；已有明确资料直接沿用，不重复询问。没有库则列素材待补，按用户实际授权再补来源，不默认下载/购买，不把BGM改名计作音效。只做粗剪或BGM候选不触发此问；技能分享不附带音效库。

涉及音效/短音乐选材且有库后，按[本地库识别流程](local-sfx-library.md)先只读盘点、识别用途和试听状态，再选材：SHORT支撑情绪段，CUT绑定真实切镜/交接，CLOSE绑定具体强调事件，其他或证据不足另列。目录名和长短不是分类结论；同源改名/切版不算新素材。已有有效记录复用并核本批变化，拟用文件逐一复核，认知记录通过scene_review.episodes[*].sources纳入现有冻结。库了解可与BGM研究并行，不绕过候选、选曲、画面交接或写入授权，也不让route自动扫描库。


### 仅处理BGM的明确范围

用户明确只调整、续接或更换BGM且不添加音效时，在plan与context同时填写`"sound_edit_scope":"bgm_only"`，并将plan的`sound_edit_scope_source`设为当前context.user_request的同一path/SHA引用。缺省或显式`full_sound`仍执行完整声音制作；不因缺音效库、仅有BGM素材或trial模式自行收窄范围。范围及用户要求一起冻结，变更须新run。

`bgm_only`不要求为本次任务新增CUT、SHORT或换曲SFX，仍核真实切镜/情绪声明合法性、BGM录音及使用资格、音量/淡化、换曲/跨集交接设计、画面交接、归属、保护和适用听审。新cue只能是BGM，不接收SFX素材或待新增的非BGM任务；范围外任务只能明确skip。准备与保存回读采用同一范围。

替换本程序已生成对象时，回执中每条packed记录的role必须由本版实际分组写入，并经成功提交证书认证；只替换BGM，非BGM原生轨及materials精确认证后保留且继续进入新回执。旧回执缺role或字段非法时提前拒绝，不从轨名推断，不自动认领/删除。新BGM计划不重复列入已保留音效或其素材，因此无需为本次BGM任务扫描音效库。此处身份保护不替代旧音效的听感认证。

## 声音精剪的候选交接

新context必须增加`bgm_handoff`真实path/SHA256引用。记录由执行者整理，客户无需手填JSON。

```json
{
  "kind": "sound_bgm_handoff",
  "stage": "sound_finecut",
  "project_id": "实际剪映项目ID",
  "scope_episodes": [1],
  "candidate_project_name": "研究包project的实际项目名称",
  "candidate_package": {"path": "项目outputs/候选包.json", "sha256": "文件全部字节SHA256"},
  "episode_bindings": [{"episode": 1, "candidate_episode_id": "EP01"}],
  "selection": {"path": "项目work/采用选曲.json", "sha256": "文件全部字节SHA256"},
  "sound_plan_object_sha256": "picture_contract.object_sha(当前完整plan对象)"
}
```

对应候选JSON保留真实`project`、`tracks`（track_id）、`pools`（members的track_id）、`emotion_cues`（episode_id）和`music_regions`（episode_id），另满足候选规范的来源、数量/缺口、时基和完整分析要求。历史包格式不同可在项目中显式整理适配副本，保留原来源、状态和指纹；不能编造分析或将裸通用库改kind当项目候选。

采用选曲记录：

```json
{
  "kind": "bgm_selection",
  "project_id": "实际剪映项目ID",
  "mode": "assistant_authorized",
  "evidence": {"path": "当前用户自主选曲授权的直接证据.txt", "sha256": "文件全部字节SHA256"},
  "episodes": [{"episode": 1, "track_ids": ["真实候选track_id"]}]
}
```

mode仅user_selected或assistant_authorized。研究主备建议、试听结果、许可成功不能代替选择依据。每集登记当前真正采用的全部BGM；执行者核与实际plan录音版本、资格/来源一致，不能用无关回执放行。完整plan内容哈希绑定本次方案，身份记录不证明授权真实性、音频已试听或实际媒体匹配。

固定入口context_inputs实际调用bgm_inputs：核项目/集数、研究项目名称、每集候选分析/时间轴存在、池/曲引用、选曲方式及直接证据、选中ID属于本候选、plan哈希。引用读取同一份字节解析与哈希；null、缺SHA、错误类型/哈希都拒绝。候选、选择、依据与交接加入原事务inputs，prepare前后及提交前复核，不得中途刷新SHA复用旧run。

候选包完整性由程序检查，不只核数组和集数存在：

- 逐段分析须有`segment_id`、`event`（对白/画面依据）、`perspective`、`music_judgment`（或`music_function`）、`default_pool_id`、`region_ids`、`evidence_path`及`evidence_method`（或`method`），并按同集区间与音乐区互相对应。
- 音乐区须有`region_id`、`episode_id`、`kind`（music/blank/silence）、`timebase`、`pool_id`、`covered_segment_ids`、`audition_status`；配乐区主曲必填且必须是所在池成员，备曲也须在本池，缺备曲须在`gap_reason`/`limitation`/`shortfall_reason`说明。每个在区间里出现过的时基起止组都要成对出现且同时为null或同时为有限数，当前时基与通用`start_s`/`end_s`须一致。`parts`若提供，段ID须属于本区，使用与本区同一时基的绝对秒；本区时长已知时全部parts须为数值、落在区间内、首尾贴合且连续。
- 曲目须登记`track_id`、`title`、`artist`，以`platform`/`provider`/`source_library`至少一项明确声明Artlist，所有声明须一致，并在`url`/`web_url`/`source_url`至少一项提供官网具体单曲URL；`library_url`不能替代来源声明或单曲链接。还须登记可得时长（`duration_s`>0或可解析的`duration`）、标签、使用资格与试听状态。每池`target`固定整数10，`requested_candidates_per_emotion`若提供也须为整数10；`shortfall`必须与真实成员缺口一致且说明原因，不允许用`target_basis`或`count_override_reason`降低目标、覆写平台配额或冒充满额。
- 结构化JSON须有`sources`和`limitations`：登记本地`path`的来源须带64位SHA且与实际字节一致并加入冻结，只有URL/ID的网络条目按登记处理；`limitations`须非空列出未验项；未知时长用成对null表示，缺键不得当成null；包须声明`schema_version`，当前只支持1，其它版本显式拒绝而不是猜测兼容。
- 已知时长按同一集、同一时基核非负起点、正长、无重叠；无据空隙拒绝，显式`gap_reason`或同组存在未知时长区间时不武断数值连续。未知时长区间核集段覆盖、入退触发点和段序，按未知时长不适用处理（不当作数值通过），不因合法null判失败。同一集同一时基内按包内数组顺序核段序，后一区间不得从更早的段开始；相邻区间可在段内换曲处共享边界段。单边null、缺键、字符串/布尔、NaN/Infinity、负起点、零长或倒序一律拒绝。

这是候选前置的身份/结构检查，不认证艺术质量、研究时间轴完整数值正确、编译器用了正确录音或听感；项目候选包自带的精确秒点/parts数值审计仍按候选规范执行，不作为本入口放行依据的唯一证明。候选通过仍不能跳过画面版本、时间线、fps、秒点映射及写入授权。

旧context缺bgm_handoff时新prepare拒绝，补真实已有候选/选择并新建run。旧事务recover仍按原归属及备份执行，不为安全恢复追加今天的创作候选要求。

## 只读候选预检

`preflight`只读`bgm_handoff`、候选包与选曲依据，不加载环境、不调用编译器、不读草稿；可附`--plan`核项目/集数/plan对象哈希，未附时报告`plan_bound:false`，此时PASS不等于已绑定当前计划。输出`CANDIDATE_PREFLIGHT_PASS/BLOCKED`、按阶段的错误（候选包/来源/集数绑定/选曲）、按集与时基的已知/未知时长计数、池目标与缺口、来源数；有错误退出码1。它与prepare复用同一候选检查，只用于提前修包，不替代画面交接、写入授权、doctor或实际听审。本轮记录见候选预检与集成恢复（历史记录未随分享包提供）。

## 固定复验

`tests/test_unified_entry.py`用包内MemoryFiles，项目、候选、用户依据、原生路径与编译器均为内存资料（本版测试数量及结果见[当前验证记录](narrative-validation.json)，含既有隔离用例与3项本地库识别记录绑定回归）。覆盖询问/三分支、缺包不调用编译器、错项目/漏集/旧计划、裸库、未定曲、越池、空/错/缺SHA、文件变动、准备后复查与冻结；并覆盖占位逐段/时间轴、倒序/零长/负起点/单边null/缺键/非有限时码、非当前时基的非法值、主备曲越池、来源字节变动/缺失、曲目元数据与时长口径、池缺口与请求数量不符、集段覆盖不齐、parts不完整/越界、段序与共享边界段、未知时长的顺序检查、schema版本拒绝、多时基同段表示、只读预检的通过/阻断/指标/无环境加载，以及独立审计B1—B11变异的永久回归表。内存绕过候选检查后要求拒绝断言失败，恢复后再次拒绝。不接触真实草稿、目录外依赖或试听；编译器隔离测试另行报告，不计入上述固定回归。

本轮修复范围与验证记录见候选完整性更新（历史记录未随分享包提供）。
