# 首稿从事件与状态构造

英、西语新推文VO的prepare视图还显示narration_rate_target，和终稿共用完整源句/计划窗计算；prefix保留真实duration，正常内停合并，未写完可pending，完整超0.30—0.33秒/词则需修改。原声不按画面容量压缩，数字不编入九栏。

新快推的prepare同时显示当前已采纳前缀＋本镜的 `speech_chain_timing`，完整同源声句复用正式check的跨镜粗词率提醒；前缀未覆盖完整句时保留unknown，不猜未来声窗。`construction.empty_shot_caps`只是兼容类别值，不授予当前镜长；所有类别实际读取timing_context的普通/绝对上限和用途例外。

来源作者准备中的 `source_timing.status=pending_complete_map_verification` 表示摄影候选已匹配，完整map、真实原镜时长及合法精确语音延时尚未在最终整批核实。prepare/commit不签来源时长通过；compose和check必须实际通过完整来源resolver及各自shot/unit硬限，不能以这个准备状态生成或交付。

新普通旁白快推与redesign采用 [快推、镜头张力与旁白主导](fast-narration.md)：先自然完整旁白，后镜头与段界；常用0.6—1秒、普通≤1.2秒、必要辨识最高1.5秒，单镜与真实摄影单元均核；两项25%、严格源转译、采样与旧任务分别按该主项。

本镜visual_preview及场级constraints最终会发射到提示词，prepare与compose共用原internal_work_text提前拒绝待核、待验或审核路径等工作备注；state_usage.*也会进入画面“素材状态用途”，只写本镜实际参考职责。constraints沿用场级文本检查，不拿单镜绑定范围否定合法跨镜引用；不按event参数豁免内部compose。真实未决留在资源与正文外状态，不自动删字或把待补改采用；纯物理用途、受保护原文字面及确实未发射的内部purpose保持原边界。原程序终查保留，早拒不代表内容或媒体通过。

新契约且有units时，既有known_state_text_differences展示space/hands/state/gaze的真实前后文字差异（含gaze:null解除），并附retained_facts_to_recheck：本人仍原样保留的space/hands/state/gaze，以及其他实体明确用当前合法姓名/别名或本镜绑定代号指向它的未改space/hands/gaze。动作预算的差异触发仍只看space/hands/state，纯转目或解除目线不强造身体动作或预算。值直接来自真实起末态；同名只标歧义候选，受保护原文、裸子串、代词及未绑定状态图不猜归属。开册后本人旧gaze仍写合着，可从本人的hands差异直接重读，不必猜“相册”指向哪个物件。这是采纳前重读提醒，文字变化不证明移动，持物随行、持续看同一人和静态澄清可合法保留；不自动清状态、不硬拦、不新增表/ACK。无此提示也不证明所有接触、动作与相对关系已核。

当本镜作者画面非原文字面明确引用两个已绑定道具，一个道具的space或state发生变化时，同一提示可展示另一道具未改的state；按实际接触核是否仍成立，不猜容器或自动判错。位置文字变化后的保留目线也就近提示，不认定文字变化一定是移动。

正式新契约prepare把原有bindings完整放在源声片、全局场景与实际预览旁；逐项核具体direct_description、用途和reference_role是否适合本镜。反复或画外不自动使文字定义非法，图库有图不等于本镜选图；如源事实要求当前本人图，明确写本镜context，不拿全局历史说明代替当前状态。合法纯声音/文字定义保持，语义仍独审，不增加字段或ACK。

当前可信全剧盘点之外首次设计出可见人物时，正式prepare与compose先拒绝缺项，回原盘点核本人真实出现范围，不把缺行当成单段人物。compose排完真实生成段后再共用最终检查的实际重复人物绑定核对：跨段反复出场者在其可见镜需要本人已登记图片或明确pending图片，待审账本不能遮掉此项。普通单段文字人物、只在画外的反复身份与未使用姓名不凭空索图；总控绑定的主配角必需图片状态在可见镜绑定相应正式码；pending只足以设计文字，不证明实物已配齐。原全剧粗段中其他集的反复身份规则仍保留。

既有FORBIDDEN_FACE_DESCRIPTION词组及原文字面保护由同一有限函数供正式prepare、compose和终查复用，覆盖原有视觉制作字段、performance与state_usage，不扫描采用台词、内部purpose或音效，不新增情绪词判断。生成期须改为适合当前可见主体的具体表达；终查仍保留原draft警告/delivery错误层级，无命中不证明情绪或画面正确。

