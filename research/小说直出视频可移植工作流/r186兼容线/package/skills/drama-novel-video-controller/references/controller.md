# 状态接口

## 统一接收与分阶段目标（0.3.0）

`init` 传 `project_id`、`source={path,sha256}`、`workflow_intake={path,sha256}` 和可为空的 `settings`；来源与接收记录 primary 实际文件一致。接收记录遵守 `workflow-intake/1`；登记不代表创作放行。新创作时对实际操作逐次核目标、来源、卡点、语言和授权；`freeze`、`claim`、`reserve` 均受守门。creative 的 spare 必须显式传 `action`，其他队伍按 asset_plan/prompt；按集领取未冻结时以接收范围核集数。原版 video 默认不要求 HD，hd 目标要求 HD；final 默认要求 HD，明确 `settings.require_hd=false` 须另提供 `settings.require_hd_decision` 文件引用，绑定项目、原源 SHA、require_hd=false、授权者、用户决定和 evidence。init 不强制预算、SFX 或平台信息；付费及平台阶段仍核实际额度、授权和引用。

来源集号和制作集号分别记录。原片、显式分源制或卡点重分集时，`scope.episodes` / `source_episodes` 不推断制作集号；实际制作范围使用 `scope.production_episodes`，经共享 `production_episodes(record)` 解析。总控规划、领取、目标验收和已有媒体范围按该结果核对；有明确制作范围时，资产与提示词项目目标集也须完整一致。缺制作范围时允许只读分析，但新资产或提示词创作依共享门槛阻断。

`status.selected_goals` 逐项重验已选目标。`selected_goals.binding_in_scope` 由本次目标及来源决定；为 true 时 `formal_ready` 与顶层 `blockers` 保留正式平台准备与授权检查，其余路线的顶层 `blockers` 反映已选目标的首个未满足条件。`materials` 在 `selected_goals.details.materials` 显示规划模式、未标作失效的已登记素材数、已登记提示词出口数与交接登记状态；是否可交付仍按 `selected_goals.complete`。未齐项按实际依赖接续。`goal-record` 接 `goal`、专业 `project`、`scope`、`outputs` 和 `review`，资产目标运行当前固定包 `asset_plan.py check --action deliver`，新制作的提示词目标运行当前 `prompt_workflow.py check --stage delivery`。提示词目标均要求已由 `project-render` 实际核验的出口 `render_id`；提示词目标和production交接均再次验证该render关联的原生project/export/state，登记或实际输出变化后不能沿旧render放行；均核项目、接收记录、范围、源、输出和三方审阅。review 中 `subject_sha256` 为 `{goal,project_id,source_sha256,project_sha256,scope,outputs}` 的排序紧凑 UTF-8 JSON SHA256，另含 project_id、goal、scope、observation、open_issues=[]、evidence、author 及三方独立记录和讨论。文字 localization/script 目标传 `handoff`，先用 `module` 登记 text 及当前正式 `hit-drama-novel-adapter/scripts/unified_text.py` 和合同，再运行该专业结构/来源/逐段映射及真实审阅绑定验证；具体 handoff 格式见该专业入口。记录与结构检查不能证明语义审阅真实完成。仅部分目标时 `finalize` 逐项重验后结束所选范围；完整 final 保持下文严格成片验收。

只做资产可 `freeze` 传 `mode=asset-only`、`asset_project` 和 `review_evidence`，先绑定 asset module，实际运行固定资产包 `asset_plan.py check --action plan`；冻结真实资源需求 ID/正式码/身份/集数/计划文件名/拥有者和处置，仅 system 且 generate/variant 可做 image 预留，预算、授权和结果未知限制不变。审阅 subject 为 `{project_sha256,resources_sha256,scope}` 排序紧凑 JSON SHA256，并绑定项目、范围和三方独立审阅。无需提示词项目或音色。

只做音色可 `freeze` 传 `mode=voice-only`、现有资产与提示词专业项目及审阅证据，复用双方需求、图片和 voice_routes，只消费已存在的规划，不要求本轮细化九栏。沿正式图、真实音色提示词与任务记录预留，人工采用图和实际 MP3 逐项登记与三方审核；`status` 对每个必需音色复核解码、音频来源、本人图、设计、成功任务和审核。已有音频按有据 import 复用，不虚构生成任务。

