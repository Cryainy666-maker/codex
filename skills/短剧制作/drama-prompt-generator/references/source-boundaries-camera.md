# 源事实、段界三联、连续摄影与变更保护

正片先定采用台本声句与画面落点，再写真实镜头及段界。对白版与随生成旁白的时长、节奏和连续摄影分别沿[快推主项](fast-narration.md)。

1.3.0新增执行主项，接收/规划、写作、修正和交付均必读。落实追加报告P17—P21，沿用原两遍自检、独审与终查，不另堆检查遍数。前置图片代号、全剧按段盘点、反复/单段音色分流不变。目录/程序默认值、上校的姓名、2处尾帧、10个首镜及3秒不是另一部剧的已采用答案。

## 独立源事实，防止文稿互相自证

先图片代号对应，再按完整采用范围盘点和设计音色；写镜头时核当前采用剧本、资产及可用源画面。源画面可选，不强制原创项目找原片；有对应画面时不能只从已写提示词反推可见集合。特别看前、中、后景、被遮挡者、肩背/手脚、虚焦人物，以及人物世界位置、面对谁、摄影机从哪面看。人物背朝摄影机不等于背朝对话对象。证据不清保持待核，不猜左右、不补人，不恢复调度图或全员坐标。

project.sources.observations引用任务外输入文件，路径/摘要均当前。文件协议prompt-source-facts/1，project_id必须本剧；items独立登记观察/采用设计，而不是生成程序抄计划后自动盖reviewed。每项：

```json
{
  "id":"本剧唯一事实ID", "target":"EP01_A/shot01", "status":"pending",
  "reviewer":"", "basis":"",
  "basis_type":"source_frame", "evidence_role":"source_reference", "evidence":null,
  "visible_ids":[],
  "people":{}, "start":{}, "end":{}
}
```

basis_type为source_frame、adopted_design或source_script。source_frame证据是真正所看图/视频的file-ref，另在basis写源位置及限制；不能把报告中的时间标签当已独立重解码。adopted_design用于无原片的本项目采用空间设计，有实际设计依据；source_script只登记原剧本能证明的事实，不凭文字假称看过图。pending不进入“已核事实”。

shot.source_fact_id指向该项。visible_ids独立与计划可见集合比对；people以本剧entity_id为键，可只记录必要的world_position、facing_entity、camera_side(front/back/profile)、depth(foreground/midground/background)。计划对应在shot.state_facts.people，不能把朝向对象与相对摄影机的朝向合成一个“背面”。明确事实冲突会阻断；自然正文是否相符仍由六域读实际编译文字。

真正新构图将原可见者裁出画幅是合法分支：shot.frame_transform显式reviewed/reviewer/reason/source_fact_id/visible_ids/evidence，subject_sha256取frame_transform_subject(当前镜,该源事实)，解释当前裁切依据；世界位置照常保留，画外不等于离场。程序核这条记录的当前出处，不认证随意写的裁切理由为真。无可用观察或采用设计时，draft/delivery保留SOURCE_FRAME_OR_DESIGN_PENDING与导出待核；pre_generate阻断，不能宣称已核当前图像或实片。

## 段界必须读前末、本首、下一镜

不直接用尾帧也必须承接必要剧情状态。每镜state_facts.start/end仅保存必要的明确键值，例如“card.instance_a.holder”“call.handset.ear”“approach.phase”；键由本剧稳定实体/实例设计，同外观参考的两部手机仍是两个实例，不为分实例擅加素材码。源事实start/end与计划对应阶段逐键对照；相邻前末end与本首start同键冲突必须处理，不能重新走近、接卡、举指或把未来跪姿倒灌首态。

每个非首段continuation.handoff含status=reviewed、reviewer、reason、subject_sha256、state_keys、evidence。subject取triad_subject(当前前末,本首,下一镜,observations引用)，不从段标题重置。state_facts.end只列下镜明确必需的状态；这些键必须出现在本首start及handoff.state_keys，不能同时从本首和其源观察删掉，再用“无共享状态”洗过。只有有效的有来源新集/省时/换场reset可解除对应旧首态要求。确实没有必承接状态时才写具体no_shared_state_basis。模板pending不算实际审读。三联内容、摄影、观察或必要下一镜变化使旧判定失效。追加文字也能改变事实，不存在纯追加自动豁免；append_only_base不能绕过当前subject、实际审阅身份或证据。

