# 候选包完整性前置修复与验证（2026-10-22）

## 本轮触发

Codex复查统一入口后发现：入口文字和职责划分一致，但程序原有候选前置只核数组存在、曲目ID和集数对应，**不能保证“BGM候选完成后才能精剪”**。用内存资料复现的两个反例都通过了前置检查并调用了模拟编译器：

- 逐段分析和时间轴条目只有`episode_id`，没有实际分析、秒点或来源；
- 时间轴起点20秒、终点10秒（倒序），主曲ID不在候选池中。

原有正向测试也使用这种简化占位包，因此216项固定测试仍全部通过，未捕获该遗漏。

修复完成后另做一轮独立对抗审计，又发现并修复了非当前时基藏倒序、parts部分空值绕过数值检查、请求数量被低报target抹平、`sources`只登记不核字节、若干不可哈希类型抛`TypeError`等缺口；下面一并记录。审计未发现当前真实候选包被误伤。

## 程序修改

`scripts/sound_workflow.py`新增`track_duration_seconds`/`candidate_timeline`/`candidate_parts`/`candidate_package_check`等，由`bgm_inputs`在现有项目/集数/选曲检查之后、调用编译器之前执行，返回全局候选池供选中ID越池检查；本地来源文件另由`bgm_inputs`核字节并加入冻结。拒绝即抛`WorkflowError`，不调用编译器、不写草稿、不新增冻结状态。错误码按对象分组，均可回查：

- 曲目：`BGM_CANDIDATE_TRACK_METADATA_INCOMPLETE`、`BGM_CANDIDATE_TRACK_DURATION_MISSING`、`BGM_CANDIDATE_TRACK_USAGE_OR_AUDITION_MISSING`；仍保留`BGM_CANDIDATE_TRACK_IDS_INVALID`。
- 池：`BGM_POOL_ID_INVALID`、`BGM_POOL_METADATA_INCOMPLETE`、`BGM_POOL_TARGET_INVALID`、`BGM_CANDIDATE_REQUESTED_COUNT_INVALID`、`BGM_POOL_TARGET_MISMATCH_REQUESTED`、`BGM_POOL_SHORTFALL_INVALID`、`BGM_POOL_SHORTFALL_MISMATCH`、`BGM_POOL_SHORTFALL_UNDOCUMENTED`；仍保留`BGM_POOL_MEMBERS_INVALID`、`BGM_POOL_TRACK_MISSING_OR_DUPLICATED`。
- 逐段分析：`BGM_CUE_ANALYSIS_INCOMPLETE`、`BGM_CUE_EVIDENCE_MISSING`、`BGM_CUE_TIMEBASE_INVALID`、`BGM_CUE_POOL_INVALID`、`BGM_CUE_REGION_REFERENCE_INVALID`、`BGM_CUE_SEGMENT_DUPLICATED`。
- 时间轴：`BGM_REGION_ID_INVALID`、`BGM_REGION_EPISODE_INVALID`、`BGM_REGION_KIND_INVALID`、`BGM_REGION_TIMEBASE_INVALID`、`BGM_REGION_TIMEBASE_MIXED`、`BGM_REGION_TIMELINE_INCOMPLETE`、`BGM_REGION_TIMELINE_MISSING`、`BGM_REGION_TIMELINE_INVALID`、`BGM_REGION_TIMELINE_OVERLAP`、`BGM_REGION_TIMELINE_GAP`、`BGM_REGION_POOL_INVALID`、`BGM_REGION_TRACKS_INVALID`、`BGM_REGION_TRACK_OUTSIDE_POOL`、`BGM_REGION_TRACK_TOO_SHORT`、`BGM_REGION_AUDITION_STATUS_MISSING`、`BGM_REGION_SEGMENT_COVERAGE_INVALID`/`MISMATCH`、`BGM_REGION_SEGMENT_ORDER_INVALID`、`BGM_REGION_PARTS_INVALID`、`BGM_REGION_UNKNOWN_TIMELINE_MISSING`。
- 包级来源与未验项：`BGM_CANDIDATE_SOURCES_INVALID`、`BGM_CANDIDATE_SOURCE_WITHOUT_LOCATION`、`BGM_CANDIDATE_SOURCE_SHA_INVALID`、`BGM_CANDIDATE_SOURCE_MISSING`、`BGM_CANDIDATE_SOURCE_CHANGED`、`BGM_CANDIDATE_LIMITATIONS_MISSING`。

检查口径：

- 逐段分析必须有段ID、事件/画面依据、视角、音乐功能、默认池、区间引用、证据路径与审查方法，并与音乐区双向对应。
- 配乐区主曲必须是所在池成员；备曲也须在本池且不同于主曲；缺备曲须有`gap_reason`/`limitation`/`shortfall_reason`说明。
- **每个在区间里出现过的时基起止组都检查**，不只看当前时基：必须成对出现，且同时为null或同时为有限数；倒序/零长/负值放在非当前时基也拒绝；当前时基与通用`start_s`/`end_s`必须一致。未知时长必须写显式成对null，缺键报`INCOMPLETE`/`MISSING`，不冒充未知。
- `parts`须属于本区并使用与本区同一时基的绝对秒；本区时长已知时必须全部为数值、落在区间内、首尾贴合且连续，单边null或越界都拒绝。
- 已知时长按同一集、同一时基检查非负起点、正长度、无重叠；无据空隙拒绝，显式`gap_reason`或同组存在未知时长区间时不武断数值连续。未知时长检查入退触发点、集段覆盖和段序，按未知时长不适用处理（`NOT_APPLICABLE_UNKNOWN_DURATION`语义），不把0或null当成数值通过。
- 同一集同一时基内按包内数组顺序核段序，后一区间不得从更早的段开始；段内换曲允许相邻区间共享边界段。
- 曲目须有标题、作者、来源、可得时长（`duration_s`或可解析的`duration`，解析值参与“曲长不短于区间”检查）、标签、使用资格和试听状态；池须有名称、目标数、缺口数，缺口必须与实际成员数一致并有原因；`requested_candidates_per_emotion`存在时`target`必须与之一致，差异须写明`target_basis`/`count_override_reason`。
- 包须有`sources`和非空`limitations`；登记本地`path`的来源须带64位SHA并与实际字节一致，变化或缺文件都拒绝并加入冻结；只有URL/ID的网络条目按登记处理。
- 不可哈希/错误类型（列表池ID、对象默认池、列表mode等）必须给`WorkflowError`域错误，不向调用方抛`TypeError`。

