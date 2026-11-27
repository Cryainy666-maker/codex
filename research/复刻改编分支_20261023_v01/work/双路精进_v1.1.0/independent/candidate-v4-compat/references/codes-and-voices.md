# 先设计图片代号，再按段盘点与设计人物音色

此主项落实用户固定流程。输入先有本项目实际资产与采用剧本，不能在看见资产前先写提示词，再把不相符的图片硬套进去。只处理当前项目；已有采用关系、当前用户纠正与实际采用结果一并核，职业、制服、相似名字不是合并人物的依据。

## 1. 第一个产物：图片到代号的对应

init收到剧本、names、资产、当前决定后，在resources.code_design建立pending草表，逐图列resource_id、entity_id、state_id、version、kind、code、file、selection、origin。已有合法码原样保留；未编码图片提出Image1001起、场景Scene2001起、道具Prop3001起的空闲码，避开本表已占码。代码范围只是新项目未指定时的候选，不覆盖用户既定码。

未编码图片可在prompt-assets/1中省略code或置null，其他实体、状态、版本及文件事实仍须显式。设计码覆盖在本地视图，原始交接行只读；不为加码重命名、移动、替换或生成素材。音频仍以明确实际Audio引用或独立声音路由处理，不能将图片码借给声音。

执行者实际对照每张图片、文件及剧本身份后，补code_design.status=reviewed、reviewer、具体basis；subject_sha256与当前输入一致，bindings完整且对应。模板/程序不会替人完成这次查看，也不把reviewed等同采用或原生绑定。实体认不清、已生成独立人物原结果缺失时登记identity_conflicts，不凭“柜台地勤”等职业词归入主角。

已有多种造型分别保留实体与状态：同人不同图可以各有码，同一码不能漂成另一人物；同一实际文件不能静默换身份。当前人答/采用结果与旧标签冲突时，先记录冲突及受影响段，取得真实来源后联动图、声音、正文与对应表。没有真实结果的冲突保持待核。

## 2. 按生成段盘点人物，不能按集判断

在写完整镜头正文前先设计必要分段和人物出现清单。batch.appearances记录当前全采用范围：status、reviewer、basis、coverage、subject_sha256、entities。每条entities有entity_id、segments、具体basis。coverage只有经过全采用剧本及可用来源核对后才能写full_adopted_script；范围不全写unresolved，不能自称单段人物。程序从visible_ids、visibility.offscreen_ids及实际发声者交叉核当前段集合；文本索引与人工依据不能自证已理解全剧。

“只出现一段”包括该段内多镜，**同一集跨两段就是反复人物**。部分集交接须在盘点中保留全采用范围的其他出现段；不能因本次只制作一个段就把反复人物降为临时人物。分段、可见集合或说话分配改变后，旧盘点失效并重核音色和图需求。

- 只出现一段的人物：不新建独立图片资产，不放入pending_images申请补图；names中的direct_description用“imageA 具体外观”登记本段文字形象。段首定义后，在本段后续镜头仅用imageA等代号。多人分别imageA/imageB，同段不两义，不借正式Image/Audio数字码。已有真实采用图片可直接复用，本条不授权删除、重编号或重生旧资产。
- 反复人物：采用本项目图片码及对应服态；缺真实图时明确待补，不能把临时文字描述冒作已有形象。后续镜头复用当前码，不重复人物外观长描述。复现为新造型时明确选用，不能按集号猜状态。
- 单段人物声音只描述声色，voice_routes.state=described、code=null、resource_id=null；没有个人Audio空号、独立样本申请或假MP3。
- names.role=series_narrator只用于来源已明确的全剧稳定旁白声轨，即使本次摘录仅一段也保留稳定声音设计；不能自动把任何VO人物都判为全剧旁白。

“本次新建”按当前采用资产交接中的资源身份区分，不能凭上游历史local_creation标记判断。来源中既有采用图片即使带此标记仍可复用；本任务新增、未在来源中的单段人物独立图，无论是否填写该标记都阻断。上游行继续逐项保护，不能靠冒用已有资源ID绕过新建检查。

## 3. 反复人物的音色设计

voice_routes.design：mode=sample_prompt、description=具体音色与语言/口音/年龄质感、target_seconds=4.0、sample_lines为2或3句短示例、timing_status=estimated_unverified。样本台词由执行者按本项目语言设计，不复制另一部剧的人名或句子，不修改采用剧本对白。示例服务声色识别，不承担完整剧情。