已有continuity六域证据的段界/尾帧目标加next字段，联读前末、本首、下一镜的当前正文、状态与源事实；必要时扩大到动作开始/结束。下一镜不存在可明确无下一镜，不强造。正常有来源的新集首、省时或换场可建立新首态：shot.state_reset登记本剧project_id、kind=new_episode/ellipsis/scene_change、具体reason和source。kind必须符合实际新集或continuity.mode；不补拍来源没有的松手、交机、走动来填空。

## 公开分镜的可见切点

新建正片采用 `distinct_shot_contract=visible-cut/1`。拆台本时，先定前镜最后能看清什么、本镜第一眼要看清什么，再决定要不要另起编号。一次行动可以在一个编号里连续拍完，受本项目镜长上限约束。超过上限时，为已有动作、证据或人物反应另选取景，保留原台词、声主、声窗、动作顺序和总时长。复刻中需要一条源镜对应多个公开镜时，按[复刻分流](remake-routing.md)留原镜依据、登记局部摄影重设计。

在原转场和镜头栏写清切出时刻与开幅。移动镜头可在已有 `camera_note` 写“起幅：说话人正脸；落幅：桌上的账页”，让相邻镜按实际端点比较。主体或清晰细节、观察方向、画面范围、前后景关系至少有一处观众可辨的变化。例如，报告时先交代说话者，听者抬眼时切到脸，原话可以继续响；递卡时从两人关系切到手指夹住卡边，接同一次交接。遮挡或遮罩则比较覆盖前和揭开后可辨的画面。人物眨眼、换词、微调数字、给同一画面换运镜名均不足以说明换镜。

首稿和审阅均看实际相邻两幅，含同集跨段及复刻与重设计接界。程序不能判清时，先核原文与两镜构图；确有可见切点才在后镜的内部 `visible_cut_review` 填当前镜对指纹 `pair_sha256`、实际审阅者 `reviewer`、前幅落点 `previous_end`、本镜开幅 `current_open` 和具体差别 `visible_change`。引用两侧原有取景用语，勿用“已换镜”代替。确定同幅或拆号续拍应直接改摄影设计。局部改镜连看前→本、本→后。已有媒体可回看切点前后两侧，分开登记“提示词已写出变化”与“成片实现了变化”。下文允许同一摄影连续分片的规则适用于既有未采用本契约的任务。

## 真实摄影单元跨段累计

当前项目config.camera_policy必须显式reviewed/reviewer/reason/project_id/max_seconds/source。init只给pending空表，不把默认镜长或上校报告当有效摄影政策。例外在exceptions中逐unit_id列本剧project_id、完整targets、有效max_seconds、reason和当前source；错误项目、漏靶点或过期证据拒绝。逐镜和摄影整链按[快推主项](fast-narration.md)的当前模式核，独立shot_hard_max、更窄shot_max和unit硬限各自生效。已采用的严格来源和旧工程按各自保存的模式继续。shot_min是常用参考而非硬下限。

每镜photography字段：unit_id、relation(opening/cut/continue)、viewpoint_key、subject_ids、body、optics、time_mode、path_id、reason。viewpoint/path是本项目世界参照与真实连续路径，不是为消报错随便换的标签。body从原motion明确分层：rack_focus、zoom机身为fixed；dolly_zoom另有位移与光学关系；其余按实际主机身运动。optics=none/rack_focus/zoom/dolly_zoom；time_mode如normal/slow_motion/time_lapse。

subject_ids表示本镜可见人物中的取景主体集合，顺序无摄影含义；同一组人换排列不算换取景、不能要求改摄影授权，也不能重置累计时长。不得填画外人物来制造切点。真实改变主体集合或实际世界取景仍按当前依据与授权检查。假cut或只换unit_id被拒绝时，累计检查也继续沿原有效单元，不借错误标签清零。

