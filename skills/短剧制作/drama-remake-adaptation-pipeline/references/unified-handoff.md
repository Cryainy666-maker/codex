# 统一总控原片交接：只读接口 1.1

用户选定原片复刻后，由 drama-novel-video-controller 按本次范围接入此接口。参考视频仅按用户指定的用途交给当前制作路线。本接口不创建旧 adaptation-pipeline 状态或锁、不调用旧 accept、不伪造用户答复。先用 preflight 核当前来源与内部专业结果，细提示词就绪后用 check 核映射，再按实际目标运行提示词原生完整 draft 或交付检查。三方真实审阅、实际看听、完整声句语义与用户接受仍由执行者负责，不能由 PASS 自动声称完成。

```text
python -B skills/drama-remake-adaptation-pipeline/scripts/unified_remake.py analysis-preflight --project PROJECT --adoption ADOPTION --action script --require-source-evidence
python -B skills/drama-remake-adaptation-pipeline/scripts/unified_remake.py preflight --project PROJECT --adoption ADOPTION --action prompt --require-source-evidence
python -B skills/drama-remake-adaptation-pipeline/scripts/unified_remake.py preflight --project PROJECT --adoption ADOPTION --action asset_plan --require-source-evidence
python -B skills/drama-remake-adaptation-pipeline/scripts/unified_remake.py check --project PROMPT_PROJECT --batch BATCH --adoption ADOPTION --action analyze --require-source-evidence
```

首次制作原片对应的剧本或本地化前，使用 `validate_analysis_preflight(project_path, adoption_path, action="script")`，仅要求真实 analysis、三方审阅和相应 script/localize 授权，不要求尚未创作的 script 父；不能拿它替代后续双父预检。

Python：`validate_preflight(project_path, adoption_path, action='prompt')`、`validate_handoff(project_path, batch_path, adoption_path, action='analyze')`。preflight 的 action 可为 analyze/localize/script/asset_plan/prompt/voice，按统一 intake 的对应目标及真实授权检查；实际开始创作须传实际行动，prompt/asset_plan 会执行卡点门槛。analyze 仅只读复验，不授权创建或修改。check 默认 analyze，便于后续用户仅授权 binding/video/hd 时复用当前已审稿；新创作仍须另外核真实行动。成功 PASS 只表示文件与结构条件，返回 `content_review_performed=false` 和 `full_sentence_coverage_verified=false`。

preflight 允许尚无 batch、细镜或提示词映射；若项目已引用 remake.source_map，则检查已有父表与 unit 血缘，空 entries 不伪造内容。它核当次授权、当前来源、分析与剧本映射、二者的派生及审阅、原视频身份和当前采用剧本，返回 `script_path`/`script_sha256` 供调用方与资产或提示词项目真实 script 比对。check 还运行提示词原生 remake_contract；完整字符覆盖、声句顺序与跨段句界须另运行当前提示词 `prompt_workflow.py check --project <项目> --stage draft` 及阶段适用检查，该命令使用自己的任务锁并可能恢复已有事务。此附加检查不能被本只读 preflight 或 check 替代。

## 真实采用与当前双父

`adoption.json` 协议 `remake-internal-adoption/1`，包含 `project_id`、与 intake.scope 一致的 `scope` 对象、`authorization` 和 `decision` 文件引用，以及 `stages`：analysis-only 阶段只需 `analysis`，双父阶段须含 `analysis`、`script`。文件引用 `{path,sha256}` 相对所在 JSON 解析。每阶段包含 `source_map`、`reviews`、不可变 `intake_snapshot`、该阶段历史 `authorization` 引用及 `paywall_sensitive` 布尔；analysis 必须为 false，script 根据实际是否设计付费结构如实填写。script 阶段另含 `manuscript` 文件引用，必须与 script 表 `adopted_script` 指向相同当前文件且该文件在 intake.sources（可为 derived）。阶段授权文件必须与该阶段历史 intake 的真实授权证据为同一文件。当前与各阶段历史的原始来源、scope、localization（不含声音 accent）一致时，允许 goals/authorization 或非正文 derived 变化；analysis 的 source-scope 比较单独排除后续才确定的 `production_episodes`，原始范围其他字段与来源、语言仍严格核对，历史审阅仍绑定当时实际 scope；script 与下游必须绑定完整当前制作范围。analysis 和未设计收费结构的 script 不因后续卡点确认而撤销审阅，`paywall_sensitive=true` 的 script 必须核 paywall。动作仍核当前权限，旧审阅不改写。内部采用只代表授权范围内实际决定，不是用户 accepted。

