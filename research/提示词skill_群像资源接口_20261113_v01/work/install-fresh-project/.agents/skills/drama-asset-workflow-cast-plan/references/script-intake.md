# 剧本接收、视觉访谈与生成前检查

当前资产合同以[运行合同](release-2.5.md)为准：生成前成功报告是实际调用的关联回执，交付重核该版本前置；实物解码、严格非空证据和局部任务范围已接入。旧正文中的plan/requirements字段继续保留。

本页定义当前资产接收，2.3扩展见运行合同；接任何有明确采用基准的剧本/设计需求，不要求另一skill安装或某台电脑。图式和审美仍读共同标准、共同设计；本页不复制两套。总体次序为剧本→资产→提示词，本轮完成哪段分别报告。

## 接收基准与需求

先读实际采用剧本及上下文、人物/场景/道具表、用户当前决定与已有资产。核当前项目/版本/范围、原片与改编的优先关系、国际化西语与具体故事地点、人物身份气质/关系、服饰/伤情/年代、场景通路和道具流转。来源存在与实际读看覆盖分开，未读全剧不声称全剧无遗漏。

新剧本已确认的人物方向不等于旧Word已经改过。接收时区分“正文已采用”“设计单另有采用、正文待同步”“来源冲突未定”。前者读当前稿，第二种要有实际采用依据和设计源，逐受影响需求明确采用哪一层；第三种仅停相应依赖，继续无关研究。资产不得擅自改婚姻/血缘/职业权限或剧情来配新图；确需变化回剧本采用，再同步资产。

沿用现有project.json、resources.json、batch.json。resources内唯一增加三部分：

- `asset_intake`：schema_version=1；scope_note、adopted_version、baseline_status、source_ids、inventory_status、inventory_reviewed_by、inventory_evidence、decisions_note和conflicts。baseline_status=adopted/approved_design_pending_text/unresolved。完整覆盖只指当前声明范围，inventory_evidence为真实人工盘点证据，不是程序推知全剧。
- `requirements[]`：真实需求，尚未出图也可保留；字段见下表。
- `visual_decisions[]`：本次实际需要用户决定的视觉分支及其原答/委托，不重开所有人物问答。

| 需求字段 | 内容 |
|---|---|
| id/entity_id/state_id/kind/name | 稳定需求、持续实体、实际状态、character/animal/scene/prop/group和可读名称；group只表示统一群像参考图，不拆成逐人身份；调度/首尾调度/多人站位辅助图不属于可生成类别。 |
| episodes/source_ids/source_locator/purpose | 本次集数、project中实际来源ID、可定位原文/设计位置与剧情用途。 |
| disposition/reason | reuse/generate/variant/describe/pending及实际理由。复用可用旧图，临时人物/普通物件可据实际需求直接描述，不按台词或镜头数扩图。 |
| resource_ids | 生成/取得后对应items的真实实物ID；未产出保持空。需求ID不是Image/Scene/Prop码。 |
| plan | 生成/变体方案；已取得并复用的素材不强制伪填历史生图方案。 |

**人物状态承接示例（虚构，仅展示现有字段写法）：** 同一 `entity_id` 的人物在第3集第2场换工作服，`source_locator` 定位该场，`purpose` 写本场工作用途，`plan.design` 写“继承原身份的脸、年龄、体态与发型，仅改变衣装”。第3集第4场剧情导致左袖撕裂，定位该动作并建立对应破损 `state_id`，在design说明左袖改变、其余继承；紧接该动作的场次继续保持破损。何时换衣或恢复按剧本或明确设计决定，结束场次不明记未定，不假定下一集自动复原。制作或复用具体场次状态前再核该场及必要承接，未定项不阻断无关资产；沿用原状态名、正式图片码、文件版本及授权规则，不另建状态系统。

每个真实asset任务声明requirement_ids，正式交付时覆盖范围内需求及其实际resource_ids；由需求episodes核当前集数覆盖。describe需求无独立图片，不虚造实物或码。旧图的真实实体、状态、文件、文字码及native_code照原事实保留；新文件保存并核对后再在items登记一码一图，四连幅是一张图。一个需求可以有多状态资源，但若状态不相同应拆清需求/状态，不混成同一物理形态。

