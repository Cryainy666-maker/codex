# 给执行模型的创作任务

实际阅读本技能路由正文、当前project/resources/batch及采用剧本原件。只在当前范围写batch.segments，不能改story_units、sources、上游items、names或伪造readings/reviews。

先在内部理解连续场次的信息、人物知情、目标、冲突、关键行动和情绪；按[情绪与表达](../references/emotion-expression.md)写逐句performance“怎样说”及picture可见主体，关键情绪随剧情放足，跨镜跨段承接，不套情绪微动作配对；从实际采用素材选择当前状态。以观众应看到什么来选择镜头，发挥构图/光影/表演/转场，但不改原句/发声者/声型或新造事件。原片只有实际提供且看过时作节奏方法参考，不逐镜复制。

按intake.md字段写真实shots，每次切镜有purpose，动作引用action_ids，发声以unit_id字符区间和本镜window表示，确保全句只发一次/完整拼回。单镜1.2—3秒、段≤30秒；连续声句先排完再定段，每个边界写boundary_reason与merge_alternative。不要凑镜、凑30秒或随机时长。

场景/身份/道具resource_ids与visible_ids正确，必要空间/手物与可见结果明确；机位/运动族/景别真实变化，不靠同义词。逐段明确continuation.use/from/reason/state及planned状态，首段不用尾帧也写真实理由。稳定语言/声线在段首sound，鼓点/节拍只在sfx。无音效写无，不生BGM或字幕。

写完sync，check draft，build样稿；打开真实正文核表达与采用原文，再按checks.md做初稿后first、修正后二检、独审与通用终查。不能根据脚本pass编造看图/听声/平台结论。

每镜必须按references/continuity.md写continuity.from/mode/end_state，跨段from不断链，镜末状态真正进入复制正文。先核世界站位、轴线、视线、手物与动作结果，再核段界和指定尾帧源；图音代号核实体/具体状态/版本/发声身份。不要为填写检查而新增道具、人物或坐标。draft/build后由实际审稿者逐镜/边界填写六域证据，continuity-template只产pending；禁止执行模型自造人答或批量pass。

## 1.2.0先决条件

先实际复核code_design，再按全采用范围填写appearances及voice_routes.design。反复人物设计约4秒、2—3短句；单段人物不建独立图音资产，仅文字代号与声色。每镜visibility区分可见、局部入镜和画外，必要context_resource_ids只作关系参考；画外不等于离场，临时职业标签不等于某个已采用实体。段首定义后视觉字段写具体代号，声音原句不改。

语义复核要读镜头、运镜、站位、画面、镜末及相邻镜，明确起态—过程—末态；缺真实图、独立地勤结果或尾帧采用证据写待核，不把pending模板或记录通过当媒体验收。

## 1.3.0开写与修正必须衔接

补本项目camera_policy（init保持pending）、独立sources.observations及source_fact_id；观察含前中后景/局部/遮挡/画外和相互朝向，不从计划反推事实。必要state_facts.people/start/end保持精简。每镜photography声明真实unit_id与cut/continue及机身/光学/时间层；非首段handoff绑定前末、本首、下一镜及观察版本。修旧计划用真实protection_baseline/current authorization，不沿用另一部的许可。

详见[源事实与摄影链](../references/source-boundaries-camera.md)。源未知保留pending，不自动生成reviewed；正文只出本镜必要关系，不把全部事实表塞进去。已有图片代号、单段人物、音色设计和源台词保护继续执行。

## 1.3.1把切镜写进本次创作

写提示词时就排真实切点、动作承接和观看用途，再定段界。每个非首段continuation.edit_plan={entry_relation:cut或continue,first_cut_target:本段首个真实cut的镜key或null,reason:具体观看/动作/节奏用途}，与photography逐镜关系一致。直接用前段末帧须首态取景相容，可短暂continue后在已定镜切新角度；不能因尾帧整段锁机位。只取状态参考而从新构图开始，明确use=false。切镜保动作与状态，不重新走近/递卡/换手。把前末、本首、下一镜连读，同镜整链累计本剧上限，段标题不当切点。缺真实视频只交计划，缺授权不擅改旧摄影。

## 1.3.2反例警示

开写先读references/action-sentence-warnings.md。先排完整声句和源中动作过程，再划生成段；跨镜可说完，句中不分生成段。核具体持物/接触面及当前服态，未知画外转换不编已放桌。源明确action_paths和appearance时与计划对应，缺真实源待核；不要用完成态或空泛接触不中断替代可见过程。

## 当前A九栏职责（新旧契约显式区分）

本副本采用A九栏。1.6.6-a或1.6.7-a新栏目显式启用后为衔接/转场/镜头/运镜/场景与站位/画面/音效/旁白/对白；旧1.5.*及1.6.0—1.6.5仍保留旧站位标签与格式，不默升级。global_scene仅环境/固定陈设/光照；constraints明确采用素材职责与有源继承例外。space只写本镜开始时必要的世界位置/朝向/人际关系及站坐姿态，不放手物或行动计划；前景/遮挡/局部身体归镜头，手物起态移画面开头。picture写人物物体动作与可见过程，包括移动、转身、视线变化、表情和手物接触；continuity.end_state写本镜真实结果。站位不是全程锁位，动作后更新落点和下镜衔接。镜头/运镜仍各管取景/摄影，不塞入人物动作。衔接从实际前镜末态自动派生，首镜取同集上一段尾镜，不能手抄自由初态；尾帧源另核。非开篇段continuation.state只能为“人物起态由首镜衔接派生；本镜起始空间见站位，动作见画面。”，开篇填采用起态。旧任务先保留旧state并人工关掉矛盾后明确迁移，不能只替标记。

跨段临时码按实体重映射，必要纯历史context单列定义，不加出镜或造资产；本镜实际在场/发声/动作对象照全范围重盘点。手物实例、服态和动作阶段不因换码重置。九栏及来源映射/各镜所属段首均进入当前审稿，合法反打/裁切/画外/省时正例保留，坏语义由真实人工审稿阻断。

批量按references/batch-delivery.md：图片码后先coarse_segments粗段/人物表、声音分流，再细镜头做差异核对；review-ledger自动锚点，一份账本保存真实判断和未决；resume-build续写同输入暂存，输入变改新版本；局部变更先status和账本refresh，仅复查实际变更目标，根签署仍当前终核。

同一review-ledger自动生成quality：六项段级结论+每段一次具体综合观察/必要问题；按本任务每集实际范围连读并首中尾比较。自动锚点和源ID不重复填；逐段全覆盖，不平均抵消，局部不冒整集。独审同记录增加quality功能，真实未验待核。详见references/quality-consistency.md。

显式迁移新栏目时，每镜先明确当前环境来源，场景或照片/屏幕来源码在本段定义一次，逐镜引用。身体起态/人际位置与站坐姿态留space，手物起态无损移picture开头，遮挡/前景/局部身体归镜头；镜头允许必要图片码限定主体归属，不写人名或人物动作。具体mm/f/机高机距/组合构图按实际设计审阅，预填保留候选；运镜短术语不删除body/optics/time_mode的真实含义。照片内场景有明确来源即可，不强塞现实卧室或造独立图。

采用一套候选补丁、一份review-ledger及现有resume-build，先预览、核before版本再应用。追加也使相关语义判定失效，不用append_only_base豁免；完整覆盖修改镜及实际依赖并连读受影响集，不能批量pass、换hash或只抽样冒新稿验收。