旧 `novel-video/1` 状态仍可读；没有 intake 时不得新创作。`bind-intake` 显式传 `workflow_intake` 与真实用户 `decision` 引用，决定绑定 project_id、原 source_sha256、新 intake_sha256、user_decision、authorized_by 和 evidence；保留历史作品、预算和审核，不补造卡点或地域。source_kind=script 时专业提示词可用原剧本；有据保真规范化稿通过专业提取 handoff 绑定，提示词项目置于 `sources.extraction_handoff`，资产项目置于顶层 `extraction_handoff`；实际改编稿经已选 script/localization 专业目标审核，无需伪造小说。提取专业检查固定为 `unified_text.py extract`，输出文件路径和摘要必须与实际采用稿一致。novel 的 preserve/有限 relocate 保留原小说协议和回指；novel+adapt 使用与原小说、范围及三方审核绑定的已采用内部改编剧本，不伪造轻转写映射或把小说冒充剧本。

同一项目分阶段改目标、授权、添加非正文来源的 derived、补充卡点或调整口音时，用 `update-intake` 指向新的不可变接收记录及真实用户 `decision`；决定绑定 project_id、previous_intake_sha256、intake_sha256、authorized_by、user_decision、evidence。旧记录、原预算、未决任务和已验收成果保留；部分目标已 finalize 时保留完成历史并开放新目标，完整 final 后仍须明确修订。若制作范围原先未知，在尚无冻结、创作工件、历史领取/提交或费用时可仅追加明确 `production_episodes`，且原始来源范围与正文地域/语言不变；真正改变主来源、制作范围或正文地域/语言时，现有 `update-intake` 拒绝原地变更；`impact` 只计算受影响依赖并在 apply 时撤回，不替换来源或接收记录，不能承诺其后即可原地恢复。需要继续时，先确认受影响成果及用户决定，按当前能力另行明确新项目接收；旧项目和作品保留，不刷新哈希绕过。已有创作后改变卡点返回影响待审，不把旧作品刷新哈希当成通过。

新增或变更口音不撤销无关文本；音色 artifact 登记时绑定实际采用的当前 accent 与决定文件，voice_samples 和完整 ready 复核其一致性。历史音频未绑定当前口音或口音变化时，可通过 `voice-accent-bind` 引入绑定项目、音频 SHA、范围、当前口音决定及三方独立实际听审的真实证据，无须自动重生音频。

目标为提示词、资产等时，`source-adopt` 按实际内容传 `goal=localization|script` 和专业文字 handoff，可登记内部文字前置，不额外增加文字交付目标或声称用户验收。preserve 的保真翻译、relocate 的文化适配用 localization 并须有实际 localize 授权；adapt 的完整改编用 script 并须有实际 script 授权。专业检查使用 `--purpose prerequisite` 并核来源、范围、内容映射与三方审阅；首次采用核实际授权，后续只读复核使用 analyze。保真格式提取另按提取合同检查。

video 在创作前先 `source-preflight`，输入 `project`、`adoption` 及当前实际 `action`；该 project 可以只有 project_id 和 workflow_intake，不必已有批次或细稿。首次 script/localize 用 analysis-only 阶段，核真实原片分析及三方审阅，无需预造尚不存在的剧本；下游 asset/prompt/voice 消费剧本前须升级为双父 preflight。纯提示词目标可 `freeze` 传 `mode=remake-preflight` 和同一 adoption 作为 `review_evidence`，再按范围领取创作。专业 preflight 核当前双父、各自独审讨论、原片身份和已存在的映射，并将已采用的剧本实际文件与资产、提示词输入对照；创作 claim、freeze 按操作再核授权与同一采用证据。记录固定 adapter、pipeline、prompt remake contract 和双父阶段所用 prompt 规范化执行包清单的 SHA，代码变化须在无活动任务时重新 preflight；已有 production 时保持同一采用并附绑定旧新代码、现存未失效作品和测试输出的真实兼容审查证据。联合 freeze 另传同一 `remake_adoption`。成稿交接、提示词目标及正式 production 必须通过 `unified_remake.py check` 和固定提示词包 draft 原生检查，验证完整声句及跨段覆盖；只读复验用 analyze，实际新创作仍核对应授权。前置通过不代表细稿、语义或媒体验收通过。