analysis/script 表为 `remake-source-map/1`，含本项目 ID、准确 stage 与真实 entries。script.parent_maps 使用 role=source_map 指向当前 analysis 文件及 SHA，每个 script 事件通过 source_event_ids 沿 analysis 实际事件继承，保留 unit_ids；预检调用提示词原生规范化检查该实际采用稿非空，父表单元必须覆盖规范稿全部当前范围。视频来源或发生重分集的新资产/提示词创作，须在 `scope.production_episodes` 明确制作集号，前置 helper 会按实际创作动作检查；预检按该制作集范围筛选。原片集号和 `scope.episodes` 不自动等于制作集号。直接转译逐项保留真实源镜标识、实际原视频、起止位置及顺序。删除、合并、替换用 dispositions 记录有效理由、真实目标与采用依据；不能遗漏原事件。analysis 每一 source_shots.video 须匹配 intake 当前真实来源，source_kind=video 时每个 primary 原视频须有源镜，真实视听和全时长覆盖仍由专业审阅完成。新创作的 script redesign 事件须有真实 decision 依据。

提示词映射已存在时必须引用上述 analysis、script 两父的当前版本；已有条目的 source_event_ids 须指向 script 实际事件、unit_ids 属于这些事件的已采用单元。preflight 不要求覆盖尚未编写的单元；完成后 check 和原生 draft 再核整体镜头、完整声句与实际范围。

## 每阶段三方审阅

`reviews` 为 `{author,main,buddy,discussion}` 四个不同记录文件的引用。每份 author/main/buddy JSON 须有：相同 `project_id`、`stage`、该阶段历史 intake 的 `scope`、`subject_sha256` 等于对应 source_map 当前 SHA、`intake_sha256` 等于该阶段历史 intake_snapshot SHA、`paywall_sensitive` 等于该阶段真实依赖标记，`phase` 对应作者/主/搭档，三个互不相同的 `reviewer`，`status=PASS`、`open_issues=[]`、实际 `observation`、非空 `source_positions`、`sources` 文件引用数组、各自不同真实 `evidence` 引用、含时区 `created_at`。sources 必须覆盖该阶段历史 intake 的全部真实来源及 SHA；每份记录应写与本阶段有关的实际观察及位置，程序不能认证观察本身。

discussion JSON 绑定相同项目、阶段、范围、历史 intake SHA、paywall_sensitive 和 subject，`phase=discussion`、`status=PASS`、`open_issues=[]`、`agreement=true`、具体 observation 和不同 evidence；author/main/buddy 身份须与初判一致，并以 `author_initial`、`main_initial`、`buddy_initial` 引用各自原记录。讨论 created_at 须晚于三份初判。时间和文件仅核记录顺序与版本，不能替代真实先独判后讨论。

示例和负例只用 `tests/synthetic_preflight_fixture.py:video_preflight(base, action)` 与 `tests/synthetic_full_remake_fixture.py:full_video_fixture(base)`，均显式 SYNTHETIC，不可当真实用户、真实原片或真实审阅。旧独立复刻包装仍先要求真实用户 accepted，再复用原父表纯检查；统一内部采用不升级为用户验收。

声音 action 仍须当前 intake 的 accent；音色方案和媒体效果由声音专业入口另核。asset_plan/prompt 的实际创作始终核当前卡点。


