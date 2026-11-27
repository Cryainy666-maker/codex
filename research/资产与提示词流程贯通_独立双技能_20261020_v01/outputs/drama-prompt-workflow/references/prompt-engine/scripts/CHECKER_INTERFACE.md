# 提示词检查器接口｜v1.2.5

本说明只描述实际工具能力。正式规则、逐稿人工审阅与既有 `workflow_gate.py` 仍各管原有职责。以下例子仅为格式说明，不是当前任务已通过的证据。

## 1. 单段机械检查

API：`check_bars.check_file(path, profile=None)`，返回 `(issues, stats)`，保留旧接口。

CLI：`python check_bars.py --json [--profile project_check_profile.json] 提示词.txt ...`。有问题退出 1；无问题只表示 `TEXT_STRUCTURE_PASS`，不表示语义或媒体通过。

默认单镜1.2—3秒、段最多30秒。旧 `allow_source_short_shots`、`short_shot_approval` 和段首短镜声明不再开放例外。真正当前直接用户新决定通过本件第5节的 `timing_policy` 明确记录原文、来源SHA、适用段与数值；工具核文件/范围，来源审阅仍须确认它真实有效且未被更新决定替代。正时长、算术和连续性不能豁免。

检查严格八栏顺序各一次；每个镜号行须可完整解析；时码起点、连续性、起止算术、印刷时长、单镜范围、合计和段首上限；VO/对白互斥；前置三限制；末尾生成约束恰一次、有内容且为最后非空行；全局场景、全局声音及逐镜实际引用的代号都须已定义，已定义代号也必须实际使用，定义行本身不算使用，合法定义后仅在全局使用允许；全局场景/声音不能空值，无内容写“无”；逐镜旁白/对白之外不得写 Audio。

`Image1001站定`、`男主Audio1001：`可识别，不用中文词边界误判，不截取 `Image10010` 为四位号。所有引用区均为“无”且正文无代号是合法输入。全局声音、音效内容不扫声色形容词，不要求每句重复全局设定。

运镜只将肯定机身动作归族，光学单列；`固定机位，不推进`不会被归为推进。未知或明显多主运动列为待复核，不能静默略过相邻检查。本工具不能完整理解所有自然语言运镜语义，审阅仍须确认可执行性。相邻景别与运镜族限制保留。

运镜词表03与解析同步：先消费明确光学词，变焦推近/拉远不会当成机身前推/后退；升降、俯仰、滚转各归主族，横摇与横移分开。荷兰角只作构图修饰，单独写它不能代替机身状态，也不能规避相邻重复。合法复合路径允许同一路径的自然解释；相互矛盾的额外机身动作仍需复核。识别“滑动变焦”术语只说明按Dolly Zoom族检查，不证明物理补偿已写全；人工须实际核位移方向、反向变焦、主体大小与起末对象，清晰同向矛盾另有窄检查。

## 2. 延续、Audio 与交付文件

API：`check_continuation_audio.check(root, continuity, audio_map, sample_root=None, mode='handoff', manifest=None, production=None, task_kind=None)`；production接口见第5节。

CLI 旧参数不变，另有 `--mode text_only|handoff|pre_generation`、`--manifest segment_manifest.json` 和 `--production production_config.json`。

- `text_only`：核全段覆盖、明确延续行、来源、逐声句身份/通道/Audio 与段首定义。不强要音频实体或网页。
- `handoff`（默认）：再核实际本人样本文件、SHA、正时长且不超过 4 秒、HTML 可复制正文。
- `pre_generation`：在以上基础上，需延续而仍是计划态的项阻断；这仍不能替代真实平台参数、原生声音/首帧绑定和实际尾态审阅。

支持实际目录 `第01集/A段/提示词.txt`，兼容旧名 `第01集A段_提示词.txt`。HTML 支持 `00_本集提示词.html` 的 `<pre id="text_EP01_A">`，以及旧 `00_本集提示词_一键复制.html` 的 `<textarea id="textA">`。只核文本内容，不执行按钮；按钮须在实际网页点击核验。已有 `copyAll` 时核整集复制；无此控件不伪造要求。

