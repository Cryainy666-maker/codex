# 检查、修正与恢复

`scripts/run-tests.ps1` 先读取已指定项目的工具配置，再在临时标准项目中运行全量提示词测试；临时配置、技能根与测试专用根一致，成功或失败后均恢复原环境与位置。此入口执行合成测试，不写回来源项目或替代专业审阅。

短镜复核优先登记在原 `review-ledger` 对应 `shot:段号/shot序号` 行的 `short_shot_review`，状态、理由、basis和真实证据仍按下文原标准；用原 `review-bind` 绑定，pending根不因此通过。局部返修后沿 `review-ledger --previous` 刷新：同内容记录可复用，时长、动作预算、真实动作阶段或源事实变化按原target失效；证据缺失或字节变化只撤下该短镜记录，未变目标的其他判断保留。正式检查重验账本、目标和证据的当前摘要；旧batch内逐镜记录仍兼容，已有无效记录不会被账本掩盖。作者plan不承载审核通过。

新英、西语推文VO另核[完整句目标](fast-narration.md#英西语推文vo的目标语速)：0.30—0.33秒/词含端点，实际check报告planned_narration_rate；超界/缺计划句窗在draft/delivery/pre_generate分别阻断为需修改/补计划。原粗词率不替代该目标，其他语言和对白保持。

实际draft/delivery/pre_generate报告提供 `planned_speech_chain_timing`，同源完整声句跨cut的异常沿原 `SPEECH_RATE_SUSPICIOUS` 给出具体targets；逐片单词无提醒不能绕过整句诊断。它仍是计划提醒，完整旁白自然语速和可懂度在原sound_rhythm实际审阅，真实效果须听审。delivery/pre_generate 对低于项目 `shot_min` 的镜头要求逐镜 `short_shot_review`，其中包含 `status=reviewed`、理由、`basis` 和真实证据文件；没有明确依据时阻断。draft/prepare 的历史短镜兼容行为保留。快推与镜头张力的数字及来源边界统一读[专业主项](fast-narration.md)。

新普通旁白快推与redesign采用 [快推、镜头张力与旁白主导](fast-narration.md)：先自然完整旁白，后镜头与段界；常用0.6—1秒、普通≤1.2秒、必要辨识最高1.5秒，单镜与真实摄影单元均核；两项25%、严格源转译、采样与旧任务分别按该主项。

新任务默认[音效决策子契约](sound-decisions.md)：draft/delivery/pre_generate独立读取同一quality根声音区，核场次覆盖、实际落镜、事件引用、当前摘要与独审问题。根几何pending不妨碍声音层单独验证；原全局生成/交付关口不变。review-bind默认预览，--yes才事务登记当前审阅文件，pending可登记、rootpass先内存验证。无标记旧任务不增新必填字段，仍须完成模型音效内容判断，但不得宣称已完成该程序子契约闭环；规则升级使旧证据陈旧时按实刷新。

从台本逐句核到具体镜头，再按镜号反查该镜的可见画面、声主和实际词句。按[首稿规则](first-draft.md#旁白逐句对应画面)查同集相邻镜及段界，核对补句或调整切点后的实际九栏旁白、对白与计划声窗。

阶段不同，必需条件不同：

候选/待补场景在文字阶段按真实引用、种类、代号、绑定与设计核查，不以“尚未采用”退回文字；局部栏目补丁预览同样区分。实际生成前仍核场景及其他媒体的真实采用、文件和审阅状态，不因文字构建成功补签采用。

- plan：当前来源/采用/配置/全表身份/读取回执；允许镜头尚未写，报告不是开拍许可。
- draft：再核覆盖、声句拼接、相邻摄影声明、时长/空镜、延续、代号角色及音色设计。按Audio引用可用，不查音频存在、实测时长或听审，不报音频待补；实际图片依赖保持原检查。
- delivery：draft加当前内容的first/second/general和适用独审证据、阻塞内容问题关闭，之后verify真实导出。与draft一样不探音频实物或列音频缺失警告；Audio归属、声主/声型及音色视频设计仍检查。pre_generate才核真实本人样本、按样本版本核实际时长及听审等媒体条件，不能把文字通过当媒体可用。
- pre_generate：针对正式剧情片段，delivery加实际依赖图/本人音频已采用、有当前技术/实图或听审证据，采用尾帧实物存在；use=true/status=planned尚未落实，一律阻断pre_generate。它不用于阻止先交音色视频提示词或生成音色样本；缺音频不算文字首稿失败。这里只检查记录，不执行视频，不验证平台模型/参数/容量或原生引用，实际调用另核。

## 人工检查不可省略

普通cut的transition缺值或为已知泛化占位时报TRANSITION_CONNECTION_REQUIRED；prepare仅提示待设计，compose不再自动回填正常切镜。固定与完整运动/光学摄影都核实际声明的同幅假cut，不能只改景别/视点/路径标签取得新单元；未知不冒同幅。真实接法、两端依据及同方向机位串的观看用途仍在现有quality与六域实读，不以非空文字、basis选项或程序绿灯代替。

转场/尾帧简化按[转场、尾帧与生成段](format.md#转场尾帧与生成段)核：换场不自动分段，不用尾帧仍接状态，合法continue不改cut；段首引用后仍可真切。新窄配置须类型/契约合法，旧缺省输出不默迁移；未知/缺项/过期/错误from不被检查或导出补false。实际复制正文须保必要开头与切点，HTML记录、折叠详情及总览同源，平台真实引用另验。

完整初稿后first先核守规再核源句/发声、叙事因果、取景用途、情绪、动作；不把准备阅读算first。修正后second重开实际正文、原剧本及采用图，核知情、表演、空间/手物、源声型、段界与最近声音；general交付前核范围/版本/各流程和实物/未完。没有视频/音轨不写实片/试听通过。

batch.reviews.first/second/general均需`status:pass, reviewer, subject_sha256, findings, evidence:{path,sha256}`，subject取fingerprint当前结果。证据写具体所读位置、对象、发现及实际范围；一段空话不是审阅。程序仅核记录存在/版本，不能认证人真看过或内容正确。

required独审：reviews.independent有subject_sha256、functions数组，每项id、reviewers两名、root_initial/buddy_initial/discussion三个真实file-ref、points数组（id/root/buddy/reason）、blocking_issues。points保留本功能冻结的关键判断点，不计算认同比例；每点双方均agree并给具体reason，且blocking_issues为空。当前阶段验收继续由既有六域、quality及first/second/general检查共同核。普通、不影响验收的偏好分歧留在discussion，由主模型说明取舍；不得把既有关键或未决判断点移出points来制造通过。初判先独立后交换的实际先后与判断实质由执行者核证，程序不证明心理独立。

外部没有宿主/用户强制且确实没有独审能力时才best_available：config同时host_or_user_requires_independent=false、independent_available=false、unavailability_reason真实，报告单方未独审，不称已完成独审。当前工作树强制独审，不能用便携默认降级。

## 失效与边界

fingerprint绑定当前入口/计划模板/规则/代码、源文件实际字节、采用索引、配置、段计划、实际用的资源/证据（含延续video/frame/adoption_evidence实际字节）、声音路由、读取回执。改内容使旧审阅/导出stale。--segment的fingerprint供批量局部比较，包含本段及前邻段；只读状态不代表完成。全局源检查仍核完整文件；局部observations只取所依赖的实际行与证据字节，未更新引用的源文件变化仍由全局检查阻断；无关未用媒体不混入单段依赖。源文件未变仅换JSON外壳hash不要求重生成图。

程序可拦错route/漏读回执、源索引漂移、非法时长/顺序/引用/声源、已知错名、复制内容/文件/链接变化；不能证明索引从原Word抽全、角色此时知情正确、natural语言自然、camera文字匹配结构声明、图里真的长这样、停顿理由真实、音频真为本人/口音合适或平台绑定。明确这些人工项，不能用自己的JSON对自己打勾。

问题先保留失败报告，定位实际集段镜，最小修正。撤回受影响旧结论，不改原源/旧版或假装此前通过。没有新可行修法/缺能力就停依赖步骤并列未决，其余已授权部分继续。不新增检查遍数或自造全宿主拦截器。

## 批量状态（当前执行见batch-delivery.md）

`status --project ... --state work/state.json`只读派生各段todo/current/stale，并分别返回shared_outputs及package_status。段current只代表该段局部文件和依赖；整包current另须当前契约全部共享出口与manifest都当前，且实际文件/目录集合符合编译计划；新增文件、异常空目录或链接使包级stale，未变段仍可current。status、verify与resume共用集合规则，合法素材父目录不误拦。1.6.7-a为单HTML及外置manifest，旧布局为根/集入口和素材表。共享页损坏可使package_status=stale而段仍current，不要求重写无变化镜头。旧state没有共享记录时明确untracked/incomplete，不推断整包已核。`record --project ... --state work/state.json --out 已核导出目录`仅在当前delivery和verify都通过后登记文字交付；保留旧段记录history、共享文件shared_history和已见code→媒体摘要，已知旧码静默换字节会阻断。状态不代替当前检查，current不等于视频或平台完成；没历史时不能追溯未提供过去。

单段依赖指纹包含当前段和前邻段、实用媒体/声音及实际源。原剧本/名字/采用资产交接整体换版影响读取它的任务；本地无关新增媒体不进入局部快照。合法改变后重核文字与必要连续性，不意味着重生无变化图片。状态JSON仅作内部恢复，不替代给用户的当前契约可读对应表（1.6.7-a为单HTML，旧布局含HTML/TXT）。

延续实物只有use=true且status=adopted才是实际文件依赖；use=false残留的无关video/frame/evidence字节不引起失效，planned也不冒实物已用。reason仅在实际发射进复制正文时按制作指令扫描，正文外内部解释可留在记录中。

## 六域连续性专检

draft再核每镜continuity链及end_state；delivery/pre_generate在原first/second/general与适用独审之外，强制核[空间与连续性](continuity.md)定义的当前逐镜/段界/尾帧源六域JSON证据。首检先发现空间/轴线/视线/手物/承接和码表问题，修正后二检看真实正文与图，独审分别覆盖六域并查漏检、合法变化误报、齐标签但语义冲突假通过，general核关闭和未完。

记录合规不等于语义、媒体或人类真实性通过。不能因为程序已绿而关闭人工发现；正文和计划矛盾、明显适用项标NA、同码错人物/状态/声源等人工发现必须登记阻塞，修正后重新检查当前版本。

## 1.2.0新增检查与回归

plan先核当前图片代号设计；draft再核全剧按段盘点、声音分流、短示例、可见/局部/画外集合、明确state_facts及全字段声音边界。六域审稿必须联合引用本域全部必要当前栏；手物与连续性包含camera，不能遗漏运镜中的握手完成。断言几何/拍向时对已采用图及必要固定结构，不凭场景名或反打词选码。

未解决identity_conflicts阻断delivery/pre_generate；缺实际图/本人音频/采用尾帧仍不许开拍。draft预览在复制正文外列待核。当前契约的代号对应、人物音色、延续判断、复制正文及manifest纳入同一编译及指纹；1.6.7-a只交付一个HTML，审稿/恢复资料与manifest留工作区，旧布局保持原多页出口，不允许旧“当前报告”继续冒新结论。测试详细正反例见[问题回归](issue-regressions.md)，测试夹具不能充当真实项目独审。

## 1.3.0追加报告执行检查

新增production正式读取路由；draft起检查独立源事实及明确冲突、必要三联handoff、当前项目camera_policy、实际摄影单元整链、分层摄影文字、变更基线与授权。具体字段及C01—C20见[源事实与摄影链](source-boundaries-camera.md)。delivery的六域证据加入当前source_fact/state_facts/photography及适用next端，不能拿旧两端证据当新三联通过。

缺真实画面/采用设计明确source_pending，可交待核文字计划；pre_generate阻断。明确已核事实与当前计划冲突是错误，不能用待核警告洗掉。photography未知正文的人工审阅及frame_transform裁切审阅均需当前subject_sha256，文字或取景变版失效。程序不认证证据真伪或语义理解。

摄影/源事实/三联/基线/授权及实际使用证据进入指纹与当前检查报告（1.6.7-a存工作区，旧布局另有根03报告）；public_claims与实际计算不符阻断，真实导出篡改即使重manifest也不放行。不同项目政策、源事实、保护基线和授权不能串用。测试夹具的合成旧协议适配仅供回归，不在任何生产命令中导入或自动批准。

## 1.3.1切镜预设计复测

draft起要求非首段edit_plan；缺计划、段首关系/首次切点与真实photography不符、仅尾帧理由均阻断。直接用尾帧但首镜cut/源初帧取景不相容分别阻断；合法短承接后真切保留。axis/continuity当前证据包含segment.edit_plan，变更后旧证据失效。导出实际给切镜指令，verify检查当前契约的复制正文、代号对应、素材与工作清单；旧布局额外核TXT及两级复制页，不以内部计划齐全代替实际正文。新增test_editing_plan.py专测漏检/误报/假分段，并完整复跑原222；所有夹具明确合成，不把计划、记录或测试通过当实片。

## 1.3.2反例警示

所有阶段新增warning_cases必读。草稿起核源明确action_paths/appearance及最近实际声音句界，完整根报告列speech_boundaries。明确同unit句中跨生成段阻断；同ID多完整句的句间分段和同段跨镜合法；缩写/小数/省略号等有限含糊情况转人工，不冒语法/试听通过。当前continuity证据须包含segment.speech_boundary，缺锚点或过期阻断交付。

计划声窗的句内静音与普通句间停顿按同一源字符边界核，不因同unit就一律报断音；词中间隔不接受停顿备注豁免。身体空间复用提醒只查身体调度，手物或视线离开不自动当人物走位；提醒本身不证明跳位。

## A1.4专项验收

核当前HTML复制正文每镜九栏且顺序唯一；旧布局同时核TXT/HTML，衔接按[连续事件链](continuity.md#一条连续事件链)取实际叙事前镜末态，真实无前镜开篇不虚构承接；首镜不是拿尾帧from冒叙事前镜。非开篇自由state拒绝，段首不重复初态，全局环境无人物码；临时码跨段异实体无串用、正式多状态不静默替换、历史context不增加实际出镜。当前各镜所属段首与衔接/映射锚点不可漏，旧证据/篡改导出重新hash不放行。

开篇不能填非开篇派生标记冒采用起态，程序以A_OPENING_STATE_REQUIRED阻断；正常开篇仍允许实际采用起态。临时历史参考不仅正文header要明确，正文的历史承接参考也须写清“仅解释上镜末态，不据此声明本镜在场或出镜”；1.6.7-a文件码表排除纯历史说明，旧布局独立素材TXT/HTML保留用途，不能把它当真实离场证明。

同时读语义正反例：合法反打、画外手物、局部入镜不误报；无动作换位、接物重做、视线反向和末态矛盾必须由实际审稿登记违反，不能用结构通过覆盖。既有原声、完整句、动作过程、摄影整链及当前本剧配置全部复测。缺真实素材/成片明确待核，不设合成媒体通过率。

1.5.0当前批量/原子恢复、远源尾帧依赖和ledger/2按目标刷新以[批量执行](batch-delivery.md)为准。首检/二检/独审是实际职责，机械锚点由程序生成；技能开发全套回归与普通生产内容核验分开，不要求每集重跑开发全套。

## 签名、展示与内容修正

1.6.*任务区分semantic、render与rules；纯渲染版本不自动等于语义变化，但事实、摄影、环境来源及真正改变审阅要求的规则变化必须使受影响目标失效。无法确认只是显示变化时重新审阅。`render-diff`的文本分类只辅助查差异，不能以“追加”判定无语义变化。旧1.5.*任务显式迁移后才按新契约执行，保留旧判断和来源；`migrate-signatures`不代替真实复查或自动批准。

`annotate --project P --patch 补丁.json [--yes]`默认预览，应用后按真实依赖重审；重复应用幂等。逐片表达、旧前缀、拟声或特效追加仍可能改变动作/空间/摄影含义，不能自动放行。精确目标读取和补丁约束见[批量执行](batch-delivery.md#内容标注交接)。

取消`DIALOGUE_EMOTION_MISSING`/`MICRO_EXPRESSION_MISSING`的关键词缺失自动判定；`speech.performance`空白硬错仍保留。可执行的表达、可见主体与声画承接由现有quality的story/action/sound_rhythm实读判断，不靠关键词或逐镜补微动作取得通过。

情绪复查按[唯一主项](emotion-expression.md#performance怎样说picture谁被看见)及[原质量判断](quality-consistency.md)：主角感受与实际声主分核，画面有对应主要表演，声音有情绪和读法；泛泛讲话代替强情绪表演、无源套用配角情绪或新增其情绪VO、取景拍不到所写部位时，登记具体返修。固定九栏和括号格式通过后仍须重开原句、实际画面及相邻声片判断，不由字段齐全自动通过。

段界三联无追加豁免：当前内容subject失效，或status/reviewer/reason/state_keys/evidence不满足，均不能凭`append_only_base`放行。旧`boundary-bind`历史快照不构成真实审阅，不能自动把旧签署换成新hash。

显式升级须实际复核，安装新版不自动改变旧任务格式或刷新通过。1.6.6-a及1.6.7-a新栏目见[format.md](format.md)，迁移、补丁和恢复见[batch-delivery.md](batch-delivery.md)。

## 1.6.4 资产、媒体验收与检索

`asset-add --project P --kind scene|prop|character|animal|group --entity-id E --state-id S --name N --file F --version V [--bind EP01_A:1] [--reviewer R --basis B] [--yes]`：分配空闲码、写 resources.items、可选绑定镜、重算 code_design。group用于一张统一群像参考图，绑定大场面镜头时只写一个group资源ID，不为普通路人扩写逐人资源。全新实体默认candidate，后补pending也为candidate；reviewer/basis只核代号映射，不提升素材采用或补签实图审阅。未给 reviewer/basis 时代号表保持 pending，须人工复核后才能下游使用。已明确采用的调用可保留原Python显式selection，已有素材重复接入不按新默认改写历史采用/审阅。

提示词检查把群像实体固定在资源引用链：`kind=group` 可以进入段首群像参考、`resource_ids` 和 `context_resource_ids`，但同一实体进入 `visible_ids` 或 `offscreen_ids` 时必须报 `GROUP_ID_IN_VISIBLE_IDS` 或 `GROUP_ID_IN_OFFSCREEN_IDS`。群体区域、密度、层次、遮挡和共同运动由相关段 `global_scene` 或首个镜头 `picture` 承载，`usage` 只写适用段ID；`group_single` 仍由资产技能的 `pre_generate` 检查。

`media-review-template --project P --out F`：生成逐段媒体验收清单（video/tail_frame/audio/lip_sync 全 pending），只作模板；真实观看/试听结果由人填，程序不认证媒体。

`rules-search --query 关键词`：在 SKILL.md 与 references 中检索，返回 file/line/text。

`bump-version --to X [--yes]`：版本号单一来源为 `scripts/version.txt`，同时更新 SKILL.md 元数据；改完须重算 bundle-manifest。

## 1.6.5 预设与诊断

`preset-list` / `preset-show --name` / `apply-preset --project P --name N [--yes]`：配置预设只覆盖语言/画幅/镜长/段长/读者/模型/平台；`fixed_opening`、`setting` 等项目专属字段不被预设改写。`init --preset N` 可在建任务时套用。

`diagnose --project P [--stage draft] [--top N]`：把 check 输出按错误码/警告码汇总，给计数与前 3 个位置；它只是报告的另一种视图，不改变 check 结论。

渲染结构由 `tests/test_render_golden.py` 锁定：段首顺序、九栏唯一、段尾唯一、声音位格式、空声位写“无”。

## 当前统一质量下限

摄影参数与转场参考并入原审阅：实际发射的机位/构图/焦段/光圈/清晰对象和画面一致，转场真实两端及可达路径成立，原声不重启/截句，必要表演与手物不被锁焦/锁手/清背景修复误删。正文没有兑现的设计不能仅凭内部字段齐全通过。按需选读camera_parameters / repairs不增加默认回执要求；两者仍进入来源指纹，改动使依赖旧规则的判断失效。宽景按当前配置核；定格、抽帧、倍速按结构、动作预算及声音逐镜核对，后期设计与真实生成能力分开，不靠关键词、转场使用率或新增质量项判通过。

delivery/pre_generate按[质量一致性](quality-consistency.md)核当前逐段与连读结论及独审；任一适用项未过仍阻断。

## 1.6.6-a新增正反例与交付标准

- 漏检/假通过：待审三联、缺reviewer或证据、追加矛盾、未核摄影候选、来源/绑定冲突均不能取得通过。声音已有姓名时不重复前缀；两个预设文件纳入包清单摘要。
- 误报控制：静态身体姿态、静止听者、合法无人镜、局部肩手、画外声音、照片来源场景、合法反打均保留；不要求每人每镜动作或露脸。构图标签相同不独自等于实际取景重复，具体参数不从景别查表自动判已采用。
- 迁移保护：手物起态、动作过程、完成结果、源声句/时码及动作来源无损；图片代号、单段人物和已有采用音色保留。
- 开发测试：仅在用户明确安排技能内部测试或复测时，按该次范围验证中断续做、改单段、较早尾帧源、同摄影整链、过期补丁拒绝、重复应用幂等、回滚第三代保护及旧格式不默升级。换剧测试用独立人物/码/语言/开场/政策，合成测试只称合成行为通过；不作为普通创作、优化、纠错或交付前置。
- 出口：当前契约的HTML/复制正文/代号对应/媒体同源回读，旧布局另含TXT，完整覆盖全部变更镜头与依赖并连读受影响集。实际安排开发测试时，如实报告本轮执行范围、数量和结果，不把旧397项或抽样结果冒本轮完整执行；不以新增开发测试或测试报告作为普通创作、优化、纠错或交付的前置。

程序、文字语义、真实素材、平台回读、生成效果各自报告。未实看照片像素、实测/试听音频、真实尾帧、整段剧梦回读或成片持续待核，不用文本记录或合成夹具假通过。


### 姓名码与生成拒绝的有限边界

姓名=码、姓名空格码及裸姓名：码仍核真实归属；Image码后接关系句时，姓名冒号可以是状态主语标题，不能仅因相邻就断言换图。冒号后的逗号/括号也不自动证明等价；Audio姓名归属仍按原规则。未报此项不证明动作人物正确，继续按源和实际码表审。生成拒绝保留现有code、真实where和字段；尚未分段的构造只给场/场内镜/源单元，不伪造段号。职业通称与登记姓名同形时明确当前实体码，不根据裸词自动补另一人物或全放画外。
# 修订88测试版的适用增量

新栏目VO/OS把代说台词/旁白口型风险与自然口部来源核对分开。前者继续提示声型/发声者风险，后者允许有源非语言张口、核人物/源依据/新增声音，不要求移VO或藏嘴。现场对白只对实际可见嘴部的真实发言者要求台词口型；遮口或仅肩手入镜的本人现场声保持原声型，不强改画外、不补脸。确属画外的声源按具体依据填写dialogue_origin；缺省和显式口部集合仍按当前取景人工复读，不能把口部不可见等同于人物或声源画外。两类均不自动签语义通过。重开实际prepare、九栏和HTML核同一前缀及原句/Audio，不只查规范文字。旧契约、历史音色样本保持原正文；普通镜长、纯无人过渡条件和跨段摄影累计限制不变。

# 修订89候选：生成准备、普通终查与新契约音色视频复用同一有限口部提醒。正式prepare在原sound_context.mouth_findings展示，源型未知保留null，现场对白不套VO口型提醒。音色提醒进入原REVIEW_WARNINGS，仍可复制且不签语义通过；旧契约正文保持。复验否定链、听者/明确画外源、纸上表示范围与旁侧真人、已复现同义，以及原字/袋口/遮挡/重新露嘴的近邻对照；新提醒不进复制正文。



## 当前登记诊断

账本header仍严格核protocol、scope、status、reviewer原值及当前subject；不一致报header.具体字段及两侧值，不做近似姓名合并，不忽略旧指纹。机械挂接从已实核的同一账本取reviewer/subject/evidence，通过现有save_task原子保存；模板仍pending，不生成理由或代签通过。

正式record的预检、失败短路、一次真实报告和执行包核验只按[批量执行](batch-delivery.md#执行包身份与正式登记)维护。告警比较以稳定字段规范JSON的多重集合保留重复次数，分别报告新增、移除和仅排序变化；影响数量从真实target集合派生，不把镜、上下文目标、质量段与整集连读混计，不固化项目33/35配额。汇总不删除原警告、旧fail和媒体待核。
