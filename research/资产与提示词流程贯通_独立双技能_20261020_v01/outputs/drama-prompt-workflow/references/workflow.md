# 固定执行与专业适配

## 项目和采用接入

`drama-flow/1`的三个对象详见同目录协议；相对引用基准是包含该引用的JSON文件。项目事实由project/resources/batch提供，包内规则不内嵌剧名、原句、角色、真实文件路径或单剧例外。所有输出外置，技能目录只读。

保持三类身份分开：实体身份（同一人物/地点/道具）、状态资源身份（衣装/日夜/损坏/真实样本）、本任务文字码。平台原生ID再单独核。相同文件改名不算新资源；同字节只用同一码，候选替换保留旧记录并使受影响检查失效。

只将本段实际用到的真实资源列入resource_ids；缺图、尚未生成、备用不强制引用的资源放依赖缺口，不能造空文件通过。合法无图人物/一次性实体按引擎08处理，不把资产数量当内容完整度。trial只能用当前授权试用candidate，保留user adoption待定；production要当前正式采用及必要审阅。原资产索引默认只读。

### 声音编号先登记，文件状态另核

编写前在`settings.voice_code_policy`显式选`reserve_recurring`、`natural_voice`或`no_voice`。前者的`required_routes`逐项含`channel`（旁白/对白）、`speaker`（稳定发声者姓名）、`code`（无空格的Audio四位码），来源依据随当前decision冻结；不可从当前audio_map为空反推无需编号。自然声色须有当前选择理由，不因缺样本自动采用；no_voice只适用于实际没有任何人声的正文。一次性临时声源可在routes标`role: temporary`及`fallback_reason`，不用假造本人样本。

`prompt_export.audio_map`指向当前声音表。未出样本的voices行保留`code/speaker/reserved_slot_id/status: pending_sample`，filename、sha256、file和native_code为空；routes仍为该人的本人码。预留槽不是已存在的resource_id。首份样本补齐时显式更新该槽为真实文件，保留文字码；后续替换已采用的真实样本按引擎08保留旧身份记录。

段首登记“姓名及用途=Audio四位码”，逐条旁白/对白在真实发声者名后、原句前写同一本人码。检查从必需路线和真实发声逐条反查；整表空、null路线、整批删码、漏句、串码或段首缺声明均不得自洽放行。引号内容不改变发声者，旁白与对白通道分别核。

文本预留码不放进要求真实文件的`resource_ids`；导出从实际发声路线交叉得出待补Audio集合，与真实物料码共同核正文引用。每段`本段素材对应.json`及总表均保留`pending_audio`（code、speaker、channel、status、file:null、native_code:null），不复制空文件，不伪造绑定。图片和普通缺失资源仍由原通用检查阻断。

原片与剧本的优先级必须分职责写清：声音原句/声型/发声者、背景姓名、动作画面/镜头关键顺序可能各有权威。相同自制表相互一致不证明核过源。原片抽帧、ASR与文字估时不是完整连续听看或实际西语声轨。

## 批量覆盖

先冻结用户要求目标集，再记录已核源覆盖和当前段身份。segments_frozen=false可继续规划，但不能据此称整集正式段覆盖完成。冻结后每个目标集有段，每段有唯一prompt任务；增并段、移界与替换资源显式修订，只重查受影响对象/邻接。每剧段数、图数、镜数都不固定。

batch中的prompt任务`outputs`为本任务实际产物路径（相对batch.json）。正文任务需其中恰一份TXT，`segment_id`指向其段；导出程序从此文件取原文，不能从旧HTML猜当前稿。项目设置可额外提供`prompt_export`：`continuity`、`audio_map`、`production`和`segment_manifest`文件引用；这些文件由实际执行者按引擎接口维护。段TXT、复制区、交付素材都从当前清单读取。

导出用户对应表按引擎08第八节：每段`本段素材对应.html/.txt`、每集`本集素材对应.html/.txt`；复制页面链接可读表，内部JSON不作用户查看入口。程序补全资源真实名称/用途，并显式保留待补音频；即使trial导出因pending_audio采用text_only，可读表仍实际生成并检查。单独读关系可发全集无外部依赖HTML/TXT，需要图音时发完整目录；不把执行者本机路径发给接收者当文件。