已有媒体由 `import-media` 登记 `scope`、逐集 `episodes` 文件引用、ffprobe、review；各媒体须是当前 intake 来源，探测有声画流，review 的 subject 为 `{project_id,scope,episodes}` 排序紧凑 JSON 哈希并有逐方 actual_view_listen 审阅。`goal-record` 的 post 目标以同范围 `outputs`（集号到视频引用）、同源和三方看听记录验收；review subject 为 `{goal,project_id,inputs,scope,outputs}` 的排序紧凑 JSON 哈希。已有媒体 final 继续核全范围 MP4/SRT/ASS、逐集 SFX、装配和全片实际看听三方审查；`assembly.raw_sha256` 逐集绑定已登记输入，不虚构平台预留。若 final 要求 HD，输入每集视频短边至少 720；是否采用仍须真实审阅。

调用 `python scripts/controller.py COMMAND --root PROJECT --data FILE.json`，`status/doctor` 不需要 data。输入中的文件引用统一为 `{"path":"绝对路径","sha256":"小写 SHA256"}`。项目状态在 `work/novel-video.json`，每次变更另写唯一事件到 `work/novel-video-records/`；锁 `work/novel-video.lock` 排他创建，不能按超时自动抢锁，遗留锁先核实活动进程。事件与状态不是防篡改账本；不能证明人工判断真实。

## 可移植配置与本机验证

`NOVEL_VIDEO_CONFIG` 可指向配置 JSON；未设置时，从 `--root` 向上查找 `novel-video.config.json`。文件中的 `skills_root`、`project_root`、`temp_root`、`cache_root`、`tools`（`ffmpeg`、`ffprobe`、`python`、`ego_browser`、`dreama`）和可选的 `reference_library`、`design_learning_file`、`sfx_library` 均是路径，相对路径按配置文件所在目录解析。四个根路径必需且非空；可选库及单项工具未配置时可省略或设为 `null`，已配置的路径必须非空。有配置时，`NOVEL_VIDEO_SKILLS_ROOT` 必须与配置的 `skills_root` 指向同一实际根，冲突报 `SKILLS_ROOT_CONFIG_MISMATCH`；无配置时可独立指定环境根，再按逻辑安装根或 `CODEX_HOME/skills`（缺省 `~/.codex/skills`）定位。项目安装器将技能放在项目 `.agents/skills` 时，配置 `skills_root` 为 `.agents/skills`。路径仅声明和报告；使用 `--root` 及原有明确文件引用的接口不变，不能借配置替代作品的来源和审核证据。

所选技能根必须是实际启用的技能入口：总控仍核对相应专业包当前清单、全部在册文件及固定哈希；候选目录只有被明确选为该测试环境的技能根时才可测试，不能据此宣称已正式安装。`doctor` 的 `installed_here` 仅表示本包位置与所选技能根相符，并不证明宿主已启用；资产、提示词和音效入口存在与哈希单独列出。旧机器绝对路径证据标记 `HISTORICAL_EVIDENCE_NOT_MIGRATED`，结果为 `NOT_VERIFIED`。`doctor` 返回 `offline_test_command` 与 `offline_test_cwd`，在指定工作目录使用当前 Python 重跑合成测试；媒体测试从 `NOVEL_VIDEO_FFMPEG` / `NOVEL_VIDEO_FFPROBE`、配置 `tools` 或 PATH 查找工具，缺失会报告 skip；真实项目、平台、实片和用户验收仍须分别核验。

## 新项目和规划

整包项目允许安装器登记的 `.agents`、`.novel-video`、`novel-video.config.json`、`AGENTS.md` 或实际优先的 `AGENTS.override.md`；初始化前核该项目配置、受管文件、治理文件和当前总控脚本指纹。安装中断、改过受管文件、指令入口不符或未知根文件继续阻断。`work` 除当前锁外必须为空，`outputs` 必须为空；先在 `.novel-video/preflight` 做治理准备，完成 `init` 后再写制作资料。普通独立新项目仍接受原 downloads/work/outputs 入口，不据此接入旧剧。

