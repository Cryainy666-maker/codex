# 固定执行与专业适配

## 项目和采用接入

`drama-flow/1`的三个对象详见同目录协议；相对引用基准是包含该引用的JSON文件。项目事实由project/resources/batch提供，包内规则不内嵌剧名、原句、角色、真实文件路径或单剧例外。所有输出外置，技能目录只读。

保持三类身份分开：实体身份（同一人物/地点/道具）、状态资源身份（衣装/日夜/损坏/真实样本）、本任务文字码。平台原生ID再单独核。相同文件改名不算新资源；同字节只用同一码，候选替换保留旧记录并使受影响检查失效。

只将本段实际用到的真实资源列入resource_ids；缺图、尚未生成、备用不强制引用的资源放依赖缺口，不能造空文件通过。合法无图人物/一次性实体按引擎08处理，不把资产数量当内容完整度。trial只能用当前授权试用candidate，保留user adoption待定；production要当前正式采用及必要审阅。原资产索引默认只读。

原片与剧本的优先级必须分职责写清：声音原句/声型/发声者、背景姓名、动作画面/镜头关键顺序可能各有权威。相同自制表相互一致不证明核过源。原片抽帧、ASR与文字估时不是完整连续听看或实际西语声轨。

## 批量覆盖

先冻结用户要求目标集，再记录已核源覆盖和当前段身份。segments_frozen=false可继续规划，但不能据此称整集正式段覆盖完成。冻结后每个目标集有段，每段有唯一prompt任务；增并段、移界与替换资源显式修订，只重查受影响对象/邻接。每剧段数、图数、镜数都不固定。

batch中的prompt任务`outputs`为本任务实际产物路径（相对batch.json）。正文任务需其中恰一份TXT，`segment_id`指向其段；导出程序从此文件取原文，不能从旧HTML猜当前稿。项目设置可额外提供`prompt_export`：`continuity`、`audio_map`、`production`和`segment_manifest`文件引用；这些文件由实际执行者按引擎接口维护。段TXT、复制区、交付素材都从当前清单读取。

## 专业检查链

`prompt_flow check`支持包内所有现行阶段，不改stage_profiles的必检。`--pipeline-manifest`必须是真实本阶段清单，stage/task_kind与当前项目一致。每个选中任务的实际outputs需列入本阶段sources/artifacts，提示词正文在role=prompt。人工项须有当前审阅者、证据文件和当前输入覆盖，未完成保留BLOCKED。

所选task的全部source_ids须以当前项目里的真实路径和SHA出现在本阶段sources/artifacts中；不能换成别剧来源再补一份只审新文件的记录通过。TXT首行集号/段字母还须和冻结segment_id/episode相符，文件名或外层文件夹不能替代正文身份。

text_draft调用真实八栏结构及当前人工初稿审阅。text_final还调用production一致性和独审记录，再补text_only的逐段延续/本人Audio覆盖。handoff调用现有交付分支。pre_generation补已有pre_generation延续/Audio检查，计划尾帧不能当真实采纳帧。platform_bind/media_review继续要求真实人工与实际对象证据，不从文本推测。

报告含check_kind=prompt_flow、project_id、stage、mode、task_fingerprints、checked_inputs、tool_inputs和实际outputs。tool_inputs单列本次实际适配器、共同底座及专业引擎的稳定脚本/规则，并同时列入checked_inputs；恢复时重新核其真实字节，工具变动使旧结果失效，不用整个项目容器充当工具输入。只有本阶段成功、当前输出确实受核的任务进入verified_task_ids；缺必检不留下虚假的已完成任务。`--task-id`限制本次记录范围；多任务一同检查时导出每task独立报告，避免把合并outputs提交给单任务状态。报告不证明认真理解、独立思考、按钮执行或媒体验收。

两个技能共享同一项目外置state时，使用产出专业报告的技能包内flow_core记录该报告：asset_inputs报告由资产技能入口记账，prompt报告由提示词技能入口记账，再读取同一state。两个包的同源core路径不同；本版record_result仍核真实工具路径，不承诺任意跨包入口直接接报告。不得补写未实际执行的checked_inputs或替换报告来源来绕过检查。

## 导出及状态

`export`创建新目录，按“第XX集/X段/提示词.txt＋本段实际素材”展开，并提供逐段/整集HTML复制。页面展示候选/待声和未完成范围，生成正文不混入内部记录。不ZIP，不重命名源素材；同段重名不同内容时保留明确错误，不静默覆盖。复制可在浏览器限制剪贴板时回退为选择正文，真实按钮行为仍需另验。

程序导出后实际重开每个TXT、HTML复制块、素材清单与每个复制文件的SHA；有continuity/audio_map时调真实handoff检查，没有时只报告导出一致性，不能称完整handoff阶段已过。输出报告始终保留未试听、未生成、未平台绑定和用户接受待定。

TXT按源字节直接复制，UTF8-BOM与CRLF均保留；HTML按utf-8-sig读到的原文生成，复制比较只处理行尾/外围空白，不擅改声句。声明settings.prompt_export时必须同时提供真实continuity/audio_map文件引用；引用SHA、JSON、当前TXT覆盖和路由实际核，导出后真实运行原handoff分支。可附production和segment_manifest的文件引用，后者必须与当前TXT合同同集同段同路径。旧引擎内部带path+sha的证据相对各配置JSON解析后转绝对引用；逐段样本filename仍须对应本段同层实际资源。配置不合法不能被忽略成普通导出PASS。

共用status/record_result只接真实专业报告，不根据手写进度百分比运行。输入或依赖变更由指纹返回stale/blocked；不以状态旧记录覆盖当前源。