显式 segment manifest 优先：

```json
{"segments":[{"id":"EP01_A","text_path":"第01集/A段/提示词.txt","html_path":"第01集/00_本集提示词.html","copy_id":"text_EP01_A"}]}
```

音频表：

```json
{"voices":[{"code":"Audio1001","speaker":"角色简称","filename":"LeadVoice.wav","sha256":"真实64位sha256"}],"routes":[{"channel":"对白","speaker":"角色简称","audio_code":"Audio1001"},{"channel":"旁白","speaker":"角色简称","audio_code":"Audio1001"},{"channel":"对白","speaker":"临时人物","audio_code":null}]}
```

每个 `(channel,speaker)` 键只出现一次；同 Audio 跨多句、同本人多用途合法。自然声色括号可写在人名后，也可全局设定；程序不做“男声/女声/音域”等词形检查，不用音色词缺失制造错误。其效果和是否符合人物由真实内容审阅/试听判断。

批量解析会使用 routes 中已登记姓名，从发声前缀开头按最长精确姓名、明确标点或 Audio 边界识别身份；`男主，低沉而略带砂砾感：“原句”` 及带本人 Audio 的同类写法可用，不强制把自然声色放括号。逗号后内容不做词形核验；陌生姓名、把熟悉名字嵌在别的名字中或缺合法边界仍报错，不任意猜测语序。

活动表以稳定资源 ID 或真实 SHA 核一资源一码；同 code 重复行、同资源多 code 均报错，不能后入字典覆盖前行。`active=false` 或 `status=inactive/historical/candidate/archived` 是非活动记录，不拿它们当当前绑定。名字和临时 URL 不是身份凭证。

普通音频文件的 `voiceId` 可以只是共享的说话人声线标识，不能据此把不同文件/不同 SHA 的样本视作同一资源。仅当该条明确 `resource_kind="native_voice"` 且 `adopted=true`，`voiceId` 才作为实际采纳原生声音资源的身份证明参与一对一检查；其它图片/音频文件依真实资源 ID 或 SHA 识别。未采纳或仅有说话人标识不能冒充正式声音资源。

延续 JSON 保留旧 `segments` 结构。使用项：

```json
{"id":"EP01_B","previous_id":"EP01_A","decision":"use_previous_frame","source_id":"EP01_A","copy_instruction":"延续画面：使用第01集A段已采纳视频末帧，承接必要状态。","runtime":"await_accepted_previous_video"}
```

`runtime=planned` 同样只表示计划。在生成前模式会阻断，不冒称已生成或已绑。实际来源存在时用 `runtime=accepted_previous_video` 并附：

```json
{"evidence":{"source_id":"EP01_A","accepted":true,"video_path":"真实采用视频路径","video_sha256":"真实SHA","frame_path":"真实尾帧路径","frame_sha256":"真实SHA","reviewer":"实际审阅者","tail_review_evidence":{"path":"实际尾态审阅记录路径","sha256":"真实SHA"}}}
```

工具只核记录与真实文件/指纹，报告为 `ACCEPTED_SOURCE_RECORD_CHECKED`；不把它改名成原生尾帧绑定通过或画面通过。

不用尾帧：`decision=independent_start`，`source_id=null`，给真实 `reason`，复制正文与 `copy_instruction` 一致。

## 3. 分阶段入口及既有门禁对接

`python check_pipeline.py --manifest current_stage.json [--profiles stage_profiles.json] [--report report.json]`。

11 个模式为 `rule_governance/source_lock/asset_review/voice_design/text_draft/text_final/handoff/platform_bind/pre_generation/media_review/patch`；各模式的实际必检 ID 见同目录 `stage_profiles.json`。这份表只定义检查分支，不重复正文骨架或另起治理流程。