- opening只用于整个执行序列第一个摄影单元。新集可重置叙事首态，但段/集标题本身不能证明摄影已切；真实换镜用cut和新的unit_id。
- continue使用实际前镜同一unit_id及兼容路径/机身/光学；机身固定且无光学变化时构图不能凭空改变。整条单元累计所有镜长，跨三段乃至跨集也不清零；超限报完整targets和合计。
- cut必须有真实取景/路径差异和具体理由；只改unit_id、标题、angle别名或使用/不使用尾帧标签不足以形成切点。相同明确摄影签名的新cut拒绝。机器只核声明与有限短语，真切点仍须按实际取景独审。
- 完整固定或运动/光学声明均比较实际位置、角度、机高机距、焦距、景深、构图、环境及真实路径/焦点，size/viewpoint_key/path_id等标签变化不掩盖同幅假cut；未知字段不按相等推定。真实改变距离、焦距、取景或路径仍按实际用途判断，不因同方向或同运动族一刀切拒绝。相邻同向串须在原quality.shot_purpose连读，动作文字混入angle_key不能证明视点已变。
- 真实cut与相邻机位构图分别核：前者包含实际机身/光学路径，后者比较观察位置、取景和清晰对象，不能仅换body或运动方向就宣称机位构图不同。完整取景确有差异时，旧angle_key同字不压过真实字段；取景未知才保留有限标签核对。合法continue和严格源转译仍沿原适用范围。
- 合法continue不再被旧“相邻景别/运镜/角度重复”一刀切误报；旧九栏普通切镜保留相邻景别/角度构图判定，不因同运动族单独失败。十栏可设计运动按[快推主项](fast-narration.md)另核相邻可动主运镜和真实配对；全景特批原窄条件不变。一次连续机位合计2.6秒是否合规，取决于本剧当前上限及其它条件，不是上校数量配额。

直接尾帧适配和剧情承接分开。planned只能称计划；adopted必须有实际生成video/frame/adoption_evidence，并有本剧provenance.role=generated_adopted_tail、source_segment与from相符。原片参考图即使改标签也不是生成采用尾帧；明确同摘要原片图冒充拒绝。记录不能认证影片实际末帧或平台原生绑定，真实生成后另核。

## 摄影文字按对象分层

程序分别提取有限明确机身、光学和时间短语，核肯定/否定及作用对象；“固定门窗”不算固定摄影机，“人物不移动”不算机身固定。人物横移、绕桌行走不是摄影机横移/环绕；本剧真实姓名、正式码和通名参与有限主体识别，不能只检动词。机身不动＋焦点从A转到B是固定机身与移焦；慢推同时保持固定门窗关系不误报两个机身运动。光学变焦不偷换成前推，否定“不要推进”不算推进。

未识别的自然写法保留待人工，不变成全局禁词。photography.unparsed_body_review可用reviewed/reviewer/reason/evidence且subject_sha256取camera_review_subject(当前镜)，说明当前具体文字的实际机身路径；缺此记录draft警告，delivery/pre_generate不假通过。它不能豁免程序已识别的相反肯定机身、光学或时间冲突，不可为命中关键词改原摄影意图。有限词表不声称理解全部中西英同义表达。

## 摄影授权、保护与当前事实报告

batch.change_control.mode=initial表示本剧初次设计。修既有计划用revision，project.sources.protection_baseline引用prompt-protection-baseline/1，project_id本剧、segments为实际改前冻结计划。程序重新比较真实前后镜序、duration、speech和action_ids，声句/时码/声主/来源变化阻断，不只换hash。仅performance表演说明的合法修订不当作原声变更，仍使受影响的设计、六域及质量审阅失效并按实际复核。