本入口用于新任务首稿，也承接[返修分流](batch-delivery.md#返修分流与新设计)中从当前源建立的真实新设计。它把作者的源序事件、逐镜选择和状态变化组装为现有 batch，不替代创作判断、独立审稿或素材验收；旧稿按该主项选择匹配plan、栏目补丁或新设计，不猜还原原plan。九栏不加栏目，用户不用填写内部表。

正式新集首镜`scene_context.opening_source_context`并读本场源头、本镜起态和经登记源文件与完整索引核对后的紧前源场；缺源、源变化、索引不匹配、源场缺元数据或跨集不连续均保持未知，须实核完整采用原稿。索引一致不证明登记源本身提取完整；这不是自动继承或姿态识别，需实际对照原文判断是否连续。正式同集`reset:true`的首镜显式写`transition`描述换场/省时；单写“切换至本镜设计取景”无法交代变化。严格早检仅在能确认当前是该场首镜时运行，最终compose核全链；有限占位检查不证明转场语义正确。

`constraints`会在每个包含本场的实际生成段被复用；开门、人物手物和动作阶段等易变事实在相应画面及状态中表达，避免把“开场尚未开门”等静态前提带到动作完成后的段落。开场措辞在prepare和后续段检查中仅作核对提示，不自动断言矛盾。

准备的`scene_context.constraint_scope`和真实装包预览的每段`constraint_scope`并列原约束、实际绑定及原稿角色词的候选身份。前者是当前镜范围，后者才是实际生成段范围；不能以本镜未出现推定整段不出现。多义角色词不自动选人、不删字，也不证明约束成立。局部人物服装形象留本段定义/当镜画面，不向后段传播；用既有constraints审稿项核实际范围，不另填表。省略进食等过程写转场，画面直接写剩余动作；“过程已省时至……”属于编辑说明，不是可见动作，源字面与真实最后一口均保留。道具位置改变后现有差异上下文并读其他人物保留的位置关系；固定落点与移动实物分开，持续持物、目光跟随可以成立。

当前镜选用的道具会在`resource_identity_attention`并列其文件名、代号、登记名称、起末态和本镜画面；核同物后再采纳，尤其避免近似内部编号错选。没有提示或程序构造成功不证明素材身份正确；文字缺图照常设计，不能把工作提醒写进正文。

细写前的原件实读采用[接收有界阅读片段](../assets/write-plan.md#原件接收与有界阅读)，不得以本context的目标场及前源场代替全采用原件。明确源声主与同集粗段最低覆盖复用原readiness/最终检查；无提醒仍不签原稿已读或静默人物齐全。

正式[执行模板](../assets/write-plan.md)默认使用同一scene/event内的有界事件窗口，窗口内逐镜显式传递局部成功投影的`previous_camera`，完整实读后下一调用才采纳到持久writer；单镜方式仍可用。prepare返回规范`camera_context`，同集相邻新cut保留景别和机位构图判定，不因同motion单独拒绝；全景特批原窄条件及不相容continue检查保持；失败不更新状态、摄影或event。仅真实无前镜开篇或旧/1新集清None；新/2同场跨集保留实际前镜，同集场次、源省时reset、事件和段界不清。正式单镜/窗口及提交重算同传plan的construction_contract；跨集资格复用真实accepted_prefix末行source_ids与当前完整源集序，不以改集号或省参绕过。新集只重置同集景别/构图比较和定场计数，物理前镜、continue兼容/整链和连续空镜保护保留。上下文包含真实environment以保留源图文豁免，不制造最终unit_id；composer继续以真实摄影链核伪切镜、连续兼容与累计时长，并保留原诊断顺序。旧省参prepare只核单镜，不能冒称相邻已核；不新建摄影审核表、不自动修改原设计消错。

显式传入时，view原样并置前镜`previous_camera`；显式None表示没有前镜，旧省参不补该键。面对面过肩时先确认身体朝向与机位所在轴侧：A左肩旁看B右前侧、同侧反打B右肩旁看A左前侧。转身、正常重建和有意越轴按实际镜链判断，不由左右词自动判错。

正式调用还直接传当前event；prepare使用既有源归属谓词核本事件与scene的集别/范围，以及动作、声片、源字面所用原件。未知ID、错类型或跨事件引用在写入前拒绝。声画安排与event源归属按[执行模板](../assets/write-plan.md#声画关系与逐镜采纳)；旧低层省略event只保兼容。compose保持原最终检查位置与诊断顺序。

正式模板同时传实读batch，以原speech_gap_findings检查event.shots的真实已采纳前缀＋当前raw；窗口包装仅在局部副本逐镜增加已成功投影的暂存前缀。本raw不能已经收进前缀，完整未来plan也不是前缀。现有batch.speech_pauses照常使用，error在后片commit前拒绝，warning就地显示不升级。中间无声镜要等同源后片出现才能判断，跨event/scene/集或旧省batch调用仍由最终全链核；恢复读取同一工作版本，不能清空前缀绕过。无提醒不证明自然说完，不增加填写表或声音状态机。

context.intake.voice_routes显示当前路由及采用设计，旧4秒分支只显示封存状态。原码和分类按当前项目登记。细写前对照真实源说话者补漏，不能因已有MP3就略过文字设计。正式prepare与compose在实际选定路由后共用本人、声型、码归属和非空声色检查；新栏目且当前完整盘点可信为反复人物、已存在现行voice-video/2设计时，就地复用voice_video.findings的确定错误并保留原警告层级，首镜错误不拖到导出后修。缺设计、未知分类、单段描述、旧契约/省参和未用路由保留原范围，完整样本规则仍由原终查负责，不扩大成音频实物检查或新增样本门禁。

prepare_shot带当前units时，speech_timing就地给出实际切片/有效发声窗的计数、速率与原check同一提醒。新栏目契约还在view首位显示speech_completion_findings，与终查共用有限阶段谓词：现场/画外当前声片未收句却写说完/听完需要实际核查；明确上一句/上句/前一句不冒本句完成，但后续真正写听完本句仍提示。等待、否定、受保护原文、完整短答及VO/OS保留；提醒不强拒、不改原稿、不写认可。旧契约或省units低层没有这项早检。正式event早检先拒错源与非法字符区间；通过后，不可算文字或非法声窗仍置null，由原声窗检查报错。旧省event低层无units不猜，非法源投影仍可为null。该启发式是提醒，不是语速标准或硬门禁；不能用整镜时长稀释短声窗，也不能因没提醒就签自然表达。原短答、同段连续跨镜及动作后的自然呼吸保留，文字阶段明确过挤的原句先重排有用途的取景与声窗。

同一准备结果就地显示source_actions（当前action_ids所选源原件）及state_changes（当前明确delta），与原起态、picture、末态一起读；不信raw里的动作影子字段，不缓存上一项目或上次修改。正式event早检拒绝未知源；旧省event低层无units时source_actions为null、未知源ID的source_unit为null，仍须最终源绑定检查，不能据预览判通过。对照动作结果核未改目线、手物及相互关系是否仍成立；需要修改则更新当前delta，合法静止/持续看人保持，不自动猜对象依赖或清状态。投影仍只为当前创作提供依据，不增加逐镜审核表或九栏字段；真正内容验收仍核实际正文。

正式新契约且显式event的prepare，在当前facts形成时复用原state_fact_checks核action_phases的同镜结构，坏格式或同镜重复id不返回可提交预览；省略/空与合法start/ongoing/completed保持。action_phases写[{"id":"本动作持续标识","phase":"ongoing"}]，预算仍用独立action_seconds；不把action/seconds预算行填进阶段字段，也不自动删除或猜译。compose保留原跨镜action_history和完成后重启动作检查；旧省参、仅project无event及旧契约不扩大这项早检。

context.resources与prepare.bindings透传当前资源已有current_reference_observation/reference_board_usage，并与原usage_note/current_use_limit/embedded_environment就地同读；只为选图、服态及参考职责提供原观察，不自动填写人物状态、改造型或采用素材，不把这些工作观测写入九栏。缺观察不编造，历史身份参考仍按当前源服态选择。constraints与compose共用同一缺省处理（缺键为原泛句，空值为“无”）。constraints是场级原文，最终按实际生成段定义解析，不能拿本镜visible范围提前误拒合法跨镜引用；它也不证明泛句已落实职责。正式event路径复用原用途形状和多图覆盖校验，旧省参保最终诊断顺序；单参考用途仍可选。已填action_seconds仍保留中性过程提醒，数字不是动作可执行或内容通过证明。实际row设计与commit前读序见执行模板，不增加新表或自动关系推断。

正式event还对解析后的本镜视觉预览复用compose的裸代号差集：Image/Scene/Prop/image必须有本镜refs、context或临时文字定义，包含起态/末态从gaze等字段继承的码。源字面与邮箱沿原保护；旧省event低层兼容，compose仍在原位置终检。全局场景/场级constraints按最终段范围核，不能拿单镜范围拒绝；无voice_routes的prepare不猜Audio所有权，purpose不作新增视觉早检。此项只查定义，不证明人物位置、动态取景或表演正确。

同一镜的声窗按实际speech顺序跨源单元/声主共享最后有效尾点，下一镜重置。正式event先核源类型/集别/字符区间；旧省event低层非法源不计时，非法声窗同样不计时且不推进尾点。合法但无可计数文字的窗仍占时间。声窗投影置null不代替拒绝，compose仍在原声主检查后拒绝重叠/逆序，保留原错误顺序。三处共用有限窗口谓词；旧check仅保留1e-7的原浮点尾端/接点容差，不放宽负起点或零宽，不宣称所有边界输入完全同判。


正式prepare先显示已有状态文字差异，再把源片段/计时与sound_context并读，随后是photography、space、picture、end_state和完整state_facts；它们都先于bindings等长元数据。所有原字段完整保留，不以首屏或排序证明语义通过；发现旧起态与“始终”持物矛盾，先修真实初态，不添无源取物动作。自然人声已在picture保留时，sfx不重复本人发声；仍按[音效主项](sound-effects.md)主动选择合适的物理声或短设计强调，没有合适声响时可为无。构图同时出现腰上裁界与膝部时，复用原action_budget_attention给中性取景核对提醒，需结合真实姿态/先后过程核部位是否入画。固定机位不证明膝手一定不可见，抬膝抱膝也不能由最近姓名或词表自动豁免；画外手物状态可以保留，原文、否定、他人或未来动作均由作者对实际构图读清。未决先改raw重prepare，不采纳为已核。原FRAMED_PERSON_NOT_VISIBLE等明确检查仍保留并在prepare同核；本次试验过的姿态硬语义正则已撤回，失败反例保留，不冒称机器已理解几何。

## 先写什么

继承状态不等于当前空间关系成立。逐镜准备在原view就地给spatial_execution_context：明确目线原文、起末两端匹配到的实体候选及当前状态、画外世界状态。匹配只基于当前名字/代号，不猜门的遮挡、未知目光或同名身份；别名多义保留候选，gaze=null仍清除。即使无本镜变化也返回，供作者核前镜已经关闭的门、离开的人等。道具resource_identity_attention同时并列当前构图与摄影，世界末态不能冒充画面已经展示的接触。

prepare和check共用fixed_camera_follow_findings，含camera_angle中明确随下蹲等跟随措辞；只warning，不把人物跟随、否定或源字面自动当机身移动。已有frame_visibility_findings增加上部取景与杖尖/接触点落地的有限提示，不以提醒判几何或签通过。采纳前按执行模板解决实际文字矛盾，再重prepare；提醒不能代替真实原稿、九栏及相邻镜独审。旧省参和旧契约不自动改文，窗口36使旧pending不配新预览，检查102撤回受影响旧检查，呈现32与复制正文契约不变。

图片代号、全采用范围粗段人物盘点、音色仍先做。读完整场次，在写第一镜前确定本场人物初态和将发生的事件：例如后文明确“起身”，开篇要有可行坐态；不为解释这点强加无源落座镜。随后逐事件决定声音类型和完整源句、必要可见过程、观看对象及真实切点，再选择本镜摄影和时间。不要先按词数均分镜数、轮换景别/运镜，再把动作塞进去。

采用以下命令（Windows 使用 run.cmd，其他系统 run.sh）：

```text
scripts/run.cmd prompt_workflow.py compose-context --project <空镜头任务/project.json> --report <work/context.json>
scripts/run.cmd prompt_workflow.py compose --project <同一project.json> --plan <work/author_plan.json> --out <work/first_batch.json> --report <work/first_construct.json>
```

compose 只写全新候选文件；不会替换原 batch、补签审稿、采用媒体。以上首稿示例用本项目当前空镜头任务；返修已有segments时，同一入口自动recompose整个任务，范围限制按[返修分流](batch-delivery.md#返修分流与新设计)。plan 绑定当前context 的 project_id/input_sha256；资源、源句、姓名或配置变化要重取上下文。拒绝时无半写，调用日志和第一次候选保留。将已生成候选放入独立任务后，仍走现有 sync、check、真实九栏回读和审稿。不得以跳过构造器或手工补入通用机位来绕过缺设计。

以上命令的异常返回只打印拒绝、不写`--report`，这是既有事务契约。实际执行使用[write-plan的compose-attempt片段](../assets/write-plan.md)，在版本化work中每次全新目录保存真实stdout/stderr字节、退出码与报告是否存在；不伪造缺失拒绝报告或事后日志SHA，命令成功也不签内容通过。

正常build被未完成审稿或内容错误阻断时，原拒绝保持；内部审稿如需实际HTML，可在工作区将原生compile_export计划物化为“未验收预览”，不能发布或补签PASS。文本复用batch_runtime.atomic_text的UTF-8/LF写入，媒体按原计划复制；不用Windows默认换行重新序列化。核原始字节、复制正文和当前待核，预览正确不等于完整verify_export或内容通过。

context与compose入口均核当前登记源文件字节及由原剧本规范化得到的实际索引；构造指纹还绑定当前集范围、栏目契约、粗段人物盘点和计划停顿，改变这些输入后旧plan拒绝，单改无关审稿记录不重做创作。构造完成后再核依赖未在运行中改变。候选与可选报告须是不同的新文件，输入验证或生成拒绝不写候选。动作与发声实际首次触达顺序按镜头绑定核，event清单的排列不能掩盖拍反；同一源动作的后续阶段允许持续，不算新事件。此检查不证明自然语言已完整演出或时间分配合理，仍核真实正文。

接收时先固定真实原始资产交接的路径与字节；独立作者可共用只含已核输入的空镜头任务，再各自设计，不各做删行或重编号的预处理。context/compose复用现有上游事实比较，保护原人物、代号、版本和待核事实；允许原有的局部锚点补充。Audio资源的file引用在接收、任务复制及事实比较中只做词法重定基，不resolve/stat探查目标；其他来源、图片及审查证据仍保留原路径和字节校验。缺音频不改变同一文件引用的事实，也不阻止先完成音色设计与文字，实际生成条件另核。

任务副本按[执行模板](../assets/write-plan.md)的实际task-copy片段迁移三容器全部引用；保留真实旧根，不只改sources或item.file。它复用现有rebase_refs与原子save_task，不重写递归器、不改源文件、不补签审阅。已写错根后再重定位不能证明原引用正确；首稿测试保留当次错误及真实拒绝，不回填首次成功。

粗段盘点后，普通单段且没有现成图片的人物可在作者任务内复制完整names，只追加所需的`direct_description`文字代号/外观，或有原句依据的真实别名；保留所有既有人物身份、姓名和描述，不改原始/canonical人物表。记录原表摘要、实际新增字段与源依据，任务改指向该私有副本并登记真实SHA，再重取context。反复人物缺图用`pending_images`绑定正式图片码，不能借用不明通用人物或降成单段人物。context、compose与栏目检查共享合法待补资源；文件仍为null、状态仍pending，构造成功不代表图片存在或已采用。

context的`source_scenes`给当前目标源场全文；仅登记剧本与姓名文件的实际字节及完整当前索引均相符时，给索引中紧前源场（包括不在抽测集内的前场）。`source_index_status`提示核对状态，缺源、文件变动或索引删场都不猜上一场；跨集不连续也不从上个目标集拼接。登记源本身是否完整仍需对照采用原稿。它只提供来源，不自动继承手物或补演动作；先判是否连续再写initial_state。`source_voice_directions`只自动投影当前目标集真实非空的源tone及所属声源/声型，不推断缺失情绪。它是源单元级方向，不是当前声片已经选好的表演；写当前声片时就地与该源单元同读，再按实际进程选择performance，可延续或变化，原稿明确的对象和音量要求保持。自建helper按[执行模板](../assets/write-plan.md)取消未选择时的通用兜底，无声镜豁免；不增加情绪字段或关键词判错。逐镜使用共享`prepare_shot`，内部复用prepare_photography、prepare_visibility、project_state与原状态文字投影；compose使用同一准备结果。现场读当前purpose、完整摄影（含方向/构图）、可见集合、真实资源绑定、起态/画面/末态，以及原句片段、performance和实际声窗，代码见执行模板。purpose显式写短用途，不默认复制picture；新拆镜不复制整套旧摄影再局部update。局部修改后对当前raw重做同一投影，不能读旧缓存；首镜另同读源场/紧前源场与scene.basis。准备入口同时复用最终视觉解析器返回visual_preview，缺当前定义在本镜写入前拒绝；源字面先按真实units拼入，声片表达不作视觉换码。临时人物定义进入同一bindings；状态原文不被预览覆盖。该结果仍在整段九栏编译前，不签语义通过；仍回读实际render_segment正文，不另存审核表。

compose在写候选前调用check共用的完整有限text错误、state_usage合法性及同实体多参考职责覆盖；同时使用同一实体的多个实际参考须逐项说明，单参考不强制填说明，context-only不计入本镜状态采用。空泛结论不是理由，提醒不会整体升级为错误。可见性与执行helper共用prepare_visibility，三类列表必须实际选择，默认None/省略拒绝；不得按VO/OS自动设空口部，合法肩手/背影镜仍可明确选空列表。自然语言口部/取景/VO冲突保持原有限提醒与内容必审，不做硬语义解析；显式错填列表仍可能过结构检查，不得当语义合法或首稿通过。无声动作后另镜完整VO仍合法。逐镜将构图、visibility、实际起态/画面/末态同屏读，再核源方向、门态/可见性、双方目线及收合后的全部相关状态；打印不证明读过，不能声称十类内容问题已自动消除。

context的intake直接显示已有coarse_segments、appearances、code_design、image_inventory与未有粗段行的源集；image_inventory只查已登记活动图片路径的存在性（无根为not_checked），不查Audio，不证明源需求齐全、图片身份/状态适配或采用，不自动补盘点或签署。context可在接收未完成时供读源和补接收使用，其成功不表示可跳到细镜；先按既有步骤实读全采用范围，盘点静默人物和真实发声，核图片码及音色分流，再细写。仅每集有一行粗场不证明人物完整，也不证明该人物最终只占一个≤30秒段。合法局部创作继续保留未处理集盘点；缺音频不阻止文字设计。

正式write-plan的writer-context与compose CLI共用appearance_readiness，仅核当前输入粗段：已有appearances须reviewed/full_adopted_script、具体reviewer/basis及当前appearance_subject；entities须与coarse_appearances逐实体/段精确相同，不吞重复、缺行或错误字段。coarse_episode须合法并覆盖当前采用script实际规范化story_units的源集，无人源集保留people=[]行；target_episodes只是本轮局部制作范围。其他集可复用现有粗段，不要求先做其细镜。程序不认证basis真假，不从一粗场自动推断最终单段。确认单段新增pending_images人物图复用既有拒绝，来源已有图照常允许；不要求音频或素材采用。

全局及逐人basis复用既有generic_review_reason拒裸PASS、已核对等结论，具体短依据照常保留，不增加字数或新表；不扫描reviewer姓名，也不把理由非泛词视为实读或事实已核证明。反复人物实际绑定、单段声色设计及code_design的其余检查仍按现有阶段核验；本前置并非全部细写要求已经程序兜底。

input_sha256另绑定现有appearances的coverage和规范化实体→段集合，不绑定reviewer/basis纯审阅文字；改变分类须重取context并重核受影响计划，不能只给旧plan填当前hash。正式run先核原计划绑定再核readiness，来源字节/索引保护保持优先。低层compose/prepare仍可用于兼容预览，不具有正式readiness保证。只核输入盘点，compose结果的appearances照常pending，后续按真实细分做原有差异复核，不在同次构造中再次阻断。

若prepare仅因非可见changed identity在镜末缺当前定义而拒绝，原VISUAL_NAME_WITHOUT_CURRENT_DEFINITION及where/name保留，另给保留delta、补context的当前候选。候选不是自动选用，不改变visible/口部、状态或词语；无候选时仍须按本源确认合法定义。不能删除同步消错，也不能为同步提前下一镜的目线/手部动作。picture等其他字段的普通缺定义错误仍走原提示。

## plan 的最少结构

默认直接创作既有raw，不为创作选择新增S/C构造器或choices转录表；同一raw明确purpose、composition、实景角度和changes，缺字段或None保留给原prepare拒绝，静态明确{}仍合法。只有作者确有原serializer时，最外签名与逐层传值都不得代填。默认窗口直接取这些raw；可选单镜的row=raw同样只取同一个对象。源图文保留平面字段例外，实际执行片段见write-plan，不从参数齐全推定语义正确。

顶层：`project_id`、`input_sha256`、`construction_contract`、`scenes`；construction_contract取当前context的`source-sound-packing/2`。先用`compose-context --plan`预览，实读真实段首/段界后，于同一镜头设计复核中把当前`packing_sha256`及作者明确的`continuations`完整映射一次保存；无需另建尾帧清单或专开一轮填写。开篇和普通无直接尾帧需求的段，作者当场明确保存use=false和具体依据；确需引用或尚不清楚则按事实保留，不能由程序从cut/转场推断。预览None只表示尚未判断，不是新的生产阶段。逐段use为布尔、reason为本段具体理由，其余沿原结构；缺预览绑定、未知/缺项/陈旧及错误来源仍拒绝。旧`/1`保留原行为，不追认默认false。选择与展示见[转场、尾帧与生成段](format.md#转场尾帧与生成段)，真实前镜状态和较早尾帧分别核，无实物不称已采用。

每个 scene：

- `id`、`episode`、本场 `source_ids`、具体 `basis`；`environment` 明确填 `{"kind":"scene","resource_id":"本项目场景资源ID","basis":"该场与环境来源的具体对应依据"}`。嵌入照片/屏幕另按现行契约填label及实物的embedded_environment声明。场次basis不能代替环境basis；构造复用现行环境结构检查，但不会将candidate改成adopted。
- `description` 只写环境、陈设、光照，不手写场景码或人物站位；场景码从资源自动派生。`soundscape`只写必要环境声、人声距离/混响等空间连续性，可为空字符串；不另填全局语言/本人身份。旧scene.sound在新构造入口明确要求迁移，不机械剥词或默搬冲突前缀。
- `initial_state` 用人物或实物ID做键；每个值含 `space`（仅身体位置/朝向/姿态），必要时加 `hands`（手物起态）、`state`（服态、物态等）和 `gaze`（此时视线）。不要把易变化的视线混在耐久服态里。源支持的初态由作者决定；程序不从后文倒推成已核事实。内部保留全场状态，开篇衔接只投影首镜可见、明确画外及实际绑定素材所需的状态；不要为未使用的全场人物写开场定义。
- gaze投影保留“主体视线：原值”字段关系，再由同一个视觉解析器换成当前码；裸目标、方向、闭眼/回避或完整句原样保留，不自动补“看向”。与手物/物态同字也不丢gaze；null按原规则清除。此修正不删必要衔接/末态、不替作者解决“母亲”指谁等源值歧义，也不自动重写既有batch。
- 同一连续场景继续时初态必须等于实际继承状态。换场、有源省时/回忆用 `reset:true` 和真实 `source_ids/basis` 重建；不能用 reset 掩盖漏动作。新/2同场跨集继承紧前真实末态；明确源换时空并有reset及具体转场依据才重建，旧/1按原行为。
- `events` 依采用源顺序，含 `unit_ids` 和 `shots`。同一长源单元可以在合法完整句界分成多个连续 event；不能按30秒硬截一句。完整短答、同段跨镜说完均允许。

设计场次/有源省时的reset只重建当前起态，不自动另起生成段；同集reset首镜须真实cut。构造先按源序完成逐镜投影，再用nearest-speech/句界判断合包、按实际时长装入≤30秒段。新`/2`从完整链的合法镜间句界构造声句原子，优先最少段数，再减少≤10秒小段，再少移原贪心段界，固定源序择优；不更改原镜和秒数、不强求均匀。整集天然不足10秒保留，音色不走该装包。旧`/1`仍按下述原方式处理。event只承担源与动作归属，不强制等于不可拆生成容器；粗包已能容纳时保持原打包，仅过限粗包沿全plan现成镜间的同一句界细化，穿过无声event/scene也不截句。片段保留原环境、约束、声场与真实shots，不切镜头/声片、不改秒数或摄影，不修改作者plan/writer。歧义仍按原规则待审，不自签完整；真正不可拆现成镜链仍超过上限，才回到实际声句与镜头设计，错误中的链长不冒充单句真实发声时长。不同集始终分开。最终才赋段ID、衔接和切镜目标，段界变化按实际依赖复核，旧段号/尾帧覆盖不能盲搬。

同段可包含真实换场、嵌入图或同环境省时；段首环境、必要约束和声场按实际连续镜号范围生成，A→B→A保留中间变化，逐镜environment/reset仍是真实依据。新batch保留construction_contract，seg.sound仅存派生范围的声场；真正声音行从当前config.language与实际声片生成，配置后改时不会继续输出旧语言副本。纯无声图文用空soundscape、sfx="无"，不套发声总则；普通无声片镜仍可保留源笑叹和物理声。当前实际发声缺language才阻断文字，缺Audio不阻；自由声场或音色文字中的语义矛盾仍需源/正文审阅，不因共享函数通过就签正确。

旧无construction_contract的batch继续按原seg.sound逐字读取；旧`/1`plan按原版本的输入指纹和装包逻辑重放，或在私有副本明确迁移，不能静默升级。新标识及当前声音上下文进入实际局部连续性、设计与质量依赖，声音改动重核受影响段及真实依赖，无关段原fail可保留；render/check版本变化不自动重签内容。

开篇起态与prepare预览共用同一投影：只取首镜visible人物及实际resource_ids所用非人物实物/场景状态，不展开画外或context人物自己的整套状态；内部全场事实原样保留。实际可见者或实物的必要文字若提及第三人，仍须当前绑定，不递归补人。无人物实物镜不能以泛空镜句吞掉手机熄屏等唯一物态，源图文直接采用真实首帧。显式continuation覆盖仍经最终原生正文检查，预览不冒充已检查覆盖值。

每个 shot 是作者实际选择，不能用一套人体机位或循环模板批填：

|字段|写法与构造行为|
|---|---|
|purpose、picture、sfx、size|本镜用途、具体动作过程、必要声响和取景。已有源台词保持原文。|
|end_state|新栏目新写时明确填写清楚具体的本镜真实结果及后镜/跨段必需持续关系；prepare/compose沿用同一作者末态，完整state_facts保留。显式填写不追加全量起态，但picture/end_state中已有旧重复不会自动删除，须对源稿、取景和前后镜修订，保留必要手物、接触和目线；历史未提供字段仍沿原展开，显式空值拒绝。|
|duration|明确计划时长；正式prepare带当前project，与compose/check共用当前用途时长策略：新快推普通≤1.2秒、必要辨识最高1.5秒，并核独立shot_hard_max和更窄shot_max；严格来源、采样与旧任务分别分流，在view返回和commit前拒绝超时、非正数及非法时长。兼容字段shot_min只作常用参考，0.6和1.2秒都不是强制下限；人物、动作及空镜无需申请短镜例外。旧省project低层调用不具备范围早检，最终compose原位置仍核；不按词数钳秒、不自动切镜。有action_ids或action_phases时必须明确action_seconds；真实身体过程独立正数且≤duration，旁白或对白承载的身体过程同样估时。完整静态源用非空action_ids、无动作阶段及显式数值0表示无身体过程，仍保覆盖/源序及正常镜长；无action_ids的普通静态镜仍可省预算。准备/构造与最终check/render共用显式预算校验，历史省字段不被最终入口强补。预算不自动等于镜长，0不证明静态语义。|
|visible_ids、visibility|按names列真实可见人物/动物实体；partial_ids/offscreen_ids/mouth_visible_ids均明确。道具沿resource_ids的visible_reference绑定核在画内，context_reference不因此可见，不为道具伪建人物身份。不会因为画面写“母亲”而没出现图片码就删除人物。局部、背影、画外声不自动补脸。|
|resource_ids、context_resource_ids|绑定本镜真实可见与画外/历史职责；character/animal图片放resource_ids时其实体须确实visible，不按全场人物表批填。group资源可作为一张统一群像参考图绑定大场面，但不进入visible_ids、不替普通路人建立逐人身份；必要画外/历史放context；道具逐镜选，不因同组就全放。不会把错误绑定者自动加入visible，也不猜同实体服态。单段文字人物继续用names的direct_description。|
|photography|显式填camera_pos、camera_angle、camera_height_m、camera_distance_m、lens_mm、aperture、dof、composition，以及body/optics/time_mode/relation。pan/tilt等必须有当镜direction；固定机位无需虚构路径。主体、重复镜头说明由这些选择派生，不另抄一套。需要定格、抽帧或精确倍速时写`time_effect`，结构和原声不变的后期交接见[摄影参数](camera-parameters.md#时间呈现与实现边界)。duration为最终观看时长，action_seconds为动作自然时长；定格保持时间占用镜长，倍速下按动作自然时长除以倍速核容量。仍人工核冻结点前后动作和源声是否成立。|
|speech、action_ids|新写声片从当前源显式选择原片段及start，经prepare_speech_span严格匹配并计算end，仍返回既有精确数字区间，不搜索/归一化或自动分句切镜；执行片段见write-plan。旧数字区间兼容，不新增声音游标表。本人及声型对应的voice_id、声窗及performance逐片显式写入同一声片，纯定位不替选路由。正式event/project/resources/units齐备时，prepare与compose共用route、码归属、非空声色核对，不受人物盘点是否就绪控制，不检查Audio实物；旧省参预览保留原有限范围。VO/OS与现场/画外对白不同镜，正式prepare传event后在源归属及时长核验后拒绝已知混型，不能写入；同事件的不同镜可正常转换。旧省event低层预览不具备声型早检，compose仍在原路由/声窗检查后核同一碰撞，check/render最终护卫保留。原声人物、声型和路由必须一致，不从缺失原件猜类型。|
|changes|只写本镜真实改变的space/hands/state/gaze，未变写{}。省略组件=继承；gaze非空文字=替换，gaze:null=清除当前可断言视线；不能用空值清除位置/手物/服态。下镜起态从同一状态派生，gaze只进画面及末态，不加第十栏。|
|action_phases|有必要时复用现有id/phase记录一次动作start/ongoing/completed；完成记录跨中间镜保留，重做须有restart_basis。不能每镜更换动作ID假装未重复。|
|source_literal_spans|仅采用源明确要求在片名/屏幕/信件/标牌展示的原字，填本事件unit_id/start/end/label；从源取精确文字放入实际画面，不把普通台词自动转字幕、不把所有动作原文贴进提示词。标签本身不证明显示依据，仍核原场与本镜。无语言动作镜沿当前event.unit_ids实读来源，不为审稿锚点借填此字段；否则动作原文也会被发射进实际画面。|

prepare的source_speech取当前units的实际声片、声主/声型与本片performance、声窗，缺原件或非法区间不伪造片段。global_scene与实际编译同源展示；bindings和context.resources的accepted_forms、complete_visual_forms、explicit_aliases取实际解析器接受的形式，不将资源显示名、文件名或自动短称冒充映射。源动作、原句、头部、起态、过程、末态就在同一view中逐镜实读，不能只缓存大数组后推进。默认prepare_window对当前同一scene/event内连续raw使用完整正式prepare，在局部副本传状态/摄影/图文帧和真实前缀；返回完整views与冻结raw及暂存next，拒绝不改传入对象。模型逐镜读完窗口后，下一调用复用现有run(context)核真实磁盘源，比较window_subject绑定的输入、root、scene、事件前缀、起态/摄影/图文帧和raw，未变才采纳pending；改输入不得配旧view。窗口不是切镜、生成段或截句依据，不硬写镜数/秒数套餐，不在包装内跨场调度；超长实际分页读完，不以文件/计数/截断输出冒实读。原单镜prepare/read/下一调用commit仍可用于复杂镜或排错。compose内部完整校验循环不受限，最终仍走正式CLI与真实九栏连读、自检和独审；未变输入重读已有view即可，真变只重prepare本窗口及实际依赖。该边界只提供判断机会，不能认证理解、签内容或追认历史F59方法合规；具体准备、分页、源重读/恢复及采纳代码见执行模板。

同一unit包含从走廊进房等真实环境变化时，按实际观看区域拆现有scene片段，source_ids/event.unit_ids可复用该uid，speech区间仍接续原字符游标；连续换环境以当前末态作为下场initial_state，不用reset掩盖漏动作。原句由同一打包器跨scene收齐，真实环境切点不必成为生成段界。开门/开册的状态只留实物state；已有space中的旧闭合字样必须随本镜动作明确更新，不能让位置字段继承另一份相反物态。具体执行仍见同一模板，不增加表或状态推断器。

names条目可在来源和实际资产确认主名完整时显式写`visual_name_complete:true`，默认false且不写回；仅放宽本条`name`后接中文动作的边界，翻译字段和aliases仍按原规则。它不是语义认证，泛短名不能冒完整名；未知普通复合词仍用保守条目，已知更长名不能被短名抢码，同名多状态仍要求明确码。源字面保留原字。布尔类型和主名缺失会拒绝，不自动全设true。

动作预算投影保留实际是否提供、已有阶段，以及已知space/hands/state的before/after文字差异；同值重申、首次观察到未知静态分量和仅gaze不会强造预算。差异提示不等于动作识别，伸手再收回等起末态相同的真实过程仍由作者实读picture后估时。自建helper用[执行模板](../assets/write-plan.md)的action_for_shot原样传预算/阶段，不按源单元类型过滤，也不从duration补值；显式None/bool/负数/非有限或溢出拒绝；0只准非空action_ids且无raw/final动作阶段的明确静态声明，不从空changes自动选择，动态/混合过程仍正预算。独立估计恰与镜长相等合法。原质量账本的action/space_state/sound_rhythm据真实过程与时间判断，提示消失或数值合规不能签pass。

执行模板的row是本镜作者已选择的原记录，S显式接收可选预算/阶段并保留，U在prepare前实际从row传入raw；直接字典时二者可指同一记录，不另填表。只定义helper或只测返回值不算接线完成。名称解释也进入原审稿依赖：逐镜绑定形式与段首实际resolver scope同源，保留资源并集、临时定义及首镜覆盖；current/previous/next各取所属段，纯呈现文案不变成语义失效理由。变更解释后相应codes等判断回pending，不能仅因raw原字和码未改而复用旧签署。

无语言声片镜仍可做有源非语言动作与发声：无词人声写picture的本人可听表演，不进sfx，不新增台词或Audio；这不是全静音。新栏目VO/OS画面允许有源自然非语言张口、进食和无词反应；不代说旁白、不按旁白或内心声对口型，不为藏嘴拆镜或挪VO。张口不自动新增声音，有源无词人声仍按本人画面表演。旧栏目保留原口型说明，不静默改正文。需要低语时核真实声源和取景，不能把“人群交谈”随手加进禁止说话的可见画面。音色设计先用本剧有源年龄/人物身份确定声线，不默认全部成年声；不从此处自动生成或认证音频。

`changes`更新同一份内部状态；构造出的`space/picture/continuity.end_state/state_facts`及真实正文保持可复查。非持有人的hands只保留其自身手态，不复制实物仍在何处；需追踪的实物落点用既有实物ID在同一状态中记录，拿起/放下时连同主动者更新。各状态分量缺主语时由结构实体键补当前登记姓名/代号，相同“空手”等状态不跨人去重；不用作者再填一份归属表。素材差异待核、审核记录等内部说明放现有工作资料，不进入实际画面、镜末或段首；真实源台词和明确源字面不按制作指令扫描。程序不知道一条自然语言是否漏写转身或动作真能做完，因此作者必须在构造时读“当前状态→本镜动作→下一状态”，不能把空changes或格式有效当语义通过。

先设计完整源话轮和事件声窗再细分镜；源unit可能含多句或有情绪落点的长句，不能一律给每unit唯一3秒。清楚列举、温柔解除负担和出现/走近/停住等实际过程要有可用声窗及观看时间，保持原句与整段收句，用有用途的取景重排，不靠加快语速或改小数消警告。短完整句一镜、合理等长和短声后动作呼吸仍合法。

同一句跨镜的声窗按实际发声连续设计，不给每镜机械留相同头尾静音；完整句间允许自然停顿。compose与check共用实际源字符句界分类：不明句内间隔在写候选前拒绝，词中断音不能由停顿备注豁免；缩写、小数、省略号等有限含糊边界转待审，不算语法或试听通过。原有speech_pauses仍仅表示有具体依据的计划停顿，不能签署实际声音效果。

局部集任务保留未处理集的原粗段ID、episode及people，目标集用当前细段的可见、明确画外和声源盘点替换，不用人工重建未改全剧。非标准粗段ID须有明确源episode；标准EP编号与episode冲突、越源或无法定位不猜测、不重编号。相同空镜允许people为空，不凭空补人物。刷新现有appearances模板仍pending，粗场不等于已确认的≤30秒最终段，不能自动签全剧单段人物分类。

逐镜写composition，特别核上一动作是否已关门、抱起/放下人、收袋/合盒或离开。可复用的摄影设置只保存焦段/光圈等候选；不保存固定人体高度、默认平视、“某人肩缘”“怀抱睡着的孩子”等带人物状态的构图，再把它整套复制。camera_pos若含人也要按本镜核。局部手臂、衣襟真实入画仍需本人visible/partial与绑定；泛称不代替身份。接触动作不仅改主动者：放开扶持后被扶者须有可行独立姿态，折好画纸后手中、纸张物态和实物落点一同更新，不在space埋“展开文件”等易变描述。动作过程仍写在picture，changes不能代替过程。无需变化的静态镜仍用{}。嵌入照片/屏幕须实看实际使用区域，不把相邻独立图的背景挪入当前画面。取物安排等工作备注不写进picture；人物在源剧情中谈下集仍可按原句表达。

compose-context直接给当前配置与上述构造约束。compose/check共用现行相邻景别、运动、角度构图判断及有限入画矛盾检查；不靠改变subject_ids或镜号制造真切镜。合法continue不强制换摄影，但累计时长；不自动循环镜头来消错。画外、否定、源字面和合法局部入镜有对照；没有报错不证明构图实际可拍。状态文本提到另一个必要画外人时仍需明确依赖，不能删除提及或改通称来躲定义。

明确offscreen的无图临时人物与visible临时人物共用同一段首身份范围；仅画外者放“画外关系参考”并保留文字定义，不新增可见出场或缺图需求。段首定义、姓名换码、上镜末态承接使用同一范围；历史引用按实体重映射。已有真实图片context时用该码，不再另定义同一人的临时代号。未声明依赖仍拒绝，同段两个实体不能共用一个临时码。

构造入口按同一有效定义范围核正文、摄影文案与段首文字；人物换成真实图片后，未被本段合法定义的旧临时代号拒绝，不因它仍在人物表或其他段出现就放行。代号已被另一人物合法使用时，文字是否错贴仍需按源实体与实际动作审阅，定义齐全不证明人物归属正确。

窗口恢复只在原writer工作文件原子保存一份最终plan及现有scene/event索引、状态与pending；恢复后从plan重取真实scene/event，不能依赖JSON不会保留的对象别名，也不另存一份游离event充当目标。prepare固定本窗口locator，commit核索引类型/范围与同一locator、原plan项目/input_sha256、真实源及原subject/前缀后，才把镜头写进该plan内事件并推进状态。暂存next须与最后完整view的末态/摄影一致，源图文才取其end_state作graphic_frame，普通场保留原frame；这是普通缓存误改护卫，不是防恶意认证或阅读证明。恢复测试必须直接保存这个plan交正式compose，不能额外手工回填event；未关联的未来事件不加入本窗口依赖。

## 源内平面文字

原稿明确的纯黑片名等无人物、无声、无真实参考图的文字显隐，`environment={"kind":"source_graphic","source_ids":["本场真实action单元"],"basis":"原稿明确图文的具体依据"}`；不造pending场景或借实景。`initial_state={}`，`empty_space`写开镜文字尚未出现等真实起态，每镜`end_state`写最终画面，由画面写清最终画面，内部末态用于衔接；展示方式见[九栏](format.md)。`description`只写耐久平面背景、字形与光色；不放动作末态。

同源场只在首镜取`empty_space`，后镜场景与站位从实际前镜`end_state`派生，跨事件和生成段也不回到无字开镜。共享prepare与compose使用同一投影：作者helper在本源场开始时令`graphic_frame=None`，调用`prepare_shot(..., previous_graphic_frame=graphic_frame)`，读过当前投影且本镜写入后再令`graphic_frame=view['end_state']`；新源场重新取其真实开镜。它是既有末态的本次传递，不另填起态表；实体状态仍为空。起末态复用现有信息性判断拒绝裸PASS/OK/正常，保留“纯黑画幅”等短态，不扫描原字literal。开镜仍实际进入首镜space与原设计/连续性签名，不能只移动文字后保留旧审稿。

每镜`size="全屏图文"`；photography只用`relation`、实际`composition`以及`body="fixed"/optics="none"/time_mode="normal"`的展示层元数据，不能加米制机位、焦距/光圈/景深。它们不表示真实摄影；正文由图文构图与“平面图文，无摄影运镜”同源输出。完整纯图文段使用当前`config.frame`而不套真人实拍开头，普通段固定开头不变。visible/partial/offscreen/mouth、resource/context、speech均为空；没有Audio和待补图片，单HTML码表不造假文件。

每个显隐阶段绑定本镜实际`action_ids`；本场至少一处`source_literal_spans`精确选择原稿明确展示的原字，后续不新增文字的hold/fade可不重复span。语音单元、跨集动作、越界字面或未绑定本镜的原字不能代替依据。实际源动作仍按源序覆盖，原字不能改成旁白或字幕。程序核结构与锚点，不能用图文标签把任意有人实景判成合法；原稿许可继续独立内容审阅。

单镜及同一连续展示链保持有限正数并核当前用途共享上限；新快推普通1.2秒、必要辨识最高1.5秒，严格来源及旧任务各守原资格，段长上限保留；图文本身有源动作，不冒充定场/情绪/道具/过渡空镜，不套功能空镜的用途分类或连续数量规则。相同图文构图继续展示时用continue并累计，换源ID或字面不是切镜。仅旧策略或当前完整验证source_transfer确需保留源静止两秒时，可用半秒显字、两秒保持、半秒淡出作为三秒示例；新快推redesign不能借此放宽1.2/1.5上限；是否符合缓缓、英文长片名是否实际可读，必须另审，不能由秒数合规签通过。

## 首稿稳定性怎么计

`compose-context`与`compose`把输入指纹绑定到实际读取的字节，并在返回上下文或写候选前复核。项目容器在读取与快照之间变化、剧本/人物表在规范化期间变化、构造计划在输出期间变化均拒绝；不能把之后的新字节当旧对象的有效指纹。此核验只证明本次读取一致，不证明素材采用或内容质量。

新作者从原源及冻结技能起稿，不看旧稿、返修脚本或另一作者。第一份构造输入、每次生成期拒绝、第一份成功组装batch和第一次真实HTML分别封存。语法/API修正记次数；看见检查或搭档意见后的内容修订不能回填“首稿”。程序构造成功、作者自检、独审文字、实际视听分别报告。测试使用同两剧只证明当前回归语料上的表现，不证明任意新剧或无人复查的稳定性。


## 固定开头的实际输出

普通视频段会复制项目`config.fixed_opening`；新建或明确迁移的展示版本2按[九栏](format.md)采用统一原文，旧稿沿原契约。开始细写前查看context的`fixed_opening_attention`，对照实际用途移出测试、盲测或项目配置说明，保留真正的风格与画幅；正式prepare、compose及check共用有限检测，不自动改写。嵌入人物或物件叙述的相似表述可能是剧情，context与check只提醒对照源稿，后者同一开头合并一次提醒。纯源图文段按自身图文开头呈现，未输出的配置不以正文错误拦截；混有普通视频时仍核实际会输出的段。合法源字按原文字边界保留，未命中不代表整个正文无工作说明。

## 当前图片与声音分流在生成时复用

新栏目契约的全局场景沿用现有终查“无人物码”规则，prepare在真实姓名/别名投影后、返回前拒绝当前人物、动物及临时代号；direct compose在最终头部投影处复用同一有限谓词，终查原位置不删除。即使“某人的住处”只表达所有权，投影为人物码仍违反当前契约，应由作者据源改成足够明确的环境描述，不自动删名或增人。“站立式落地灯”等环境用语、Scene/Prop及场级约束的原范围保留，不新增中文站位解析或动作禁词。原铭牌、消息及邮箱沿既有literal_parts分界；受保护的人名或Image样原字不是人物引用，串外真实人物仍拒，普通引号和不闭合原文不能绕过。无project与旧契约的低层预览维持原边界。

正式writer-context和run(plan)按当前project_path.parent调用既有validate_codes，再核输入appearances；源文件/索引/原plan指纹保护仍优先，context继续可读。码表零当前图且无实际bindings的共用不适用边界见代号主项，非空/错误绑定不豁免。缺真实图/Audio或素材未采用本身不阻文字。

正式prepare_shot另传当前resources，与batch/project共同核可信输入分类；资源请求错误不能把已核分类降成未知。仅明确反复且实际visible者要求本镜本人图/pending绑定；仅当前speech实际选择的真单段route核原description_only/不得sample判据。compose在实际可见/声主选择点与最终validator复用同一有限谓词，不把整套最终人审塞进构造，也不对新pending结果重跑输入审批。prepare省resources、无盘点等低层兼容预览仍保留原范围，不能声称完成这些正式准入；未用路由、只声不入画、未知分类不被自动改写或图像化。



## 首输入与真实构造尝试

CJ历史首次资源缺失只能事后重构，不能追认为原时间留存。后续作者用现有compose-attempt实读read_task恢复后三容器、project.sources所有角色及plan并存原字节/路径/摘要；同路径多角色保留归属，不同路径同名不覆盖。畸形project/缺来源保可读原件与捕获错误，仍执行原CLI；CLI真实exit与stdout/stderr不被快照错误替代，启动失败exit=null。候选exit0时另存实际字节，输入不完整或前后变化仍拒推进并保exit0事实。仅单作者无并发写入前提，不保证原子/ABA；不遍历Audio或图片实物。

本轮新增只接compose/context尝试；prepare_window/prepare_shot的raw/前态/原异常、首次实际HTML仍须由各自现有调用位置留存，不能靠compose报告冒已覆盖。实际首HTML可复用archive_file独占保存，后版不覆盖首版。检查56/呈现21，元数据49；原失败与待核保持，不安装、不重签内容或宣告稳定。

## 生成窗口的动作历史与重演复查

正式`/2`窗口与单镜准备从`action_history_from_plan(plan, scene_index, event_index)`重建真实已采纳前缀，传`action_history`给prepare_shot/prepare_window。同集换event、scene、reset或生成段不清历史；旧/1新集清零，新/2同场跨集保留实际前缀。有源回忆/省时仍核源事实，不用reset豁免重演。窗口指纹及next携带历史；采纳及恢复再从同一plan前缀重建比对，拒绝旧暂存配新前缀。旧省参低层调用仍只是局部结构预览，不能冒完整新流程。

`advance_action_history`与正式compose共查已声明阶段；completed后无明确重启依据的start/ongoing提前拒绝。再次声明completed可只是在确认结果，不自动当重做；填了restart_basis或换了动作ID也不证明语义合理。沿现有账本action/space_state/sound_rhythm读源触发、主体、对象、事件、阶段和画面全过程，不新增动作表或相似度门禁。

必核反例：开门完成→隔一静默镜又开门；同物换ID再拿起；转身完成→反打重新转身；每条VO都重复看照片/抬头/叹气；changes为空但picture重演；改同义词或小数秒数掩盖重复。合法持续持物/注视、未走完的移动、源中第二次敲门、明确放下后再拿、当前取景的必要结果说明不误拦。三镜等长仍看用途与负荷，不能自动判错或改小数洗过。

新`/2`预览绑定源输入及最终镜链/段界/时长/环境，排除continuations本身，避免填判断造成循环。改变原句、镜链或时长先重预览，再逐段重核真实前段和所引尾帧；旧段ID仍存在不代表旧判断继续适用。判断与正文/HTML仍同源，不另填第二份。


修订84：正式/2生成前从accepted_prefix_from_plan读取真实采纳前缀（新/2含同场跨集，旧/1按原同集行为）（含无阶段的画面与声片），与action_history共同传入prepare/window；窗口指纹绑定此前实际内容，恢复从plan重建，跨事件不清。写raw前读前缀和当前源触发，写后读完整view，不以阶段记录或关键字证明不重演。声句完成后另核实际镜尾余量，整镜动作预算不冒后过程预算；单轴摄影不接受明确斜向/双轴相机路径。提醒不是通过，原句、原动作与实际九栏仍独审。

### 音效与鼓点同读真实前缀
prepare的sound_context带当前声场/sfx、上一镜和最近明确音效；完整历史仍用既有accepted_prefix，正式window、commit与恢复都从当前plan构建，不填新声音表。最近音效可能已结束，须读中间镜；合法持续/余尾/再次触发不按同词拦。写词时按[音效主项](sound-effects.md)主动设计并落实到本镜raw.sfx，不能用候选列表代替实际声音。

已有完整细镜稿可用`segment-plan --project <副本project.json> --report <新文件>`生成不写入任务的分段候选。它保完整源句/动作、真实摄影链与一次性人物的段范围，择少段/少可避免短段/少移原边界；不改镜长。改段后旧尾帧判断和相关审稿撤回，先核真实前段末态与新开镜，再写延续，不自动通过。新写仍走当前/2预览与compose。

原生组装对多范围或源文字本身形似范围的头部，自动保存内部`header_context`：逐镜的constraints/global_scene/sound真实值及当前镜链绑定，不新增栏目或要求作者填表。重排先核镜序和实际内容绑定、逐镜数及三字段能否精确重现当前头部，再按新镜号范围生成；源内“镜XX”等原字不解析、空声场不猜回填，A→B→A保留。纯design_review变化不影响该来源绑定；镜头内容、顺序或头部改变使旧来源失效。候选重建自己的绑定，不能搬旧签名。旧稿普通单值照常支持；已经聚合但无可靠来源时返回HEADER_CONTEXT_REQUIRED，来源损坏或与当前内容不符返回HEADER_CONTEXT_STALE，须回到可追溯原计划重新构造，不手抄源码表或猜拆自由文本。段界未变时保持原稿逐字不动，这不构成内容通过。
# 修订89准备提醒：新栏目且原声型已知时，原sound_context.mouth_findings同屏显示普通终查的有限VO/OS口部风险/自然核源；未知源型为null，非VO/OS为[]。这是只读准备视图，不是新增必填字段或审稿签署。实际声片、Audio、画面、可见性与原字保留；不能以提醒出现/缺席冒源事实或内容通过。


修订92：默认context/compose调用收敛为现有attempt_evidence.run_attempt（含context=True的带plan只读预览），执行前捕获恢复后的原输入、后核未变；旧原生API成功不代表捕获。音色默认prepare_route/下一调用commit_route与实际read_task配合，pending不证明实读或采用。空间同屏并读当前摄影与人物起末目线；明确主体前侧且所望目标在背景只给有限warning，不能泛词硬判。窄内部范围词“本fixture”等按共享正文边界拒绝，源内受保护字面及普通灯具fixture保留。实际用法唯一见write-plan，不另填表。

### 修订94：集号不重置物理世界

新`/2`同场跨集复用实际末态、摄影与动作历史，现有scene.reset=false时initial_state须等于真实current；改变身体/持物/照护职责先写有源动作与真实changes。独立首场自然开篇；明确换场、省时或回忆仍使用原scene.reset=true与具体transition，不靠集名自动完成。显式reset前后仍须对照源：原来的护理、支撑、持枪或守线由谁持续、谁先接稳、谁才能离手/换位，按真实双手和路径设计；不凭“已处理”或一个身份码补第三人。源允许的普通制作调度与原文明确事实分开记录，缺实图不反向否决已成立文字方案。

跨段修正按实际前末→本首→下一镜/下一段推进，跨集边界仍进原continuity账本；原局部邻域失效继续复用，不扩相邻邻域到全剧。混合回忆按逐镜实际environment/源场划层，返回现在恢复该时间层此前实际末态，不按整段ID排除。动作前缀保留原scene_id与source_ids供区分触发，历史不是当前人物状态，也不是自动语义通过。旧`/1`的构造仍保持原自动新集开篇行为，不能悄迁移旧稿。


修订94：逐镜 prepare 的准备view中，projection_basis携带实际起末态、visibility和画面，与保持纯摄影数据的camera_context并列。身体左右、画面左右、当前朝向和机位必须对应同一矩形。正面/半侧不能机械替换左右词；静态 state 连续不代表摄影正确。护理交接后，腰上或肩部镜中真实按压手仍可只露手袖；紧脸裁切可排除接触点。独审对实际画面和原稿判断，不由词表或该上下文自动放行。

修订95生成复查：spatial_execution_context同时列可见及已在真实前态中的画外主体目线，owner_visible只说明本人是否入画。名字歧义及未登记简称不自动配人，目标移动或坐跪阶段变化时实核旧目线指向。sound_context的audio_reference_attention只定位当前未绑定Audio，后续同段定义仍按最终检查；不能据提示自动删源发声、编台词、申请样本或强加缺音频阻塞。context.intake.adopted_design_attention来自真实既有登记与当前镜头字段比较；只是差异入口。仅在当前源、实际正文和独审证据明确后采纳对应设计字段，未审及未受影响结论分别保留原状态，根签署不自动续签。