边界不变：该函数只核身份/结构与关系，不认证艺术适配、真实试听、录音版本接线、用户授权真实性或项目数值审计（精确秒点与parts逐段数值覆盖仍由项目候选规范核）。不替代画面版本、时间线、fps、秒点映射及写入授权检查。

## 文件改动

| 文件 | 改动 |
|---|---|
| `scripts/sound_workflow.py` | 新增时长解析、逐时基时间轴、parts、候选包检查与来源字节校验，`bgm_inputs`调用并复用返回池；输入类型域错误化 |
| `tests/test_unified_entry.py` | 夹具升级为完整内存候选包；新增占位、倒序/零长/负起点/单边null/缺键/非有限/非当前时基、越池、缺口与请求数量、覆盖与段序、parts、来源字节、未知时长等拒绝/接受用例，共55项 |
| `tests/test_picture_handoff.py` | 候选夹具同步升级（含本地来源文件），画面交接用例语义不变，41项仍通过 |
| `SKILL.md` | 精剪入口说明补充“结构不完整候选包在prepare前阻断且不调用编译器” |
| `references/unified-entry.md` | 增列程序检查字段、逐时基/parts/来源/段序口径与已知/未知时长处理；复验计数更新 |
| `references/bgm-candidate-package.md` | 交付检查补充固定入口机器检查与项目数值审计的分界 |
| `references/execution.md` | 整理输入处补充候选完整性检查；复验计数与本轮记录链接 |
| `references/candidate-completeness-update-20261022.md` | 本记录 |
| `backups/before-candidate-completeness-20261022.json` | 修改前文件快照（按1.4.0封存清单校验字节） |
| `manifest.json` | 版本1.5.0，重新封存全部文件SHA |

## 验证

全部使用当前包代码与内存替身，未知文件读取直接失败，不调用外部编译器、不接触真实草稿或媒体：

| 套件 | 通过 |
|---|---:|
| `test_scoped_regressions.py`（执行保护/SHA故障注入） | 81 |
| `test_bgm_flow_contract.py`（BGM研究与制作文档分界） | 11 |
| `test_picture_handoff.py`（已保存画面/版本/映射） | 41 |
| `test_unified_entry.py`（统一入口与候选完整性） | 55 |
| 本包合计 | 188 |

同轮只读复跑相邻两包既有回归：粗剪画面交接生产方12项、通用曲库身份去重与合法移除39项，均通过；三包合计239项。依赖外部编译器的`tests/test_workflow.py`集成测试在本机因编译器测试夹具引用缺失路径不可运行，且其context早于固定入口新增前置，本轮未运行、未计入，也不据此声称集成通过。

本机发布身份另核：`doctor`（不带runtime）通过，返回技能1.5.0、编译器1.2.0、4条兼容规则身份一致；`package_integrity()`核对封存清单通过。`doctor --runtime runtime.local.json`失败于该本机配置的`native_codec.helper`仍指向已不存在的旧迁移包路径，属于本机外部配置漂移，与本轮代码/文档改动无关；本轮未修改该配置，也未据此声称真实剪映/native能力通过。

真实候选包兼容性只读交叉核对：`两个房间_BGM候选与时间轴_20261022_v01/outputs/两个房间_BGM候选与时间轴.json`（SHA256 `0c911f3fb2d337e41439fcc8ca677a69f3ea949c0a1a4198bf0d7a2589553807`，29曲/4池/126逐段/67区间/130来源）通过新检查；其130个本地来源文件逐一核字节，全部存在且SHA一致。该包与任何项目文件均未修改，仅用于防止新检查误伤当前格式；其中相邻区间共享段内换曲边界段的写法已被明确接受。历史格式包（如`上校_BGM情绪池与时间轴_20261021_v01`使用`emotion_pools`/`primary_library_id`字段）不在当前schema内，按统一入口原有规定需在项目中整理显式适配副本后使用，不能直接冒充当前候选包。

已记录为边界的判断：同一段可由不同时基的两条区间分别表示（按不同时基组检查，不视为重复覆盖）；parts按与本区同一时基的绝对秒解释；缺备曲原因须写在区间本身，仅池级`basis`不算。这些是显式schema口径，不是漏检。

独立对抗审计（另一次只读会话）对完整包做了33项变异及13项补充探测，并复跑上述套件与封存检查；其发现已全部纳入本轮修复或明确记录为边界，未发现当前真实候选包被误拒。

## 未验与后续

- 真实剪映执行、原生回读、实际听审、GUI可调性、授权真实性均未由本轮验证或改变。
- 程序不替代项目候选包自带的精确秒点/parts数值审计；若项目验证结果变化，仍须重新核受影响区间并新建run，不能只刷新哈希。
- 集成测试`tests/test_workflow.py`的夹具与固定入口前置已脱节，需要单独一轮按其外部依赖恢复后更新，本轮未伪装其为通过。
