# 开工与只读交接

三份任务JSON：project记录来源/范围/采用/配置；resources记录实际素材和独立voice_routes；batch记录采用内容索引、创作镜头、读取和检查。安装目录不写任务。

## 接受什么

采用剧本支持当前上游同源结构稿：最外层episodes数组（可直接数组），每集`episode/scenes`，每场`id/heading_es/beats`，beat有`type/speaker/es`（非西语可用text）。type为action、dialogue、offscreen、vo、os；无声动作不当台词。程序从该结构保留全部原句、发声者和声型，不从散文猜谁在说话。

上游Word/TXT/其他结构先由执行者实际阅读，按同一结构建立规范化JSON；保留原文件、具体段落/场次定位和提取记录，并在首/二检逐条核原件覆盖。该JSON是已核采用稿的索引，不是自动新主稿；未经核实不可用自己的索引自证完整。脚本哈希只证明文件相同。原稿与已采用设计未同步时，明确本次基线；不能拿旧正文假称新设定已落实。

names.json为显式ID到条目：`{"ines":{"name":"Inés","voice":"中音略哑，清楚克制","forbidden_aliases":["伊内斯"]},"guard":{"name":"守卫","direct_description":"imageA 深灰制服短发青年","voice":"中低音，短促"}}`。ID与采用剧本speaker、素材entity_id严格对应，不按相似名猜。姓名/别名、图码、音码、平台原生ID分开。只有临时无图人物可direct_description；同段imageA不两义，跨段可复用。

资产输入二选一：

- 资产skill2.1导出的`drama-flow/1` handoff：保留project_id、mode、asset_intake/requirements、items及状态，内部路径按交接文件位置重定位；不要求资产端预造prompt段，不安装/运行资产skill。source_report不等于媒体或当前采用证明。
- 用户既有素材清单：`{"protocol":"prompt-assets/1","items":[...]}`，每项必须显式提供id/entity_id/state_id/kind/version/selection非空字符串；已有code保留，未编码图片的code可缺省/null，先走图片代号设计、usage数组、reviews对象和file字段（文件引用或保持原态的null），真实文件引用需path+sha256。状态与版本不可省略或由程序猜测。无素材可空数组，不冒已全部齐全。

items只放真实媒体（导入旧清单的未齐项保持原态，不洗成adopted）；预留声音在voice_routes，缺图需求在pending_images，不造空PNG/MP3。活动全表先扫一物一码和身份，后索引。既有文件名保留。HOLD/rejected/retained不作为可用活动素材；draft警告，pre_generate依赖实物/采用/当前技术+实图/听审。

### 一次性实体与后续再现

按生成段判断人物。单段多镜仍只出现一段，同集跨两段是反复人物；单段人物不新建独立资产，采用imageA等本段文字代号，声音仅描述，不申请个人样本。既有采用资产可复用，不删除/重编号。batch.appearances按全采用范围记录身份及出现段，未覆盖保留unresolved，不凭本次局部制作范围猜一次性。场景/道具按现有采用关系与具体复用需要核，不把人物单段规则机械扩大到所有资源。后来再次出现先更新盘点、代号和声色分流，重查受影响段；全协议见[代号与音色](codes-and-voices.md)。

## 命令

下列任务目录/源文件换实际路径。命令不会调用模型、生图/视频/声音或平台。

```text
python scripts/prompt_workflow.py init --out 新任务 --project-id 与资产项目一致的ID --script adopted.json --names names.json --assets 资产交接.json --decision 当前要求.txt
python scripts/prompt_workflow.py read --project 新任务/project.json --rule intake --excerpt "本文件实际读到的至少八字连续原文" --application "本次怎样落实"
python scripts/prompt_workflow.py sync --project 新任务/project.json
python scripts/prompt_workflow.py check --project 新任务/project.json --stage plan
python scripts/prompt_workflow.py check --project 新任务/project.json --stage draft
python scripts/prompt_workflow.py build --project 新任务/project.json --out 新任务/outputs/预览_v01
python scripts/prompt_workflow.py fingerprint --project 新任务/project.json
python scripts/prompt_workflow.py check --project 新任务/project.json --stage delivery --report 新任务/work/正式检查_v01.json
python scripts/prompt_workflow.py verify --project 新任务/project.json --out 新任务/outputs/预览_v01 --report 新任务/work/导出核验_v01.json
```

