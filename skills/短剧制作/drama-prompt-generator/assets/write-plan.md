# 给执行模型的创作任务

## 按十栏填写

**入口。** 打开当前项目，确认 `config.shot_design_contract=ten-column/1`。一次读取当前采用剧本、人物/图音码、场景状态和必要前后镜。同集保持真实前镜，先排完整源句、声窗及动作，再写镜头与切点。按 [十栏职责](../references/format.md#逐镜职责) 回读逐镜正文。

**逐镜决定。** 同一段内连续写镜头。每开新镜写出前镜在哪一刻切出、本镜第一眼能看见什么、镜末观众看见了什么变化。同一源动作跨镜时，把必要接触、到位或完成点落实到观众看得见的那一镜。跨到另一场前核当前场的实际结果。运动镜说明机身相对谁移动、落在哪里。焦点、观看者、演法、切点和镜长取自实际动作、原句或作者采用的设计。与剧本明确的视角或地点不同，写明取舍和如何保留剧情信息。外部作者稿也沿原生 author plan 和 compose 装段；仅有描述、运动和画面的输入先补待写项，原词分片、编号与时码可按已采用决定计算。

**选型。** 用 `scripts/run.cmd prompt_workflow.py shot-options --domain view`（按需替换类别，POSIX 用 `scripts/run.sh`）读取当前索引返回的选项和适用条件。景别查 `size`，构图查 `composition`，观察关系查 `view`，机位高度与拍向查 `angle`，机身/光学查 `motion`，时间效果查 `time`，两镜接法查 `transition`，现场与强调音效查 `sfx`。源片、形态与实际路径必须成立。[当前八类共111项](../references/shot-options.json)。转场先按[正式转场库的分级](../references/transitions.md#首稿选用顺序)选择。按选项指向的对应库读取必要章节。

| 工作次序 | 作者输出 |
| --- | --- |
| 源句、素材、状态 | 保留原字/实际声主、本人音色和声窗。为本镜所读片段写情绪、说法或实际重点，后一句的重音留给后一句。明确开镜时的身体、手物、视线，以及必须在本镜可见的动作过程。 |
| 镜头、运镜 | 先从原动作、当前声句、前镜末态决定观众此刻要看清什么。构图和视点说明关系与前景，机位只补相机在哪里和拍向。取景给完整画内边界，焦点指认已入画的关键细节，如「从人物弯背到脚边地面」与「放下清洁工具的手」。实际改变构图时，摄影备注各写一次起幅、落幅，稳定的全程要求留在取景。运镜写方式、方向与路径，例如「沿台边与手同向短跟」。晚出现的细节按实际先后写进画面，接前镜的时点交给转场。 |
| 转场 | 从实际前镜末到本镜首选术语与实施语句，记录切出、接入和承接依据。配对只用于真实需要同主运镜且两端都达到目标的甩镜、横移遮挡、旋转或缩放。验证对象、方向、遮挡、声响及切点，普通相邻可动主运镜重复须改拍法，固定机身须核两镜取景确实不同。 |
| 人声与动物声、音效 | 人兽无词声填实际声源和时间关系。音效分场内、切镜、剧情强调。重要切点或情绪节点明确选声、续接或留白。旁白及对白仍绑定原字、声主及实际声片。 |
| 回读、装段 | 用以下原有作者窗口核这镜和相邻依赖后采纳。装段后读实际可复制十栏，对照镜头、运镜和画面核观看参照、动作阶段及首末取景边界。按真实镜对核动作、视线、构图或声音的接法，再按快推主项核固定摄影复核线和无承接直切上限，分别报明写硬切和实际无承接直切。最后核完整句界、打断及原动作完成点。修正文时重核受影响的镜对、声音及较早真实引用。|

有库的选型按当前有效条目填写。使用登记的景别、构图、视点、机位、机身或光学运镜、时间效果、转场和预设音效。镜内实际画面、运动路径、与谁接触和剧本里的环境声按原场写。已经采用的角色、地点、道具和音色沿当前真实代号及素材引用，缺项沿现有待补流程登记。

对白后配路线逐镜“旁白：无”，只让实际对白和现场声参与声音承接。随视频生成的VO/OS只在完整句首次起声时挂音色。标准摄影、动作和 `speech` 沿当前 raw。每镜只在同一个 raw 写一份 `shot_design`。适用项如下，空声音列表表示本镜无该类声音，实际引用按当前任务事实填写：

- `composition`、`angle` 为对应库 ID。 `view.kind` 可选 `third_person`、`over_shoulder`、`over_waist`、`over_hip`、`pov`。后四类需真实 `anchor` 和 `target`。过肩/腰/胯写实际 `foreground`，主观视角写角色当时的 `eye_height_m`，与实际机高一致。 `framing` 与 `focus` 分别说明入画、裁切和清晰对象。 要固定倾斜画幅时，在选定拍向之外另设 `dutch=true`。场景实际变化填 `scene_state`，子弹时间填 `time_term=bullet_time`，仅在影响执行时填 `time_detail`。
- `transition` 包含 `kind`、`instruction`、`exit`、`entry`、`basis`。有承接时按实际选择 `action/gaze/sound/visual`，无承接直切为 `hard_cut` 与 `["none"]`。两端都确有配对时才填写 `pair.direction/exit/entry`，配对机制为 `whip_pan/slide/spin/zoom`，实际方向分别选 `left/right`、`left/right`、`clockwise/counterclockwise`、`in/out`，两镜声明相匹配。开篇按原摄影关系派生；新公开镜号须有可见切点。转场句和音效串由选择派生，作者在这一处修改。普通无词人兽声、场内音效、对白与后配旁白分别核对真实声源。
- `vocal` 每项填写 `source`、当前源单元 `source_id`、`sound`、`when`、`phase`。一次性声用 `point`。同一次声从 `start` 到 `continue/end` 共享实际 `event`。`effects` 每项填写 `slot=scene/cut/accent`、`sound`、`when`，需持续时也填写实际 `phase/event`。切镜和剧情强调音必须以 `kind` 选当前库项。场内物件和环境声按实际触发写。
- 严格源转译按 [复刻分流](../references/remake-routing.md) 保护实际原片词句、动作和摄影。纯源图文沿 [源内平面文字](../references/first-draft.md#源内平面文字)。普通新增设计严格核十栏，原格式的已采用作品按授权受控接收。
- 按 [声音决定](../references/sound-decisions.md) 复用当前唯一审稿账本。独审先独立识别源中有作用的节点，再核实际声音落位和未被作者列到的节点。效果是否听得见仍留真实听审。

## 按五块写作

作者统筹本集组的连续声画，独立集组和资产按现行分工并行。组界查实际前镜，连续声句、动作或摄影在组界难以交接时归同一任务。各块填回同一作者计划，按实际依赖联查。

以下五块统筹同一份逐镜计划；每块内容按当前源、画面和相邻声画决定，不预设情绪、运镜或转场套餐。各块仍填同一作者计划，不另交一套表。

| 板块 | 读什么、怎么判断 | 写回哪里、做什么 | 何时联查 |
| --- | --- | --- | --- |
| **段首与素材** | 当前采用稿、正式码、素材状态与真实前镜。判断所需人物、场景、道具、音色，以及空间或动作是否确实依赖待补图。 | 设定和代号已定的段可先写，确需看图的只等该段。素材进原绑定，稳定环境进场次头部，装段后核实际段首。[原件与代号](#原件接收与有界阅读) · [素材映射](#图片码映射与实图核验分层) | 素材变化时复查实际引用和受影响镜头。 |
| **声句与情绪** | 连读完整原句，分清主角感受视角、实际声主、声型和人物已知；正片VO按主角当时感受、画面新信息与前句判断情绪延续或转折，外部旁白不换身份。先定完整源句和句级声窗，再排声画。 | 原 `speech` 保原字、本人声路和声窗，`performance` 简写本句情绪＋必要读法；同句跨镜连续读，起声和接续写进原片。不为配角补情绪VO，原有声音按源保留。[声画关系](#声画关系与逐镜采纳) · [逐句表达](../references/emotion-expression.md) | 改情绪、起声、重音或接句时核触发、画面落点与两侧声窗。新普通快推沿[快推主项](../references/fast-narration.md)；采样、严格源转译、旧任务各走原分支。 |
| **表演与摄影** | 当前情绪、外显或掩饰意图、实际起态及必须看清的动作/证据。先定主要可见表演及所需时间，再确定能容纳这个过程的取景和必要参照，最后选切点和摄影变化。机身或光学有变化时，说清哪一处信息因此更可见。 | 站位写身体起点；画面简写人物代号＋情绪＋主要表演，主体/对象用本段具体C1/C2等，不写泛称主角/对方；对话写实际大喊/追问/安慰等说话动作，必要手物、目线、接触与结果保留；镜头写取景，运镜写摄影路径/移焦，画面不重述二者；末态传下一镜。[可见过程](#可见过程先于摄影选择) · [逐镜职责](../references/format.md#逐镜职责) | 核声音与画面是否表现同一情境，实际部位能否拍到；画外、静默和VO不强加嘴部说话。改动作再核前镜与声音时点。 |
| **衔接与音效** | 实际前镜末态、真实摄影关系、声音是否延续。 | 衔接承接必要事实，转场只写上一镜接本镜的真实接法及必要匹配点，不写本镜摄影路径；按段首视觉需要选尾帧，计划来源与已采用素材分开。音效写有依据的触发、持续或收尾，留白沿原声音决定。[转场与尾帧](../references/format.md#转场尾帧与生成段) · [音效决定](../references/sound-decisions.md) | 跨镜、跨段时核前末、本首、下一镜和同次声音。 |
| **装段与回读** | 按原准备窗口实读画面、原字声片、起末态后采纳；沿原分段预览核切点、完整声句和容量。 | /2 计划写回原 `packing_sha256` 与 `continuations` 再构造。重开实际可复制的逐镜正文和原账本，连读本镜及相邻段，核素材、声主、时序、情绪、连续性；按实际用途补必要声窗，已知/未知、计划/实测沿交付定义分开。[准备窗口](#默认有界事件窗口) · [语言覆盖与节奏](../references/generation.md#语言覆盖与节奏) · [批量执行](../references/batch-delivery.md) | 装段、改时长或改声画后，重核实际出口及受影响接续。 |

版本3正片现场/画外对白由编译器按当前声音规则首镜展示完整原句、后镜中文续声，底层片段逐项核全。新版随视频生成旁白时，前句收完再起后句。画面需要保持时按两个独立声窗在同镜顺说。当前句首次起声挂一次原句与音色，续镜保留原声片与声窗，公开栏只写同句延续。已采用旧工程及音色样片按原展示。对白版保留用于排画面的原声句和完整声窗，每镜复制稿固定「旁白：无」。

新建正片在写下一个编号前，先按[可见切点](../references/source-boundaries-camera.md#公开分镜的可见切点)对照前镜末幅和本镜开幅。开写每个真实cut时，从上一镜已经发生的动作、手物、目线或现场声音接起。先选接法，例如接住动作中的相同阶段、跟随视线到实际目标、借前镜触发给出源中还未看清的信息，或延续本来会生成的同一次对白和现场声。再明确本镜让观众看见什么，并选拍得清的实际新景别与机位。一镜能看清完整过程时允许在限时内拍完。静态取景能看清反应或证据时可直接用，切换需要具体观看用途。

十栏普通cut在shot_design.transition写两端具体接法，由原编译器得到raw.transition。未登记十栏的旧稿仍在raw.transition直接填写，取景归原photography，新增信息和可见过程归purpose及picture。对白版及采用 `visible-cut/1` 的随视频生成旁白正片在带当前事件的首稿准备窗口采纳前拒绝缺值和已知占位（如“切镜至本镜取景，承接当前状态”）。独立开篇写opening。既有未采用可见切点契约的项目按原约定写真实continue。外配VO/OS时窗可指导画面落点，声音承接只引用实际生成的对白或现场声。画外对白接镜时，转场写声源方位及接法，未入画声主的姓名留对白行。连读真实摄影链以识别重复观察位置，构图动作句、焦段数字和运动名称不足以说明视点已改变。

例如前镜止在C1低头翻收据，本镜顺她目线切到纸背，让原台本里的签名擦痕第一次可辨，手指停在同一处。笔划若被手指挡住，就在首稿调整构图或切点。原旁白有情绪转折时仍把转折留在计划声窗，复制稿依当前旁白模式输出。

新任务沿[音效决策闭环](../references/sound-decisions.md)完成原有作者、独审与整合交接；作者可兼整合，不增加角色或阶段：

- **作者**：先从完整源场次识别各种声音节点，明确选用或具体留白，把实际选择写入逐镜正文，保存author_initial。
- **独审**：首次查看作者选效结论前，先从完整源场次自行找节点、形成source_initial；再对照作者决定及当前完整逐镜正文，重点查原清单之外的遗漏和不当选声，差异进入原review.issues。
- **整合**：按音效决策主项步骤3逐项处理实际差异；作者明确选用或有据留白，更新真实节点与必要正文，独审对实际结果复核并刷新findings。不能以“没有新问题”的总述代替逐项处理，也不为取得一致删掉原初判或把建议当已落实；合理留白不强制改成加声。

同一quality根记录当前决定与实际落镜，review-bind登记文件，程序拦缺项、未兑现、陈旧和未决；原初判、分歧及处理依据保留。不增加每镜理由、配额或第七质量项。独立source_sound_decision_context不替代下文完整prepare阅读，也不进入canonical segment_sound_context；旧任务只读与授权接入按该主项分流。

实际阅读本技能路由正文、当前project/resources/batch及采用剧本原件。新任务首稿先用[事件与状态构造](../references/first-draft.md)的compose-context/compose形成候选batch，再接原审稿/导出流程；已有作者plan的返修改同一plan，重取compose-context当前指纹后交同一compose入口；现有segments走recompose候选，不覆盖当前任务或自动续签。无匹配plan按[返修分流主项](../references/batch-delivery.md#返修分流与新设计)：白名单小改用column-apply，大幅返修从当前源新建真实设计；不从摘要猜回原plan，不扩大本次授权范围。不能改story_units、原始来源、上游items或既有人物身份，也不能伪造readings/reviews。单段人物外观和真实源别名按该主项追加到作者私有完整names，更新任务真实引用并重取context；不得覆盖共享源表。

## 原件接收与有界阅读

先由当前可用且适合原件的提取器取得真实原段落序列，保留原顺序和空段，连同原文件path/sha256留在任务work；不能以规范化JSON代替已提供的Word原件。复杂Word的表格、文本框、脚注、修订或图片文字继续由原件实核，不将纯body提取推广成通用解析。下文original_paragraphs只取这一原文序列，original_ref只取其真实原件引用，不是自己生成的索引引用。

生成前按原位置分屏完整实读全采用范围，再核索引、粗段和人物，不能先签full再补读。初次source_position=[0,0]；本片段一次只显示一页，source_page_bytes按实际工具输出容量选择，例如6000。完整输出包括原件引用、原段落号、字符区间、原文和下一位置，按实际UTF-8字节预算计数；超长单段也可续读：

```python
# original-source-page: one actual display, never a reading acknowledgement
from source_page import source_page, page_text

page = source_page(original_paragraphs, original_ref, source_position,
                   max_bytes=source_page_bytes)
print(page_text(page), end='')
```

实读本页完整返回后，下一真实工具调用才使用page['next']；next=None只表示这份提取序列到末尾，不证明已读或理解。start/next为0起段落下标及Unicode字符偏移，part.paragraph为1起原段号，start/end为[起,止)字符区间。不得循环一次打印整稿、按集号猜跳接或把阅读页切点当生成段/断句。外层工具包装仍留输出容量；若显示截断，丢弃该页未完整显示的next，从同start缩小预算重读，不能把计算出的页尾当实际看到的页尾。原件或提取变化先重核来源，从当前原位置重读，不拿旧游标签新原稿。

现有人物盘点还同核每集四种明确声主：现场/画外对白、VO、OS的speaker须至少在该源集一个coarse.people中；别集同人不抵消，不推断静默人或指定本集哪一段，也不据此要求出镜、图片或Audio实物。原writer-context/compose与最终check共用有限核对；有页、有索引或无提醒都不证明全稿已读。以下原构造与审稿路径照常执行。

## 图片码映射与实图核验分层

按references/codes-and-voices.md逐条核完整交接声明的资源、实体、状态、版本、文件和代号，再填写reviewed/reviewer/basis；这是声明映射复核，basis明确依据，不声称未看过的图已看。缺图与媒体未核留原状态和最终汇总，不阻普通有码文字；影响写法的身份/状态冲突继续未决。pending、少行、错配或旧指纹不能跳过，不自动签审或借低层接口绕过正式compose。

## 可见过程先于摄影选择

继续只写本镜原raw。先从完整源声句/动作及真实起态写picture，把需要发生的转身、目线/接触变化写成过程，changes只记这个过程结束时真实达到的状态，再选择能看见必要部位的composition。手部镜可继承画外视线，不把“转目光”写成本镜可见表演。脚可以真实抬入既有画幅；若接触点始终在画外，应换可拍过程的取景，不能只改可见列表。

写下一镜前先从真实前镜末态核空间，再读当前spatial_execution_context：目光指向的是可见人物、画外方向、门面还是门后不可见人物；门关闭、人物移动的变化即使发生在更早镜，本镜changes={}也不能省核。明确目标状态只是原字段投影，画外不等于被遮挡，未知对象不猜。发现目线不成立，在原changes中写真实方向，并在当前picture落实必要的转目过程。

为picture选择构图时明确需要看见哪个动作部位及接触点。道具在画外停稳可以作为世界末态继承；若要求观众看见杖尖落地，就选择真实包含该接触点的取景或明确揭示过程，不能只拍杖柄却把触地写成已展示。保持固定机位时，composition写清全程能容纳的起姿和终姿，camera_angle只写当前固定角度；人物下蹲不写成相机“随下蹲”。确实调整摄影时用真实运镜及取景，不靠删词掩盖过程。prepare返回的camera_findings和frame_action_findings只定位重读；作者改原raw、重prepare、完整实读后才采纳，不新增ACK或审核表。

照片/屏幕先实看所用同一矩形。肩坐照片里，孩子胸腹在成人头上方：可选择“孩子胸腹/上臂＋成人发顶上缘”或“成人颈下肩胸＋孩子垂手”等实际成立区域；不要在同一连续裁幅同时要两端身体、又排除夹在中间的脸。选何处仍按当前真实图，不把例子复制成固定镜头套餐。

下面片段仅用于当前原源确需“停步后回身”且持抱状态不变的那一镜。actor_id、actor_ref、target、final_space由当前源场与已选码明确选择；最终落点必须是真实已达到的位置。它直接填原raw字段，不增加新的动作表/审核字段，也不是其它镜头默认动作。

```python
# visible-process-before-framing
raw['picture'] = f'{actor_ref}抱稳怀中人物，停步后转身朝向{target}，站稳后低看。'
raw['changes'][actor_id] = dict(raw['changes'].get(actor_id, {}), space=final_space,
                                gaze=f'低看{target}')
# 随后依据上面实际过程选择原raw.photography.composition与独立动作预算。
# 若镜长容不下停步/转身，先重排真实过程与切点，不把动作仅塞入changes。
```

## 按需查参数、转场与修复

继续先写本镜实际动作/声句和观看任务，再按需要查[摄影参数](../references/camera-parameters.md)、[42项运镜](../references/camera-library.md)。确定下一镜要交代的信息后，按[转场选用顺序](../references/transitions.md#首稿选用顺序)从两端已有的动作、物件和声音中选接点。先明确要让谁/什么清楚，再联合选择机位、composition、lens_mm、aperture、dof；必要器材观感进camera_note，body仍只写机身状态，optics与time_mode独立。稳定环境/光照进原场次description/global_scene，局部变化进picture；不添栏目、固定套餐或每镜理由表。两份新增参考用原read的camera_parameters / repairs及rules-search检索，不把选读资料变成所有任务必读。

|已有问题或需求|填回原字段的正例|需要避免的写法|
|---|---|---|
|前景证据与后景反应同样重要|composition明确两者，dof选同时可辨，或rack_focus及focus_from/to交代先后，再联合选参数|因为是人像自动85mm/f/1.4，又要求远近全清楚|
|源已有走廊入室和门框|前镜picture写覆盖，后镜picture写相容遮挡揭开及对象；transition交代两端，photography保可达路径|只写“无缝遮挡”，无遮挡物或为转场新增路人|
|同一次递交换取景|接真实前镜手位继续接触、脱手、接稳，end_state交下一镜；transition说明动作匹配|前镜已经接稳，后镜又从桌上拿起重递|
|同句发言切到听者|源声片原序恰一次，声主/声型/Audio不变；transition写L-cut，声音窗真实续接|已完话重发、搬下一生成段半句、让听者替人对口型|
|交接前道具短暂消失|查[定向修复](../references/prompt-repairs.md)，仅限定交接前持物，正常交接继续发生|整镜锁在右手，或双手静置导致既有行动不能完成|

参数名称不等于真实效果。新init的ordinary-wide/1配置已接通大远景/远景/全景；旧任务未启用时保留原范围及窄特批，不自动迁移。定格/抽帧和精确倍速按[摄影参数](../references/camera-parameters.md#时间呈现与实现边界)填写photography.time_effect，沿prepare/compose编入原运镜栏，作为后期交接；duration是最终观看时长，动作自然预算按倍速或定格占用核容量，原声原时码不变。实际平台可控性和媒体效果另验。合法固定、普通硬切、不添微表演及留白均可成立，沿现行相邻摄影/时长/声音保护审阅。定向修复仅问题相关时读，不加万能负面尾行；新旧相反指令须实际消除。

## 保留真实构造尝试

首次compose-context也必须使用下面同一run_attempt入口；plan_path=None为初始context，带plan做只读打包预览时另传context=True，正式compose带plan和candidate_path。不要先直接调用first_draft.run/context再补快照；原生API保兼容但不具备该历史留存。每次attempt_directory全新。

构造尝试用以下现有调用留存，attempt_directory在版本化工作目录内且每次全新。运行前用read_task恢复后真实三容器、project.sources全部来源及plan原字节留input；不遍历素材或音频文件。接收缺文件或畸形JSON也尽力留原字节和错误，继续原CLI，真实退出/stdout/stderr不被快照错误改写；启动失败exit_code=null。成功候选另留当次实际字节，后续改稿不覆盖。完整且前后未变才推进；这是单作者、无并发写入前提下的留存，不证明原子冻结或排除ABA，不追认旧缺失快照。首次失败、首成功和返修分目录。--report仅正常返回才可能存在；程序记录不证明阅读、质量或媒体通过。

```python
# compose-attempt: preserve actual CLI return
import contextlib, io
import prompt_workflow as workflow
from attempt_evidence import run_attempt

with contextlib.redirect_stdout(io.StringIO()):
    result = run_attempt(workflow, project_path, attempt_directory,
                         plan_path=plan_path, candidate_path=candidate_path)
```

run_attempt已将真实CLI的stdout、stderr、完整report及输入保存到本次attempt_directory；上面只抑制外层重复展示，不删原记录。按下文所需context字段或packing分屏读取实际report，不再次print整个result或同时打印stdout与同一返回对象。失败仍保留真实异常，回读该次stderr/stdout定位；不能把短返回当作原内容已读。后续窗口复用同一任务内的机械prepare/commit代码和canonical writer文件，只更新本次显式raw与实际索引，不逐窗复制新脚本、不代填创作字段。

独立作者复用已经冻结、无人写入的空镜头任务时，用当前真实旧根迁移全部引用，不只改sources或图片file；项目配置的camera_policy.source、素材origin等也保留原件与摘要。以下原样执行，输入source_project及全新new_task目录；不复制运行中事务，也不补签旧审稿：

```python
# task-copy: actual old root
import prompt_workflow as workflow
import copy
from workflow_contract import appearance_readiness, appearance_subject, coarse_appearances

source = workflow.outside(source_project)
target = workflow.outside(new_task)
source, project, resources_path, resources, batch_path, batch = workflow.read_task(source)
old_project, old_resources, old_batch = copy.deepcopy(project), copy.deepcopy(resources), copy.deepcopy(batch)
old_names = workflow.load(workflow.resolve(project['sources']['names'], source.parent))
old_ready = not appearance_readiness(project, resources, batch, old_names)
target.mkdir(parents=True, exist_ok=False)
project = workflow.rebase_refs(project, source.parent, target)
resources = workflow.rebase_refs(resources, resources_path.parent, target)
batch = workflow.rebase_refs(batch, source.parent, target)
if isinstance(old_resources.get('upstream'), dict) and 'image_inputs' in old_resources['upstream']:
    resources['upstream']['image_inputs'] = workflow.rebase_image_inputs(
        old_resources['upstream']['image_inputs'], resources_path.parent, target)
same_sources = True
for role in ('script', 'names'):
    old_ref, new_ref = old_project['sources'][role], project['sources'][role]
    old_path = workflow.resolve(old_ref, source.parent)
    new_path = workflow.resolve(new_ref, target)
    same_sources = same_sources and (old_path.resolve() == new_path.resolve() and
        old_path.is_file() and workflow.sha_equal(old_ref.get('sha256'), new_ref.get('sha256')) and
        workflow.sha_equal(workflow.digest(old_path), old_ref.get('sha256')) and
        workflow.sha_equal(workflow.digest(new_path), new_ref.get('sha256')))
reuse = (old_ready and same_sources and old_project['project_id'] == project['project_id'] and
    old_project.get('workflow_contract_version') == project.get('workflow_contract_version') and
    old_project.get('target_episodes') == project.get('target_episodes') and
    old_batch.get('coarse_segments') == batch.get('coarse_segments') and
    coarse_appearances(old_batch) == coarse_appearances(batch) and
    old_batch.get('appearances') == batch.get('appearances'))
if reuse:
    batch['appearances']['subject_sha256'] = appearance_subject(project, batch)
workflow.save_task(target / 'project.json', project, target / 'resources.json',
                   resources, target / 'batch.json', batch)
workflow.write(target / 'work' / 'task_copy_reuse.json', {
    'classification_reused': bool(reuse), 'same_source_files_and_sha256': bool(same_sources),
    'source_project': str(source), 'old_subject': old_batch.get('appearances', {}).get('subject_sha256'),
    'new_subject': batch.get('appearances', {}).get('subject_sha256'),
    'scope': '仅同源路径重定基复用原分类；不改变status/reviewer/basis，不确认新内容或媒体。'}, fresh=True)
```

save_task重绑当前三容器的真实摘要；外部来源仍指向同一原件，不换剧、不改码、不改候选/待核与已存审稿判断。重取compose-context后再起稿。单段人物direct_description只写实际外观，“不新增个人文件”等制作安排留工作资料，不进入人物定义；prepare实际临时绑定、compose段首及既有check共用有限识别，识别通过不代表所有自然语言均已审清。

实物已有embedded_environment声明时保持原值；新看图得到的当前裁切观察写本场environment.basis/description或已有anchors，不覆盖原声明及待核限制。只有上游确实缺少该字段时，才在私有资源补有实图依据的声明。给脚步或接触声指定材质前，对照本镜实际场景裁切与已有观察；石面、地毯不能默认套木地板。无依据时只写自然脚步或接触声，不发明材质，也不新增材质推断器。

新plan从context取construction_contract（新稿当前为source-sound-packing/2；旧/1保持原行为）。在现有scene构造中先定真实initial_state与events源范围及会发生的变化，再填description/soundscape固定头部，完成后才首次正式prepare；不从initial_state字符串拼全局，不先采纳镜头再补头部。蜡笔停下前后的擦纸声进当镜sfx；外套入箱、相册开合等阶段在initial_state/changes，description只留耐久环境。确需持续声场变化才按真实范围用现有scene，连续时间的后scene沿前末态且reset=false，不额外强切或拆声句。若修改头部，重prepare并完整重读受影响窗口，不能改指纹续用旧pending。

写description时按原源时段和实际采用图片选择具体光从哪里来、什么灯及相关材质；室内不能只写“下午”，无图可按当前剧情合理设计光照但不冒实图已核。木门/木柜不推出木地板；落脚/接触确需材质时对当前实图，无依据则写自然接触声。正式prepare首部scene_context同屏原源场头部、当前basis/reset/environment及选图已有观察，与最终global_scene/constraints一起核后再采纳；新集首镜另对照opening_source_context的相邻来源及本镜起态，须核完整原稿；源缺元数据或跨集不连续不猜。场级开场约束可能跨段复用，务必与后续实际起态对读；同集reset首镜的transition明确说明有源换场或省时。无需重抄场景表、不据空观察补造材质。连续起身/绕椅/开门不能仅为换取景设置reset=true。

完整原action本身仅含静态事实时，保留action_ids及原源序，作者显式填action_seconds=0，不编身体动作或把镜长冒作动作预算；此选择要求非空action_ids、无动作阶段，镜长仍独立。先对原句、当前画面和起末态确认没有身体过程，不从空changes推定；字面状态差异仍沿原提醒重读，合法同义澄清不硬拒，真实动态却填0不能签过。无action_ids的静态镜仍按原流程省预算，无需填0。source_graphic显字/淡入淡出等过程仍估正预算，静止hold才可显式声明无过程。

复合源action的静态部分由另一镜实际呈现时，在该raw选填source_context_ids=[真实源uid]，沿scene.source_ids/event.unit_ids显式选，不跨范围借源。它不触发动作预算，不取消真正身体过程的action_ids/action_seconds；同镜双列表相同uid仅去重展示，列表内重复拒绝。不要给全event批填，也不把只在画外延续的事实当可见承载。附加归属不代替完整源覆盖，完整静态原单元用上一段明确选择。

scene只填soundscape必要声场或空字符串，不再手写scene.sound及全局语言。实际语种由当前项目配置在渲染时派生，保持本人route和逐句performance；源无声图文填空soundscape与sfx="无"。设计场次/省时reset用于真实开镜起态，同集须实际cut；完整声句事件跨场时继续排完，由构造统一打包，不为迎合旧scene自动分段另拆一句。最终段ID和范围头部以真实构造结果为准，再核尾帧覆盖与实际依赖。

### 声画关系与逐镜采纳

每采纳一镜，把本镜实际听到的词与可见画面对上，再连读前一镜；同集换段也接上段尾镜。旁白跨镜、单镜留白和连续缺词的补写按[首稿规则](../references/first-draft.md#旁白逐句对应画面)。

填逐镜字段前，连读同一意图下的完整原声、源动作与真实起态，核人物知情、目标及观众要看清的冲突、关系、接触或结果。先决定声音在动作哪个阶段发生，再选取景、真实切点和镜长：同一次回应可在递材料后段起答、说话中继续已有动作；必须听完、看见或完成后才反应时保留先后。有作用的等待、犹豫和纯说／听照常保留，不为讲话另补小动作，也不拖慢动作或加快旁白填时长。

同一真实动作和VO的两种源记述可共用既有event.unit_ids，不因源类型不同或每个beat另建事件而默认先演完再回述。未完动作仍用同一action_ids，必要阶段与独立预算沿原action_phases/action_seconds逐镜填写；已完成不重启。原声可跨真实切点连续，保留字序及可用声窗；镜头与生成段仍按原完整句、摄影整链和容量规则处理。

用原picture写可见过程，原speech声窗安排并校核起声与动作的关系；内部window_start/window_end不会自动变成正文中的起声时点。确需模型读到起声／接续关系时，在原performance简短说明声音的起接（如“推送后段起答，温和鼓励”），与picture已有阶段对应。旁白的起声、接句和重音写回原说法。对白版核同源声窗及后配交接，生成旁白的原模式同时核实际复制正文。详见[旁白接句与画面落点](../references/fast-narration.md#旁白接句与画面落点)。身体主体、手别和调度仍在picture，不将原句重抄画面或堆“VO覆盖”等制作说明。采纳前在现有prepare/window返回中同读visual_preview、sound_context、前缀和起末态；声句包排完后连读整串，发现“动作做完后仅重复姿态回述”或“回应动作全做完才停下讲话”时，比较既有声窗与过程能否自然重叠，再决定保留或修正，不直接统一合并。装包后重开实际逐镜正文复制正文，核必要起声关系是否读得出，不能以内部声窗正确代替出口表达。对照见[连场正反例](../references/issue-regressions.md#声画关系的连场对照)，判断落原quality观察，不另填表。

必要手物、承重、落地、完成点和关键情绪随剧情放足；逐句说法与可见主体按[情绪与表达](../references/emotion-expression.md)分工。从实际采用素材选择当前状态，不改原句／发声者／声型或新造事件。普通按稿设计及原片参考路线，只有实际提供且看过时才取原片节奏方法，不默认逐镜复制；已明确的source_transfer另沿当前来源映射保真实源镜、动作和声音。

源明确的无人物无声平面文字先按[源内平面文字](../references/first-draft.md#源内平面文字)选择source_graphic；同一prepare_shot会核动作/原字并给实际图文预览，不先套下文实景摄影helper或造缺图占位。同一图文源场的helper保留一个`graphic_frame`，首镜为None，后镜传`previous_graphic_frame=graphic_frame`并在本镜写入后取`view['end_state']`，跨事件/段界不清零，新源场才重置。直接单用prepare_photography时显式graphic=True；最终环境仍是唯一模式依据，不能让实景只改这个helper参数来绕过检查。

细写前读context.intake.voice_routes的实际description/design，与source_scenes中的说话者逐一对上；对白版只为实际生成现场/画外对白的声主按盘点设计声色及所需样片。纯后配VO/OS的原声主和表达留在台本与后配交接。读取真实资源中的设计，沿当前Audio引用准备文字。有原方案时按授权补漏。新引用码只在全范围盘点后一次分配。compose的非空声色底线只阻漏写、空白或错类型，完整单段/反复设计仍按原流程核。

当前模式确需音色视频时，按实际生成声型选择取景与可见部位，再构造音色样片九栏。对白版同人既有对白又有后配旁白时，生成声样只用该演员的实际对白。不要复制现场正脸镜后仅翻转mode/mouth_visible。画外口部须真实在画外，不能同时写完整面部/口部可见；可按实际用眉眼局部、肩背或手部，VO/OS闭口正脸仍合法。按音色主项写本人、样句、目标时长和情绪读法，最后实读共享voice_prompt的完整实际正文；mouth_visible只是输入选择，不能给相反构图洗过。构造完成当前样本、写入真实route前调用`voice_video.review_view(route, project, resources, names)`并读本人图实际状态/限制、每种声型的音色样片九栏正文与提醒；已有设计也从context.intake.voice_video_previews同源回读。核姿态、画幅能否看到身体动作、手物起态及声源归属，不能用空提示或结构通过代替判断。实际需随身物时写该variant的可选`props`，本人图自带物可用本人图码描述；旧样本未写仍输出“道具：无”。缺音频照常先交设计，不阻文字。

音色默认使用下面两次独立工具调用；第一步只保存候选pending，不改真实resources。必须实际显示并读完review_view里各声型的音色样片九栏；分页/截断继续读，不用一次脚本内print后save冒读后写。第二步重新read_task及names，由当前源字节和当前route核旧pending。两函数不能认证模型理解或是否分调用，真实调用记录仍由搭档核；不新建审核表或阅读ACK。

```python
# voice-route-prepare: this invocation must not save_task
import copy, json, voice_video
route_candidate = copy.deepcopy(route)  # route来自当前resources；只在副本构造design
pending = voice_video.prepare_route(route_candidate, project, resources, names, root=p.parent)
workflow.write(pending_path, pending, fresh=True)
print(json.dumps(pending['review_view'], ensure_ascii=False))
```

读完上述实际正文后，在下一次工具调用中执行：

```python
# voice-route-commit: separate invocation after complete readback
p, project, rp, resources, bp, batch = workflow.read_task(project_path)
names = workflow.load(workflow.resolve(project['sources']['names'], p.parent))
pending = workflow.load(pending_path)
resources = voice_video.commit_route(pending, project, resources, names, root=p.parent)
workflow.save_task(p, project, rp, resources, bp, batch)
```

先读context的`source_scenes`：当前场及登记源与完整索引一致时的紧前源场全文；源或索引不一致时前场未知，须核完整采用原稿。索引一致不证明提取本身完整；抽测第13集时不能拿上个目标第2集当上一场。核原场是否直接延续，再决定开篇手物等初态；新场或省时不自动继承。使用`source_voice_directions`保留原稿明确的说话对象、音量等方向，写当前声片时就地与原单元同读，不能只在开工时列过一次；它是源单元级依据，本片表达仍按实际进程选择，可继续或变化，不逐片重启同一反应，也不把说话对象补成出镜者。没有源方向时正常创作，不补假标签。若自建序列化helper，`perf`默认必须为`None`，仅发声分支检查显式选择；禁止用“按当前话义、保持自然语种、不新增字词”等通用值自动补齐。已有源区间和声窗构造不动，在其前使用：

```python
if words is not None and not (isinstance(perf, str) and perf.strip()):
    raise ValueError('发声片须显式传入本句表达 perf')
```

无声镜免填；已按原句选好的自然短答、温和挽留或连续同一语气，可以逐片显式复用，不按重复次数或情绪词判错。

按每镜实际观看任务选择可容纳的部位。中近景中的“眼睛、攥布手、脚位同时保留”，不能仅靠写“俯仰到手”成立：若本镜需确认脚不退，改用合适全身取景或明确拍脚的实际阶段；若脚已由源起态和过程交代，只保留必要手物与脸部，不把所有耐久状态硬塞进构图。无需新增镜头计算器或动作表，合法脸手同框、先脚后脸俯仰照常按实际设计。

可见性也逐镜显式选择，不能按VO/OS自动把mouth设为[]，或按全身/正脸自动补嘴部。自建helper沿用以下缺选择拒绝的入口；partial/offscreen/mouth均须传本镜真实列表，合法背影/肩手镜仍可明确选[]。它只校结构，不证明自然语言取景和口部事实相符。

自建S的context参数同样使用必填关键字参数（例如`*, ctx`），不要以`ctx=()`静默代表未选择；在改声句游标或append前处理。明确选择[]合法；同读继承起态的身体朝向、目线、手物和本镜过程/末态后选真实context，不能自动批填[]或全场画外。prepare仍核实际绑定，显式选择不证明完整或正确。

```python
from first_draft import prepare_visibility
def visibility_for_frame(visible, *, partial=None, offscreen=None, mouth=None):
    return prepare_visibility(visible, {'partial_ids': partial,
        'offscreen_ids': offscreen, 'mouth_visible_ids': mouth}, names)
```

首稿序列化复用`first_draft.prepare_shot`，与compose共用当前镜准备逻辑。设计同一个row时，先用真实起点和源句决定本镜承担的过程、持物/受伤限制及说话表达，分别估身体过程和声句，再选镜长与真实切点；不先选秒数再填略小的action_seconds。跨镜过程按需要用已有action_phases的同id阶段，不强迫静态或单步动作分表。helper的`purpose`须显式传入短而具体的观看用途，不能默认复制picture或composition+picture；新拆镜从当前动作重选摄影，不deepcopy整镜摄影后只改几个字段。helper不得从景别表给高度、从“低位/俯”等词猜角度，或用`pos+向构图中心`补运镜方向；必需字段或要求方向的运动缺选择就报错，不能伪装显式设计。dolly_in/out本身已表达轴向趋近/远离，不要求另造方向；pan/tilt/truck等继续按原契约填真实方向。焦段/光圈可参考中性候选，实际高度、角度、距离、构图、方向须逐镜决定。在现有逐镜写入位置使用以下片段，`current/raw/row/names/items/units/scene`均取本项目当前对象；items是下面拆包得到的资源ID索引，不能传整个返回tuple或丢掉问题列表。units为当前story_units的ID索引，scene为当前源场设计（含实际环境来源和无人起态），event为本镜所属的现有事件，不另建审核表。

当前project/resources/batch/names读取后初始化一次；复用已经实核的现有粗段盘点，不另填表。全采用规范化源集含无人行均有合法粗段，appearances的实体→段集合完整且reviewed/full/当前指纹才进入细写；其他未制作集保留现有粗段，不需先做细镜，不以缺Audio/素材未采用阻断文字。context可先读源，单粗场不自动等于最终单段。资源、源单元或分类语义改变后重取context并核受影响计划；纯reviewer/basis改动不重创作，不逐镜重复准备未变输入：

```python
# writer-context: current inputs
from first_draft import require
from workflow_contract import planning_items, appearance_readiness, validate_codes
from pathlib import Path
items, problems = planning_items(resources)
require(not problems, 'DRAFT_PENDING_IMAGES:' + str(problems))
problems = []
validate_codes(project, resources, Path(project_path).parent, lambda *args: problems.append(args))
require(not problems, 'DRAFT_IMAGE_CODE_NOT_READY:' + str(problems))
problems = appearance_readiness(project, resources, batch, names)
require(not problems, 'DRAFT_APPEARANCE_NOT_READY:' + str(problems))
units = {unit['id']: unit for unit in batch['story_units']}
```

在既有S或直接raw中，道具也在写原字符串时用当前明确选定对象的`items[resource_id]['code']`。不要先写“照片、文件夹”等未登记短称，再期待渲染器自动猜配；它会原样保留未知普通词。下面只是源中确有右手按住并转动物件这一镜的表达式示例，`prop_resource_id`和`actor_visual`都由本镜真实选择传入，不是其他镜头的默认动作或构图。把所得`picture`和`composition`放入原有raw对应字段，再走同一prepare；不另存一份对象表、不做事后全局replace。

```python
# explicit-prop-reference
prop_ref = items[prop_resource_id]['code']
picture = f'{actor_visual}右手按住{prop_ref}边角，转动纸面后停住。'
composition = [f'{actor_visual}右手与{prop_ref}同框，口部在画外。']
```

具体码标识对象，封面、图面、书脊等仍是部件描述；普通背景陈设和受保护原字保持原义。同一物件的不同状态码按当前本镜实际职责分别选择，不把两张参考图写成两个实物。回读当前visual_preview的镜头、过程与起末态，不能因末态出现过一次码就略过其它字段残留；准备成功也不证明所有普通名都已识别。

此处只核输入盘点；细写中首次需要未盘点的可见身份，先回原粗段盘点补齐真实范围，再重取context，不把缺项当成单段人物；不是遍历names给未用人物造出场。compose出候选后appearances照常pending，按真实细分复核差异，不重跑此输入前置卡住同次候选。若实际分段把原单段身份变为反复出场，复核分类并在其可见镜明确本人图片或pending绑定，不能继续沿用临时代号。若非可见changed identity的镜末缺定义，保留真实delta，按错误给的候选显式补context后重prepare，不自动加visible、删变化或提前下一镜动作；多个服态须由作者按本镜选择。

## 默认有界事件窗口

主要去重复通则与无关快照，不把具体画面压成泛词。按本镜需要写清主体、身体左右、接触对象、动作起终点、视线与可见情绪；必要前提在相邻栏/镜、独立生成段可以再交代。闭口要求不能在精简中删掉：旁白准备的sound_context.mouth_subjects仅显示声明可见的嘴部主体和当前绑定，先核取景，再在picture点具体代号写闭口或源自然张口、进食等动作；肩手/无人镜不补脸，不凭旁白身份自动列闭口对象。

新镜直接在原raw填写清楚具体的end_state：保留后镜、跨段承接所需结果及持续手物、画外接触、视线目标和伤态；不是只写变化量。prepare与compose使用同一作者末态，完整state_facts不删，旧未填字段计划沿用原展开。新末态的视觉主体用当前scope已选正式码/临时代号，或登记全名交原resolver解析，不造未登记简称；画外对象先按原context绑定。被说出的姓名词和源原字不当作出镜身份替换，未知别称靠原源和独审核，不以英文首名猜测器自动过关。picture自己写模型执行所需起态与过程，不靠自动全量快照补足，也不把其它人的服态清单铺进画面。每段独立可用，换场保因果和仍相关状态，不抄旧场全员站位；无法确定是否冗余则保留并独审。

默认直接创作本镜现有raw字典，在同一份raw中明确填写purpose、photography.composition、实景photography.camera_angle、changes及清楚具体的end_state，其余原字段沿用当前契约；不为写镜新建带创作默认值的S/C/U包装器。确无变化写{}，漏选择或None由原prepare拒绝，不用get(...,{})、delta or {}、默认平视或复制task/purpose/picture为构图来消掉漏项。purpose与构图同文、真实静态、连续平视或持续同语气可以合法。源图文保持原平面字段例外，不要求实景角度。

新写speech先从当前原源显式选本片字面（含选定标点、空白），沿本unit已排定的真实位置填source_start；首片为0，后片取同一plan前片真实end，不拿另一源的游标或手算end。voice_id从本项目已设计路由中显式选择与本源speaker及声型一致者；纯定位不替选声线。填写performance先区分“本声主怎样说／原句说了什么／画内人物做什么”，只把本句声音表达写在这里。正片VO按本句画面新信息、声主知情和上一句判断情绪，写入同一performance，再写怎么说。比如“旁白说父亲皱眉”只是复述，按叙述视角选择说法，不把父亲的怒意套给旁白。“委屈而哽咽，自然收尾”可以指导声音，“说完仍望着父亲”留在已有画面；原句中的动作原字保留。按[情绪与表达](../references/emotion-expression.md)的对照例判断，不统一套低声、紧张或固定声学参数。同时核当前源tone及prepare同屏source_direction：本片适用的明确受听/发声对象限定必须进入这条实际表达，再写怎样说；不只留在内部源表。比如源确写心声仅女主听见，可写“仅女主能听见的心声；急促恳求，句尾收紧”，不自动套到普通OS、不整份照搬跨句情绪。用下段产生原区间字段，再将本人voice_id、本片真实声窗及performance写进同一speech_row。多个声片各自同法写入本镜原speech列表；不新增持久声音游标表，不用原数字切片倒造“选定原文”。

写入原speech前先确定声型和真实起声顺序。对白版可把外配VO/OS与对白按先后放在同一镜的不重叠声窗里，保留原声主、原字和时长。切点从画面过程选择。生成旁白的既有模式仍按不同镜安排VO/OS与对白。编译器按当前模式输出`旁白：`、`对白：`两行。不要在performance、picture或其他字段手工插入换行、解释或判断草稿。可见现场发言者的自然开合口型由当前编译器提示，画面栏只补有剧情依据的具体嘴部动作；画外发声、听者、VO/OS和嘴部不可见时不添加泛化张嘴。

```python
# speech-literal: exact current source selection, no timing or cut defaults
from first_draft import prepare_speech_span
speech_row = prepare_speech_span(units[unit_id], source_fragment, start=source_start)
speech_row.update(voice_id=voice_id, window_start=window_start, window_end=window_end, performance=performance)
```

source_fragment不strip、不规范化重音、不find跳搜；错位/拼写不一致先拒绝，由作者对照原源重新选择。纯定位不决定句界、时长、机位或声主；旧数字区间及刻意词内选择仍兼容。source_valid仅表示实际原源区间结构合法，不签表达或连续发声效果；完整原句、preview、声窗和最终收句检查继续保留。

只有确有现存serializer需要时才用helper：其真实最外调用的composition、实景angle及changes/delta均为无默认值的关键字参数，逐层原样传到同一raw；不能内层F必填、外层C又代填，也不要为满足此条新增helper或choices表。直接raw默认分支不增加函数层；实际已填值仍须读完整预览，程序不能知道它来自本人选择还是违规代填，更不自动识别显式写错的目线、构图与表达。

默认按当前同一scene/event内的短连续过程准备窗口，调用原prepare_shot投影每镜，模型逐镜读完后在下一次工具调用采纳。窗口不是切镜、生成段或截句依据，不硬写五镜/三秒套餐；跨窗口仍保留真实前镜、完整源句上下文和动作阶段。完整正式writer-context与最终compose CLI保持。复杂镜和排错可用下面保留的单镜方式，不把旧F59未执行逐镜两调用的记录追认为新方法合规。

写本窗口raw之前，先从同一plan读取实际已采纳前缀的picture、源归属、changes、阶段和声片表达，再决定本镜的新过程。对白版同时读取前缀的摄影关系及计划duration；旧契约下的真实continue沿链累计到本镜。跨event/scene/reset和恢复都从真实前缀重建；不要只看动作ID或人物位置。用当前源触发区分再次执行、保持结果与尚未结束；已收笑不得无触发再收一次。窗口内后镜继续并读前镜暂存正文。prepare返回accepted_prefix，commit重算指纹核前缀；旧pending不能配新前缀。它是派生上下文，不另填动作表，也不证明模型已审过。

写听完/说完后的动作前，先排完整声窗，直接计算镜长减该声片末端的可用尾窗，再把真实后动作安排进去。边听边反应应明确写成随听进行；上一句已结束的状态不绑定到本句末端。读POST_SPEECH_ACTION_WINDOW_NEEDS_REVIEW中的实际余量和画面；整镜action_seconds不能冒充后过程预算。不得先排满对白，再把多个后动作挤进0.1秒或改小数洗过。无需新反应秒数标准，不自动删动作；安排不下就调整合法切点、声窗或过程并重prepare。

纯pan/tilt只声明各自单轴；明确向左上俯仰或先纵后横不符合单轴。实际复合路径须显式选当前允许的对应运动并核取景，不让检查器自动替换。目标在左上、机位位于左侧和人物斜向移动不等于相机双轴。

window_raws是作者本次已实际选择的连续raw列表；预算/阶段由原row原样传入，仍显式选择摄影、visibility、context、performance。plan是最终保存并交compose的同一计划；scene_index/event_index取现有writer循环的当前索引（从0起），scene/event必须是该plan内真实对象，event.shots只放已采纳前缀。previous_camera/graphic_frame按原场次边界初始化，不能从缺省猜测。prepare_window只在局部模拟当前窗口前缀，失败不推进任何传入对象；next是暂存末态。先准备并读第一页，page_start/page_stop按本次输出容量明确选择，不以计数/文件存在代替阅读：

```python
# window-prepare: returns provisional views, never commits
from first_draft import (prepare_window, require, action_history_from_plan, accepted_prefix_from_plan,
                         CURRENT_CONSTRUCTION_CONTRACT, review_window_page, dialogue_only)
from pathlib import Path
import copy
import json
pending = None
require(isinstance(plan, dict) and isinstance(plan.get('scenes'), list) and
    type(scene_index) is int and 0 <= scene_index < len(plan['scenes']),
    'DRAFT_WRITER_TARGET_INVALID')
selected_scene = plan['scenes'][scene_index]
require(isinstance(selected_scene, dict) and isinstance(selected_scene.get('events'), list) and
    type(event_index) is int and 0 <= event_index < len(selected_scene['events']),
    'DRAFT_WRITER_TARGET_INVALID')
require(scene is selected_scene and event is selected_scene['events'][event_index],
    'DRAFT_WRITER_TARGET_DETACHED')
action_history = (action_history_from_plan(plan, scene_index, event_index)
    if plan.get('construction_contract') == CURRENT_CONSTRUCTION_CONTRACT else None)
pending = prepare_window(window_raws, current, names, scene,
    project=project, root=Path(project_path).parent, resources=resources, batch=batch,
    event=event, previous_camera=previous_camera, previous_graphic_frame=graphic_frame,
    action_history=action_history, construction_contract=plan.get('construction_contract'),
    accepted_prefix=(accepted_prefix_from_plan(plan, scene_index, event_index, include_camera=(dialogue_only(project) or project["config"].get("timing_profile") == "fast-narration/2"))
        if plan.get('construction_contract') == CURRENT_CONSTRUCTION_CONTRACT or dialogue_only(project) else None))
pending['writer_target'] = [scene_index, event_index]
require(type(page_start) is int and type(page_stop) is int and
    0 <= page_start < page_stop <= len(pending['views']), 'DRAFT_WINDOW_PAGE_RANGE')
print(json.dumps(review_window_page(pending, page_start, page_stop), ensure_ascii=False))
```

同一pending的逻辑页面可先保存为一份原生review_window_page返回，再按实际工具容量分屏连续实读同一文件；物理分屏不重建逻辑页面，已显示的大段源和前缀继续复用本页精确$ref。若工具截断，接着读未完整显示的位置；引用须回查本页实际原位置，不用摘要替代。page_start/page_stop是实际起止索引，不是镜数套餐；不能为少读而缩减字段或跳过镜头。

本次调用结束后实读无损页面：$ref仅指本页先前完整保留的同一值，核职责与原字段都保留；canonical pending/next/hash/commit不使用展示投影。先看speech_completion_findings，并与当前真实声片、完整源句及画面/末态的完成词比较；若确属本句尚未说完却提前听完/说完，改同一raw的阶段措辞或实际过程并重新prepare，再读完整新返回，不能先commit等终查返工。本镜选用道具时，同读resource_identity_attention并排给出的文件名、代号、已登记名称、实际起末态及本镜画面；识别近似内部编号时尤其要核是同一个物件，冲突先修正绑定。该字段是自动投影，不自动判身份、采用或质量，不进入复制正文。明确上一句已收、听着、等待、否定、源字面和VO/OS仍分别判断；warning不是自动错或通过，不强拆合法同段跨镜句。超长或工具截断时，重读未完整显示的实际页面；未读完不能采纳，不自动添加阅读ACK。下一页仍从同一pending读取全部原字段，不重新prepare未变窗口，也不做摘要/有损去重：

```python
# window-read: repeat for actual unread or truncated pages
from first_draft import require, review_window_page
import json
require(type(page_start) is int and type(page_stop) is int and
    0 <= page_start < page_stop <= len(pending['views']), 'DRAFT_WINDOW_PAGE_RANGE')
print(json.dumps(review_window_page(pending, page_start, page_stop), ensure_ascii=False))
```

同一窗口只改局部raw后，重prepare并比较新旧完整canonical views。旧字段确已完整实读、来源/当前输入/目标及实际前缀未变、字段值精确相同的部分可复用；实读全部变动字段、新增镜及必要邻镜，不重复展开未变通则和源。此前截断/未读的字段仍补齐，来源或场头/前缀改变时重核真实依赖，不从摘要或相似度推定可复用。新pending及真实完整输出保留，实际复用依据写现有writer工作记录，不另造阅读ACK；commit仍核同一新pending和当前指纹。

逐镜同读完整源片段/明确tone、performance、声窗与声型/口部指令、原动作、摄影、可见性、绑定用途、起态—过程—末态及仍有关的未改目线/手物。转目光、移动、解除接触或开合实物后，核另一人物及实物的未改字段（含移动参照和另一人hands中的旧物态）是否仍成立；补本镜changes与必要画外context，不能强拉入visible。当前performance的具体词落点也须存在于本片实际声句。画面只写可见过程，“旁白覆盖等待”留在既有旁白声片；自然痛哼、听见后抬头和受保护源原字照常保留。明确上/下摇用tilt、左/右横摇用pan并同步body及方向，不能只改显示名；普通摇向对象、否定或原字不自动猜轴。读后改raw先修改本窗口选择再重prepare，不能把新raw配旧view；原窗口保留，真正后继依赖重做，未变内容不机械重跑。窗口超过输出容量可以分页或在当前event内分连续窗口，不裁声句、不改事件/段界。

实读窗口后，下一调用用writer_inputs打开同一工作版本。同进程中，真实依赖字节仍相同才复用已经核过的源解析。然后从当前文件、前缀、起态、摄影和图文帧重算窗口指纹。输入改变时旧窗口须重新准备，在原位置只复读变更及其依赖。采纳使用同一pending冻结的raw及末态。

```python
# window-commit: only after the model has read every actual view
import copy
import first_draft as draft
import prompt_workflow as workflow
from first_draft import require, window_subject
require(isinstance(pending, dict), 'DRAFT_WINDOW_PENDING_REQUIRED')
require(isinstance(plan, dict) and isinstance(plan.get('scenes'), list) and
    type(scene_index) is int and 0 <= scene_index < len(plan['scenes']),
    'DRAFT_WRITER_TARGET_INVALID')
target_scene = plan['scenes'][scene_index]
require(isinstance(target_scene, dict) and isinstance(target_scene.get('events'), list) and
    type(event_index) is int and 0 <= event_index < len(target_scene['events']),
    'DRAFT_WRITER_TARGET_INVALID')
require(pending.get('writer_target') == [scene_index, event_index], 'DRAFT_WRITER_TARGET_CHANGED')
target_event = target_scene['events'][event_index]
fresh_context, fresh_path, fresh_project, fresh_resources, fresh_batch, fresh_names = draft.writer_inputs(
    workflow, project_path, construction_contract=plan.get('construction_contract', draft.CONSTRUCTION_CONTRACT))
require(plan.get('project_id') == fresh_project['project_id'] and
    plan.get('input_sha256') == fresh_context['input_sha256'], 'DRAFT_WINDOW_INPUT_CHANGED')
require(window_raws == pending['shots'], 'DRAFT_WINDOW_INPUT_CHANGED')
current_history = (draft.action_history_from_plan(plan, scene_index, event_index)
    if plan.get('construction_contract') == draft.CURRENT_CONSTRUCTION_CONTRACT else None)
require(action_history == current_history, 'DRAFT_ACTION_HISTORY_CHANGED')
require(pending['subject_sha256'] == window_subject(pending['shots'], current, fresh_names, target_scene,
    project=fresh_project, root=fresh_path.parent, resources=fresh_resources, batch=fresh_batch,
    event=target_event, previous_camera=previous_camera, previous_graphic_frame=graphic_frame,
    action_history=current_history, construction_contract=plan.get('construction_contract'),
    accepted_prefix=(draft.accepted_prefix_from_plan(plan, scene_index, event_index,
        include_camera=(draft.dialogue_only(fresh_project)
                        or fresh_project["config"].get("timing_profile") == "fast-narration/2"))
        if plan.get('construction_contract') == draft.CURRENT_CONSTRUCTION_CONTRACT
        or draft.dialogue_only(fresh_project) else None)),
    'DRAFT_WINDOW_INPUT_CHANGED')
last_view = pending['views'][-1]
expected_next = {'current': last_view['state_facts']['end'],
    'previous_camera': last_view['camera_context'],
    'graphic_frame': last_view['end_state'] if draft.columns.source_graphic(target_scene) else graphic_frame,
    **({'action_history': last_view['action_history']} if current_history is not None else {})}
require(pending['next'] == expected_next, 'DRAFT_WINDOW_RESULT_CHANGED')
next_shots = copy.deepcopy(target_event['shots'] + pending['shots'])
next_writer = copy.deepcopy(expected_next)
target_event['shots'] = next_shots
scene, event = target_scene, target_event
current = next_writer['current']
action_history = next_writer.get('action_history')
previous_camera = next_writer['previous_camera']
graphic_frame = next_writer['graphic_frame']
project, resources, batch, names = fresh_project, fresh_resources, fresh_batch, fresh_names
pending = None
```

不新增任务容器或接受服务。沿原版本化writer工作文件原子保存一份plan、当前索引和原有工作状态，不再同时另存scene/event副本；JSON不会保留对象别名。以下writer_path仍在本任务work中，窗口准备后可先保存待续状态，采纳后再保存pending=None的同一当前版本。原子写入复用workflow.write，不增加第二本审稿记录：

```python
# writer-save: one canonical plan, no duplicate scene/event objects
import prompt_workflow as workflow
workflow.write(workflow.outside(writer_path), {
    'plan': plan, 'scene_index': scene_index, 'event_index': event_index,
    'current': current, 'previous_camera': previous_camera, 'graphic_frame': graphic_frame,
    'action_history': action_history,
    'window_raws': window_raws, 'pending': pending})
```

新进程先重开同一writer版本，从恢复plan定位真实场次和事件。先核所有读取/索引，成功后才替换当前工作变量；不得把另存event手工拼回近似plan。恢复后仍须真读pending完整投影，并执行上面的当前源核验与采纳，不把文件存在当读过：

```python
# writer-restore: rebind the actual final plan before reading/commit
from first_draft import require, action_history_from_plan, accepted_prefix_from_plan, CURRENT_CONSTRUCTION_CONTRACT
import prompt_workflow as workflow
saved = workflow.load(workflow.outside(writer_path))
restored_plan = saved['plan']
si, ei = saved['scene_index'], saved['event_index']
require(isinstance(restored_plan, dict) and isinstance(restored_plan.get('scenes'), list) and
    type(si) is int and 0 <= si < len(restored_plan['scenes']), 'DRAFT_WRITER_TARGET_INVALID')
restored_scene = restored_plan['scenes'][si]
require(isinstance(restored_scene, dict) and isinstance(restored_scene.get('events'), list) and
    type(ei) is int and 0 <= ei < len(restored_scene['events']), 'DRAFT_WRITER_TARGET_INVALID')
restored_event = restored_scene['events'][ei]
restored_values = [saved[key] for key in
    ('current', 'previous_camera', 'graphic_frame', 'window_raws', 'pending')]
restored_history = (action_history_from_plan(restored_plan, si, ei)
    if restored_plan.get('construction_contract') == CURRENT_CONSTRUCTION_CONTRACT else None)
require(saved.get('action_history') == restored_history, 'DRAFT_ACTION_HISTORY_CHANGED')
plan, scene, event = restored_plan, restored_scene, restored_event
scene_index, event_index = si, ei
current, previous_camera, graphic_frame, window_raws, pending = restored_values
action_history = restored_history
```

采纳块始终重取plan内目标并核同一窗口游标，真实源/前缀/起态或游标变化拒旧pending；新集首镜指纹同时绑定剧本与姓名登记源的实际观测，窗口指纹还绑定当前预览契约，升级前的旧pending不能冒称读过新增场景依据。同一raw重新prepare并完整实读后再采纳，保留原暂存和拒绝记录，不改原源或已完成batch。暂存next与最后实际view不一致时拒普通误改，仍不是防恶意篡改或阅读证明。源在核后又外部变化仍由后续上下文/最终compose拒绝，不冒跨进程锁。场景/事件/新集调度留原writer：同集换场/reset/事件/段界不清摄影，仅真实无前镜开篇或旧/1新集显式清None；新/2同场跨集保留实际前镜；同源图文跨event传graphic_frame，新图文源场才重建。包装不另写声句游标/打包器。最终直接保存上述真实plan交原compose，不在测试或生产中额外手填event回plan。首次输入、每次拒绝、首成功及首HTML照原流程留存，完整回读实际render_segment并做自检/独审；窗口成功不签质量或媒体。

## 可选单镜准备与写入

**准备与写入是两次真实工具调用。** 以下保留单镜方式：第一块每次只准备当前一镜，返回完整view后本次调用结束；执行模型实际读到结果，才能在下一次调用修改该镜或执行第二块。不能把单镜两块围进一个循环后自动采纳，或把未读整剧数组当窗口。默认窗口只允许上文局部模拟及读后采纳；compose内部完整校验循环继续保留。若工具每次启动新进程，就从已有工作文件重开同一版本raw/current/scene与结果，不能假定变量自动保留。

默认直接raw的作者在本镜填好后、执行下一块之前使用同一个对象，不另抄一份选择；确有现存serializer的条件分支则保留其原row，不同时执行这个直接分支。窗口默认直接把当前raw列入window_raws，不增加row或字段转录：

```python
# direct-author-row: default direct-raw path, no constructor or fallback
row = raw
```

```python
from first_draft import prepare_shot
from first_draft import action_history_from_plan, accepted_prefix_from_plan, CURRENT_CONSTRUCTION_CONTRACT, dialogue_only
from column_contract import source_graphic
from pathlib import Path
import copy
import json
_UNSET = object()
def action_for_shot(*, action_seconds=_UNSET, action_phases=_UNSET):
    # 自建S/U原样传本镜显式选择，不按源声型省略，也不从duration补预算。
    return {key: copy.deepcopy(value) for key, value in
        (('action_seconds', action_seconds), ('action_phases', action_phases)) if value is not _UNSET}
# 第一集开镜前初始化previous_camera=None；新/2同场跨集沿用；仅真实独立开篇重建摄影，旧/1保留原新集清零行为；新/2同场跨集保留实际前缀。
# 图文场循环外初始化graphic_frame=None；本镜内不重置。
# row是本镜S的原选择记录，S须显式接收预算/阶段并原样写row；直接字典模式令row=raw，不另填表。
# 即使U构造raw时只复制基础字段，这里仍从row传入本镜实际选择，不按VO/对白/无声过滤。
view = None
raw.update(action_for_shot(**{key: row[key] for key in ('action_seconds', 'action_phases') if key in row}))
view = prepare_shot(raw, current, names, items, scene, units=units,
    previous_graphic_frame=graphic_frame if source_graphic(scene) else None,
    previous_camera=previous_camera, event=event, batch=batch,
    project=project, root=Path(project_path).parent, resources=resources,
    construction_contract=plan.get('construction_contract') if isinstance(globals().get('plan'), dict) else None,
    action_history=(action_history_from_plan(plan, scene_index, event_index)
        if isinstance(globals().get("plan"), dict) and plan.get("construction_contract") == CURRENT_CONSTRUCTION_CONTRACT else None),
    accepted_prefix=(accepted_prefix_from_plan(plan, scene_index, event_index, include_camera=(dialogue_only(project) or project["config"].get("timing_profile") == "fast-narration/2"))
        if isinstance(globals().get('plan'), dict) and
        (plan.get('construction_contract') == CURRENT_CONSTRUCTION_CONTRACT or dialogue_only(project)) else None))
print(json.dumps(view, ensure_ascii=False))
# 首镜另就地同读当前scene.basis与context.source_scenes；不是每镜重抄场次。
# 写入前同读source_speech实际片段/表达/声窗与提醒、sound_context原声场/当镜音效/实际VO口部指令、global_scene、source_actions、state_changes及起态/过程/末态。
# bindings同读usage_note/current_use_limit/embedded_environment；只是原事实与当前职责，不是采用或像素已核。
# 无语言动作镜沿当前event.unit_ids实读来源，可speech=[]；不为证明动作来源填source_literal_spans，该字段会把原字写进画面，只供源明确要求展示的片名、屏幕、信件或标牌。
# constraints显示实际最终缺省/原文；最终按整段定义解析，不用单镜visible范围误拒场级合法引用。
# accepted_forms/complete_visual_forms/explicit_aliases与最终解析同源，不按文件名猜短称。视觉仅用当前accepted_forms或明确图码；未登记简称不自动识别，确需简称先显式登记唯一alias；视线中的画外人物用既有context_resource_ids承接。
# speech_timing复用正式check的有限提醒，结合原句与performance重排声窗；提醒或其缺失都不是自然语速通过。
# 同读action_phases、action_seconds_provided、known_state_text_differences和frame_action_findings；已填数仍需核过程，差异/提醒不证明通过。
# VO/对白承载的真实动作也先独立估时；静止镜不编运动，伸手再收回即使起末态相同仍要估时。
# 正式event的本镜视觉字段：登记名与裸Image/Scene/Prop/image代号缺定义均在本次prepare拒绝。
# 全场约束按整段定义核；Audio所有权由正式prepare与compose共用声路核验，不按视觉定义补人。
# 修正真实绑定后重跑；拒绝时不能推进current。
# 保存VisualReferenceError时沿用其现成code/where/name，不仅存str(exc)丢掉字段位置。
```

读到当前结果后，改了raw、current、scene或相关来源就重prepare当前镜；不能拿旧view写新raw。未变输入可以直接重读保存的view，不为证明阅读而整包重跑。实际变更只重做本镜及状态、环境、源句或绑定真正受影响的后继，直到状态相同或有源重建点；最终compose仍完整执行。准备失败时view保持None，下一块须在任何写入之前失败，不能沿用上次成功结果。

sound_context原样显示当前scene.soundscape、当镜sfx与已知实际声型对应的固定VO/OS口部要求，不冒完整段首语言或声画相容结论。源未知保留None。源内无词笑、叹息、呻吟等发声在十栏写shot_design.vocal，picture写可见表演；旧九栏沿用本人表演写法，不造speech、台词或Audio，sfx不重复；有原词仍沿原speech声型。场次声场只留持续成立的环境声，画笔划纸等物理动作声随本镜起止写sfx，停笔后不从段首复活；声场确需分时按原场次片段范围设计。新栏目VO/OS与有源自然张口可并行，只限制代说台词及旁白/内心声口型；不为藏嘴挪VO、删动作或自动加尖叫。旧栏目保留原口型说明。既有check相关提醒仍需审阅处理，预览出现该指令不是自动检查通过。

`previous_camera`是现有writer中成功commit的`view.camera_context`，跨进程与current一起持久保存；首次独立开镜为None；新/2同场跨集继续真实值，明确独立新时点开篇才重建，旧/1保留；同集换场、事件或生成段界不凭标签清零。正式路径不能省参、用缺省None或`globals.get`掩盖未初始化。它只存规范摄影与环境/集别，不另写一份机位标签或审核结论；正式调用同时传plan当前construction_contract，新/2跨集还核已有accepted_prefix末行source_ids及当前完整源集序的紧前关系，不重标集号或清空真实前镜。prepare对新契约按实际相邻画面核可见切点，跨集独立opening除外；原景别/构图错落限同集，旧契约的continue仍跨集核兼容与整链时长；拒绝时不推进。旧低层省参调用保留单镜兼容，不能声称已核相邻；最终compose保留原有检查顺序、真实unit_id和整链上限。

上方同一调用始终传本任务实读的`project/project_path`，以共享时长策略及当前shot/unit适用域在view返回、commit之前拒绝超时或非法时长；新版两条快推路线普通镜和实际连续摄影单元限2秒，纯反应镜限1秒。纯反应用已有 `purpose` 记为“纯反应：具体变化”，并在镜头用途审阅时对照实际画面；适用的更窄项目限继续执行。shot_min只作常用参考。按真实声句和动作安排时长，不自动钳秒或补切镜。只有设置`camera_policy.adjacency_exceptions`时camera_context自动附精确scope；普通项目不增加字段，不另换一套prepare。旧省project的低层调用保留兼容，不代表已核项目时长；最终compose在原范围位置复用同一判断，保留诊断顺序及摄影整链检查。

旧任务未启用ordinary-wide/1时，若用户明确批准具体相邻两镜用默认范围外全景，先按原源及用户许可完成这两镜的raw摄影与声片设计，再为二者用`prepare_photography`和`camera_context(..., adjacency=True)`生成有序实际投影。已有授权行用`adjacency_pair_projection(a,b,contexts=True)`填`wide_pair`，用`adjacency_pair_subject(a,b,contexts=True)`填`pair_sha256`，并填写这对实际声片的`wide_source_units`与授权来源文件中逐字存在的`wide_approval_quote`。按[单处同景别授权](../references/source-boundaries-camera.md#单处同景别授权)的字段将当前项目、集、原话来源、当前完整源单元内容指纹及该对摘要写成独立范围JSON，以其path/sha256填`wide_scope`；一条原话只能用于一对。独审对照真实用户指令与原剧本确认该范围，文件和摘要不能代替用户本人批准。登记后按新输入重新准备该对并完整回读，不能套到其他镜或剧，也不能为消错变造摄影与台词。仅用户许可同景别但未批准全景时，不添加这些字段。

event直接传当前既有对象，unit_ids必须包含本事件动作、声片和源字面所用原件，并属于当前scene.source_ids及集别；不另抄ID清单，不用空对象兜底。正式prepare在commit前核归属/类型/区间；省略event的旧低层调用只保兼容，不能声称核过事件。最终compose仍保留原源序、完整声句、声主/声窗、动作已完成重启及原诊断顺序。

`event.shots`在单镜方式只取本事件已经成功commit的真实前缀，当前raw尚未append；默认窗口仅在局部副本增加本窗口已成功投影的暂存raw，读完采纳前不改持久前缀。跨进程从同一writer工作记录恢复，不能传完整预写event或清空历史。正式prepare传实读batch，以现有speech_gap_findings及batch.speech_pauses核前缀＋本镜；同源后片写入前拒绝已能确定的句中空白，合法停顿或含糊句界在view.speech_gap_findings保留warning。同读提醒，不能据无提醒判语速或完整收句通过。没有后续发声时，中间无声镜尚不能判句中gap；跨event/scene/集及省略batch的旧调用仍由最终compose全链核，不新建声音游标或停顿表，不补通用停顿理由消错。

第二块只能在模型实际读完当前结果后的**下一次工具调用**执行，再创作下一镜。写入前先以本镜state_changes定位移动/交接主体，对照同一state_facts.end里未改人物及实物的相邻、接触、目线是否仍成立，再核可见构图；“轮椅旁”等移动参照不能当世界位置自动跟随，初态先写耐久位置，合法跟走须有真实过程。例如轮椅已推离而另一人仍在原地，space/end_state也写轮椅原停位外侧，与picture一致；桌两侧到贴近先明确实际相邻桌角及可走路径，不凭“半步”掩盖隔桌距离。程序不从自由文本挪人或清状态。候选图片与源服态有已见差异时，就地用已有state_usage或scene.constraints明确采用职责（如只取身份、服态按源宽松袖），保留候选待核；泛化缺省句不代表已作选择。它把当前raw收进已有事件并传递真实末态；执行成功仍不代表语义通过，不增加阅读ACK或签署：

```python
# writer-commit: next tool invocation
next_state = copy.deepcopy(view['state_facts']['end'])
next_camera = copy.deepcopy(view['camera_context'])
if source_graphic(scene):
    next_graphic_frame = view['end_state']
event['shots'].append(copy.deepcopy(raw))
current = next_state
previous_camera = next_camera
if source_graphic(scene):
    graphic_frame = next_graphic_frame
```

投影中的source_actions只取当前units中本镜action_ids对应的原件，state_changes直接显示本镜实际delta；不要用raw内另写的动作摘要或旧预览代替。动作结束后，对照未改字段核涉及人物、对方及实物的视线/接触/落点是否仍成立，再决定保留或明确更新；正式event先拒未知源，旧省event低层未知原件或缺units才显示null，不能当已核。静止镜或合法继续看人不自动清目线；空delta不等于有错，source_actions也不证明所有可见过程已落实。

正式view先显示本镜原源、实际全局与约束、visual_preview、sound_context及既有文字差异，再展开完整状态。逐项核当前动作是否已结束而固定声场仍要求发声、当前物件已移动/开合而全局仍写旧阶段。这里只调现有键顺序，原值、整份state_facts和完整views均保留；提前显示不代替全部实读，也不自动判这两类语义冲突已修。

显式传入的previous_camera原样并列本镜摄影；结合身体朝向判断肩位和轴侧，画面左/右不能代替人体左/右。仅在实际面对面且无转身等变化时用左右肩与对方面侧关系对照；合法重建、转身及有意越轴依具体镜链判断。

同一space/hands/state差异项的retained_facts_to_recheck把本人未改手物/视线及他人明确指向它的未改事实原值放在变化旁。按实际过程读这些值，若已过时只修涉及的raw.changes并重新准备完整实读；合法保持则保留。开册后本人的旧gaze可从已变化hands旁直接核，不猜物件别名。它不判移动、不猜代词或陌生名、不自动跟随，同名候选不是唯一归属，也不增加采纳ACK。

场景constraints原样进入复制正文，首镜purpose默认会成为延续及切镜理由；purpose_export_preview同屏显示若本镜成为段首的实际默认理由，以及既有解析器按当前单镜定义试投影的文字或具体未解称谓。它仅是条件提醒：非首镜purpose不一定输出，continuations可显式覆盖，整段另镜也可能合法定义；不因当前试投影失败硬拦、不自动补人/改名，最终compose按真实整段核。写生成所需的具体画面约束与用途，来源依据留在scene.basis，不凭“原稿”等词一律拦截实物或原文字面。本镜作者画面非原文字面明确提到两个绑定道具且其中一个状态/位置变化时，该列表还可能呈现另一个未改道具状态；核接触或收纳后是否仍成立，合理静态状态保留。sound_context在音效含笑哭等明确有声词时给一条中性核对：十栏本人无词发声归人声与动物声，可见表演归画面，播放、动物及其他来源按实际保留；合法否定或录音也可能看到提示，不认定错误、不要求因提示改稿。粗词率无提醒不证明自然：连读已选原句，结合长词、重音和停连预算声窗，未选后片仍未知。

scene.description仅写环境，来源码从environment派生，不手写Scene等码前缀。正式event的prepare与compose复用原有authored_resource_codes判据，原文字面中的码和basis来源依据不因此改写；省event的旧低层调用不具备此早检，最终组装原守卫继续保留。

投影保留原状态文字，并用与最终正文同一个视觉解析器给出visual_preview，覆盖起态、末态、摄影、画面原字和当镜素材用途；仍不是最终逐镜正文或语义认证。临时人物也在当前bindings显示登记名、文字码及无文件状态。写视觉人物主体时使用本项目登记名，预览转成当前码；已定义照护员为imageA，后文不要改写成未登记的“照护员/工作人员”等角色词。程序不猜陌生角色词所指，读预览时须核主体与绑定，不能据解析成功签内容通过。声片performance保持原有声音方向和placeholder检查，不要求为“仅某人听见”新加视觉参考。最终仍回读render_segment实际正文。

双向对视却只改一方、垂眼看纸却继承看人、从未建立的方向转回、右掌落在对方胸口却写自己胸口、合册入箱后人物仍面对展开页，都要在此修正。持久gaze尽量只记注视对象/方向，不夹带对象的短暂动作，例如“看着正在读的她”；本镜合册、停读或转身时，同时检查另一人的注视描述是否过时，明确更新所涉gaze为仍成立的“看向她”，保留未变手物、服态与位置。摄影中的方向、构图与purpose也必须服务当前过程，不能只读picture。非持有人的hands只留自身手态，不将“文件仍在桌上”复制成耐久人物状态；需要追踪的实物落点用现有实物ID在同一份状态里表达。短暂低看后明确抬回、原地不动的{}、有源高台上的儿童1.5米眼平均可成立，不按词袋或年龄硬猜。不得给所有镜头添加同一个delta，或静默清空未改手物来掩错。发现缺定义时按具体字段选择实际visible/partial或画外context，不递归扫描后把缺的人一律追加offscreen。

先把同一view的spatial_execution_context内人物起末态、目线、camera_pos/camera_angle和composition同屏并读；“前侧”明确参照人还是台阶/门。若人物正面机位与同一所望目标的背景位置不明，在raw里选清楚机位/目线后重新prepare，不靠另造一扇窗或推给实片。人物回头看背景、侧背机位都可成立，提醒不是几何判决。

首稿逐镜先取当前起态，写本镜画面过程，再更新受影响人物及实物，最后确定取景与实际素材。全局description只写耐久环境，门开闭等易变物态放initial_state，不先写敞开又无关门就拉开。space只写身体位置/朝向/姿态，持物与视线分别放hands/gaze，避免放下人物后仍从space继承抱姿。放下或松开接触时，同时核接触双方身体、手与落点；合拢或收起物体时，核手物、物态和视线，不能还看已不可见的展开内容。未变字段不重抄，静态镜允许空changes。摄影设置复用只限无人物姿态的物理参数；`composition`和含人物的`camera_pos`每镜重新写，不能让闭门后的镜头仍穿过门外肩膀，或盒盖合上后还写盒内物。只将本镜visible人物的正确版本放resource_ids；必要画外关系进context，不复制全场演员/道具清单。普通路人/随行群体不进入visible_ids，不逐人挂resource_ids。首镜或明显改取景时，在space/picture写约数或密度、区域、前后层、遮挡和共同运动方向，后镜按区域与密度承接。只有台词、关键动作、独立表情/视线或被镜头单独辨认的人才升为visible_id。视线改变时写changes.gaze，结束当前可断言视线时写null，没改就继承；衣着与持物保持。先按compose-context的当前约束设计，不用循环摄影消检查错误。

物态只由对应实物的state承担：位置写“床面近边”，不要再写“合着放在床面近边”；人物写“卧室门前”，门态另归门所在实物/场景的state。原来已经混入space的开闭事实，在本镜开门/开册时显式修正，不能只改另一份state。源明确两人已到同一高度互视时，按该关系写目线；低头回避、起身后的高低变化仍可成立，不能因蹲/跪一词统一改成平视。

一个源unit可以跨实际环境：人物进房后，下一镜已在窗边拍摄，就在这个切点新建现有scene片段并选房内environment；source_ids与events.unit_ids继续包含同一uid，speech字符游标接前片而不重置。普通连续换环境的initial_state取`copy.deepcopy(current)`，reset省略或false；源明确省时才另设计reset。不要等整句/整个unit结束才切环境，也不因换scene强拆生成段；既有source-sound-packing会收齐同一声句。走廊向已经敞开的门内拍摄仍按本镜实际观看区域判断，不把所有门框镜机械换场。

局部手臂、衣襟等真实入画仍属于该人物，明确本人代号、visible和partial，不用“孩子/男人”掩去身份。照片内场先实看当前文件所用区域，在既有environment.basis说明实际可见部位；骑肩关系不证明照片裁界外的双腿或扶腿手可取，也不能把相邻独立风景当合照背景。源VO提到自然张口或非语言动作时，在当前取景保留有源过程，原声片照本人和原声型执行；不代说旁白、不对旁白口型，不为藏嘴挪VO或加声。picture只写可见过程，“取物状态留给下集”等工作备注移到工作资料，原剧中谈电视下集不因此被禁。

新首稿按first-draft.md写源序事件和显式摄影/状态变化，由compose派生现有shots与段界；旧稿按[返修分流主项](../references/batch-delivery.md#返修分流与新设计)选择匹配plan、受控栏目修改或真实新设计，保留采用源和未授权设计。每次切镜有purpose，动作引用action_ids，发声以unit_id字符区间和本镜window表示，确保全句只发一次/完整拼回；版本3正片显示首镜完整句及后镜续声不替代底层核片。单镜与真实连续摄影按[当前时长策略](../references/fast-narration.md#时长与用途)核。新版普通镜≤2秒、纯反应≤1秒，真实continue整链同样受限。已采用旧契约和更窄项目限按各自配置执行。段≤当前配置（默认30秒），先排完连续声句再定段。event可含多个完整句；compose仅对过限粗包沿全链现成镜间句界细化，不改作者plan或真实shots，真正不可拆镜链仍拒。不要为分段额外手工拆event、凑镜、凑30秒或随机时长。先看本镜观看任务和自然过程，再选与下一镜接力的切点及计划镜长。让必要内容读清后进入下一动作、反应或信息。动作/声句/反应可以真实重叠，不机械加时；情绪或信息仍在发展时保留必要过程，不按人物数、动作词数或静止本身定镜长。快速动作不悬停凑下限，动作中切镜不从起点重做；例如源有信封交接，可先看双方距离/手别及递出途中，再以真实新取景接当前递送位置和接稳结果，信封不回桌、手不重新伸出。一个取景已能清楚承载整次交接时，不为快切硬拆。叙事连续不等于摄影continue，后者按真实同一单元累计；0.5秒不是新下限。完整VO可以跨有用画面，不逐逗号切、固定轮换机位或每镜复读整句。具体判断复用generation.md，不另填表。

场景/身份/道具resource_ids与visible_ids正确，必要空间/手物与可见结果明确；景别与实际机位构图按当前相邻规则核，运动按叙事选择；普通相邻新切镜可同族，不靠改名冒真实切点，全景特批仍守原许可条件。逐段明确continuation.use/from/reason/state及planned状态，首段不用尾帧也写真实理由。稳定语言/声线在段首sound，鼓点/节拍只在sfx。写入raw时按[音效主项](../references/sound-effects.md)主动完成剧情音效设计，把合适的可爱、悬疑等强调落实到本镜sfx，交代触发与收尾/延续；合理无需音效才写无，不生BGM或字幕。

写完sync，check draft，build样稿；打开真实正文核表达与采用原文，再按checks.md做初稿后first、修正后二检、独审与通用终查。不能根据脚本pass编造看图/听声/平台结论。

每镜必须按references/continuity.md写continuity.from/mode/end_state，跨段from不断链；picture及公开末态按[逐镜正文](../references/format.md)区分展示版本。先核世界站位、轴线、视线、手物与动作结果，再核段界和指定尾帧源；图音代号核实体/具体状态/版本/发声身份。不要为填写检查而新增道具、人物或坐标。draft/build后由实际审稿者逐镜/边界填写六域证据，continuity-template只产pending；禁止执行模型自造人答或批量pass。

## 1.2.0先决条件

先实际复核code_design，再按全采用范围填写appearances及voice_routes.design。反复人物按音色主项设计样片；普通单段人物不建独立图音资产，仅文字代号与声色；总控绑定的主配角需图状态使用本人正式图片码，单段声音仍仅声色。每镜visibility区分可见、局部入镜和画外，必要context_resource_ids只作关系参考；画外不等于离场，临时职业标签不等于某个已采用实体。段首定义后视觉字段写具体代号，声音原句不改。

compose按实际细镜头刷新盘点为待核后，沿用同一appearances与原粗段记录核差异，再导出首HTML；不能仅填description_only却跳过全采用范围盘点。单段文字声色变成“待补”时先查实际coverage和细分段变化，不擅加个人Audio，也不放宽单段判定。

语义复核要读镜头、运镜、站位、画面、镜末及相邻镜，明确起态—过程—末态；缺真实图、独立地勤结果或尾帧采用证据写待核，不把pending模板或记录通过当媒体验收。

## 1.3.0开写与修正必须衔接

补本项目camera_policy（init保持pending）、独立sources.observations及source_fact_id；观察含前中后景/局部/遮挡/画外和相互朝向，不从计划反推事实。必要state_facts.people/start/end保持精简。每镜photography声明真实unit_id、开篇或实际切点及机身/光学/时间层；既有未采用可见切点契约的项目保留真实continue；非首段handoff绑定前末、本首、下一镜及观察版本。修旧计划用真实protection_baseline/current authorization，不沿用另一部的许可。

详见[源事实与摄影链](../references/source-boundaries-camera.md)。源未知保留pending，不自动生成reviewed；正文只出本镜必要关系，不把全部事实表塞进去。已有图片代号、单段人物、音色设计和源台词保护继续执行。

## 1.3.1把切镜写进本次创作

写提示词时就排真实切点、动作承接和观看用途，再定段界。每个非首段结果保留continuation.edit_plan={entry_relation:cut或continue,first_cut_target:本段首个真实cut的镜key或null,reason:具体观看/动作/节奏用途}，与photography逐镜关系一致；新/2从镜链派生入口和首次切镜，作者核对必要用途，不重复手抄派生值，已有稿与旧/1仍沿原结构真实填写或核对。新建正片将同一次拍摄写在同一编号内，跨段另起编号也须有可见新取景。仅既有未采用该契约的项目可直接接相容末帧，用短continue续拍再切新角度。只取状态参考而从新构图开始，明确use=false。切镜保动作与状态，不重新走近/递卡/换手。把前末、本首、下一镜连读，同镜整链累计本剧上限，段标题不当切点。缺真实视频只交计划，缺授权不擅改旧摄影。

## 1.3.2反例警示

开写先读references/action-sentence-warnings.md。先排完整声句和源中动作过程，再划生成段；跨镜可说完，句中不分生成段。核具体持物/接触面及当前服态，未知画外转换不编已放桌。源明确action_paths和appearance时与计划对应，缺真实源待核；不要用完成态或空泛接触不中断替代可见过程。

## 既有九栏工程的格式

以下仅用于未登记 ten-column/1 的既有九栏工程。1.6.6-a或1.6.7-a新栏目显式启用后为衔接/转场/镜头/运镜/场景与站位/画面/音效/旁白/对白；旧1.5.*及1.6.0—1.6.5仍保留旧站位标签与格式，不默升级。global_scene仅环境/固定陈设/光照；constraints明确采用素材职责与有源继承例外。space只写本镜开始时必要的世界位置/朝向/人际关系及站坐姿态，不放手物或行动计划；前景/遮挡/局部身体归镜头，手物起态移画面开头。picture写人物物体动作与可见过程，包括移动、转身、视线变化、表情和手物接触；continuity.end_state写本镜真实结果。站位不是全程锁位，动作后更新落点和下镜衔接。镜头/运镜仍各管取景/摄影，不塞入人物动作。衔接从实际前镜末态自动派生，首镜取实际上一段尾镜；新/2同场跨集也保留，旧/1与真实独立开篇按原行为，不能手抄自由初态；尾帧源另核。非开篇段continuation.state只能为“人物起态由首镜衔接派生；本镜起始空间见站位，动作见画面。”，开篇填采用起态。旧任务先保留旧state并人工关掉矛盾后明确迁移，不能只替标记。

跨段临时码按实体重映射，必要纯历史context单列定义，不加出镜或造资产；本镜实际在场/发声/动作对象照全范围重盘点。手物实例、服态和动作阶段不因换码重置。逐镜正文及来源映射/各镜所属段首均进入当前审稿，合法反打/裁切/画外/省时正例保留，坏语义由真实人工审稿阻断。

批量按references/batch-delivery.md：图片码后先coarse_segments粗段/人物表、声音分流，再细镜头做差异核对；review-ledger自动锚点，一份账本保存真实判断和未决；resume-build续写同输入暂存，输入变改新版本；局部变更先status和账本refresh，仅复查实际变更目标，根签署仍当前终核。

同一review-ledger自动生成quality：六项段级结论+每段一次具体综合观察/必要问题；按本任务每集实际范围连读并首中尾比较。自动锚点和源ID不重复填；逐段全覆盖，不平均抵消，局部不冒整集。独审同记录增加quality功能，真实未验待核。详见references/quality-consistency.md。

显式迁移新栏目时，每镜先明确当前环境来源，场景或照片/屏幕来源码在本段定义一次，逐镜引用。身体起态/人际位置与站坐姿态留space，手物起态无损移picture开头，遮挡/前景/局部身体归镜头；镜头允许必要图片码限定主体归属，不写人名或人物动作。具体mm/f/机高机距/组合构图按实际设计审阅，预填保留候选；运镜短术语不删除body/optics/time_mode的真实含义。照片内场景有明确来源即可，不强塞现实卧室或造独立图。

采用一套候选补丁、一份review-ledger及现有resume-build，先预览、核before版本再应用。追加也使相关语义判定失效，不用append_only_base豁免；完整覆盖修改镜及实际依赖并连读受影响集，不能批量pass、换hash或只抽样冒新稿验收。


正式writer-context新增的码表校验使用本任务实际project_path作root；没有当前图片码映射对象时共用validate_codes返回不适用，不手填空表PASS。逐镜prepare显式传当前resources，才能就实际visible及实际speech使用者复用可信分类下的图/声分流；旧省参只作原范围预览。未用路由和纯声源不靠图片前置阻断。合法旧render不因这些准入校验改写，拒绝/修改后仍重新读当前view再commit。


首HTML由同一当前compile_export/build首次实际产出后，用attempt_evidence.archive_file把真实00_提示词.html以独占新文件保存到本次work的首次导出留存目录；记录返回的实际path/sha，不用render摘要代替。新契约默认按Audio引用编译，原登记和源根不变；不删音频file或移动project。直接编译仍是内部预览，不能冒正常build/verify/delivery通过；明确实际包装才选择package_registered_audio=True或build的--package-registered-audio，恢复与验证沿原工作记录。prepare_window/prepare_shot发生在compose前，其实际raw、writer前态和原异常仍须在现有writer调用位置留存；本compose包装不冒称覆盖它们。不为留存重签审稿或复制音频候选。

未审文字预览用下面同一编译器及既有atomic_text物化，避免Windows默认换行改掉真实复制正文。preview_dir取本任务work中不存在的新目录，project_path取当前独立候选；只落单HTML作文字实读，保留实际check报告，不写审稿PASS。图片等媒体文件夹仍由原正式build在满足门禁后配齐；本预览不代表完整离线包、verify、浏览器复制或交付通过。

```python
# candidate-html-preview: text review only, no build or release bypass
from pathlib import Path
import prompt_workflow as pw
from batch_runtime import atomic_text

preview_dir = Path(preview_dir)
preview_dir.mkdir(parents=True, exist_ok=False)
compiled_preview = pw.compile_export(project_path, package_registered_audio=False)
html_preview = compiled_preview['00_提示词.html']
if html_preview['kind'] != 'text':
    raise ValueError('CANDIDATE_HTML_TEXT_REQUIRED')
atomic_text(preview_dir / '00_提示词.html', html_preview['text'], fresh=True)
```

## /2真实分段预览与延续判断

先设计镜头、完整声句和转场，再看当前实际装包。换场/回忆/反打、scene/reset和准备窗口不单独拆生成段；同段多场/转场时不增加段内尾帧选择。尾帧决定并入同一次镜头设计复核，普通无直接视觉依赖的真实段首由作者当场明确false，不另建专项表；必要引用与未知按真实需要保留。入口关系和首次切镜号由镜链派生，核实际意图即可，不重抄。详见[转场、尾帧与生成段](../references/format.md#转场尾帧与生成段)。

细写完成后保存同一plan，先执行只读预览，不生成候选batch：

```text
scripts/run.cmd prompt_workflow.py compose-context --project 任务/project.json --plan 任务/work/plan.json --report 任务/work/packing_preview_vNN.json
```

逐项实际读返回segments的真实id、seconds、首末镜及现有decision；预览不是决定或审核通过。把返回packing_sha256写回plan.packing_sha256；在同次设计复核中按真实段ID一次保存plan.continuations的use/reason，需要尾帧时保留真实来源与状态。入口关系和首次切镜由镜链派生，核对即可，不另建尾帧清单或重抄切点；仅有必要的用途说明按原edit_plan保留。开篇和use=false也给具体理由，不能批量填false套话。旧continuations不影响新预览，不能因仍同名就复用旧判断。正式compose与预览共用装包，改变源/镜链/秒数后旧hash拒绝；只填写判断不改变packing_sha256。

新窗口逐镜读action_attention的前缀历史、当前阶段和源；明确情绪/意图及本句语气写performance，可见表情/视线/身体表现写picture，不贴抽象小说比喻。源要求强情绪就明确表达，不惯性写轻微；没有源触发不增加哭抖砸或新动作。音色视频每句也有表达，可以同一主情绪持续。所有结论沿原账本，不能把没有程序提醒当语义通过。

本轮简明表达及主角旁白判断沿[唯一情绪主项](../references/emotion-expression.md#performance怎样说picture谁被看见)；装段回读时对照实际复制正文检查原句前括号中的情绪/读法、画面主要表演及二者落点，不把判断过程塞进逐镜正文。

简明不等于删过程。打戏在“表演与摄影”块直接消费[打戏专业方案](../references/fight-scenes.md#把专业设计写进实际画面)，按复杂度写足肢体/武器、来向、对象、应对、接触或落空、受力及落位；必要时跨镜接力，原手物和连续状态不省。其余镜头写到情绪和行动清楚即可，不固定字数。

声音准备同读view.sound_context和既有action_attention.accepted_prefix里的sfx/soundscape，先核已有声音结束或延续再写本镜；不因换事件/段界重启同次音效或鼓点。原声句与真实窗口保持，不为声音造静默。发声配置只写实际语种/口音，中文审阅用途留小剧本。按[音效主项](../references/sound-effects.md)主动完成本场选型并落到实际raw.sfx；28条只在选型需要时查，不作必填菜单，也不以库里已有代替本镜已写。

修订94调用前沿用同一writer.current：新/2进入下一个scene时仅真实首场或scene.reset=true采用该场initial_state；同场跨集不把current/previous_camera/动作前缀清空，先核scene.initial_state与current一致，再prepare。明示省时/换场的transition在首次prepare之前写具体，不能先重置世界再补理由。复核接触/护理/缴物时逐个核双方双手和既有职责，移动后重选可达对象及另一实物参照；同一场当前状态链须走到真实源变位/新时点，独立回忆按实际镜层保留。

返修闭环：保留作者plan与旧稿；修改原raw，prepare后再采纳原plan，用当前compose-context重新预览完整句界、尾帧与依赖，再compose为全新候选文件。原生run在已有segments时复用recompose，状态与逐镜正文仍经同prepare/compose投影；不改story_units，不自动改采用观察或签任何新审核。保留旧外部账本，用原review-ledger刷新仅复用当前相等目标；变化目标pending，最后走同fixed_export。无匹配plan的栏目小改与大幅新设计按[唯一分流主项](../references/batch-delivery.md#返修分流与新设计)，不猜还原或自动嵌回局部。column-apply仍需变更事实与实际投影，后继及尾帧依赖逐项复核。


明确齐声的source/speech接口按[接收主项](../references/intake.md#明确齐声的来源与声片)；无plan的picture＋end_state小修、当前执行身份及一次record报告按[批量主项](../references/batch-delivery.md#镜末文字的小补丁)。原源、真实取景与依赖回读不因模板或程序提示齐全而自动通过。