例如声色“西语女声中音，微哑、清楚、克制”，示例为“Hola. / Soy yo. / Escucha.”。正常语速，总长约4秒；不为塞下长句强行赶速。程序核目标3.5—4秒及2—3个非空短句，明显过长阻断，临界长度提示实际试听；文字长度不能证明真实时长、口音或听感。voices的description与design.description必须一致，避免写作声线与样本设计分叉。

voice_prompt由同一description/target/sample_lines编译，1.6.7-a在唯一HTML的《人物音色设计》入口提供可复制提示词，内部JSON与审查资料归工作区；旧任务保持旧HTML/TXT/JSON出口。设计稿不证明已经生成该录音；真实样本另有资源、时长测量与本人听审，保留pending/available原状态。已有采用短样本可复用，不为本设计擅自重生；设计示例也不冒充旧样本实际说过的词。

反复人物即使暂用described作文字预览，也仍是本人样本待补，不能凭完整design绕过pre_generate。实际生成前必须available并具备同实体实物、采用和当前声音检查；单段人物才允许只靠自然声色进入生成条件的记录检查。

单段人物design可省略，或仅`{mode:"description_only",description:"中低音，短促清楚"}`，不得填target_seconds或sample_lines。其自然声色出现在段首声音对应和该发声位置，明确无独立文件。

## 4. 段首定义一次，视觉正文用代号

段首角色/场景/道具/音频逐项“采用名称=代号”，临时人物为“通名=imageA 外观”。正文的全局场景、延续状态、转场、镜头、运镜、场景与站位（旧任务站位）、画面、镜末状态、状态用途和音效中的人物/参考，用本段已定义码。编译器根据本镜选用及明确关系参考替换全名，保护重音、复合名和相似名；已经“姓名+本人的码”转为单一代号，不重复“姓名 代号”。一个人同时用多个状态，裸姓名有歧义时必须明确具体码，不任取一张。

声音位用“真实姓名 Audio码”或“真实姓名 voiceA（音色描述）”，姓名取段首定义、只出现一次；内部speaker仍是采用剧本的真实身份。**源对白、旁白原句中的姓名逐字保留**，不能因“只用代号”改掉人物真的说出口的词。voiceA仅为本段发声对应，不是独立Audio资产或平台绑定。视觉正文不出现的纯旁白无需图片。

同一个发声身份不因切到听者、情绪强弱或说话意图变化而换voice/Audio码；逐句怎样说写当前speech.performance，不重设计稳定声色。局部手/肩入镜不等于能看到口型。visibility.mouth_visible_ids可明确当前能看见嘴部的人；局部入镜默认不对口型，不能为配口型强制露脸。

同显示名的不同实体不能按名字自动合并。字段中只有裸姓名且可能指向两人/两状态时阻断，改为各自明确代号；自动生成的可见集合和口型对象按entity_id解析。已离场或其他段人物若没有本段定义，不能把裸姓名留在视觉字段蒙混通过；纯历史解释放内部purpose，必要关系另登记本段参考。此条不要求把画外或历史人物塞进画面。

新设计示例每项是一句单行短句，不含换行/控制符（含C0、DEL、C1、NEL及Unicode行/段分隔符）、工作路径、无依据绑定宣称或正向配乐安排；实际音色提示词用清晰引号隔离示例并声明仅朗读引号内文字。样例是新设计字段，不能无条件冒作采用剧本原句而跳过检查；采用剧本原句的原有保护不变。

code_design与appearances的subject_sha256为十六进制摘要，大小写等价，错误字节或实际变版仍使旧证据失效。

## 5. 实际操作与待核

命令均只生成pending模板，拒绝覆盖，不自动更新任务的审核/采用状态：

```text
python scripts/prompt_workflow.py code-template --project 任务/project.json --out 任务/work/图片代号待核_v01.json
python scripts/prompt_workflow.py appearance-template --project 任务/project.json --out 任务/work/按段盘点待核_v01.json
python scripts/prompt_workflow.py voice-template --project 任务/project.json --out 任务/work/人物音色待设计_v01.json
```

code_design先实际复核，appearance-template才可用；按段盘点实际复核并覆盖完整来源后，voice-template才可用。执行者填好短示例和声色再写/完善镜头，不能把空模板算完成。init对没有已采用样本的身份仅建unclassified路由，code=null，不预留个人Audio。单段按盘点切到description_only，反复人物才提出空闲Audio码和样本设计；未分流不得build。

identity_conflicts每项id/reason/status及受影响段、实体与证据。未解决时draft可保留明确警告的文本预览，delivery/pre_generate均阻断；resolved须具体resolution和当前evidence文件。程序核记录，不认证凭空写出的证据是真实采用。缺图、缺本人声音、缺尾帧、身份待接回、未听审与原生绑定分别列出，不用一个“通过”吞掉未决。
