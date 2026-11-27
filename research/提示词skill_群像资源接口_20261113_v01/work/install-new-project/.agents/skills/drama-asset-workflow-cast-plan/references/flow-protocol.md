# 固定对象如何接起来

本资产2.5包保留drama-flow/1接口，core1.5.0统一独立与联合资产门，完整交接按完整范围检查；不依赖其他提示词包。导出事实仍可被drama-flow/1消费者读取，状态恢复需使用记录所属当前工具版本。Python 3.10及以上，标准库；任务输出必须放skill文件夹之外。无需原作者的D盘规则树，不安装对方skill也能接已有素材。专业图片/提示词方法仍由各自skill负责，协议只管任务事实和对应。

## 1. 开工输入

运行本包`scripts/init_task.py`，传`--out 新任务文件夹 --project-id 唯一项目名 --episode 01 --decision 当前决定.txt --source script=实际剧本路径 --source video=实际原片路径`。多个集重复`--episode`，来源顺序必须按本次真实决定核对，示例顺序没有默认效力。`--language`与`--setting`填已确认项目配置；未知留空，计划报告提示，真实依赖阶段阻断。只有当前任务已授权候选试用才加`--trial-use`；此开关不是授权来源。

程序只记录现有文件和真实摘要，不造剧情、媒体、采用记录或平台绑定。外部来源未复制，整包转电脑时应连任务源一起带走并更新真实相对引用。跨盘无法相对定位时保留绝对路径，报告不能因此声称已可跨电脑直接读取。

资产独立初始化用`scripts/init_asset_task.py`。它保留同样三个JSON，在settings.workflow_focus=assets时不要求下游段。resources.asset_intake、requirements及visual_decisions按[接收合同](script-intake.md)填写；实际asset任务声明requirement_ids。没有真实文件的需求不进入items或素材码采用表。

## 2. 分析后冻结

先读原片/剧本并确定声音组织、姓名地域、保护范围和情绪动作单元，再在batch.json写实际segments与tasks。目标集一开始固定，段清单后冻结；没有每集必须几段的配额。以下段覆盖只用于联合/提示词流程；显式assets模式拒绝任何prompt任务，改按需求的episode覆盖与asset任务对应核验。冻结后每个目标集至少有一段，每段恰有一个prompt任务，任务声明实际source_ids/resource_ids/depends_on/stage/outputs。合法增并移界修订batch版本及相应段文本，并复查覆盖；制作时码仍只在专业制作数据/正式段文本维护，不再抄一套到batch。

资源表每项必填id/entity_id/state_id/kind/code/version/file/selection/usage/reviews；kind为character/animal/scene/prop/group/audio。group表示一张统一的群像参考图，服务同一大场面中的普通路人/随行群体，不代表逐人身份或声主。code须非空、无空白。资产阶段尚无正式图片码时可复用该实物的唯一id作内部文字码；后续在提示词接收视图保留id/code/file到正式码的映射，原资产码和文件不改。源C01或自起文字码不证明原生引用。file是实际path+sha256；未产出可null，在plan留缺口，不能当真实引用。usage写段ID或episode:01，父景同身份的日夜/服装等按实体、状态区分。

同字节改名/复制沿用同一码。换图须新资源新code，旧项转retained历史不活动；不可旧码换新字节。state保存已见code到摘要，恢复/记结果时拦截历史换绑；若没有历史记录，程序不能推断未提供的过去。

reviews分technical/visual/auditory/native；pending不是pass。pass必须有reviewer、scope、subject_sha256及实际evidence文件引用，且图/音摘要与当前实物相同。这是证据对应校验，不能自动证明审美、发音或人工陈述真伪。图默认需technical+visual，音频需technical+auditory；当前人物/道具资产交付的visual跳审，以及同实体人物作为本批换装/状态基准的适用条件，分别按[项目记录](project-records.md)对应用途核实；人物基准另核真实授权、当前技术检查、同实体与阶段适用，候选试用条件仅在适用时核查。保留not_applicable和未审警告，不伪造采用。该例外不用于技术、场景、音频、提示词消费或其他母图依赖。native状态不替代实物审阅。

## 3. 计划、试用、正式

`check --project project.json --mode plan`可接受明确缺口，不等于可以生成。trial使用candidate须本项目permissions含trial_use、资源trial_allowed=true，当前决定人工复核适用范围；known failed review不可借试用通过。production对任务真实引用核adopted及当前必要review。HOLD、rejected及retained不能当活动可用素材。原生ID未知诚实留空，文字引用与平台原生绑定分层报告。

既有图可用provenance.operation=import和source_index引用，不编历史calls。新生成/edit由资产adapter核研究、必读/必传引用、计划输入、底图和真实调用actual_inputs。远程对象至少真实uri/native_id一项和接收证据，未获取媒体仍待验，不能造本地SHA或不可得原生ID。

修改resources.json/batch.json后，用当前实物摘要更新project.json中两个文件引用。不要手抄假hash；`flow_core.file_ref`可生成。跨技能交接用export-handoff导出新文件，程序重定位引用并保留pending/selection/已知缺口，不覆写原件。完整资产包的交接从真实清单填写`producer.skill`和`producer.version`，`producer.interface`为当前`drama-flow/1`；选用小说直出profile时另填`producer.profile=novel-direct/1`，普通路线不填写该项。脱离资产包且没有清单的通用结构交接沿原行为，不以此冒充总控生产交接；身份字段不代替采用及专业检查。

## 4. 批量与恢复

`status --project project.json --state state.json`从当前依赖派生todo/current/stale/blocked。当前结构pass不能登记成专业任务完成。专业adapter结果必须check_kind=asset_flow或prompt_flow、stage与task一致、verified_task_ids包含实际通过的任务、当前task_fingerprints、checked_inputs和完全匹配该任务合同的真实outputs，才能`flow_core.py record --project ... --state ... --task ... --report 实际报告.json`。

专业报告另列tool_inputs（实际执行工具与生效规则文件）并合入checked_inputs。记录结果及恢复时重核这些工具/规则摘要；专业规则或工具改变，旧通过失效。不能把整个project/resources/batch或无关媒体都混入tool_inputs造成全量失效，实际剧素材仍按任务局部依赖判断。

状态保留旧报告，不静默覆盖事实。改某段实际源/资源/合同或其真实依赖会使对应任务及后继失效；无关batch/resources外壳版本不让整剧一律重跑。共享配置改变则影响其使用任务。恢复时也重核报告和交付文件摘要；旧报告、错项目、改过的结果不能直接复用。

程序固定输入、对应、依赖及漏项拦截；剧情理解、实际图音视频、使用权、平台保存与用户采用仍必须真实判断。STRUCTURE_PASS不承诺以后没有任何错误。