init只建真实源引用/原句索引和待填配置，不造采用、人答、镜头、阅读/审阅通过。填写project.adoption.version/basis（真实采用依据）、config语言/地域/画幅/固定开场；西语target_readers=[spain,latin-america]。固定开场真正不需要时需明确项目采用无开场，设fixed_opening="无固定开场"并在输出前核该项目决定；不能自己选一个旧剧开头。主默认时长改变须timing_override真实source/范围/理由，程序不认证该来源是人类授权。

人工写JSON后sync只更新resources/batch容器真实摘要，不更新来源、不刷审阅。source变化先核新来源/采用，再显式重新导入，旧索引不自动洗新。read只接受该route当前文件的连续原文和应用，错规则/旧字节/空应用拒绝。

## batch.segments与shots

每段字段：id（EP01_A）、episode（01）、label（A）、constraints（无特殊约束可省略或用空字符串，正文统一显示“无”；非字符串拒绝）、global_scene、sound（稳定语言/声线/必要环境）、boundary_reason、merge_alternative、continuation、shots。

A开篇continuation=`{use:false,reason:"开篇",state:"采用起态：右手握信封，面向门内"}`；同集非开篇段state固定为“人物起态由首镜衔接派生；本镜起始空间见站位，动作见画面。”；use=true另有from唯一前段ID、status=planned。真实adopted另需video/frame/adoption_evidence三个当前file-ref。planned的段首只写计划素材源/状态和切镜安排，人物承接输出至首镜衔接，不写“已采纳”；1.6.7-a只在延续画面判断显示唯一来源及“计划待落实”，不把计划尾帧放进文件码表；旧布局对应表保留原计划行。pre_generate在use=true时必须为adopted且三个file-ref当前，否则阻断。实际采用与平台原生绑定分开。

每镜：duration、purpose、size、motion、camera、angle_key、transition、framing、space、picture、sfx、visible_ids、resource_ids、action_ids、speech。size在中全景/中景/中近景/近景/特写/大特写；motion在程序MOTIONS列的物理族，旧格式camera写完整自然描述；1.6.6-a及1.6.7-a新栏目从结构化镜头/摄影数据编译术语与参数，具体接口以当前程序为准，angle_key仍描述真实机位构图而非任意轮换号码。无画内人物填empty_purpose（establishing/emotion/prop/transition）。

action_ids引用采用action单元；speech每项`{unit_id,start,end,window_start,window_end,voice_id,performance}`。start/end为Python Unicode字符区间[起,止)，源text只发这段；不另抄text/speaker/type避免漂移。performance是本片怎样说的简短具体自然语言，写法见[情绪与表达](emotion-expression.md)，不加新必填字段。window为本镜计划发声秒，不是样本位置，不能有重叠/越界。同句多镜区间连续拼回全文，同一生成段内的跨镜片段可以非完整句；生成段界必须在完整句后，不能漏/复读/改序。源句内有依据的停顿可在同段用batch.speech_pauses登记并人工核，停顿说明不能豁免跨生成段截句，解释文本不是自动真实性证明。

voices在init对无采用样本的身份设unclassified且code=null，不抢先预留Audio；按段盘点后反复人物才分配Audio文字码；单段人物必须改为described/code=null/resource_id=null。available必须对应实际audio资源同实体同码；pending无resource_id；described无code、自然description。一个人的同一实际样本可路由多种声型，多样本时明确选择，不自动借别人声音。新增实际音频作为新item加入本地表，原上游行只读。本技能先设计音色提示词及约4秒、两三句短示例，实际生成/转换另阶段；单段人物仅声色描述。

所有实际进入复制正文的制作字段统一核工作路径/内部文字、肯定配乐安排、已登记错名和无依据的绑定宣称，包括固定开场、段首、延续reason/state、逐镜六栏、speech.performance、实际使用的姓名/素材名/临时人物描述/自然声色。已采用speech原句不按制作指令扫描，不删改其文字；明确“不生成BGM/无背景音乐”等禁止指令合法。代号按字段的图/音角色分别核。

标签中明确“背景音乐渐强”等配乐安排同样拦截；正常采用名称仅含BGM术语且没有安排动作时，不把名称本身误当播放指令。“尚未原生绑定”“不声称音频已绑定”等否定说明与明确已绑定宣称分开；不会据文字宣称认证绑定。字符规则只检查确定性形式，复杂语义仍由人工核稿。