- `init` 按上方统一接收合同，项目使用新目录；已有非空 work/outputs 不作为新项目。`platform_kind/platform_project_id` 可前期缺省，之后用 `platform` 补齐。
- 完整素材路线 `freeze`：`asset_project`、`prompt_project`、`review_evidence`。读取资产 requirements 和提示词 resources、code_design、voice_routes、coarse_segments，按来源类型验证源、两侧采用脚本 SHA、制作语言对应的采用人名、明确 `prompt_resource_id`、entity/state、formal_prompt_code、图片码与范围、用户/系统所有权；根据 requirement 的 `short_name/planned_version/planned_extension` 返回完整文件名。输入应为不可变版本副本：原文件继续变化会触发 stale。西语制作按 name 取采用名；其他语言优先使用对应的 name_语言代码，缺失时使用 name。合法 disposition=describe 需求保留在专业来源，不建独立图片；主角/主要配角不能借此跳过必需图。输出只是规划，不证明图片、声音或内容采用。单资产或单提示词目标不强行走此联合冻结。
- `project-segments`：输入 `prompt_project`，从其 batch 生成逐段内容寻址投影，返回 `segment_files`；投影必须逐项等于专业原 batch。此投影是作品版本依据，不是新的资产账。`project-render` 另接收 prompt_project、prompt_export、prompt_state（现有正式登记文件引用）和renderer_file（固定出口fixed_export.py），先以当前专业verify-delivery核同项目、同一已登记HTML及音频包装模式，再用baseline_text取得逐段复制正文，创建前后复核并返回render_id；该 render_id 纳入 bind-production。源集范围及连续边界仍以专业结果为准。

## 专业交接与正式放行

- `module` 登记 `name`（asset、prompt、sfx、text）、producer_version、contract_major、semantic_fingerprint（64 位）、producer_file 和 contract_file；asset/prompt 还需 execution_manifest（其 bundle-manifest.json）。总控读取原清单并核每个在册执行文件哈希、执行修订和版本；prompt delivery 的 execution.manifest_sha256/revision 与资产报告 checked_inputs 必须对应已固定包。仅 helper 改变也会被发现。后续兼容更新还需 tested_before 与 test_evidence；test_evidence JSON 必须含 before、after、当前各未失效产物的 subjects、status=pass、reviewer、observation、open_issues=[]、test_output 引用。主版本变化拒绝。记录检查不证明报告真实性。
- `bind-production` 接收 asset_project、asset_handoff、prompt_project、prompt_report、prompt_export、segment_files、render_id、review_evidence、ffprobe、ffmpeg 引用。读取真实 drama-flow/1 production 导出及 prompt-generation/1 delivery 报告，核 report.checked_inputs、真实原表、producer version、代码与项目/小说/剧本来源、完整集数、图片及本人音频路径/hash、提示词实际采用资源的 asset_resource_id/asset_code、实际段图/声音引用及相邻边界；ffprobe 核实图片解码，声音要求真实 MP3 且 ffmpeg 量测峰值高于 -80 dBFS；解码结果缓存按媒体 SHA、实际工具 SHA 和检查版本绑定，续接仍核文件与工具 SHA。程序并不认证本人声线。review_evidence JSON 需绑定 project_id、prompt_project_sha256、prompt_subject_sha256、prompt_export_sha256、scope、reviewer、observation、open_issues=[]、evidence 引用。音频 item 的 controller 接口扩展为 `provenance={mode,reason,evidence,source_image?}`：`mode=image_conditioned` 时 `source_image={prompt_resource_id,sha256}` 须为实际生成输入并与本人当前采用图一致；通过本总控付费生成时，provenance.task_id 与 voice_prompt_sha256 必须对应实际成功任务、所用提示词和本人图；artifact 与 production 两条入口均检查生成历史，不得省略 reservation_id 绕过；`mode=audio_only` 仅限 `origin=import` 的有据复用或 `origin=synthetic_fixture` 的显式合成测试。规划阶段的本人图候选或 design.video 不能冒充实际来源，缺失保持阻断。新音色制作仍须先选本人已采用图与样本提示词。字段保留在专业音频 item，不新造素材账；总控负责该扩展校验。早期图片登记需实际 ffprobe 解码；系统图只要存在本总控生成历史，登记时必须提供对应成功且待验的 `reservation_id`，未决任务保持阻断，无法用其他任务冒充本图；导入图无本控生成历史则不虚造付费记录。早期音频 artifact 引用真实 audio_resources、ffprobe、ffmpeg 和 reservation_id，并核 MP3 非静音，登记时保存实际源图、音色提示词与证据；旧 artifact 缺来源时走 voice-source-preview→attach-voice-source，独立审阅后撤回旧审查并复核实际消费者。资产实际生图模型沿 handoff 的 item.provenance 及其专业生成记录回查，与执行智能体的模型分开；导入图不得猜测生成模型。总控对声明真实性和艺术质量不作认证。