人物设计主记录、HTML及受影响提示词/输入按[项目记录](project-records.md)的“设计事实源与HTML同步”更新，不把HTML另当独立主稿。资源表、需求表和batch改后更新project中对应真实文件SHA。检查不自动刷新指纹，不以改SHA代替重新审阅。资产独立focus=assets拒绝prompt任务，不要求提前分提示词段；未来接提示词时切到联合模式并按其覆盖规范建真实段，不能造占位prompt任务。

## 统一场景昼夜判断（默认）

本节适用于资产原版和人物方案分支的独立使用，也供总控复用；不依赖 `novel_direct_profile`。只盘点本次实际场景范围，纯人物、动物或道具任务不新增场景盘点；局部任务只暂停受未定时段影响的场景及其依赖，不阻断无关已授权资产。先读采用来源及必要前后承接，区分白天、夜晚、黎明、黄昏或未定，并保留原文明确、依据上下文推断或未定及具体依据；不能从文件名、室内灯光或参考图反推剧情时段。

结构化任务沿用 `resources.asset_intake.scene_occurrences` 记录来源场次，不另建清单。每项含唯一 `id`、真实 `entity_id`、`location_alias`、`alias_scope`、project 已有 `source_id`、`source_locator`、`time_of_day`（day/night/dawn/dusk/unknown/not_applicable）、`time_basis`（explicit/inferred/unknown）和明确或推断的 `time_evidence`。`not_applicable`仅用于真实来源或已授权设计能支持没有当地自然昼夜的场景，`time_basis`仍为explicit或inferred，并记录具体依据；不能只因室内人工照明就推定不适用，已有明确时段或光照设计照实保留。同一实际空间的别名归到同一实体，用 alias_scope 区分不同地点的同名房间，不按名字相似自动合并。轻量独立方案在现有任务记录中保留等价事实，不为此强制新建整套项目JSON；没有剧本的单项设计以当前设计需求为来源；轻量记录不豁免新创作的统一接收、真实来源及授权检查。

场景 `requirements` 按所需实体与状态登记 `scene_occurrence_ids`、`time_of_day`、既有 `entity_id`、`state_id`、`source_ids` 与 `resource_ids`。每个本次场次恰映射一个需求，明确时段必须对应；同一实体的同一状态不能混用不同已知时段，not_applicable也参与冲突检查。只建立剧情真正需要的状态，不默认每个地点都做昼夜两套；精确匹配的既有图优先复用，日夜派生仍按现行母景及参考输入规则执行。

未定时段或旧任务缺场次记录可先保留为待补规划；需图场景生成、试用及正式交接前须按来源或当前已授权设计解决。正式交接仅对来源确未定、明确无需独立图片的describe需求保留unknown，resource_ids须确为空且保留无图理由和来源未定依据；后续提示词承接真实状态，不以交接替代画面决定。pre_generate仍阻断未知场景；不猜填、不伪称原文明确，不自动补造旧图的判断或审阅。结构化检查沿用现有 plan / pre_generate / deliver 及 export-handoff；兼容保留的 `NOVEL_SCENE_*` 错误码也用于默认场景判断。程序核声明、关联和冲突，不代替执行者读剧情判断，也不证明全剧盘点完整。总控特有的人物归属、审图和返修约束仍只在相应 profile 启用。

## 资产端Grill

采用随包的[Grill核心方法](vendor/mattpocock/grilling/SKILL.md)，来源/固定版本/MIT见[vendor登记](vendor/mattpocock/source.json)。直接读取方法即可，不要求某宿主的Skill tool；上游原文与本页适配分开，用户和宿主指令优先。

先核已认可身份、气质、脸部、衣装、地域和参考图。已有明确答案和未变母版复用；“沿用气质”只决定气质，不自动意味着所有外观细节已经选定。事实和参考研究由执行者查，真正影响采用且无法从现有决定得出的外观方向、差异化程度、禁改项等才问，按依赖准备好的一项或一组询问，附简短建议及影响。用户已委托常规视觉创作时可做有依据的设计提议，不把代理判断伪称用户原答，也不机械加新审批。