所有字段严格区分内部计划和复制正文：purpose/action_ids/字符区间/边界比较/来源/待补不进正文；只有影响生成的图声描述输出。

## 镜头连续性与审稿字段

每镜新增必填`continuity={"from":null,"mode":"opening","end_state":"Inés仍在门内，右手持纸，目光停在纸上。"}`；后镜from用真实`EP01_A/shot01`格式，跨段仍指向前段末镜，mode为continuous/ellipsis/scene_change；新集首镜才opening/from=null。end_state是简短生成指令，纳入正文扫描与指纹，不抄内部ID。

完整规范、六域审稿JSON协议和合法反打/换场边界只见[空间与连续性](continuity.md)。待审模板命令：`python scripts/prompt_workflow.py continuity-template --project 新任务/project.json --out 新任务/work/连续性待审_v01.json`。这是pending检查表，不能以命令成功替代实际审稿；审核完成后在batch.reviews.continuity登记当前证据。

单镜同时选同实体多份视觉素材时，填`state_usage={"本镜resource_id":"具体状态/参考用途"}`完整覆盖该组素材；只填本镜资源，空值/未选引用拒绝。用途实际输出在画面栏，纳入六域审稿；详情与临时代号隔离见连续性主项。单参考镜头无须重复填本字段。

## 1.2.0新任务必填

先复核resources.code_design，再建立batch.appearances及voice_routes.design，协议见[代号与音色](codes-and-voices.md)。每镜visibility={partial_ids:[],offscreen_ids:[]}，局部人物仍列visible_ids；mouth_visible_ids可明确露脸口型集合。context_resource_ids用于必须进入正文的画外/关系参考，段级与镜级同名；它与resource_ids共用依赖提取和导出，但不增加出镜者。手工历史解释留purpose等内部字段；A版由前末派生所必需的历史码由程序单列承接参考，不表示本镜在场，不可借它逃过实际出现段数重盘点。

可选state_facts只登记本镜必要的明确事实，不强迫每镜写坐标或全员表；结构和语义核法见空间主项。identity_conflicts用于真实身份/采用结果未接回，不能以其他同事或空文件顶替。

## 1.3.0新增输入与pending模板

保持先图片码表、段级盘点与音色的顺序。镜头阶段按[源事实与摄影链](source-boundaries-camera.md)接独立observations、当前camera_policy、photography和段界handoff；修既有计划另接protection_baseline和当前摄影授权。原1.2.0在新副本补齐并重读production路由；不迁移旧人答或沿用上校数值。

`python scripts/prompt_workflow.py production-template --project 任务/project.json --out 任务/work/源事实与摄影待核_v01.json`只输出pending政策和空可见集合观察模板，不从已有提示词抄成已看图，不改任务，拒绝覆盖。实际核源后再把独立事实文件以path/sha256接入sources.observations；摄影与handoff填入当前计划，原continuity-template仍用于当前六域审稿。

1.3.1迁移在新的任务副本中补每个非首段continuation.edit_plan。production-template输出editing空表，不反推首态或自动批准。已有1.3.0通过不自动成为新版本通过；重核必要前后镜、原声/时码、当前摄影授权和实际导出，不擅改生产稿。

当前粗分段可先batch.coarse_segments，再appearance-template/声音设计，细镜后差异核对；批量命令和唯一账本见[批量执行](batch-delivery.md)。

## 1.6.6-a栏目与采用接口

新任务默认使用`workflow_contract_version=1.6.7-a`；显式迁移到1.6.6-a或1.6.7-a均使用新栏目契约；已有1.5.*及1.6.0—1.6.5保持原格式。迁移先复制任务，保留旧事实及审阅，不只换版本号。每镜来源须指向本段已定义场景或明确照片/屏幕图片，冲突待核；段首定义来源全称及已核固定特征一次。新参数和构图只是候选时保留待审，不伪造reviewed。

站位身体起态留space；手物起态无损移picture开头；遮挡/前景/局部归framing或结构化镜头，镜末只保留下镜必需结果。镜头可用本段必要图片码说明主体与局部归属，视觉不写人名、声音保原身份。补丁接口与默认预览、备份/恢复见[批量执行](batch-delivery.md)；字段以当前实现为准，不能为通过猜造环境或具体摄影数值。