- `binding` 需 receipt 和 review 两个文件引用。receipt 写 project_id、platform_project_id、segments；每段有 id、series_id、storyboard_id、readback=true、evidence，以及逐依赖 references（id、code、entity、native_id、file_sha256、readback=true、evidence）；还需逐段 model=九梦2.5 Pro、quality=当前采用稿正片制作第1集720p/其余集480p、seconds=实际选中的时长档（默认字符串“智能时长”，已有符合原段首时长校验的整数回执继续可读）、quoted_cost、settings_evidence、prompt_projection_sha256 与 saved_prompt 实际回读文件。画质使用该prompt冻结行的单项scope制作集号判断，不按原片源集号、卡ID或范围首项推断；集号不明先核清。review 绑定 receipt SHA、该批各段、native_node 和三方实际证据；可按单段追加，无须全剧先填完。已登记且receipt/review与现有binding完全一致的旧480p回执保留可读，供既有raw/HD/成片链复核；新video费用仍须报价、binding实际画质及当前本集默认三者一致，不沿旧480p回执新发首集生成。正式 video/hd 预留前核目标段全部引用；不可把码文本当作原生节点。
- `raw` 写 logical_id、kind=video|hd、reservation_id、file、native_evidence、qa。qa JSON 绑定 project_id、logical_id、kind、成功 task_id、file_sha256、adopted=true、actual_view_listen、observation、evidence、三方独立审阅与讨论。它登记真实下载与实际审核，不下载、不审核。HD 须先有原始 video 采纳记录；voice 无 HD。

- 每项 `artifact` 输入冻结行的 id/code/kind/entity/state/owner/scope/dependencies、file、stage_evidence、producer/producer_version/interface_version、author 与 evidence_kind（text、media、native_node、actual_view_listen）；图片附 version。已登记对象经 `review` 记录 author_review、main_review、partner_review，各含 reviewer、observation、version=subject SHA、at、evidence；三人不同且在 discussion_at 之前独立完成，另有 discussion、open_issues=[] 和 scope。所有项齐、审查当前、模块当前、平台信息存在后 `status.formal_ready` 才为 true。实际平台调用和逐卡回读由专业执行者负责。
- `plan-repair-preview` / `plan-repair` 用于第一次 production 前补齐首次图片/音色设计（该项不得已有付费或生成记录、码/版本不变），或同一需图 v01→v02：旧 ID、正式码、身份、范围不变，先绑定新旧资产/提示词与目标范围，再三方独审；只撤回实际受影响项，未知音色/提示词映射先补证，原计费记录保留。非目标设计比较排除专业首审/讨论，不能只比是否存在设计。`impact` 输入 targets、apply 和 change_evidence；仅在实际完整专业映射上计算消费者及边界。apply 后，若新本人图、音色须先制作才能形成新交接，使用 `repair-stage-preview` / `repair-stage` 审阅同身份、同范围的暂存计划，登记并审阅新图，再用原逻辑音色 ID 执行预留、任务回执、实物来源和独立审阅；暂存期间正式门禁持续关闭。原成功任务及实际费用保留，未知任务不能被清洗；换图改变声音输入时需明确新设计决定。最终接回核对暂存计划的身份、范围和实质设计，仅允许计划中的待图变为实际采用。历史基线仅供对照，不视作当前音色。`rebind-production` 接收新一版全部 production 引用和 asset_project，保持稳定 IDs/正式码，核非影响项相同、撤回受影响及边界审查；受影响已采用视频的任务仍保留成功与实际扣费、旧 QA，并标记为被新版本取代。新生成按原逻辑 ID 累计次数，改变设计另需明确授权，未影响段及未知未决预留不清洗。scope 或依赖无法限定时必须先复查范围，不刷 hash 代替审查。


- `extend-preview` 输入新 asset_project、prompt_project，返回新增稳定 ID 和 subject_sha256。确属新发现且经 author/main/partner 各自独审后，`extend-plan` 再带 review 登记；可在首次 planning 阶段执行，旧实物和无关审查保留。若已有 production，期间保留旧记录但禁止正式放行；新实物齐备后 `extend-bind` 允许 pending→adopted 的预期文件变化并按冻结身份/需求/来源/范围核新版本，旧 ID、码、身份和非目标设计实质不能删改（审阅元数据例外），旧依赖只能增加新 ID；只撤回新增依赖所涉及的消费者和相邻边界，新增项单独审查。复杂改写或 scope 缩减不借增量入口洗白。

