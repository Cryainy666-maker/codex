# 先设计图片代号，再按段盘点与设计人物音色

此主项落实用户固定流程。有现成图片时先核本项目采用剧本与实际图片，不把不相符的图片硬套进已写提示词；无图时按[接收规则的无图先行](intake.md#接受什么)建立空交接与真实需求，正常设计代号和文字。只处理当前项目；已有采用关系、当前用户纠正与实际采用结果一并核，职业、制服、相似名字不是合并人物的依据。

## 1. 第一个产物：图片到代号的对应

init收到剧本、names、资产、当前决定后，在resources.code_design建立pending草表，逐图列resource_id、entity_id、state_id、version、kind、code、file、selection、origin。已有合法码原样保留；未编码图片提出Image1001起、场景Scene2001起、道具Prop3001起的空闲码，避开本表已占码。代码范围只是新项目未指定时的候选，不覆盖用户既定码。接收保留上游全部资产行，包括候选、失败或未听审音频；它们未可用不等于不存在，不能预先过滤后再把过滤版冒充原交接。

未编码图片可在prompt-assets/1中省略code或置null，其他实体、状态、版本及文件事实仍须显式。设计码覆盖在本地视图，原始交接行只读；不为加码重命名、移动、替换或生成素材。音频仍以明确实际Audio引用或独立声音路由处理，不能将图片码借给声音。

写词阶段先逐条核完整交接声明中的资源→实体→状态/版本→文件→代号映射，与当前采用源对应，再补code_design.status=reviewed、reviewer和具体basis；subject_sha256须当前、bindings须完整。reviewed只表示声明映射已核，basis如实写明采用的交接/源依据，不表示实图已看、媒体存在、采用或原生绑定。缺图、不可读图和未视觉核验沿现有selection、reviews、pending_images保留，不因此阻止正常有码文字；身份或状态冲突影响写法时沿identity_conflicts保留相关文字未决，不猜配。实际采用/生成前仍按原媒体与身份门禁实看核验。模板/程序不自动签审，不把文件名当图面证据。

已有多种造型分别保留实体与状态：同人不同图可以各有码，同一码不能漂成另一人物；同一实际文件不能静默换身份。当前人答/采用结果与旧标签冲突时，先记录冲突及受影响段，取得真实来源后联动图、声音、正文与对应表。没有真实结果的冲突保持待核。

写镜头前，对完整采用源与实际图片核所需实体及明确状态，不能只扫登记表后称全剧齐备。context.intake.image_inventory仅核活动图片登记路径；已有图不等于身份、服态、采用已确认。真缺项沿用pending_images，认不清沿用identity_conflicts，不新造表或假文件。缺图的反复身份与有图身份一样正常用正式码；真正单段人物保留原文字定义。为缺图在原pending_images填写能区别实体及状态的name或proposed_filename，按交付规范形成统一设计名，不以内部ID代替名称；后补图保留原码。最终细分/新增服态后复核差异，段及集码表显示设计名及待补状态，具体需求与图片对应疑点集中在总HTML页末，复制正文不加待补说明。

## 2. 按生成段盘点人物，不能按集判断

在写完整镜头正文前先设计必要分段和人物出现清单。batch.appearances记录当前全采用范围：status、reviewer、basis、coverage、subject_sha256、entities。每条entities有entity_id、segments、具体basis。coverage只有经过全采用剧本及可用来源核对后才能写full_adopted_script；范围不全写unresolved，不能自称单段人物。程序从visible_ids、visibility.offscreen_ids及实际发声者交叉核当前段集合；文本索引与人工依据不能自证已理解全剧。

“只出现一段”包括该段内多镜，**同一集跨两段就是反复人物**。部分集交接须在盘点中保留全采用范围的其他出现段；不能因本次只制作一个段就把反复人物降为临时人物。分段、可见集合或说话分配改变后，旧盘点失效并重核音色和图需求。

盘点同时核已有结构中的明确发声者：dialogue/offscreen/vo/os的speaker至少在该源集某个coarse.people出现，别集同人不抵消。原入口与有粗段的最终检查共用这一有限核对，诊断指回集/身份/源单元；不猜静默人、不要求特定粗段、出镜或图音实物，不能据此证明原件已读或分类语义全部正确。旧无粗段的细稿沿原实际appearances路径，计划阶段空稿不冒交付通过。

- 只出现一段的人物：不新建独立图片资产，不放入pending_images申请补图；names中的direct_description用“imageA 具体外观”登记本段文字形象。段首定义后，在本段后续镜头仅用imageA等代号。多人分别imageA/imageB，同段不两义，不借正式Image/Audio数字码。已有真实采用图片可直接复用，本条不授权删除、重编号或重生旧资产。
- 反复人物：采用本项目图片码及对应服态；缺真实图时明确待补，不能把临时文字描述冒作已有形象。后续镜头复用当前码，不重复人物外观长描述。复现为新造型时明确选用，不能按集号猜状态。
- 单段人物声音只描述声色，voice_routes.state=described、code=null、resource_id=null；没有个人Audio空号、独立样本申请或假MP3。
- names.role=series_narrator只用于来源已明确的全剧稳定旁白声轨，即使本次摘录仅一段也保留稳定声音设计；不能自动把任何VO人物都判为全剧旁白。

“本次新建”按当前采用资产交接中的资源身份区分，不能凭上游历史local_creation标记判断。来源中既有采用图片即使带此标记仍可复用；本任务新增、未在来源中的单段人物独立图，无论是否填写该标记都阻断。上游行继续逐项保护，不能靠冒用已有资源ID绕过新建检查。

## 3. 反复人物的音色设计

当前compose-context原样显示voice_routes，先对照实际源说话者而非手写人名子集。所有实际使用的路由须有非空字符串description，单段也一样；此共用文字底线不查音频存在、不猜分类，也不代表完整样本设计已过。未用路由不因这个新增底线阻本范围，原代号/身份等全局检查保持。

voice_routes.design：mode=sample_prompt、description=具体音色与语言/口音/年龄质感、target_seconds为本次总秒数且≤4、sample_lines为2或3句短示例、timing_status=estimated_unverified；新设计同时填写下述video。样本台词由执行者按本项目语言设计，不复制另一部剧的人名或句子，不修改采用剧本对白。示例服务声色识别，不承担完整剧情。

例如声色“西语女声中音，微哑、清楚、克制”，示例为“Hola. / Soy yo. / Escucha.”。正常语速，总长≤4秒；不为塞下长句强行赶速。程序核有限正数目标及2—3个非空短句，明显过长阻断，临界长度提示实际试听；文字长度不能证明真实时长、口音或听感。voices的description与design.description必须一致，避免写作声线与样本设计分叉。

音色视频使用本技能的镜头、动作、声音分工与九栏，不能把“只读示例”的纯声音指令冒作完整视频。仍在同一design中填写`video={contract:"voice-video/1",visual_resource_id或visual_description,variants:[...]}`；不另建制作项目或音色表。visual_resource_id只选本人的实际人物/动物图资源ID；没有采用图时可明确填写本次文字形象visual_description，两者互斥，不据此申请单段人物图或假称看过、采用素材。选图阶段与声线年龄仍须实际核对。姓名、画幅和发声语言从当前项目names/config编译，不手填第二套。

音色视频专用本人图即使没有出现在正剧镜头，也随原有交付布局的实际图片计划导出；音色区单列“代号=实际交付文件名”和相对链接，沿用真实媒体命名、去重、拷贝与verify，不加进正剧镜头或普通段码表。缺实图只标待补，不造空图；已有正剧用图可复用同一交付文件。采样开场按[九栏](format.md)区分展示版本：版本2当前video复用统一影像开场并保留本份采样语言、短句与口型职责，不重复画幅；缺省/1保持原采样开场，不猜拆自由文本。

canonical与历史样本的本人图查询、生成文本允许码及样本图出口共用planning_items的合法只读映射，并传播规划问题；明确本人且合法的pending_images可承担原代号职责，视图固定file=None/selection=pending，出口待补且generation_ready=false。不挪入items、不改用临时代号、不吞重ID/码或伪file，不把待补图当采用或存在文件；错本人/未知引用照常拒绝。

每份variant为`{mode,environment,shots}`，mode明确取本路由的dialogue/offscreen/vo/os之一；本人兼有对白和旁白时按声型分开设计，每份各自完整且≤4秒，不把声型混在同镜；总HTML按本人只列一个主生成任务，其它声型完整折叠保留，不重复列生成任务。旧布局沿原有复制方式。environment只写固定环境/光照。shots复用正常镜头字段：duration、size、motion、angle_key、transition、photography、space、picture、continuity.end_state、sfx；photography沿用当前镜头/运镜词表、实际参数、unit_id/relation/viewpoint_key/path_id/subject_ids。speech每项只存`{line_index:0,performance:"温柔招呼，语气清楚"}`，索引从0起；样句只在sample_lines一处，所有句子按序各读一次，不复写第二套台词。动作按本人阶段自然设计，不为凑秒数批量套动作。

每个sample_line的performance明确本句情绪/意图与语气，需要时再补声音指令，例如“愤怒质问，语气强硬”；可见神情与动作归picture，不塞入声音说明。两三句可以持续同一主情绪，例如`sample_lines=["Hola.","Escucha."]`分别配“温柔招呼，语气清楚”和“温柔提醒，语气清楚”；不默认每句切一种情绪，也不为了短样本惯性削弱关键表达。只贴情绪词不算充分创作说明，但程序只核performance非空字符串及原有结构，不用情绪关键词、字数或命中率自动PASS/FAIL；实际说法是否充分沿现有情绪审稿判断。旧长表达逐字保留；本人稳定声色与Audio身份不因情绪变化而改码。

普通单镜沿当前项目有效范围且≤3秒；总长可以短于3.5秒。4秒设计须真实切镜，各镜时长和等于target_seconds；continue累计，改摄影标签或重复同一固定取景不冒真实切点。第一镜衔接取space，后镜取前镜真实末态。现场对白默认本人嘴部可见并对口型；嘴在画外时设`mouth_visible:false`，画外对白不得设true，保持发声且不补脸；新栏目VO/OS不代说台词、不按旁白或内心声对口型；有源自然非语言口部动作按画面执行，不自动加声，旧栏目仍保留原口型说明。样本用姓名voiceA与本人文字声色，不引用正要生成的Audio文件，路由原候选码保持资源事实。

每份variant先按当前声型选择真实取景，再写space/picture/摄影与末态，不能把现场正脸模板只改mode或mouth_visible就当画外设计。画外发声或明确mouth_visible:false时，不能同时要求本人完整面部或口部可见；眉眼局部、肩背、手部及嘴在画外的取景可以按实际需要设计，VO/OS也可保留闭口的完整面部。共享findings在check与最终voice_prompt/render同核有限的明确入画矛盾（VOICE_VIDEO_MOUTH_FRAME_CONFLICT）；不凭“脸”字判错、不自动裁切或更改声型，未命中仍须实读当前构图，文字检查不证明媒体实现。

合法静默镜speech可为空，两三句在其余镜头按序完整说；该镜只限制台词/台词口型，不要求对口型。镜头与运镜的最终摄影文字同其余视觉字段在校验和编译走同一身份解析。environment/visual_description只承担静态环境或本人形象，明确已登记人物执行站立、转身等有限动作描写阻断；姓名出现本身不等于人物在场，Doctor's office等地点与明确引号原字保留。含糊静态归属输出VOICE_VIDEO_STATIC_IDENTITY_NEEDS_REVIEW提醒人工判断，程序不冒充已确定没有人物，也不声称有限提示能识别所有自然语言动作。

visual_description中的本人明确衣着属于形象状态，例如“本人姓名穿着深色上衣，短发成年女性”；按当前路由entity_id及完整名/合法别名唯一归属处理，同拼写多实体不擅自合并。此例不放宽environment人物描写、他人衣着/身份串入或本人站立、转身、移动；后者仍写space/picture，含糊静态归属继续人工待核。

voice-template给新反复人物设计空的video/variants和空sample_lines，仍待作者填写，不自动生成动作或摄影。真正没有video/sample_video/narration_sample的旧纯声音设计继续兼容，完整正文保持，明确标“旧版纯声音文字设计”；目标3.5—4秒校验保持原样。任何视频键按是否出现识别，空值/畸形值不能退回纯声音；canonical video与旧字段同时出现须先明确选择，不能静默取一份。单段description_only不得带这些新旧视频键，即使空值也不申请样本。

历史sample_video不自动迁移；展示版本2须实际迁移为当前video设计。旧版本按video-4s-v1原单镜字段完整回读九栏，并明确标“历史视频预览、待按现行连续镜≤3秒/总≤4秒规范重设计”，不冒充新canonical合格设计。独立narration_sample保留其自己的原sample_lines、target_seconds与VO/OS归属，沿原语义继承未覆盖的声色/timing；主样本仅纯声音、另有合法独立VO/OS视频的混合形式同样保留。每份分别核两三短句/总长≤4秒、实际本人图/声型及文字边界，主/VO在两种HTML布局分别复制。合法本人候选图或已登记pending_images/file=None只告警待采用/待补，图片身份和pending结构复用planning_items，缺文件沿现有样本媒体逻辑标待补；无本人图只保留series_narrator的纯VO/OS例外。历史4秒单镜仅供回读，不自动截短、赶读、补摄影/假切或扩canonical schema；新设计仍按现规范。格式提醒不取消已有采用Audio、不要求重生，不把缺Audio变成文字前置；pre_generate仍针对正片实际采用音频事实。

同人物跨年龄时，一条约4秒样本指令明确本次采用的一个有源阶段，两三句保持该阶段；不能同时要求幼童和少女声线或从图片文件名臆定年龄。本次样本阶段不改全剧各场年龄，不因情绪另换Audio；跨阶段复用是否合适仍待真实听审，缺样本不拦文字。相同声主的合法跨镜/情绪变化无需重复生成样本。

voice_prompt由同一design编译，新视频按每份variant在正常九栏中输出原sample_lines；1.6.7-a在唯一HTML的《人物音色设计》入口逐份提供完整可复制提示词，内部JSON与审查资料归工作区；旧任务保持旧HTML/TXT/JSON出口且共用同一编译器。先交设计供用户生成音频，缺样本不打回提示词或音色设计，文字可独立审阅、导出与交付；真实样本后续另核时长、本人音色及采用，保留pending/available事实。已有采用短样本可复用，不为本设计擅自重生；设计示例也不冒充旧样本实际说过的词。

反复人物即使暂用described作文字预览，也仍是本人样本待补，不能凭完整design绕过pre_generate。实际生成前必须available并具备同实体实物、采用和当前声音检查；单段人物才允许只靠自然声色进入生成条件的记录检查。

单段人物design可省略，或仅`{mode:"description_only",description:"中低音，短促清楚"}`，不得填target_seconds或sample_lines。其自然声色出现在段首声音对应和该发声位置，明确无独立文件。

## 4. 段首定义一次，视觉正文用代号

段首角色/场景/道具/音频逐项“采用名称=代号”，临时人物为“通名=imageA 外观”。正文的全局场景、延续状态、转场、镜头、运镜、场景与站位（旧任务站位）、画面、状态用途和音效中的人物/参考，以及内部末态与下镜衔接，均按当前段定义解析代号；版本1公开末态同样适用。编译器根据本镜选用及明确关系参考替换全名，保护重音、复合名和相似名；已经“姓名+本人的码”转为单一代号，不重复“姓名 代号”。一个人同时用多个状态，裸姓名有歧义时必须明确具体码，不任取一张。

多人或多状态逐个写完整名称或完整代号，例如Image1032/Image1033；不将第二项缩成裸数字（如港口孩子1/2、Image1032/2）。共享解析在生成准备、段首构造、最终呈现与衔接中拒绝这种残缺引用，不猜补第二身份；真正登记的完整别名、画内原字及原声台词仍按原边界处理。

声音位沿[九栏声音与代号](format.md#声音与代号)区分：现场/画外对白保留“真实姓名 Audio码”或“真实姓名 voiceA（音色描述）”；旁白VO/内心OS只显示音色代号，不复述声主人名。内部speaker仍是采用剧本的真实身份。**源对白、旁白原句中的姓名逐字保留**，不能因“只用代号”改掉人物真的说出口的词。voiceA仅为本段发声对应，不是独立Audio资产或平台绑定。视觉正文不出现的纯旁白无需图片。

屏幕消息、书信、铭文等实际显示/书写的原文字面同样逐字保护，用清楚的引号界定；它们不是人物身份引用，其中的人名或Image样字符串不换码，也不据此增加素材。引号外实际人物照常用当前码；不能因一句出现“手机”就豁免全句人物。原文边界不完整或无法区分时明确阻断待核，不静默改词。普通给人物加引号并不变成原文字面；词内撇号也不当起止引号。

同一个发声身份不因切到听者、情绪强弱或说话意图变化而换voice/Audio码；逐句怎样说写当前speech.performance，不重设计稳定声色。局部手/肩入镜不等于能看到口型。visibility.mouth_visible_ids可明确当前能看见嘴部的人；局部入镜默认不对口型，不能为配口型强制露脸。

同显示名的不同实体不能按名字自动合并。字段中只有裸姓名且可能指向两人/两状态时阻断，改为各自明确代号；自动生成的可见集合和口型对象按entity_id解析。已离场或其他段人物若没有本段定义，不能把裸姓名留在视觉字段蒙混通过；纯历史解释放内部purpose，必要关系另登记本段参考。此条不要求把画外或历史人物塞进画面。

新设计示例每项是一句单行短句，不含换行/控制符（含C0、DEL、C1、NEL及Unicode行/段分隔符）、工作路径、无依据绑定宣称或正向配乐安排；实际音色提示词用清晰引号隔离示例并声明仅朗读引号内文字。样例是新设计字段，不能无条件冒作采用剧本原句而跳过检查；采用剧本原句的原有保护不变。

code_design与appearances的subject_sha256为十六进制摘要，大小写等价，错误字节或实际变版仍使旧证据失效。

## 5. 实际操作与待核

命令均只生成pending模板，拒绝覆盖，不自动更新任务的审核/采用状态：

```text
scripts/run.cmd prompt_workflow.py code-template --project 任务/project.json --out 任务/work/图片代号待核_v01.json
scripts/run.cmd prompt_workflow.py appearance-template --project 任务/project.json --out 任务/work/按段盘点待核_v01.json
scripts/run.cmd prompt_workflow.py voice-template --project 任务/project.json --out 任务/work/人物音色待设计_v01.json
```

code_design先实际复核，appearance-template才可用；按段盘点实际复核并覆盖完整来源后，voice-template才可用。填好本剧声色与短示例，不把空模板算完成。反复人物保留已锁Audio码；无锁定码时复用同实体唯一已知码，否则一次分配空闲文字引用码，pending/resource_id=null，不采用候选文件。单段人物仍description_only、无个人Audio与独立文件。

提示词写作与文字复查直接按Audio引用可用来设计，不检查音频目录、是否存在、实际时长或听审，不因没交音频追问、退回或暂停。保留声主、声型、代号归属和音色视频文字设计；实际采用、上传、打包明确登记的文件时再核实物，不编造文件、采用或听审通过。新总HTML中未明确绑定文件的反复Audio码表显示“Audio编号=人物姓名”，只表示当前引用归属；不列虚构文件名或待选、无文件。旧布局仍可显示引用音频。兼容已有described/null稿，正文仍保留原声色描述，不因升级重编号或重签。实际登记并包装的文件继续核真实字节，页面不凭文字引用声明已听审、实测≤4秒或可生成。

identity_conflicts每项id/reason/status及受影响段、实体与证据。未解决时draft可保留明确警告的文本预览，delivery/pre_generate均阻断；resolved须具体resolution和当前evidence文件。程序核记录，不认证凭空写出的证据是真实采用。缺图、缺本人声音、缺尾帧、身份待接回、未听审与原生绑定分别列出，不用一个“通过”吞掉未决。


## 正式生成的有限接收与使用点

正式细写模板和compose CLI复用validate_codes核原有图片码接收前提；context仍可先读待核输入。确无当前image_rows且code_design缺省/合法dict的bindings缺省或明确[]时，没有图片码映射对象，前置与最终check共用不适用，不新增空表人审。None、非dict、非空或畸形bindings不豁免；任何当前scene/prop/character/animal行（含file=None的待补图）照常核身份/状态/码映射，音频不算图片，不把映射已核冒作媒体存在或采用。

已通过输入盘点readiness、明确跨段反复的人物，在本次镜头实际visible时，正式prepare/compose与最终check共用本人图或pending图的本镜resource_ids绑定底线；context-only不冒可见绑定。粗段people、源提名、纯VO/OS或画外声源、未知分类不触发这个图片要求。单段实际使用route共用原described/code=null/resource_id=null及description_only/禁止个人样本判据；design出现已知video、sample_video或narration_sample任一字段也属申请样本，不扫描任意注释，不扫未用旧路由；series_narrator仍按既有例外。

音色视频的音效、鼓点与声桥同按[声音承接](sound-effects.md)设计。本人无词呼吸、叹息等必要表演归画面，不在sfx重复下达；sfx仅写所需环境/接触/明确选用的声音，也可为无。不得把“保持自然呼吸”批量塞进每镜音效或为移栏新增一遍吸气动作。
# 修订89新契约音色审阅补充：voice-video/1的VO/OS与普通终查共用有限口部warning；真实本人码、可见性及受保护原字按当前投影判断。明确旁白口型风险与自然口部来源核对仍是两类提醒，不硬拒、不挪原声或自动改画面；review_view与findings同源，quality_verified_by_tool保持false。旧契约正文及非VO/OS声片不套新提醒。



## 源对象与共同发声的回核

身份先按当前采用源的具体对象→稳定实体ID→本时点状态→资源码/实际文件→本镜可见/画外及相邻依赖核对。源已明确不同的老朋友与同场病友，不因同场、近名或相似病号服合并；关系/性别词是核源线索，不是自动选图规则。复用code_design.basis、identity_conflicts和原codes/quality观察，不新造性别字段或第二套映射。结构上所有码一致仍可能选错人，需实际源与图片语义判断。

齐声逐人核本人路由和当前声型，沿[接收主项](intake.md#明确齐声的来源与声片)保留一个源单元及共同声窗；不要把首speaker或首voice当作全部人。纠正身份要联动可见/画外/嘴部、摄影主体、资源/context、画面/目线/末态及后镜，但改绑定不冒栏目小补丁；无plan时保留现行新设计范围限制。