受控[单段结构返修](batch-delivery.md#受控单段结构返修)使用prompt-segment-replacement/1窄授权：保留并重新核此前baseline/授权，允许在目标段内重新分配镜头与源声片，但字符顺序、本人路由、每源总可用声窗、动作覆盖和两端状态不变。有效新基准由不可变before与当前补丁派生，随后仍逐镜保护，不清空原change_control冒initial；真实依赖及审阅变更保持失效。

已授权把相邻、同集同环境的无声准备镜并入已有镜头时，在原change_control登记可选structure_authorization：本剧project_id、原保护基线baseline_sha256、真实授权source和具体reason，以及按实际新镜序排列的shot_groups=[{target, sources:[原镜目标…], anchor:其中保留的原镜目标}]。sources拼接必须逐项等于完整原镜序，每个原镜恰一次；非anchor须无speech且sfx="无"，不能吸收另一环境或有源reset。按anchor严格保护剩余镜长及除performance外全部有序原声字段，action_ids必须等于该组合并源按原序去重的完整列表；摄影也按anchor对齐后沿原摄影授权核。无声标记不证明可删，既有作者/独审仍核表演、自然发声和合理停留。无此记录保持旧严格路径，错映射、增镜、重排或原声变化仍拒绝；不改initial、不以候选重做基线，不增加步骤或CLI。

真实摄影变化按size、机身/光学/时间、世界视点、主体和路径签名比较，必须有change_control.camera_authorization：本剧project_id、baseline_sha256、实际授权targets、reason、source。授权以当前真人指令和有效来源为准，不从上校10首镜许可延伸到下一部；程序只能核记录与文件，不认证伪造的“用户说过”。不以升级技能授权擅改任何生产摄影。

单段替换后，原production-template的camera_revision_context提供effective_baseline、original_baseline、当前targets及original_compatible_targets，均为只读身份交接，不是授权。基准未就绪时模板保持pending并列问题，不把空值或旧摘要冒当前有效基准。后续新摄影许可和wording_reviews使用同一有效基准；原基准许可仅能用于逐目标证实仍为同一原镜、未落入任一替换/重排/吸收段的兼容集合。本次实际变化目标须同时在原许可及兼容集合内，许可中未使用的其他目标不连带使有效目标失效。替换前已登记且字典未变的摄影许可仍交同一两基准及实际目标检查，不因原样继承就整条剥离，也不接受任意旧补丁摘要。无来源锚点的原样镜头，经前镜引用核验和全镜规范化严格相等后也可证明兼容，不仅按同号或摄影签名推定。比较只忽略已验证的相邻from机械修正、design_review/unparsed_body_review纯审阅记录和performance；这些记录的当前摘要、来源及实际审阅仍按原检查核验，忽略比较不等于记录有效。不能无条件接受旧hash、按同号猜身份或把旧许可扩到新镜号。结构合并继续按当前有效基准的原结构授权接口核，不用摄影兼容集合豁免结构保护。

camera文字具体化、angle标签或photography.reason/审阅元数据变化分别记录，不自动算真实取景变化。签名不变且前后有限短语层明确相同的措辞可通过；未知/不同层文字或framing重述需change_control.wording_reviews[target]，含本剧project_id、reviewed/reviewer/reason、evidence及wording_review_subject(project_id,target,baseline_sha256,改前镜,当前镜)摘要，证明当前理解为同一真实摄影。未核词义不自动豁免，也不变成“改摄影已授权”。根报告分别列实际摄影变化、文字变化、记录变化，不能以“摄影不变”隐瞒真正有变化的字段。

public_claims若有direct_tail_count/no_direct_tail_count/camera_changed_count/all_photography_unchanged，必须与真实计划/改前后差异一致。当前数量、摄影链累计、真实变更范围和待核由检查报告保存到工作区；1.6.7-a交付单HTML不增加审计文件或报告链接。旧布局仍同源导出根03_源事实_连续摄影_变更保护HTML/TXT/JSON及首页链接。旧首页/报告被手工改为12处或“摄影全不变”，即使重hash也不能通过verify。

有效新基准保护后续编辑，不代表本次替换没改摄影。检查分别保留authorized_replacement_changes和post_baseline_camera_changes，并从原保护基准（无原基准则首个真实before）计算当前摄影净差异；三层均保留摄影措辞及审阅/标签记录变化，后续层另列post_baseline_camera_wording_changes及post_baseline_review_or_label_metadata_changes，根camera_wording_changes和review_or_label_metadata_changes表达当前净差异。只报告差异，不因此补签措辞审核或另索替换许可。两代替换不洗掉早先仍存在的差异，真正恢复原摄影或措辞时对应净差异可归零。先核源/人物/素材绑定可稳定对应，再给精确镜数；结构增删或归属无法对应时camera_changed_count为null并列camera_change_segments，changed_fields仅表示该段摄影字段序列的变化，不按同号猜镜；all_photography_unchanged也按已知/未知判断，不能把null当0或据此宣布全部未变。无锚点旧镜仅完全未变或只改画面正文、performance及纯审阅记录时可沿窄相等判断保留零值，不能凭摄影序列相同掩盖源声/人物/素材重新分配。报告在比较副本中按已验证的目标及before→after端点链规范化from：替换层仅用本次repairs，净层用完整历史；实际前镜须命中链末，默认独立调用、错目标或断端点的from差异不忽略。规范化不改真实输入或代替连续性检查。该状态只表达当前文字计划，不证明实片摄影效果。

指纹包含本规则、程序、源事实文件及所用证据实字节、三联、同摄影链和当前变更基线/授权。局部状态重查必要前后段及同单元链，不无故重生成无关图音。真实源文件整体换版影响使用它的任务；保留旧失败、旧报告和所有未决，不把两个不同版本的通过拼在一起。

## C01—C20内部测试规格，不作为普通优化前置

|ID|坏例／合法控制|验证对象|
|---|---|---|
|C01|源事实背景可见而文稿同写画外|独立源事实与计划可见集合冲突|
|C02|背朝摄影机误成背朝对话对象|camera_side与facing_entity分别核|
|C03|鞋轮切中景不用尾帧，必要状态保留|不强迫同场用尾帧；三联及状态合法|
|C04|真实新构图裁出原可见者|具体裁切依据可合法画外，世界位置不消失|
|C05|通用“不用＋指定机位”未核三联|缺当前handoff或所需状态阻断|
|C06|已走近／抬手，又重走／抬一次|前末与本首阶段冲突|
|C07|名片已接又接／提前抬眼|源阶段与当前起态，必要下一镜|
|C08|后镜跪姿倒灌首态|独立本首事实不从后镜反推|
|C09|两部手机因同参考混成一件|实例与持有人，原图码可复用|
|C10|未触悬手变收回或抓住|接触/距离起末事实|
|C11|三段同单元1.2秒，上限3秒|整链3.6秒超限，不只算最后两段|
|C12|同单元累计2.6秒且本剧允许|合法continue不被相邻重复误报|
|C13|只改不使用标签，机位未切|摄影单元仍累计，假cut拒绝|
|C14|当前授权真实换取景且声音时码保护|实际diff、作用范围、必要邻镜与授权|
|C15|无生成视频，仅文字尾帧计划|可交计划，pre_generate阻断，不称绑定|
|C16|原片宽截图冒生成特写尾帧|来源角色、采用层级与图文适配|
|C17|固定机身移焦／慢推固定门窗|分层、否定和主体，未知文字人工复核|
|C18|首页/保护仍旧数量或全不变|真实差异与同源事实/出口反篡改|
|C19|有来源新集首／省时改变状态|合法初始化，不编过渡动作|
|C20|另一部人物、码、当前镜长不同|从本剧输入加载；旧项目政策/源事实/授权拒绝|

本节仅用于用户明确安排的技能内部测试或复测，按该次范围执行，不要求普通创作、优化、纠错或交付另做合成剧、开发回归或测试报告。测试素材、采用和审稿须标合成；该次范围涉及旧代号、单段人物、音色或换剧行为时，再验证相应项目。没有另一部真实生产剧/真实媒体时，报告只称“不同剧配置的合成全链验证”，不得声称真实跨剧成片已验收。正常任务仍按实际稿件核源事实、摄影和连续性，不能用规格表或测试代替内容判断。

## 1.3.1在提示词阶段设计切镜

先把采用事件连成戏，明确每次切镜让观众看见什么，再划生成段。生成段是制作分块；真实镜头是观众看到的连续取景，两者不能混同。不为制造切点增加转身、移动、换手或重做交接。切到新角度时，必要位置/视线/持物实例/接触和动作阶段仍从前末承接。

每个非首段在draft前核实continuation.edit_plan。新建正片从逐镜真实切点派生段首接法。以下为旧契约允许同一摄影单元跨段续拍的示例。

```json
{"entry_relation":"continue","first_cut_target":"EP01_B/shot02","reason":"先接住已完成的持卡状态，再切听者反应，原手别不变"}
```

entry_relation与该段首镜photography.relation一致；first_cut_target是本段实际第一个cut（段首即切则指首镜），无真实cut填null，不写不存在的切点。reason说明观看对象/信息/动作或节奏收益，不能只写“因为用了尾帧”“沿用同一机位”。模板editing只留空项，不替人设计、签审或改任务。初始全剧首段opening不填这个段界计划。

“pass/通过/OK/待定”等批准或占位词不能代替具体切镜用途，大小写、空格和标点不改变这点；“通过门口后切看纸张”等有具体事件的正常用途不因含“通过”被误拒。有限词表不能认证所有理由都有实质，独审仍须实读。

旧契约允许直接使用前段末帧作本首初帧，此时首镜按真实continue与指定源尾的起始取景相容；尺寸/世界视点/可见取景主体不得直接变成另一构图。随后可在本段明确切镜，不能因为已经用尾帧就整段锁机位。仅将尾帧或前段文字作为状态参考、开头便换取景时，用use=false并明确新取景和保留状态，不宣称直接尾帧已采用。相容声明不证明真实生成末帧已看过，planned/adopted及真实首帧适配继续分别核。

切镜计划进入当前HTML逐段复制正文；旧布局同时进入TXT及两级复制正文：段首给切镜安排，普通cut在各镜转场写具体两端及必要匹配点，不能只填“切镜至本镜取景”；合法continue说明延续前镜并承接动作与状态。后续采用动作按原顺序照常发生，不将承接误写成禁止人物做新动作。不把内部镜ID、工作路径塞入提示词。六域axis/continuity须加读当前segment.edit_plan；实际改切点、理由或后镜使旧证据失效。原声、时码和主要事件不因完善切镜被改写；修旧稿仍核本剧当前摄影授权。

有限明确转场词还核声明矛盾：continue却肯定“直接切至”，或cut却说“不切镜/延续前镜”会阻断；否定“不要切至”不算肯定切镜。此检查不穷尽自然语言，也不把“切镜后继续人物动作”误当继续同一取景。旧稿若转场与真实意图不符，应实际核意图后更正，不为过词表随便改摄影。

“不要直接切”“不要硬切”“无需再切镜”按否定处理；同句随后又肯定“硬切至”仍按真实肯定部分报矛盾。不能为容纳否定句全局忽略同句其它切镜指令。

反向同样处理：“不要延续前镜取景，切至反应”不被误判为肯定继续同镜；同句后面再肯定“继续前镜”仍须核矛盾。以上有限短语对照不等于穷尽全部双重否定或复杂转场语义。

报告editing_plan按实际逐镜声明重算段首关系、首次切点、尾帧选择及必要状态；camera_units仍按全链真实切点累计。只换标题、假cut、新unit_id或主体码排列不清零。合规2.6秒continue合法，没有必须每段切或必须切几次的配额；3.6是否超限由本剧当前有效政策判断。程序只核有限事实和记录，不认证真实取景或全部自然文字。

## 1.6.6-a结构化镜头与环境来源

新栏目契约显式启用，不从版本前缀推断旧任务采用。镜头数据除原size/机身/光学/时间/世界视点/主体/路径外，还保留真实使用的机高、机距、等效焦距、光圈、景深、组合构图及环境来源；这些内容一旦改变，进入当前保护比较、摄影/连续性审稿依赖和实际差异。不能让参数变化留在显示字段而被判“摄影未变”。

程序预填或查表数值只是设计候选，须实际复核及当前依据；机位、取景或镜内光学改变依现有授权边界处理。构图允许组合，角度不代替构图，标签相同不自动等于同取景。新运镜正文短写术语，但结构层的body/optics/time_mode仍完整保留，不丢光学和慢动作/变速。

每镜环境来源可为当前真实场景资源，也可为已明确采用的照片/屏幕来源图片。后者以该图片内环境为参照，不能强塞现实房间；需实际看图或保持素材待核。多个场景/来源不一致不自动取第一项，缺独立场景图不一定是缺失，明确来源图即可走嵌入分支。环境来源及段首定义改变，使实际使用镜头和相关边界进入复查。

## 单处同景别授权

只有用户明确批准的实际相邻声片镜头对，才在当前`config.camera_policy.adjacency_exceptions`登记；不改变全剧相邻规则，也不复用摄影单元时长`exceptions`。每项为`project_id`、两位`episode`、当前实际`script_sha256/names_sha256`、真实授权文件`source`、具体`reason`和`pair_sha256`。后者用`production_contract.adjacency_pair_subject(previous,shot)`从有序两镜派生，绑定实际摄影/环境、时长、可见人物和有序源声片字符区间、声路及声窗；不能用后生成的unit_id或手填PASS代替。授权的内容与范围仍由独立审稿核，摘要不认证用户身份或摄影效果。

prepare按执行模板显式传当前project/root，成功camera_context附派生scope供后镜继承；普通项目保持原格式，缺scope的旧镜可走原本合法规则但不能用例外。compose/check从实际shot字段重新派生，忽略同名shadow。只有当前文件真实存在且字节一致、项目/集别/精确镜头对都匹配时，过滤`ADJACENT_SAME_SHOT_SIZE`；运动合法值与真实路径、角度构图、真实cut、时长及整链检查照常；旧九栏普通相邻不因同motion单独报错，下述全景特批的不同运镜条件仍保持。最终完整序列要求每项恰好命中一次；重复项、重复使用、未用项、改源/换剧/改摄影或声片皆拒绝。未生成视频不证明两个机位实际实现。

旧配置未启用普通宽景时，若用户对这同一对额外明确批准使用中全景范围外的`全景`，在同一条现有授权记录增加`wide_pair`（`adjacency_pair_projection`按实际两镜产生的有序投影）、`wide_source_units`（该对实际发声源单元ID）、`wide_approval_quote`（授权来源文本中可逐字找到的明确全景批准原话）和`wide_scope`（独立范围JSON的path及sha256）。范围文件固定`kind=scoped-wide-pair-v1`、`project_id`、`episode`、`script_sha256`、`names_sha256`、原授权`approval_source`、`approval_quote`、`source_units`、`pair_sha256`，及`unit_fingerprints`：各源单元ID对应当前完整源单元对象的`production_contract.hashed`。程序逐项比对范围文件、实际有序两镜、当前源单元内容与来源；同一来源原话的单处许可只能登记一对。授权文字来源限JSON/MD/TXT，范围凭据限JSON，音频路径在文件访问前拒绝。

范围文件内`approval_source.path`相对该范围JSON所在目录解释（也可保存绝对路径），再与当前授权行引用的同一规范路径和sha256核对；任务工作目录复制或移动不因相对路径拼写改变而失效，真实来源文件变动仍拒绝。

两镜分别≤3秒，仍须不同机位构图、不同运镜及真实切镜，完整序列各出现一次且相邻；缺任何字段、换集/剧/授权来源、改源句或镜头、复用同一许可扩为多对均拒绝。未启用普通宽景的旧配置没有这些条件时，`全景`继续禁止；不能因已有相邻同景别许可自动获得更宽景别。新init普通宽景也不豁免同景别相邻检查。有限否定词检查只拦已覆盖的明确拒绝，不能理解全部自然语言；摘要及范围文件也不认证用户身份。独立审稿须对照当前用户真实指令、原剧本和实际所指位置，不能凭自写文件声称获得许可，未生成视频仍不证明画面。

配对投影将有限正数时长、声窗与摄影数值统一为float，避免2与2.0等同值误拦；源字符区间仍为严格整数，bool、NaN和无穷值不能归一成合法数。只影响该配对摘要，不修改通用哈希或既有审稿指纹。