## 并发、费用与声音

`claim` 输入 owner、phase、episode、resources、actual_runtime_slots 和 execution（model、reasoning_effort、spawn_call_id、spawn_evidence 文件引用）；creative 另需 team=asset|prompt|spare。资产执行者在按资产对象分工时用 `resources` 登记其唯一对象键（如 `asset:<需求ID>`），省略 `episode`；分镜执行者按制作集领取 `episode`。同一资产或同一分镜文件仍由唯一执行者写入。实际参数及证据必须来自执行时 spawn 记录，不编造。主代理和讨论搭档占两位；asset+prompt 共最多六位、各自最多四位，另有一名 spare，默认 3+3 而可 4+2。平台 claim 需本次明确制作范围内 ready；每次共享界面操作先 lease account-clipboard-focus 并执行 platform-action，操作完成即 unlease，允许不同集的任务并存；跨集仍须避免共享资源冲突。`release` 可在暂停时释放；`transfer` 要有旧 owner 已退出的 exit_evidence。共享账号焦点、剪贴板、上传、预算及渲染应显式申领；工具不会识别宿主实际容量。`pause/resume` 不调用平台。

`design-preview` 调用资产专业 plan_fingerprint（剔除输出版本等元数据、保留实际提示词和母图，专业函数排除首审与讨论）或按音色实际提示词/本人图、段落及所有实际依赖 SHA、已采用原片计算操作设计指纹，`reserve` 在提交之前使用该指纹和冻结 logical_id、kind=image|voice|video|hd、design_sha256、amount、授权和持有 budget 资源的 owner；结果未知时禁止重试，`resolve` 以真实 task_id、状态、actual charged 和 task_evidence 结算。视频/高清预留另需绑定目标卡当前参数及报价的 quote_evidence。任务成功后仍待实审；`reject-quality` 接实际文件与三方拒收证据。媒体质量问题先实际核可用镜头及相邻承接，在既有拒收和影响记录中按问题、授权与现有映射选择最小处置：保留可用镜头、剪辑调整、更正输入、补短镜或重生整段；未知提交先查询结果，未决预留不得清洗。处置仍受既有授权、次数、费用和实际范围约束，不另建预算或素材账。拒收后仍按同一逻辑项累计次数，已采用或待审不可自动重试。已审通过的现行图片/音色不可在不先撤回的情况下又被拒收或自动重试。原始加两次同设计尝试；超出或换设计前 `authorize-retry` 引用用户真实决定 JSON（project_id、logical_id、kind、design_sha256、additional_attempts、authorized_by、user_decision、evidence）；预算变动先 `budget` 绑定前额度及用户新决定。用户负责的图片禁止系统生成。HD 是否要求按目标及用户明确决定，预留前须真实原片采用及看听证据，声音禁止 HD。

`sfx` 正常模式读 `_sfx_timeline.py` 的 `sfx-timeline/v1` receipt、manifest、原视频、输出音效，校声音检查和逐事件覆盖；输入 mixed_video、audio.py 的 mix_report、review_evidence、producer_version、ffmpeg；receipt、输入和模块 pin 的 producer_version 必须一致；验证原声加效果的实际混音文件及 ebur128 true peak；测量失败或大于 0 dBTP 则阻断，不自动套额外响度目标。所有事件已 present 时用 `mode=existing`、manifest、mixed_video、review_evidence、ffmpeg，不生成静音轨；每项必须有实际检查依据。审查证据同样绑定作者、主代理和搭档各自实际观察、时间与讨论。程序不替代看听。

`finalize` 需完整 scope、每集 MP4/SRT/ASS、各集 SFX 交接、逐段已采纳视频（若要求高清则高清也需采纳）、FFmpeg 装配清单、执行报告和锁定时间轴的 assembly_evidence，以及绑定输出文件集合的全剧 actual_view_listen QA、三方独立记录和讨论；验证视频与音频流、字幕内容标记；QA 须逐集绑定成片/字幕 SHA，实际确认字幕可见、音效和无 BGM。成功后停止继续生产，不含 BGM 或发布。`assembly_evidence` 需 project_id、scope、kind=ffmpeg、timeline.timebase=locked_edit、timeline.file、manifest、execution_report、reviewer、observation、open_issues=[]、evidence、raw_sha256（逐段）与 pre_sfx_sha256（逐集）。完成 QA 的 subject_sha256 为 outputs JSON 用 `ensure_ascii=False, sort_keys=True, separators=(",",":")` 编码后的 SHA256。`doctor` 检查所选技能根下本包位置、资产/提示词/SFX 入口及其 SHA；历史离线证据未迁移，结果保持未验证并提供本机重跑命令。真实项目、平台和实片始终分别标未验证。

