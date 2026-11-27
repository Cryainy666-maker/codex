# 原片直接转译与最新规则重设计

本兼容副本固定基于用户2026-10-23实施时明确采用的1.6.7-a revision 6，不替换共享安装技能。两种写法共用九栏、真实素材、完整句、六域、质量账本及单HTML出口；五阶段整批验收沿总控。

## 来源对应表就是唯一分流依据

分析阶段保留原片事件、源镜/时码、完整原声句与三份来源；script阶段派生到采用稿action/发言unit；prompts阶段派生到最终镜头和source_fact_id。每阶段使用自己版本文件引用上游，已验收原件不回写。原片剧本用于校词及人物/服装/场景/道具/状态的资产规划，小说核动机关系和因果。改编区的实际生产以已通过方案和新稿决定。

提示词阶段source_map用`protocol=remake-source-map/1`、本任务project_id和非空entries。每项id为稳定事件ID，source_event_ids列原事件（纯新增可空），execution_mode为source_transfer或redesign；unit_ids列实际采用稿单元；shots依最终顺序列target、source_fact_id。全部采用单元和镜头均须有去向，不能漏语句后用集号覆盖掩盖。

redesign项decision为真实采用方案file-ref，源事实用adopted_design；原片事实作为来源保留，不拿机场事实硬核车辆场景。上游映射必须放非空parent_maps，每个file-ref标role=source_map以递归核版本；父表必须同协议和项目；entries的id、execution_mode及source_shots保持真实源事件/镜头身份。每个source_shots列id/video(file-ref)/start/end。子表source_event_ids必须引用真实父事件，模式须一致；多个父表不得相互冲突。普通来源/采用证据也用有效path/sha256，空decision不合法。映射和全部声明证据的实际字节进入检查与导出依赖，不更新声明hash也能查出变化。

总控要求analysis和script各自交source_map，实际stage必须与提交阶段相符，protocol和project_id也须相符；prompts的parent_maps同时绑定二者的当前已验收版本并再核实际阶段。兼容器不接缺失或未知stage的父表。script父表标stage=script，每事件保留采用unit_ids及source_event_ids；事件可以有新ID，通过source_event_ids传递分析血缘。直接转译事件的source_shots继续携带实际继承的源镜范围。prompts必须完整继承script各事件的unit集合，不能借另列一份表重分配台词或漏掉动作。

全部父事件都须有去向。非必保情节的删除、合并、替换沿现有映射记dispositions：source_event_id、kind（deleted/merged/replaced）、具体reason、target_event_ids和采用decision文件引用；deleted目标为空，另两类必须指向本层真实事件。已验收script中的处置可传到prompts，祖先事件不会被误报漏失；prompts不能再借处置删除已采用script unit。未知或重复事件、空理由、空采用依据及不存在的目标均拒绝。仍须实际审读采用依据，脚本不自动裁定某个删除是否伤及主线。

source_transfer项每个shot还需source_shot_id、source_position={video:真实file-ref,start:源秒点,end:源秒点}。shots按原片顺序对应，源秒点有限且非负、终点晚于起点；跨事件也不许倒序或重复播放。同一真实源镜可以因生成容量拆成同摄影unit下、连续不重叠、完整覆盖源镜的continue分片，不因此新增真实切点；不能用映射顺序掩盖改镜。source_speech按采用unit列unit_id/source_utterance_id/speaker/type，保原发声者及VO/OS/对白属性；西语译句语义由真实听读核。

## 执行绑定

`prompt_workflow.py remake-bind --project <project.json> --source-map <本阶段映射.json>`预览；执行者加`--yes`保存。只绑定事件/模式/事实/当前映射摘要，不批准任何来源、素材、设计或审稿。初始化仍沿原init，细镜和源事实具备后才绑定。总控新prompts提交还需内部prompt_project，防止误接未启用两路的旧项目。

## 原片直接转译 source_transfer

沿实际源镜序、景别、构图、机位、真实运动、动作过程和真实cut/continue。只落实采用设定、实体/素材代号与忠实西语。独立source_frame观察中source_camera记录size/motion/angle_key/camera/framing/relation，以及photography中的body/optics/time_mode和实际可观察的方向、焦点端点、viewpoint/path等字段；正文与其明确事实对照。不能从自己已写的提示词反抄观察。原源看不清的物理细节不得假称已知；可以通过前后连续帧查明，真实未可见范围如实记录。

镜头栏输出可观察的景别、摄影说明和构图；未知焦距、光圈、机高机距可省略或null，不从景别猜原片设备参数。仍需当前具体设计审阅，运镜分层、环境/图码、取景用途、轴线、动作、持物、摄影整链和声音检查全部保留。新增运镜如非原片且非已采用改动需要，判返修；飞机改车导致必要新动作/取景的镜头应在redesign范围或采用变化中明示。

必要的西语声窗延长在该source shot的timing_adjustment记录reason和speech_ranges（unit_id/start/end）。原秒点仍保留，制作duration另列；源转译不自行缩短源镜。原timing_override及camera_policy仍约束单镜和整unit，不因模式免检，不冒称实际试听。原片自身省时按真实切点处理，不能为填过程增加来源没有的动作。

## 最新规则重设计 redesign

以采用新稿、资产和adopted_design事实为依据，完整执行当前摄影、镜头用途、参数设计、动作、声窗、六域和质量规则。不能只写‘改编’而漏原剧情必保事件，也不能借source_transfer标签豁免未完成设计。

相邻摄影错落硬检查只用于两端均redesign且实际新切镜；包含source_transfer或两路接回处不为了错落强加运动，仍按真实依据及现有shot_purpose/quality排除无用途重复。真实cut不能假标continue；同一摄影unit跨段照常累计时长。跨区前末/本首/下一镜及最近完整声句仍按现有三联与逐集连读核。

## 交付

统一使用1.6.7-a单总HTML、按集实图/实际音频和同源逐句小剧本，工作资料留work；不要求旧TXT出口、不混半套版本，不自动迁移旧工程。HTML复制区只含生成需要的九栏，不把来源路径、内部路由或审稿记录放入正文。缺实物不造文件，文字/原生绑定/实际媒体效果分别验。