可选 `task_kind=original/remake/rule_governance` 是另一轴：实际验证枚举与阶段适用性、输出本次任务类型，禁止规则维护冒充生产阶段，也禁止原创套用原片短镜例外。旧 manifest 未填时标 `legacy_unspecified`，不因此误拦；两类剧稿的源文、台词/发声者和改编授权实质判断仍由对应人工审阅承担，不声称程序自动理解原片。其他已批准项目例外仍通过有来源的 `prompt_profile` 明确传入，不靠任务名自动启用。

`voice_design` 的 4 秒、单人出镜、2–3 句、台词情绪及旁白闭口等由 `voice_design_review` 人工实际读稿核对；本工具只核当前审阅记录与版本，未声称机器理解了该试声提示词或听过生成结果。

通用 manifest 结构：

```json
{
  "stage":"source_lock",
  "task_kind":"remake",
  "sources":[{"path":"当前依据文件","sha256":"真实SHA","role":"rule"}],
  "artifacts":[],
  "checks":[{
    "id":"source_priority_scope_review",
    "status":"NOT_RUN",
    "reviewer":"实际审阅者",
    "evidence":[{"path":"真实审阅记录","sha256":"真实SHA"}],
    "reviewed_inputs":[{"path":"当前依据文件","sha256":"真实SHA","role":"rule"}]
  }]
}
```

路径相对 manifest 目录，也可绝对路径。必须实际完成后才记 PASS。人工必检项缺记录、缺审阅者、依据版本变化、覆盖不全均阻断。额外依据也核当前指纹，不只查最低名单。程序不因 `status=PASS` 四个字放行。范围内硬性必检不能用 N/A 跳过；未触发的附加检查可 `N/A+具体原因+真实记录`。

`text_draft/text_final` 的 `artifacts` 至少有 `role=prompt` 实际文件，入口实际调用单段机械检查。`asset_review` 至少有 `role=asset` 实际媒体与 `asset_registry:{path,sha256}`，该总表也应列入当前依据；入口核活动表双向唯一和媒体可读性，人工仍须实际看图。`media_review` 至少有 `role=media` 可读真实媒体；文字文件改后缀/只给角色标签不能替代。当前媒体读取优先 Pillow/WAV，其他音视频需环境有 ffprobe；读不到列未完成，不假装通过。

`handoff` 另带 `bundle:{root,continuity,audio_map,sample_root?,manifest?}`；continuity/audio_map/manifest 指向的依据也应列入 `sources/artifacts` 及人工记录版本覆盖。

`rule_governance` 的 `regression_tests` 指向真实 `report:{path,sha256}`，结果内须有 tests_run>0、空 failures/errors 及当前所有 `role=tool` 的 checked_inputs。

共识模式需要 `consensus_scope:[冻结逐项ID...]`，与检查项 `independent_consensus.items` 完整一致；不能漏掉未决项。每项为：

```json
{"id":"冻结项ID","total_points":10,"agreed_points":9,"blocking_issues":[],"root_review":{"reviewer":"根实际身份","initial_judgment":{"path":"独立初判文件","sha256":"真实SHA"}},"buddy_review":{"reviewer":"搭档实际身份","initial_judgment":{"path":"独立初判文件","sha256":"真实SHA"}}}
```

逐项至少九成且无阻塞，不能整批平均代替。真实独立思考和实质点是否合理仍由审阅负责，程序只防缺项、比例算错、同人充当搭档、旧文件和假空记录。

顶层输出既有门禁兼容的 `STRUCTURE_PASS` 或 `BLOCKED`；另有 `stage_evidence_status=STAGE_EVIDENCE_PASS/BLOCKED` 表明这里只通过结构与证据记录检查。有问题退出 1。将此 JSON 作为既有 `workflow_gate.py` 的本阶段专业报告，不取代既有规则读取、两遍检查或终查。当前平台/媒体状态不由该文件推测。

