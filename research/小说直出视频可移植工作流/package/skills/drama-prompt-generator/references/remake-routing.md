# 原片直接转译与最新规则重设计

本分支使用当前统一提示词技能，执行修订以本包SKILL和实际execution为准，只在本项目明确登记remake来源映射时启用；普通提示词不启用本分支。两种写法共用项目的逐镜格式、真实素材、完整句、六域、质量账本及单HTML出口；五阶段整批验收沿总控。

## 来源对应表就是唯一分流依据

写每集末镜前核对[复刻片尾取舍](../../drama-remake-adaptation-pipeline/references/adaptation-policy.md#原片片尾定格与收尾特效)。源表排除的定格、收尾特效和相应包装时长不进入末镜画面、转场、尾帧或后期提示。若特效盖在剧情上，沿分析与剧本已绑定的 `redesign` 决定接回该处的动作和完整声句，保住剧情卡点；其余直接转译的源镜仍按实际保留区间核时长。若已采用的父表还把整段包装列为必复刻内容，先从受影响的最早一层按现有返修流程更正并重绑，随后再出逐镜正文。

分析阶段保留原片事件、源镜/时码、完整原声句与三份来源；script阶段派生到采用稿action/发言unit；prompts阶段派生到最终镜头和source_fact_id。每阶段使用自己版本文件引用上游，已验收原件不回写。原片剧本用于校词及人物/服装/场景/道具/状态的资产规划，小说核动机关系和因果。改编区的实际生产以已通过方案和新稿决定。

提示词阶段source_map用`protocol=remake-source-map/1`、本任务project_id和非空entries。每项id为稳定事件ID，source_event_ids列原事件（纯新增可空），execution_mode为source_transfer或redesign；unit_ids列实际采用稿单元；shots依最终顺序列target、source_fact_id。全部采用单元和镜头均须有去向，不能漏语句后用集号覆盖掩盖。

redesign项decision为真实采用方案file-ref，源事实用adopted_design；原片事实作为来源保留，不拿机场事实硬核车辆场景。上游映射必须放非空parent_maps，每个file-ref标role=source_map以递归核版本；父表必须同协议和项目；entries的id、execution_mode及source_shots保持真实源事件/镜头身份。每个source_shots列id/video(file-ref)/start/end。子表source_event_ids必须引用真实父事件，模式须一致；多个父表不得相互冲突。普通来源/采用证据也用有效path/sha256，空decision不合法。映射和全部声明证据的实际字节进入检查与导出依赖，不更新声明hash也能查出变化。

总控要求analysis和script各自交source_map，实际stage必须与提交阶段相符，protocol和project_id也须相符；prompts的parent_maps同时绑定二者的当前已验收版本并再核实际阶段。兼容器不接缺失或未知stage的父表。script父表标stage=script，每事件保留采用unit_ids及source_event_ids；事件可以有新ID，通过source_event_ids传递分析血缘。直接转译事件的source_shots继续携带实际继承的源镜范围。prompts必须完整继承script各事件的unit集合，不能借另列一份表重分配台词或漏掉动作。

全部父事件都须有去向。非必保情节的删除、合并、替换沿现有映射记dispositions：source_event_id、kind（deleted/merged/replaced）、具体reason、target_event_ids和采用decision文件引用；deleted目标为空，另两类必须指向本层真实事件。已验收script中的处置可传到prompts，祖先事件不会被误报漏失；prompts不能再借处置删除已采用script unit。未知或重复事件、空理由、空采用依据及不存在的目标均拒绝。仍须实际审读采用依据，脚本不自动裁定某个删除是否伤及主线。

source_transfer项每个shot还需source_shot_id、source_position={video:真实file-ref,start:源秒点,end:源秒点}。shots按原片顺序对应，源秒点有限且非负、终点晚于起点；跨事件也不许倒序或重复播放。沿用旧契约的工程中，同一真实源镜可以因生成容量拆成同摄影unit下、连续不重叠、完整覆盖源镜的continue分片，不因此新增真实切点；不能用映射顺序掩盖改镜。正式批次只有在当前整链验证成功、实际相邻分片绑定同一视频及source_shot_id且源秒区间紧邻、unit/body/optics/path/time和明确几何声明一致时，才按本次原生内存证据区分viewpoint_key的阶段文字差；已知固定机位的实际取景冲突仍报错。缺完整当前证据的作者准备和音色视频保持原严格比较，不读取存盘豁免字段。source_speech按采用unit列unit_id/source_utterance_id/speaker/type，保原发声者及VO/OS/对白属性；西语译句语义由真实听读核。

## 首次拆镜与仅改机位

采用 `distinct_shot_contract=visible-cut/1` 时，每个公开编号代表独立可辨的画面。首次拆镜用 `prompt_workflow.py remake-plan --project <project.json> --source-map <采用映射.json>`。给分析或剧本父表时，先列出超过项目单镜规划上限的原镜和源秒点。在时长与动作都能容纳时用一个编号拍完。需要多个编号时，先从原有动作、信息和听者反应中安排各镜的取景。

用带目标编号的提示词来源表再次调用同一只读入口，可用 `--segment EP11_A` 聚焦一段。每对结果标明前镜、本镜和真实来源镜；后镜日后接什么声音由已采用台本决定。对已采用的声画批次，结果中的 `content_sha256` 锁定该镜的动作、发声者、原词、声窗、音效和时长。首稿尚未锁定这些内容时，先采用台本及声画计划再登记摄影决定。

在提示词映射副本里，仅在需要换机位的目标镜添加 `camera_redesign` 文件引用，并把其 `source_fact_id` 指向真实审阅的 `adopted_design`。所引采用决定为 JSON，包含本项目的 `project_id`、`scope="camera_only"` 和 `shots` 对象（目标编号对应取自采用稿的 `content_sha256`），可在同一份决定中记录各镜的视觉设计与依据。保留两份上游父表、事件模式、原镜 ID 和原片起止。该目标采用设计机位，按新开幅填写摄影、`cut` 与具体接点。绑定与检查核原片区间完整有序、声主、动作、语句与时长，同时核当前决定文件。后镜继续照抄原机位或只改标签会在写前规划或相邻检查中退回。同一原镜连续分片的旧规则仅适用于沿用旧契约的工程。

## 执行绑定

`prompt_workflow.py remake-bind --project <project.json> --source-map <本阶段映射.json>`预览；执行者加`--yes`保存。只绑定事件/模式/事实/当前映射摘要，不批准任何来源、素材、设计或审稿。初始化仍沿原init，细镜和源事实具备后才绑定。总控新prompts提交还需内部prompt_project，防止误接未启用两路的旧项目。

使用新版正式作者与compose时，source_transfer的raw复用同一来源映射中的remake_binding（event_id、execution_mode、source_fact_id、source_shot_id、source_map_sha256）及source_fact_id，不另建分流表。项目当前remake.source_map及sources.observations须有真实文件引用；作者先核当前映射、全部声明证据及独立reviewed/source_frame观察，再接入该源镜实际source_camera。真实relation和观察中的viewpoint_key/path_id须有依据；body/optics/time_mode按源记录保已知值，无法确认时各显式为null，设备运动无法确认用motion=unknown，表观画面变化仍写camera。该表示仅在当前项目、目标、当前来源映射和已审观察证据实际可核时接受；专业入口的父表覆盖按该路线核，总控的analysis/script双父前置及长摄影单元的双父条件分别沿其主项，不凭未知参数标识豁免；普通设计、音色视频、裸标签、错目标或陈旧来源不能借用。未知数值可留空或省略，不从景别补数值；已提供的摄影数值必须与观察一致。camera_context保留该绑定与源摄影，接回redesign时不为错落硬改运动；redesign仍完整执行新版参数与摄影规则。

compose保留源镜camera/framing/angle_key和绑定；完整句、动作、身份、可见范围及真实cut/continue照常检查。正式source-sound-packing/2先预览真实打包结果，按当前packing_sha256和continuations完成构造；最终源映射target须对应实际打包镜序，映射不合时拒绝而不自动改源。源映射和依赖字节纳入作者输入指纹，最终仍核整份来源血缘、采用单元覆盖及源镜切片，不靠裸source_transfer标签放行。观察/采用/实际看听须由执行者据源完成，程序不生成或自批这些事实。

## 原片直接转译 source_transfer

沿实际源镜序、景别、构图、机位、真实运动、动作过程和真实cut/continue。只落实采用设定、实体/素材代号与忠实西语。独立source_frame观察中source_camera记录size/motion/angle_key/camera/framing/relation，以及photography中的body/optics/time_mode和实际可观察的方向、焦点端点、viewpoint/path等字段；正文与其明确事实对照。不能从自己已写的提示词反抄观察。原源看不清的物理细节不得假称已知；可以通过前后连续帧查明，真实未可见范围如实记录。

镜头栏输出可观察的景别、摄影说明和构图；未知焦距、光圈、机高机距可省略或null，不从景别猜原片设备参数。仍需当前具体设计审阅，运镜分层、环境/图码、取景用途、轴线、动作、持物、摄影整链和声音检查全部保留。新增运镜如非原片且非已采用改动需要，判返修；飞机改车导致必要新动作/取景的镜头应在redesign范围或采用变化中明示。

必要的西语声窗延长在该source shot的timing_adjustment记录reason和speech_ranges（unit_id/start/end）。原秒点仍保留，制作duration另列；源转译不自行缩短源镜。既有制作窗可精确对应源区间的0.01秒ROUND_HALF_UP投影，偏差不得超过0.005秒；显式source_time_ceil_centisecond须先核原source_start/source_end、具体reason、production_duration与精确向上厘秒投影一致，错误记录不能被一般取整遮盖；实际加时仍须原有西语声片依据。原timing_override及camera_policy仍约束单镜和整unit，不因模式免检，不冒称实际试听。原片自身省时按真实切点处理，不能为填过程增加来源没有的动作。

沿用旧契约的原片转译按以下既有例外核查：单条文字镜头仍不超过3秒；同一真实长镜可在无缝源区间、同一摄影unit下分成多条文字片段或跨生成段，分片不是摄影cut。整unit确需超过3秒时，须同时具备当前analysis与script两层来源表及prompts映射、完整连续源镜覆盖、逐片独立source_frame观察、对应原声和可用声窗，以及当前已审项目camera_policy上限及其有效来源。每个观察的`source_span={video:{path,sha256},start,end}`须与对应映射片段的实际视频及秒区间一致；观察还须有真实target、reviewer、basis和有效evidence。程序在当前真实字节与已有摄影、声主/声型、来源顺序和西语延时依据均有效时，仅为该同源unit派生不超过项目上限的时长；已有更窄单元例外继续有效。缺任一条件仍按原3秒上限检查，错误照报，不由source_transfer标签自行放行。该机制不补签来源或摄影审核，不证明来源已实际看听、文本语义、平台能力及媒体效果。旧项目没有当前双父或逐片来源时先补真实映射及审阅，不把旧adopted_design改名冒source_frame。

## 最新规则重设计 redesign

以采用新稿、资产和adopted_design事实为依据，完整执行当前摄影、镜头用途、参数设计、动作、声窗、六域和质量规则。不能只写‘改编’而漏原剧情必保事件，也不能借source_transfer标签豁免未完成设计。

仅获摄影或美术重设计授权时，剧情仍以当前已采用剧本和改编决定为基线；未获授权改变的原片事件、动作过程、人物选择、信息与情绪承接继续保留。按已采用人设与机制完成必要转译，不借重设计扩大剧情权限，也不把此前已采用变化改回原片。动作与情绪沿[生成与节奏](generation.md)及原质量账本审读，不以ID或关键词代替实际落实。

原有景别错落硬检查只用于两端均redesign且实际新切镜；包含source_transfer或两路接回处不为了错落强加运动，仍按真实依据及现有shot_purpose/quality排除无用途重复。新契约下独立编号的可见换镜检查也覆盖原镜、重设计及两路接回处。真实cut不能假标continue；同一摄影unit跨段照常累计时长。跨区前末/本首/下一镜及最近完整声句仍按现有三联与逐集连读核。

## 交付

统一使用当前1.6.7-a单总HTML和同源完整双语话轮/动作纵排小剧本及展开逐句对应；图片与音色按新版文字设计/待核实物规则处理，缺图或未生成音频不伪造实际文件、采用或试听，也不阻普通文字设计；工作资料留work；不要求旧TXT出口、不混半套版本，不自动迁移旧工程。HTML复制区只含生成需要的逐镜正文，不把来源路径、内部路由或审稿记录放入正文。缺实物不造文件，文字/原生绑定/实际媒体效果分别验。