## 打戏条件分支

在当前采用源的实际场次里判断是否发生攻击、格挡、交锋或对抗接触；单次攻击局部调用，不扩成完整大战。威胁对白、比喻、普通拦路和未发生交战的追逐不因关键词触发。没有打戏直接继续原流程。

命中时实际读[打戏设计适配版](../../higgsfield-fight-scenes/SKILL.md)。给它现有源定位、场次/事件和动作ID、当前人物/道具码、手物与空间、起末态及允许细化范围；不改来源、胜负和伤情。动作设计直接回到同一创作计划，由[提示词打戏入口](../../drama-prompt-generator/references/fight-scenes.md)消费后继续细镜头、原检查和导出，不另设打戏审批或第二套素材/镜头/声音账。

资产与提示词沿原并行依赖推进。普通缺图先按已定身份和代号写，只有结构、接触或可达性确需实图时的局部等待；其他动作/场次继续。总控已完成的有源动作设计不在提示词阶段重做，未完动作与原末态接续，旁白完整性、声主情绪、快推、画幅和时间精度沿原主项。

这是一条内容判断与专业调用路径，CLI不自行识别打戏或启动另一个Agent/平台。现有运行包、采用设计与审稿依赖继续核当前指纹；新增依赖或改变动作后沿原准备与失效机制复核，旧作品不自动迁移。素材或生成阶段仍按原授权，安装本分支不产生平台调用权限。

## 人物音色库

先查当前项目已采用的声音。有复用权限时，可在同一共享人物音色目录查语言、口音、声型、声线描述和情绪，复听后选择适合当前角色与年龄阶段的样本。库是本地媒体目录，由执行时显式指定；便携工作流使用接收方自己的库目录，项目来源、声音及库目录不随包分发。

新样本由提示词技能按10秒以内、两句连续强情绪出稿，默认6秒，具体时长按两句自然清楚说完所需安排；代填技能执行音频准备，不补句或插静默填时。旧4秒制作方案继续封存，现行样片设计预览和新增音色预留接受当前5—10秒设计，不再固定10秒。既有提交和原项目采用事实沿原记录核验。保留本次提示词、任务ID与原版视频；提取的 MP3 经技术核验并实际看听，确认单人出镜发声、两句连贯完整、强情绪与本人稳定声线兼容、无掩盖人声的声音后，才收录可用音色。只测到文件时长或非静音不等于连续有效人声。项目已生成但不适合复用的样本保留原项目审查和采用事实；用户否决的样本标不合格，不进入可用音色库。

使用本技能目录内 scripts/voice_library.py。FFmpeg 与 FFprobe 使用本项目实际配置的路径。

~~~
python -B -X utf8 <脚本> probe --audio <已提取MP3> --sample-contract voice-video/2 --ffprobe <FFprobe> --ffmpeg <FFmpeg>
python -B -X utf8 <脚本> --library <人物音色目录> add --data <实际收录记录.json> --ffprobe <FFprobe> --ffmpeg <FFmpeg>
python -B -X utf8 <脚本> --library <人物音色目录> search 西语 克制
python -B -X utf8 <脚本> --library <人物音色目录> get <库条目ID>
~~~

收录记录复用实际文件引用与听审，字段如下。