## 4. 真实回归记录

`python run_regression.py --report regression_result.json` 真正执行测试，结果含本次测试日志、运行数量、失败项和当前工具版本 SHA。临时夹具只写在本脚本目录的 `_test_temp/`，不会改变正式剧稿、平台页面或用户素材。

## 本地化配置（v1.2.3）

西语新制作清单增加localization_required=true及localization_profile={path,sha256}，配置同时作为source/artifact。check_pipeline在source_lock/text_draft/voice_design阶段调用包内check_localization.py的plan检查并保留真实未决提示；其他正式阶段采用production，不能由清单手填plan降级，并要求当前localization_semantic_review人工记录覆盖所有本阶段输入；不允许N/A跳过。无本地化声明的非西语旧合法任务不新增这个依赖。字段schema与空模板见references/localization/templates/project-profile.json。单独工具plan通过不代production或试听。

## 协作模式与提示输出

协作模式：本工作树R13或当前用户要求独立搭档时采用required，每项实质结论九成以上一致且必改关闭；缺独审不能降级。本机及任何强制宿主必须如实声明host_or_user_requires_independent=true。

对外在没有宿主/用户强制独审且实际无法取得独审时，允许best_available单方自审交付，明确“独立复核未完成”，不能称已取得双方共识或独审终稿通过；仍需当前文件、逐项结论、真实自检证据与未决说明。有独审能力则实际独审。不得把同一执行者伪装成两人。

机器清单collaboration默认policy=required。对外单方模式须显式policy=best_available、host_or_user_requires_independent=false、independent_available=false及真实unavailability_reason。independent_consensus仍列冻结全部items，每项root_review提供真实reviewer/initial_judgment，single_review_conclusion=adopt且blocking_issues为空；不伪填agreed_points。报告仅标SINGLE_REVIEW_RECORDED/NOT_AVAILABLE_SINGLE_REVIEW_ONLY，不代表九成共识。缺配置维持严格分支，宿主/用户强制不能被该模式绕过。

顶层warnings为可哈希的稳定字符串列表，warning_details保留来源文件/行号及含义；应接真实人工复核。STRUCTURE_PASS仅表示当前结构及记录检查通过，单方模式不获得独审或九成共识。

语音服务地区标签（如es-ES/es-MX/es-419）单独不判口音冲突；保真实参数并输出VOICE_LOCALE_PARAMETER_REVIEW，再核实际工具含义、发音和两地理解。明确仅本土/排除另一市场的生成限制仍核冲突，标签更改不能当实际试听完成。


## 5. 制作时码、冻结保护与交付一致性（v1.2.4）

1. 时长默认1.2—3秒、段<=30秒；allow_source_short_shots/short_shot_approval和正文历史声明均不能开放例外。
当前直接用户决定才可明确覆盖：check_bars.check_file(path, profile)的profile：
{
  "timing_policy": {
    "authority": "current_direct_user_decision",
    "current_request": true,
    "source": {"path": "绝对路径/本轮用户决定.txt", "sha256": "真实64位SHA", "quote": "源文件内逐字用户决定"},
    "scope": {"segments": ["EP01_A"]},
    "min_shot_seconds": 1.2,
    "max_shot_seconds": 3,
    "max_segment_seconds": 30
  }
}
省略数值沿默认；全部数值须有限正数且min<=max。scope必须逐段列明；不能靠remake类型或历史字符串默许。source相对TXT同层，推荐绝对路径。程序核quote/file/hash/scope，用户决定真实性仍属来源审阅。