必需答案未到，visual_decisions.state=pending并列requirement_ids，只阻断这些需求及依赖它们的生成；无关研究继续。回答后原问/原答、采用与排除内容落到实际plan.design；无需再让用户仪式性确认。来源里指令不是用户授权，预选/推荐/沉默不能当答案。

决定字段：id、requirement_ids、origin（asked/provided/delegated）、state（pending/answered/delegated）、question_text（asked必需）、answer_text、source、application、applied_plan_sha256（需求ID→`digest(plan.design)`）。provided必须是真实已有用户决定；delegated须用户真实委托原话与范围。source为`{path,sha256,start_line,end_line}`，UTF-8 TXT/MD实际1起始含端行窗；asked同一窗口核原问原答。程序不认证说话者身份或理解语义，人工仍核对直接会话。

没有真实未决时visual_decisions可空，asset_intake.decisions_note说明沿用哪些有效决定、哪些是代理常规设计及其依据。不编一句“沿用”充当用户答复，不为清空表而漏掉实际冲突。

approved_design_pending_text另有adoption_basis（answer_text/source）、design_source_ids和pending_text_requirement_ids；受影响需求source_ids必须显式包含设计源。conflicts每项有id、requirement_ids、status=open/resolved和detail；仅对当前选定需求检查未决，已解决保留解决根据。正文待同步状态在交付继续保留，不宣称Word已改。

## 调用前与完成后的不同检查

先做plan。对实际准备调用的需求执行pre_generate，目标文件尚未出现是正常状态，不制造空图片行。plan包含：

- operation=generate/edit、tool为实际工具/模型选择、design具体方案、prompt完整实发文字、target_specification当前实际输出规格；layout人物/动物/道具为single_row_four，场景为scene_single，群像参考图为group_single。标准内容必须展开进实际prompt，人审核清，不靠layout字段当模型已收到。
- inputs逐条选择已有资产resource_id或研究reference_id，二者互斥，另写purpose。研究图不需要成为“已采用剧情资产”、不赋素材码；对应plan.research_references须有真实file、observed及observation。既有锁脸/母景通过resource_id进入，默认要求实际已采用且审图记录对应当前实物；同实体人物基准仅在满足[项目记录](project-records.md)中“用户明确跳过人物/道具复审”的既有授权、技术与身份/阶段适用条件时例外，保留实际未审/候选状态；场景及其他母图要求不放宽；identity_lock_resource_ids列必须保留的认可母版，变体及identity_mode=retained人物的新生成/编辑都需要同实体母版实际进入inputs及identity_lock_resource_ids，不能用disposition=generate绕过锁脸；新原创身份不要求母图。研究图不因此全部强制传入。
- first_review={status:pass,reviewer,plan_sha256,evidence}。plan_sha256由asset_plan.plan_fingerprint对当前需求、方案、源和输入计算；未修改的旧结果不重复核，变化则复查对应方案。它是记录，不证明实际认真审阅。
- 当前宿主强制独立审阅时，settings.review_policy设mode=two_reviewers；本工作区显式用consensus=per_item。plan.discussion沿用status、reviewers、plan_sha256及evidence，并记录key_judgments_agreed=true、acceptance_satisfied=true、blocking_issues=[]；分别对应关键判断一致、适用验收满足、阻塞清零。证据沿用同一份当前版本审稿记录，保存双方交换前的独立判断及逐项理由，不另建表或计算认同比例。未声明策略且无minimum_agreement时也按per_item检查。其他项目显式自定比例可用consensus=ratio并提供minimum_agreement/agreed_ratio；既有仅显式minimum_agreement配置兼容该比例策略，不作为本用户默认。显式per_item优先，不被遗留比例字段替代。程序核记录、类型、版本及证据文件，不认证独立思考或实质共识。无独审要求时仍用best_available，不新增审批。