- sample_contract 与真实样本设计对应。file 为实际MP3的 path、sha256。language、accent、mode、description、emotion 写实际听到的语言、口音、声型、声线和演出情绪；声型沿 dialogue/offscreen/vo/os。未判明的口音如实写明。描述分清稳定声色与这次情绪。
- source 填 project_id、task_id、video、prompt。后两项用当次实际源视频及已提交提示词的文件引用。收录时探测视频轨实际时长，10秒是媒体上限，不是固定片长；上限允许帧率造成的一帧取整误差，MP3仍按解码有效时长核不超过10秒。合法短样本与既有10秒样本分别保留实际时长，不因新默认6秒误拒已有样本。auditory_review 用现有 status=pass、subject_sha256、reviewer、scope、evidence 结构绑定同一MP3和真实听审记录。
- probe 读取真实MP3流并核可解码及有效声音。新样本以解码样本数除以采样率得到实际有效时长，避开 MP3 封装和编码填充。当前 prompt 音频 item 填 sample_contract=voice-video/2、duration_seconds，并将输出 probe 对象和对应实际证据留在 reviews.technical。原项目的历史已采用音频沿其现有审核与绑定事实核验。
- add 原样复制MP3，以完整文件摘要为稳定条目ID。同一字节再次收录复用原记录。search 可组合词查询已有分类与描述，get 回读条目和实际MP3哈希。库内条目ID与项目Audio代号分别使用。
- 取用时核当前采用角色、语言/口音、年龄质感和声型，按本项目命名交付同字节MP3，项目既有 voice_routes 及 audio item 记录本项目 Audio 归属与实际听审。总控按 audio_only、origin=import 引用库条目和本项目采用证据。原始生成项目仍保留自己的真实图像和任务来源。平台上传与绑定按现有授权和回读执行。

## 当前待核

同源新码合成项目已由资产/提示词真实 CLI 输出接入，总控正式 gate 与两集合成成片流程已跑通。测试中的媒体、人物与审查声明仅为程序 fixture。本地离线验证不可视作用户采用、平台保存、实片看听或剪映验收。实际 receipt 的全量语义、相邻边界的精确性、用户新决定的真实性和媒体内容均须独立审核。`fixture_only:true` 的 entries 仅供单元测试，不能作为正式账。

执行包按 asset manifest 的 package_name 或 prompt manifest 的 name 对照当前正式启用路径及全部文件；当前包变化先完成真实兼容验证，历史作品与有效审核保留。涉及单段主配角实际需图时，提示词 sources.asset_plan 必须绑定同一资产项目快照及其资源文件。正片默认智能时长，逐卡实际回读及提交报价均在 seconds 字段记录字符串“智能时长”。已有固定秒数回执沿原整数校验。音效混音报告核当前正式 audio.py 的实际路径与前后 SHA、输入视频和主声的路径及前后 SHA、主声音轨、实际执行 argv 和日志、音效混合图、输出映射与实际视频时长；缺证或不符阻断。单段人物采用粗分段实际出现集合判断，已登记的盘点行须一致，缺少人物出场不放行。
## 已有成果交接

接收表为 `existing` 且所选目标均为 `prompts` 或 `assets` 时，沿同一原生项目的采用原文、逐项规范化回指和当前采用稿核来源。提示词仍走 `project-render`、`goal-record`，使用真实原生 project、state 和 HTML。已有资产在 `goal-record` 传 `existing_prompt_project` 与 `asset_handoff`，输出同时包含当前专业资源表和交接文件。正式资产入口运行 deliver 并核实际交接的执行清单、项目、范围、代码、实体状态、版本与文件。无图文字需求沿资产计划核，保留原生项目和已交付文件。资产审阅对象在通用 subject 增加 `existing_prompt_project_sha256`。

原生交付的执行清单与当前提示词模块有差异时，执行者可在 `project-render`、提示词 `goal-record`、`status` 和 `finalize` 显式传入 `--existing-prompt-manifest PATH SHA256`，使用已核可信的项目原执行清单及摘要。它必须同时与工程已采用清单和原生 state 登记一致，清单内执行文件逐项回读，并使用其真实 `verify-delivery`。后续登记与状态回读核该次实跑绑定的输入、输出和执行文件，发现变化时重新走原生验证。提示词审阅对象增加 `prompt_state_sha256` 和 `prompt_execution_manifest_sha256`。当前正式模块照常登记和核验。已有原生出口复验采用这一接法。新的创作、正式生产绑定和平台操作沿各自当前入口。

已有成果同时选资产和提示词时，允许按原接口逐项登记新项目：两项尚未指向同一提示词项目的中间状态不能完成或 finalize，单目标仍保持原有交接约束。提示词目标的验证结果、`status.selected_goals.details.prompts.prompt_execution` 与部分目标 `finalize.details` 返回实际验证的执行清单、版本、修订及与当前正式 pin 是否一致，`frozen_existing` 表示复验原冻结执行包，`current_formal` 表示当前正式包。资产 deliver 每次真实重验，不按报告内容缓存放行。