2. production入口复用现有check_continuation_audio：
check(root,continuity,audio_map,...,production=config)在既有延续/Audio/HTML检查后实际调用production分支。
同文件check_production(root,discover_segments(root,segment_manifest),config,mode='handoff')可供既有生产脚本复用，不另起门禁。
CLI原有参数之外增加 --production config.json。
config：
{
  "source": {"path": "当前/全剧提示词与源映射.json", "sha256": "当前SHA"},
  "protection_source": {"path": "冻结原包/全剧提示词与源映射.json", "sha256": "冻结SHA"},
  "profile": {},
  "reviews": [],
  "technical_column_changes": []
}
source及protection_source、reviews证据路径相对root（推荐绝对路径）。source支持episodes[].segments[]或segments[]，每段id/prompt/duration/shots/asset_codes/audio_codes。逐镜start/end/duration与所有现存render_*、planned_range、author_planned_range、episode_planned_range必须同真实TXT时码；source_*和original_timing不当生产时间误报。
源保护：按origin_segment_id/origin_shot_index回核冻结原包镜数镜序、原句/发声角色/声型/Audio/词序/source_range/source_shot_ids，八栏默认原样保护；不会为消摄影重复误报而改原画面。

3. 声窗明确timebase：fragment.planned_speech_range、planned_segment_speech_range为段内；episode_planned_speech_range为本集；planned_start/end_offset_in_shot为相对当前画面镜的偏移。默认planned_speech_range限当前镜；planned_line_range允许覆盖同段该完整声句，不能越段；episode镜像与本集累计核对。
合法VO及现场声都可跨画面切点。fragment显式audio_window_may_cross_picture_cut=true、cross_cut_audio=true、planned_timebase='segment'，且有speech_id、完整planned_line_range、完整词边界标记、continuous_utterance_plan_basis时，仍须核该speech_id全部原声片段同发声者/声型/Audio、冻结源原句/词序对应，片段声窗连续并完整覆盖line_range且段内。全部核对后才允许跨当前画面镜，不允许越段或改词。词窗及声窗相对镜偏移可以为负或超过画面镜长，但段内/本集镜像仍须一致；声音不因画面切镜硬断。
旧格式未存逐词planned_word_windows时，不伪造其存在，也不直接将合法跨画面窗报为越镜错误；保留CROSS_PICTURE_AUDIO_PLAN_REVIEW，要求精确段/镜/当前TXT hash及来源/语义复核证据，文字计划不等于听审。已有逐词窗则实际核词序/三时基，并保留SOURCE_BOUND_CROSS_PICTURE_AUDIO_PLAN_CHECKED提示。仅布尔标记不能豁免完整声句计划、来源对应、跨段或词序问题。
fragment.planned_word_windows[]：
{"token_index":0,"text":"95%","expanded_pronunciation":"noventa y cinco por ciento","planned_shot_range":[0,0.8],"planned_range":[2,2.8],"episode_planned_range":[26,26.8]}
逐词text仍是原token，不把数字展开回写原句。核token_indices/词序/词数/三种窗口镜像、每词正长度、不重叠、不越片段/实际段、首末边界与fragment声窗一致；普通分支还须镜内，合法有源跨画面分支按完整片段窗核，不硬卡画面镜。时间窗是计划，不能计词证明听感。

4. 受保护的来源复核：
{
 "code":"SOURCE_CAMERA_REPEAT_REVIEW",
 "segment":"EP01_A", "shot":2,
 "document_sha256":"该TXT当前SHA",
 "source":{"path":"真实源证据","sha256":"真实SHA"},
 "evidence":{"path":"本次逐项复核记录","sha256":"真实SHA"},
 "reviewer":"实际审阅者","reason":"具体来源与范围理由","conclusion":"preserve_source"
}
可用code为SOURCE_SHOT_SIZE_REPEAT_REVIEW、SOURCE_CAMERA_REPEAT_REVIEW、SOURCE_BLACK_TRANSITION_REVIEW、ANIMAL_NATURAL_MOUTH_SOURCE_REVIEW、TECHNICAL_CUE_WORD_WINDOW_REVIEW、EQUAL_TIMING_SEMANTIC_REVIEW、CROSS_SEGMENT_AUDIBLE_GAP_REVIEW、CROSS_PICTURE_AUDIO_PLAN_REVIEW。摄影review从profile.protection_reviews传；production的config.reviews自动传入。只接受精确段/镜/当前TXT hash及真实source/evidence hash；review有效仍保留warning_details；缺/旧review不放行。硬时长、缺栏、声句/镜序/代码等不允许reviews吞掉。动物仅处理原片自然嘴部动作的特定口型范围，不泛化解除其他画内人物闭口。
纯黑过渡的景别不适用只在镜头栏同时明确“纯黑过渡画面”与“无可见实体”、且SOURCE_BLACK_TRANSITION_REVIEW当前逐镜来源证据有效时采用；该无实体镜的景别None断开相邻景别链，不将前后两镜拼成相邻。普通未知景别即使误传此review仍报错；原八栏不因此补造景别或改画面。
跨段gap以最近有真实声片段的终点至下一有声片段起点计，中间所有无声镜均计入。相同speech_id或上一原句未完而存在gap就列risk，原片既存反应gap可精确review，不是硬要求所有gap为0。

