# 分享测试版状态

本页是现行Artlist和本地音源批量声音编译接口。本地音源用[用户曲库协议](user-bgm-library.md)的 `user_library` 分支。剪映站内素材的选择和原生引用见[站内音频入口](jianying-catalog-audio.md)，只加音效、只调音量走[局部声音入口](unified-entry.md#只加音效或只调音量)。


声音 prepare/commit 仅接受已冻结证据的剪映原生隔离副本，先按[11.7后台副本配置](backend-117.md)设置。下文选曲、画面交接、授权、候选复核及保存回读要求照常执行；doctor 不会替接收者认证原生重开。

> **11.7 后台副本版：声音及源片段绑定的粗剪可写入已确认的原生隔离副本。** 真实安装保持11.7，独立组件不安装或降级。粗剪仅支持已核验的1倍速主视频轨、独立音轨和完整保留/移除的普通字幕，先生成外部候选再核范围提交；未知效果、变速、多画面轨或字幕被切半时拒绝。原稿不在可写范围，接收者须在自己的版本完成副本后台更新、保存和重开。详见[后台配置](backend-117.md)与[粗剪方法](roughcut-117.md)。

# 固定执行接口

## 适用阶段与候选含义

仅BGM动作范围的plan/context字段、来源冻结、已有音效保护及完整声音制作默认值见[统一入口范围协议](unified-entry.md#仅处理bgm的明确范围)。prepare和保存回读均采用该范围；未显式绑定时仍走完整声音制作。

本接口仅用于批量声音编译、草稿写入、保存回读及事务恢复，不是BGM候选研究的前置条件。新任务按[统一入口](unified-entry.md)分流。需要新选、换选BGM时按[候选包规范](bgm-candidate-package.md)准备研究资料。只有实际使用本批量接口时才要求如下事务输入。研究阶段不为满足本接口自动读取目录外规则、编译器或其他技能。

本页“候选”均指prepare生成的编译候选；曲库研究形成的BGM候选包不是编译候选、prepared或candidate_review.json，不能直接作为提交依据。以下草稿身份、规则读取、选择方式与依赖要求均属于本接口的实际制作阶段。

技能与编译器位于同一分享目录；请使用接收电脑的 64 位 Python。
首次使用前设置本机 FFmpeg、FFprobe 和剪映适配器，不要沿用作者的路径或哈希。
唯一执行脚本：技能目录中的 `scripts/sound_workflow.py`。下文用 `python` 和 `sound_workflow.py` 简写，实际使用已核绝对路径；相对测试入口以本技能目录为工作目录。`<任务目录>`等均是调用者须替换的占位，不是已存在的文件。

本地编译器及其真实SHA、已兼容规则集合登记在 `compatibility.json`。不要在每个任务里重新拼装编译器。换电脑时应重新核依赖与规则位置、在隔离环境复验并发布兼容版本，不能直接复制旧runtime中的本机路径假称可用。当前编译器的完整字段示例和runtime示例在兼容配置所指的程序目录 `examples/`、`runtime.example.json`；属于必要且已安装的依赖。

## 音效选材前置

选用本地音效或短音乐时，按[本地音效库识别流程](local-sfx-library.md)复用允许范围、盘点及用途记录，本地批量素材按现行接口冻结路径和指纹。指定剪映站内音效时直接在站内选，按[站内音频入口](jianying-catalog-audio.md)核身份和可用写入方式。仅粗剪、字幕、BGM候选或仅调整已有BGM不询问或扫描库。未试听不得报已听辨，未听审试剪按用户明确授权。

## 声画桥接与事件连续性

声先画后、画先声后或同一声音跨镜时，先核当前采用的剪辑意图、真实声源和已保存画面时基，再在本次授权内确定落点。在声音精剪范围内，不为声桥移动已采用对白、改变发声者或提前泄露尚未揭示的信息；叙事或授权不支持时，普通切接仍成立，不固定提前量或要求每处使用声桥。

例如，同一次原有电话铃被画面切点分开，后镜接续实际余尾，不重新叠一遍完整铃声。源声确实再次响起，或铃声本身有节律性重复时，保留真实发生与节律，不能机械删重；同一音频文件仍可用于有依据的不同事件。

依据和未验项沿现有scene_review的method或其引用分析资料记录，不新增表或schema字段。没有真实音轨或可靠锁剪时基时，只保留有依据的候选接续关系；实际秒点与贴片听审保持待核，不能把规划秒点写成已经对齐或听审通过。

## 换曲原生回读审查

1. **方案核交接。** 对每次实际换曲标出前曲退出、新曲有效起音、预期淡化窗口、过桥声和关键对白。项目要求全程有底乐时，明确首帧、换曲及末帧的底乐来源。沿用通用规则的转场、短音乐、特写和指定强情绪检查；仅做用户明确指定的局部返修时核原有轨道保护和本次受影响的接点。
2. **写入和反算用同一时基。** 剪映原生 `KFTypeVolume.keyframe_list[].time_offset` 是源素材坐标。片段 1 倍速时，写入值为源入点加片段内时长；回读的实际时间线位置为目标入点加 `(关键帧源坐标 - 源入点) × 目标时长 ÷ 源时长`。例如源入点是 10 秒、距片段起点 32.5 秒开始淡出，原生点应在约 42.5 秒。使用现有编译器的边界处理。关键帧已承载原有线性增益时，片段基础音量按原生默认 1.0 表达（保存时可能省略）；同一窗口只用一套淡化，不和原生淡化叠加。
3. **候选和保存稿各查一次。** 回读取真实活动时间线，核原生 ID、实际源/目标范围、两条曲线和对应的出入窗口。现有声音检查器 `runtime/jy-batch-sound/v1/jybatch/vendor/check_sound_workflow.py` 可接收 `--native-snapshots-dir` 下的真实解码 `EP<集数>.json`，通过方案的 `native_segment_id` 关联曲线。发现窗口错位、越界、错误归零或双重淡化，按实际证据修到回读一致后再放行。缺真实保存快照时，原生曲线验收留待核。
4. **核有效底乐和观众听感。** 用已回读的真实曲源和曲线核换曲前、交叠中及交叠后的底乐。禁止留白的项目还核首尾和其它可能变静音的区间。片段重叠、波形、短窗电平及峰值用于定位问题；对白是否清楚、短音乐和音效是否有存在感以及换曲是否顺，按实际播放核。界面反馈返回时，先复查当前保存稿，并把本次矫正和复验记在原项目。对白、画面、字幕、音效和特效等本次未改的对象继续按原验收边界保护和核验。

## 输入由执行者整理

本轮“精剪”仅BGM、音效和声音衔接，不改画面。context新增bgm_handoff必填引用；实际研究包、选曲依据、项目/集数映射及完整plan内容哈希按[统一入口协议](unified-entry.md)整理。缺候选先完成候选，不能拿裸库、研究主备建议或旧context绕过。候选前置不替代下面的已保存画面与秒点校验；旧事务recover仍沿用原归属/备份保护。固定入口prepare前还会按统一入口协议核候选包结构完整性（逐段分析/来源/时间轴/主备曲池归属/已知与未知时长分别检查），该机器检查不替代项目数值审计、听感或授权。

用户提供任务与素材，执行者负责查文件、情绪分析和填记录，不把以下JSON交给用户手填。`path/sha256`是实际文件全部字节SHA，不用文件名代替身份。

`context.json` 示例结构（示例值必须替换为当前任务事实）：

```json
{
  "kind": "sound_workflow_context",
  "project_id": "实际draft_id",
  "scope_episodes": [10],
  "authorized_actions": ["prepare", "commit", "recover"],
  "user_request": {"path": "D:/当前任务/work/用户直接要求.txt", "sha256": "实际SHA256"},
  "bgm_handoff": {"path": "D:/当前任务/work/bgm-handoff.json", "sha256": "实际SHA256"},
  "scene_review": {"path": "D:/当前任务/work/声画分析.json", "sha256": "实际SHA256"}
}
```

`scene_review`本体：

```json
{
  "kind": "scene_sound_review",
  "project_id": "实际draft_id",
  "episodes": [{
    "episode": 10,
    "timeline_id": "实际GUID",
    "method": "实际采用的画面/对白/原片审查方法、时段和未验范围",
    "picture_handoff": {"path": "D:/本集任务/work/picture-handoff.json", "sha256": "实际SHA256"},
    "picture_version": "实际已保存画面版本",
    "timebase": "locked_edit",
    "sound_plan_object_sha256": "picture_contract.object_sha(实际完整plan对象)",
    "plan_timing_paths": [["episodes", 0, "实际声音列表字段", 0, "实际起点秒字段"]],
    "sound_points": [{"id": "实际事件ID", "basis": "source", "source_id": "实际源ID", "segment_id": "实际保留段ID", "edge": "start", "source_us": 5000000, "target_us": 3000000, "plan_path": ["episodes", 0, "实际声音列表字段", 0, "实际起点秒字段"]}],
    "sources": [{"path": "D:/本集实际视频或审查资料", "sha256": "实际SHA256"}]
  }]
}
```

`sources`可以是原视频、真实抽帧记录、对白、当前时间线冻结或具体分析资料；记录清楚用途。程序验证这些文件及绑定是否存在和未变，不认证它们足够理解剧情。`authorized_actions`照用户实际授权填写，不能为了命令能运行就添加。当前没有写入授权只填prepare；提交时继续沿用或补充真实授权，变更context则用新run重新准备，不篡改旧冻结。

以上新增字段仅属工作流scene_review，不改变外部编译器plan schema；示例列表/秒字段名只是占位，必须按本批真实plan明确列出全部目标起点、终点、时长及事件秒字段。源音乐截取秒点不属于画面目标时码。交接schema、独立生产入口和校验边界见[画面交接](picture-handoff.md)。没有交接记录的旧context不能直接用于新版prepare，需补证并新建run；恢复旧事务仍走原recover身份与备份路线。

编译器的 `plan.json` 沿用已有schema：项目身份、实际GUID与全部镜像、完整源录音SHA、当前requirements、逐处声音决定、真实picture_cuts、emotion_segments、sound_tasks及交接。requirements.rule_sources必须包含配置中的全部兼容规则，额外项目规则仍按其真实身份和SHA添加。BGM选择分支与资格采用原编译器examples，禁止用例子伪造用户选定/申请。

## 命令顺序

正式prepare前可先做只读候选预检（不运行doctor、不加载编译器/环境、不读草稿）：

```text
python sound_workflow.py preflight --handoff <任务目录>/work/bgm-handoff.json --plan <任务目录>/work/plan.json
```

输出`CANDIDATE_PREFLIGHT_PASS/BLOCKED`、按阶段收集的错误、已知/未知时长计数、池缺口、来源数；有错退出码1，便于先修候选包。它只证明候选结构与关系，不替代doctor、已保存画面、授权或听审。候选包`schema_version`必须为当前支持的1，其它版本显式拒绝。

```text
python sound_workflow.py doctor --runtime <本机已核目录>/runtime.json
python sound_workflow.py prepare --plan <任务目录>/work/plan.json --runtime <本机已核目录>/runtime.json --context <任务目录>/work/context.json --run <任务目录>/work/batch01
```

prepare在原草稿外生成候选和 `workflow_state.json`。第一遍检查核当前规则、真实方案与候选，重开实际结果；按R21完成本轮其他检查记录。`TRIAL_MEDIA_PENDING`可能退出码0，表示可交授权试剪的技术候选，不能说正式听审完成。

提交前执行者生成 `candidate_review.json`：

```json
{
  "kind": "sound_candidate_review",
  "binding": "prepared.json中的实际binding",
  "project_id": "实际draft_id",
  "structural_result": "accepted",
  "editor_state": "saved_home",
  "editor_state_reference": {"path": "<任务目录>/work/用户已保存回首页的直接回复.txt", "sha256": "实际SHA256"},
  "candidate_review_reference": {"path": "<任务目录>/work/本次实际候选复核.json", "sha256": "实际SHA256"}
}
```

editor_state也可为`closed`（真实关闭依据）或`isolated_test`（仅实际隔离试验）。程序不替用户确认状态，不依据进程仍在就断定编辑页未退出，也不自行写“用户已确认”。复核资料中照实写已核及未核项，单独标听感；结构accepted不等于媒体accepted。

```text
python sound_workflow.py commit --run <任务目录>/work/batch01 --review <任务目录>/work/candidate_review.json
python sound_workflow.py verify --run <任务目录>/work/batch01
python sound_workflow.py status --run <任务目录>/work/batch01
```

commit自动做真实回读，第二条可用于中断后单独补核。只有`SAVED_NATIVE_PASS_MEDIA_REVIEW_PENDING`支持“已保存并原生回读一致”；它仍不证明听审或GUI调音。`COMMITTED_VERIFICATION_BLOCKED`表示写入可能已经完成、回读受阻，应查真实事务，不能声称“没有写”或盲目再叠一批。

STAGED提交前，固定入口将本次review、原始状态/复核引用、context与技能身份一并冻结到事务inputs，提交期间变更会触发条件回退；提交完成后再查原引用，不重新取新hash冒充原依据。已COMMITTED重试不回填新review。报告的`write_attempted`与`self_writes_rolled_back`分别说明曾尝试写入及自身内容是否已撤回，不把历史written列表当作当前仍有自写结果。

review先一次读取原始字节，以同一份字节解析结论并计算SHA；提交guard沿用此SHA，不能重新计算后替换。建立guard和保存guard后、调用编译器前均核原SHA。更晚的变化仍交给事务的输入检查及条件回退；提交返回后的检查继续保留。

无外部变动时相同run重试是noop；任意计划/素材/依赖/规则/技能变化需要新准备。外部保存冲突先保留当前版本，不能自动把旧候选盖回去。不要直接调用旧CLI绕过固定入口。

## 失败与恢复

```text
python sound_workflow.py recover --run <任务目录>/work/batch01
```

仅用于已获授权恢复的本工具事务。它检查冻结身份与原备份，不重新跑今天的创作政策；只撤回仍等于本批写入内容的路径。`ROLLBACK_CONFLICT`退出码2，保留外部修改；`ROLLED_BACK`仍要看`full_baseline_restored`，不把保留外部新文件当清理失败。

正式任务的读取计划、独立讨论与每流程两遍/通用终查仍接当前R21。此脚本不是通用工作流门禁的替代品，更不证明真实用户授权；执行者须能回查来源。

## 仅本技能目录的回归测试

在用户限定只能检查本技能目录、不能读外部编译器或接触草稿时，使用以下入口（PowerShell）：

```powershell
python -X utf8 -B tests/test_scoped_regressions.py
```

此入口仅加载本目录当前执行脚本；编译器、文件、事务、原生解码和登记均使用内存替身，未知文件读取直接失败，不调用`environment()`真实实现，不导入`jybatch`，不创建临时项目或草稿。`-B`禁写Python字节码缓存。它验证本入口的分支与绑定要求，不替代真实编译器/剪映集成验证，也不认证听感、原生保存或实际回退能力。

提交时机测试分为两类：`during_write_hook`在已发生模拟写入、尚未COMMITTED时触发，随后模拟事务输入检查及回退；`after_commit_hook`在COMMITTED已保存、写入期间检查结束后、编译器返回前触发。用例显式断言触发时的状态和是否已有写入，并经实际入口`main()`核错误报告中的写入/回退标记。这些断言验证入口报告与内存事务模型的一致性，不证明外部编译器真的完成了回退。

同一入口固定包含SHA边界和三种内存故障注入。边界检查包括正确混合大小写、全角十六进制相似字符、前导空白、嵌入空格及末尾换行，同时覆盖JSON快照和采用流程的只读/登记分支。`ShaFaultInjectionTests`仅临时替换测试夹具读取的内存源码字符串，分别模拟null跳过绑定、缺字段当作省略及取消哈希比较；不写执行脚本。每次先要求原实现通过，再要求被注入实现触发每个目标用例的预期拒绝断言失败且无夹具错误，恢复后要求原实现再次通过。SOURCE和Path替身必须复原。故障锚点必须唯一，重构时需相应维护注入构造，不能把未注入成功或其他异常当作已捕获故障。

分享版包含编译器和隔离测试。测试结果只证明其测试范围；剪映版本、原生重开与实际视听应分别验证。

统一入口/候选前置另运行`python -X utf8 -I -B tests/test_unified_entry.py`，本版测试数量及结果见[当前验证记录](narrative-validation.json)，均为本包代码和内存替身，不接触项目/草稿/外部依赖。全三包本轮复验记录见统一入口更新与验证（历史记录未随分享包提供）；候选完整性修复记录见候选完整性更新（历史记录未随分享包提供）；候选预检与集成恢复见候选预检更新（历史记录未随分享包提供）。

新增BGM候选包与制作阶段的指令约束检查使用：

```powershell
python -I -B tests/test_bgm_flow_contract.py
```

该入口只读本包当前SKILL.md、execution.md及bgm-candidate-package.md；本版检查数量及结果见[当前验证记录](narrative-validation.json)，验证阶段限定、两类候选、未知时长适用性、非法时码、当前Artlist官网扩选及通用库辅助与项目结果分离，含4项仅在内存恢复错误表述的拒绝检查。它是文档约束回归，不执行自然语言流程，也不是实际BGM时间轴数值校验器。与前述81项执行保护测试分别报告，不能合并计数声称已经实测候选生成或音乐质量。先前范围与结果见流程衔接修复验证（历史记录未随分享包提供），历史库优先接入的当时验证见通用库接入记录（历史记录未随分享包提供），不作为当前官网扩选顺序的依据。

画面交接的实际入口/数学映射测试另运行：

```powershell
python -X utf8 -I -B tests/test_picture_handoff.py
```

该入口含41项消费方测试及1项交接校验调用被绕过的内存故障注入（共42项），使用包内MemoryFiles替身；外部编译器、草稿和native回读均不访问。新context协议明确阻断缺交接记录的旧制作输入；研究候选包不走context，不受此制作前置条件影响。其中新增“COMMITTED重试prepare只跳过写前原生基线”用例，锁定不重算自身已提交镜像、STAGED仍拒绝的行为。
