# 生成片段对照与时序参考

生成结果沿用既有专业交接与审核。每个采用的视频单元用内嵌 `source_comparison` 记录本单元全部目标镜头的对照；缺字段的旧单元为 `LEGACY_UNVERIFIED`，不得宣称效果已验。当前任务明确要求对照时调用方设 `required=True`，缺失即阻断。实际重看原片与生成视频，对镜头运动、动作过程、人与物的接触及前后连续分别留下具体观察；失败或待核保持未通过，按现有流程修正。程序仅核声明、路径、文件摘要和时间范围，不证明审阅者真实看过、像素内容正确或媒体效果达标。

文件引用均为 `{ "path": "...", "sha256": "..." }`，相对包含该引用的交接文件或来源映射文件目录解析。`source_comparison` 使用：

- `protocol: "remake-generated-comparison/1"`、当前 `project_id`、`reviewer`、当前 `source_map` 引用和本单元实际采用的 `video` 引用。
- `items` 与调用方传入的有序 `targets` 一一对应且顺序一致，镜头输出区间按此顺序向前且互不重叠，允许镜头间留空；`target`、`source_shot_id` 必须与当前 source_map 对应镜头一致，原片直转必须具备真实源镜 ID；重新设计按当前采用映射记录，可以没有源镜 ID。
- 每项 `output_span: {start, end}` 为生成视频内秒数，`evidence` 是非空可回看图片或视频文件引用数组，`checks` 包含 `camera`、`action`、`contact`、`continuity`。每个检查含 `status: "pass"` 或 `"allowed_change"` 及具体非空 `observation`。
- `allowed_change` 仅用于对应事件的 `execution_mode: "redesign"`，其检查内 `decision` 必须引用该事件当前采用的同一决定文件；不得用于 `source_transfer`。实际内容是否符合该决定仍需专业审阅。所有引用文件的当前字节进入返回的绝对路径 `files`，调用方应将其纳入交接快照并持续核变化。

图片/视频证据通过后缀和当前摘要检查，程序不验证其可解码性或图像内容；提供实际可打开、能支持观察的证据并由审阅者核查。输出时长通过同目录 `source_evidence.probe_video` 读取视频流，检查无效时码与越界。

时序参考在计划单元可省略；存在时为 `temporal_reference`：`mode` 为 `analysis_only` 或 `required`，`purpose` 为 `motion`、`camera`、`performance` 之一，`file` 为视频文件引用。`analysis_only` 只供分析，不得称平台生成输入；若实际回执提供 `file`，必须与计划引用同一实际文件和当前摘要。`required` 的 `capability` 必须有 `status: "verified_supported"`、实际 `model_id`、当前能力证据文件引用 `evidence`；实际回执含 `status: "native_bound"`、同一 `file` 和 `model_id`、非空 `native_id`、`native_node_verified: true`、真实请求或原生节点证据文件引用 `request_evidence`。未验证、未知或不支持的能力不能放行；仅将视频加入通用引用列表不构成原生绑定。

调用 `validate_temporal_reference(planned, actual, plan_base, receipt_base)` 返回的 `NATIVE_BOUND_DECLARED` 是已核字段与文件的声明，不是本程序对平台能力、请求内容或真实原生绑定的独立认证。须由实际操作和专业回读检查证据，且本校验不调用平台或发起生成。

逐集对照片尾时，连看生成或剪辑版本从最后一个剧情动作到实际末帧，听完最后一句。按[片尾处理](adaptation-policy.md#原片片尾定格与收尾特效)复核：已排除的包装没有回到片尾，最后的动作、话尾和悬念仍成立。叠加效果改用正常画面的，只在对应 `redesign` 事件引用采用决定核差异。用于生成的尾帧或时序参考也要实看，选保留剧情里的干净画面；带收尾效果的原片帧可留作分析对照。发现生成或后期又加回原片定格、收尾特效，返修该片尾。

## 两种现有调用方的落点

独立复刻读取已采用 `reference_plan.units[].temporal_reference`，实际绑定回执在同单元 `temporal_reference` 返回原生记录；计划相对路径以计划 JSON 为准，实际引用以回执 JSON 为准。每个单元保留对应的有序 `source_targets`；生成结果把 `source_comparison` 放在同一单元回执中。

统一总控读取 `prompt_project.remake.temporal_references[段ID]`，原生绑定回执 `segments[]` 在同段记录 `temporal_reference` 与实际 `model_id`。计划引用相对 prompt_project 所在目录，实际引用相对 binding receipt；分析用原片不得填成 native_bound。`raw` 接受的既有实际看听 QA 文件包含 `source_comparison`，其中引用相对该 QA 文件所在目录，比较其同段全部当前映射目标与实际 `file`；HD 对自己的实际文件另核。新记录的对照依赖进入现有复用检查，变化后不能沿用旧对照。

当前新 analysis submit、binding 和 generation handoff 均强制当前证据或对照，不以旧状态缺合同字段作为豁免；未知合同值拒绝。旧 accepted/verified 事实不被改写，同一冻结回执的幂等读取仍沿原规则。单独调用只读辅助校验且未要求当前制作时可返回 LEGACY_UNVERIFIED，不能把它作为新提交的通过结果。