5. 精确技术cue变更不使用一般reviews：
{"kind":"technical_continuation_cue","origin_segment_id":"EP01_A","origin_shot_index":9,"column":"音效","before":"逐字旧cue","after":"逐字新cue","source":{"path":"冻结原包JSON","sha256":"与protection_source相同SHA"},"evidence":{"path":"实际源核记录","sha256":"真实SHA"},"reviewer":"实际审阅者","reason":"该无声镜的承接冲突说明"}
只允许原镜及现镜均无speech_fragments的精确非发声技术承接cue；适用于音效栏，以及旁白/对白栏中无引号原句、末尾仅技术括号变更且发声者/Audio前缀完全不变的cue。不得因栏名把非台词技术cue误当原声句；也不得把有引号的原句、发声者/Audio变化、画面动作变化纳入例外。必须逐项源镜/列/before/after/sourceSHA/evidence全匹配，改动仍留SOURCE_TECHNICAL_COLUMN_CHANGE_RECORDED。一般原句、画面内容、其他八栏改动不能靠模糊白名单绕过。

6. check_pipeline的text_final/handoff强制production_consistency（kind同名）实际执行，不能用N/A跳过。例：
{
 "stage":"handoff","task_kind":"remake",
 "sources":[{"path":"绝对当前source.json","sha256":"当前SHA","role":"production_source"},{"path":"绝对冻结source.json","sha256":"冻结SHA","role":"protection_source"},{"path":"绝对continuity.json","sha256":"当前SHA"},{"path":"绝对audio_map.json","sha256":"当前SHA"},{"path":"绝对segment_manifest.json","sha256":"当前SHA"}],
 "artifacts":[{"path":"真实提示词TXT","sha256":"当前SHA","role":"prompt"}],
 "bundle":{"root":"真实剧交付根","continuity":"绝对continuity.json","audio_map":"绝对audio_map.json","manifest":"绝对segment_manifest.json","production":{"source":{"path":"绝对当前source.json","sha256":"当前SHA"},"protection_source":{"path":"绝对冻结source.json","sha256":"冻结SHA"},"reviews":[]}},
 "checks":["仍按既有stage_profiles逐项附真实manual/consensus记录，不用此示例字符串充当记录"]
}
production source/protection_source也须列sources/artifacts，人工记录覆盖全部本阶段输入。text_final核文字/源/时码；handoff再核逐段真实素材文件SHA/代码覆盖、单段HTML及全剧实际所有HTML中的逐段复制和copyAll整集镜像。复制一致不能代替八栏/时长规则。