## 专业检查链

`prompt_flow check`支持包内所有现行阶段，不改stage_profiles的必检。`--pipeline-manifest`必须是真实本阶段清单，stage/task_kind与当前项目一致。每个选中任务的实际outputs需列入本阶段sources/artifacts，提示词正文在role=prompt。人工项须有当前审阅者、证据文件和当前输入覆盖，未完成保留BLOCKED。

所选task的全部source_ids须以当前项目里的真实路径和SHA出现在本阶段sources/artifacts中；不能换成别剧来源再补一份只审新文件的记录通过。TXT首行集号/段字母还须和冻结segment_id/episode相符，文件名或外层文件夹不能替代正文身份。

text_draft调用真实八栏结构及当前人工初稿审阅，并核独立声音契约、段首与逐句码。text_final还调用production一致性和独审记录，再补text_only的逐段延续/本人Audio覆盖。handoff调用现有交付分支。pre_generation补已有pre_generation延续/Audio检查，并阻断本次实际使用的pending_sample；计划尾帧不能当真实采纳帧。voice_design是上游试声设计阶段，不因未来样本尚未产出而循环阻断，也不能据此豁免正片pre_generation。platform_bind/media_review继续要求真实人工与实际对象证据，不从文本推测。

报告含check_kind=prompt_flow、project_id、stage、mode、task_fingerprints、checked_inputs、tool_inputs和实际outputs。tool_inputs单列本次实际适配器、共同底座及专业引擎的稳定脚本/规则，并同时列入checked_inputs；恢复时重新核其真实字节，工具变动使旧结果失效，不用整个项目容器充当工具输入。只有本阶段成功、当前输出确实受核的任务进入verified_task_ids；缺必检不留下虚假的已完成任务。`--task-id`限制本次记录范围；多任务一同检查时导出每task独立报告，避免把合并outputs提交给单任务状态。报告不证明认真理解、独立思考、按钮执行或媒体验收。

两个技能共享同一项目外置state时，使用产出专业报告的技能包内flow_core记录该报告：asset_inputs报告由资产技能入口记账，prompt报告由提示词技能入口记账，再读取同一state。两个包的同源core路径不同；本版record_result仍核真实工具路径，不承诺任意跨包入口直接接报告。不得补写未实际执行的checked_inputs或替换报告来源来绕过检查。

## 导出及状态

`export`创建新目录，按“第XX集/X段/提示词.txt＋本段实际素材”展开，并提供逐段/整集HTML复制。页面展示候选/待声和未完成范围，生成正文不混入内部记录。不ZIP，不重命名源素材；同段重名不同内容时保留明确错误，不静默覆盖。复制可在浏览器限制剪贴板时回退为选择正文，真实按钮行为仍需另验。

程序导出后实际重开每个TXT、单段/整集HTML复制块、素材清单与每个复制文件的SHA；有continuity/audio_map且音频实体齐备时调真实handoff检查。trial有已登记待补声音时，调用text_only核延续/人声，独立核全部HTML与copyAll，报告`TEXT_WITH_PENDING_AUDIO`，不声称完整handoff通过；混合存在的真实音频仍核本人的文件/哈希及正时长不超过4秒。production导出拒绝pending_sample。输出报告始终保留未试听、未生成、未平台绑定和用户接受待定。

TXT按源字节直接复制，UTF8-BOM与CRLF均保留；HTML按utf-8-sig读到的原文生成，复制比较只处理行尾/外围空白，不擅改声句。声明settings.prompt_export时必须同时提供真实continuity/audio_map文件引用；引用SHA、JSON、当前TXT覆盖和路由实际核，导出后按上述真实样本/文字待补分支检查。可附production和segment_manifest的文件引用，后者必须与当前TXT合同同集同段同路径。旧引擎内部带path+sha的证据相对各配置JSON解析后转绝对引用；逐段样本filename仍须对应本段同层实际资源。配置不合法不能被忽略成普通导出PASS。

共用status/record_result只接真实专业报告，不根据手写进度百分比运行。输入或依赖变更由指纹返回stale/blocked；不以状态旧记录覆盖当前源。