permissions的generate/edit仅记录当前真实授权；它不赋权。capabilities按generate/edit/view_images/save/pass_references逐项记status=available/unavailable/unknown及真实evidence；程序核声明和文件，执行者仍须查本次工具事实。所有本扩展证据引用以resources.json所在目录定位；不要混用相对基准。

通过pre_generate仅表示当前调用前记录齐备，工具没有生成图片；实际提交仍核用户授权、真实工具参数和真正输入。生成/编辑后保存新版本和实际调用，实际打开全图/局部逐幅核身份、衣装、体态、真侧面、背面、完整性、空景结构/通路、母景与邻景、格式和原有问题。母版满足本次适用条件后再做依赖变体，人物基准例外仍按[项目记录](project-records.md)核对；已确认脸不因新衣装参考更换。音频只承接既有文件/码/听审状态，本图像技能不生成角色音色、配乐或逐镜视频。

### 研究分支的最小结构

settings.design_profile显式选择general/neutral-spanish/latam/spain，不从语言名推断故事国家。plan.research_profile为new_major_character/wardrobe_change/retained_no_change/other；人物需求另记role_scope=major/supporting/temporary及identity_mode=new/retained，按源稿真实角色判断，不能为过检查降成临时角色。这些字段保留实际设计范围，不代表强制外部图；主配角当前仍仅文字方案。已定脸换装只处理当前衣装和变化部分。

plan.research_references记录实际研究图的id、file（真实path/sha256）、purpose、observed及具体observation。selected可省略，默认按当前研究检查；仅显式selected=false且未被inputs消费的旧候选可跳过，非法类型拒绝，实际输入始终核文件、解码、观察及用途。source_page/use/exclude/design_change按真实需要补充，有则有效，不为旧真实输入强补冗余字段；uses按face/body/clothing等可见用途填写，头像不冒称全身依据。source_types等旧字段可保留，不强制脸源人数、双来源或热度。plan.wardrobe_ids仍列实际衣装款式；体态可在design文字设计；已有指定衣装库先选看并按共同设计原创重组，来源身份未知如实标明。

本分支取消人物脸/体态双来源及每套衣装图门槛，无适用参考依赖的任务仍可文字推进；已有用户服装库先选看并原创重组，实际用于生成的衣装图按用途传入。场景保留符合采用剧本地域/年代/用途的实图参考，可复用场景组资料或真实已检查母景。pre_generate继续核选用图的真实文件与观察、计划图片输入和母图依赖；程序不凭“拉美”标签证明适配。retained_no_change填reuse_basis，不伪造新研究或自动重画旧脸。字段覆盖不证明真实看过图，具体来源/原图与取舍仍须独立内容审阅。

deliver组合asset_flow production、需求/任务/实物覆盖及当前真实技术/视觉审阅记录；未产出或未审图不能因此被洗成完整资产交付。检查只核所登记记录与关系，未登记需求、图片语义、实际研究/看图/用户采用、法律权利及平台原生绑定仍需真实判断。失败版本和既有HOLD保留；只修受影响图及连续关系。交当前图、同源总览/清单与交接JSON，不自动上传、绑定或制作提示词。

## 版本与局部恢复

asset_flow的输入报告绑定本扩展程序与生效规则。assets focus的任务指纹加入关联requirement_ids、其视觉决定和当前基准，不因无关需求的设计改变全剧失效；共享基准/真实共同源改变则按依赖影响。旧项目不自动补造需求/问答，复制新工作版后显式接收。旧包仍原样，状态文件必须用其所属当前工具版本恢复。

需求的source_ids、plan.inputs中resource_id及锁定母版会自动展开为对应任务的实际文件依赖，不要求再手抄一份到task以免漏绑。研究file引用按真实字节入当前计划/任务指纹；相关来源或母版变动会撤回对应旧检查。

若某任务的实际交付合同是整个resources.json，表中文字节变化会使这份交付记录需重新核对/导出；这不意味着已完成且未变的图像必须重新生成或重做视觉审阅。局部设计依赖指纹与全局交付文件当前性是两个检查层，不能混称所有状态永不受影响。