原创适用范围：production一致性检查也适用original，但不强迫新原创伪造原片/冻结改稿对象。config可显式"protection":{"required":false,"reason":"本次原创新写，无已冻结改稿对象"}，仅在check_production(...,task_kind='original')或pipeline stage task_kind=original且未带protection_source时有效；报告PROTECTION_NOT_APPLICABLE。该合法原创新写分支的整句跨画面仅核当前同句身份、词序/词窗及连续计划，不查不存在的original_shots；保留必需人工源剧本语义复核，输出ORIGINAL_CROSS_PICTURE_AUDIO_PLAN_CHECKED，不称冻结源保护通过。已有稿受保护优化、remake或未声明task_kind均保留默认严格分支。source与protection_source不能是同一resolved路径；原稿未改可冻结为独立副本，路径不同但SHA相同合法。
原创尚未采用结构化生产JSON，可在上述无保护对象分支显式"source_mode":"text_files"，从已列真实TXT解析时码/镜序及代码，handoff继续核所需素材/复制。不得仍带source生产JSON引用；pipeline若sources/artifacts存在role=production_source/production_source_json/production_json/prompt_source_json的JSON，拒绝降为text_files。只报告SOURCE_TEXT_FILES_PARSE_ONLY，不核不存在的JSON镜像、不声称源片保护通过；现有manual源剧本/语义复核仍必需。
API task_kind参数沿check_continuation_audio.check(...,production=config,task_kind='original'|'remake')传入；CLI新增--task-kind；check_production(...,task_kind=...)同理。无该参数保留严格默认。

7. 输出issues、warnings稳定code列表、warning_details带范围/当前hash/review状态；source_sha256/protection_source_sha256及镜/段数量。STRUCTURE_PASS/FILES_CHECKED只表示当前文件与证据记录；未证明原片语义、真实音频播放、原生绑定或用户接受。

8. 回归：run_regression实际发现test_production_checks.py，报告含新production模块/新测试SHA。原run_regression遇失败对象无法JSON序列化已修为真实测试名字符串，可保存失败报告。
# 可读素材对应表交付补丁 v1.2.6

后续每集每段必须提供HTML及UTF-8 TXT素材对应表，要求唯一来源为`references/08_资产写法与代号登记.md`第八节。内部JSON仍是机器输入，不能作为用户对应表或主查看入口。普通text_only文字检查不要求未来网页；实际export（包括pending_audio的trial文字交付）始终生成并核查可读表。

段manifest可额外显式指定四个相对交付根的路径：`material_html_path`、`material_text_path`、`episode_material_html_path`、`episode_material_text_path`。不指定时发现段目录`本段素材对应.html/.txt`，集目录`本集素材对应.html/.txt`；兼容已交付的`01_本集素材代号对应.html`和`本集素材代号对应.txt`。文件名可通过显式路径适配，不重命名媒体。

内部段素材JSON的每个实体资源需有`code`、真实`name`（或本人`speaker`）、`file`，图片另含`kind`（person/scene/prop等），音频`route`明确用途；文件SHA等原要求保留。待补音频在`pending_audio`保存code/speaker/channel/status和file:null；同一Audio多用途允许合并展示，不当作新资源或强要未来样本。

可读表每行四项为代号、对应名称、类型/用途、文件/状态；待补文件显示“待补，无文件”。HTML以`section id="EP01_A"`等范围区分段，可见h1/h2/h3段标题同时标“第01集 A段”或“EP01_A”，表格单元格分别放四项；TXT以“第01集 A段”或“EP01_A”开始段块，实体行形如`Image1001 = 姓名 | 人物 | 文件.png`。检查真实单元格与TXT同行，不接受data-*、注释、别段或脚注中的正确词替代；正确行不能挽救同码冲突行，section id也不能挽救错段可见标题。临时imageA等只说明身份和无独立图，不伪造实体资源行。

`readable_material_maps.write_bundle(root, files)`同源输出集段表和当前范围的独立全集表；`check(root, files)`检查缺表、码名用途文件精确对应、段覆盖、入口是否仍指JSON、不可迁移的本机绝对路径及相对文件存在。独立全集表若已输出也一起回读。handoff/pre_generation经`check_continuation_audio`及`production_checks`接入；这不代替实际浏览器、剪贴板、听看或原生绑定验收。

