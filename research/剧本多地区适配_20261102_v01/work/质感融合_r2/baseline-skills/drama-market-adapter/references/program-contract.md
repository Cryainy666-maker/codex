# 剧本段程序合同 v1（技能 v1.1.10）

本独立版为drama-market-adapter 1.0.0。新增唯一design.locale、target/zh、market_documents、中文多集单稿及新CLI按[地区配置与文档合同](market-contract.md)；本页其余来源、事件、采用、阶段和文件保护继续适用。下文固定es/zh、spanish/bilingual及1.1.x版本说明是继承的旧结构兼容接口，新项目不能据此回到西语硬编码。新系列完整项目同样要求客户采用和独立小剧场；文化方案与实际正文审查并入原步骤，不加固定评分或配额。

本程序只管总流程 **剧本 → 资产 → 提示词** 中的剧本段。`design` 指剧本差异化方案；`delivery` 指本次范围的剧本交付记录就绪。它不表示图片、素材码、试声、逐镜提示词、平台绑定或媒体效果已经完成。

Python 3.9 及以上，仅标准库，离线，不读本机专用路径。所有项目内文件引用使用相对项目 JSON 所在目录的正斜杠路径；拒绝绝对路径、向上越界与通过符号链接逃出项目。整个项目目录搬走后，记录仍可验证。不同剧必须独立项目、独立 `project_id`；不能借用另一剧的记录或审阅。

本页是程序接口的详细定义，日常顺序从[主流程](../SKILL.md)进入，人审与修改范围见[阶段检查](review-and-release.md)。按需查[项目字段](#项目-json)、[来源与覆盖](#来源覆盖与证据)、[审阅登记](#审阅冻结与三条件放行)、[访谈](#人物访谈记录v110)、[交付](#正式交付格式与证据v111)、[双Word格式](#双word内容格式v111)、[制作信息](#同源制作信息扩展v112)、[样式边界](#实际应用样式继承检查v114)。版本标记保留为现有引用锚点；所述均为当前规则。

以下CLI及项目JSON用于改编流程，没有独立保真翻译模式；`scope.mode=text_only`表示改编只使用文本来源，不表示“只翻译”。独立英转西按[翻译规则](localization-and-language.md#英文定稿翻译)直接保存实际来源、译稿与对照结果，不编造原事件、改编方案或十份审阅来声明`RECORDS_CURRENT`。若是在既有改编项目内翻译采用英文稿，仍按现有合同同步真实结果与相关失效记录，未变依赖可复用；不增加字段、命令或改变Word接口。

## 命令与退出码

以下从技能目录调用脚本，`python` 指运行环境实际可用的 Python 3.9+。项目JSON参数使用技能目录外的实际独立项目路径；示例中的`C:/example/workspace/projects`仅演示Windows绝对路径，可替换为本机项目地址，其他系统使用对应路径，不要求固定盘符。`--path`、`--out`、`--file`后的材料/记录路径仍相对项目JSON所在目录，与脚本运行目录无关：

```text
python scripts/adaptation_workflow.py init "C:/example/workspace/projects/drama-a/project.json" --id drama-a --title "剧名"
python scripts/adaptation_workflow.py register-source "C:/example/workspace/projects/drama-a/project.json" --id src-novel --role novel --path inputs/novel.docx
python scripts/adaptation_workflow.py register-source "C:/example/workspace/projects/drama-a/project.json" --id src-script --role hit_script --path inputs/hit-script.md
python scripts/adaptation_workflow.py register-source "C:/example/workspace/projects/drama-a/project.json" --id src-video --role hit_video --path inputs/hit.mp4
python scripts/adaptation_workflow.py check "C:/example/workspace/projects/drama-a/project.json" --stage plan
python scripts/adaptation_workflow.py status "C:/example/workspace/projects/drama-a/project.json"
python scripts/adaptation_workflow.py snapshot "C:/example/workspace/projects/drama-a/project.json" --stage analysis --kind process_before --out reviews/analysis-before-freeze.json
python scripts/adaptation_workflow.py record-review "C:/example/workspace/projects/drama-a/project.json" --file reviews/analysis-before-review.json
python scripts/adaptation_workflow.py check "C:/example/workspace/projects/drama-a/project.json" --stage delivery
python scripts/adaptation_workflow.py batch "C:/example/workspace/projects/drama-a/project.json" "C:/example/workspace/projects/drama-b/project.json" --stage design
python scripts/adaptation_workflow.py report "C:/example/workspace/projects/drama-a/project.json" --stage draft
python scripts/adaptation_workflow.py describe
```

`interview-check`、`check`、`status`、`report`、`batch`、`describe` 只读；不会偷偷更新文件 SHA 或替旧审阅续期。`init`、`snapshot` 拒绝覆盖已有文件。`register-source` 明确登记真实文件 SHA，拒绝已有记录 ID；只登记为 `registered`，不会自动宣称读过、看过或听过。`record-review` 明确登记真实审阅文件及依赖指纹；同 ID 不覆盖，复审使用新 ID。两个登记命令在项目 JSON 旁保留带时间戳的旧版备份。没有隐式下载、网络或生产操作。

登记命令在写入和创建备份前按同一项目结构及ID规则验证候选记录，非法ID/候选项目不得落盘。项目JSON顶层必须是对象，数组/null等输入错误返回结构化ERROR与退出2。实际稿件只支持可读取的TXT/MD/SRT/VTT及有效DOCX；任意非空二进制文件不算稿件。

DOCX最低包检查还包括`_rels/.rels`中唯一、内部的officeDocument主关系，规范化Target必须指向实际`word/document.xml`；缺失、外部地址、越界和重复主关系拒绝。此为最低格式校验，不是完整OOXML schema验证，也不代替实际Word重开。

**首次顺序：** init → 明确scope范围/用途 → 设置`scope.required_source_roles.analysis`（如`["novel","hit_script"]`，实际配套原片时按范围加`hit_video`）→ register-source登记对应文件 → snapshot analysis/process_before → 实际阅读/观看并登记coverage和evidence。冻结前用`scope.description`声明真实采用范围，完整采用设`scope.full_event_inventory=true`，局部采用复用已有真实`scope.event_ids`；同时要求当前阶段来源角色非空、每个声明角色有真实可读且SHA当前的文件，不要求此时已经完成阅读。首次局部分析尚无真实事件ID时，先在plan定位来源范围，不编造ID过检查；若需阅读后才能确定真实ID，该轮只作范围确认，确认后固定`scope.event_ids`，再进行该范围的事前检查和分析，不将新快照补作原轮事前记录。已冻结范围真正改变时，重做受影响的事前检查与范围分析，不能只补快照或刷新指纹；范围不变的续做继续复用有效记录。analysis-before显式绑定analysis角色配置与相应来源字节，后补coverage不使其失效；无关support文件不自动污染依赖。

退出码：`0` 表示本命令按记录合同完成，`1` 表示指定阶段或批量中有项目未通过，`2` 表示命令、输入或文件操作错误。`status` 总是输出逐阶段与逐审阅明细，退出 `0` 只表示状态读取完成；不能只看退出码宣布交付通过。

`plan` 可没有材料，结果明确为 `PLANNING_PARTIAL`。analysis/design/draft 通过仅为 `STRUCTURE_ONLY`，允许局部分析、讨论和未验草稿；delivery 通过才是 `RECORDS_CURRENT`：本次声明范围的正式剧本交付所需结构、证据和版本记录当前有效。两者都不证明内容质量或商业效果。失败项目在批量中逐项保留，任何一剧失败会令批量失败，不平均分、不跨剧补数。 无效project_id在错误输出中为null，不回显嵌套原值；过深输入/处理的递归异常按该项目报错，其他项目继续保留结果。

## 项目 JSON

空白起点见 [project-template.json](project-template.json)。`init` 产生同类 planning 起点，后续字段由真实分析和创作填写；程序不自动理解或生成这些内容。

所有表记录需 `id`、`project_id`。`id` 在整个项目各表中唯一，字符为 ASCII 字母、数字、`_`、`-`，首位字母或数字；`project_id` 必须与项目顶层一致。跨表引用必须指向本项目存在的 ID。

| 字段 | 合同 |
|---|---|
| `schema_version` | 固定 `1`。 |
| `workflow_scope` | 固定 `script`。 |
| `project_id`, `title` | 每剧唯一标识与实际剧名。 |
| `scope.mode` | `planning` / `text_only` / `paired`。planning 不能宣称后续完成。 |
| `scope.description` | 本次实际范围、缺件、用途的具体说明。 |
| `scope.required_source_roles` | 阶段到角色列表的映射，阶段 `plan/analysis/design/draft/delivery`，角色 `novel/hit_script/hit_video/support`。检查当前阶段及前序实际依赖，不把未来素材缺口提前当作所有讨论的前置。 |
| `scope.event_ids` | 本次局部事件范围；局部工作至少明确这些原事件 ID。 |
| `scope.full_event_inventory` | 是否声称采用完整已登记原剧情节清单。true 时全部已登记事件必须有改编对照，且原剧剧本必须声明 complete 覆盖及逐单元记录。它仍不证明人工清单语义无遗漏。 |
| `scope.required_reviews` | `{stage,kind}` 额外要求列表。正式 delivery 的基础集合由程序内置，不能用空列表或改 outputs.kind 绕过；本表只能增加要求。后序阶段的要求不会无故撤销前序审阅；同阶段同类审阅使用最后登记的一份。 |
| `sources` | `{id,project_id,role,path,sha256,coverage}`。纯文本来源可选`text_encoding`；coverage与编码见下节。 |
| `evidence` | 具体原文/观察证据，见下节。 |
| `original_events` | `{id,project_id,summary,content_type,evidence_ids,mechanism_ids}`。`content_type=narration/dialogue/action/mixed`；每个原事件要有爆火短剧剧本文本证据。 |
| `mechanisms` | `{id,project_id,attraction,conditions[],failure_modes[],evidence_ids[],event_ids[]}`；默认 `basis=reference`，事件与机制必须双向一致。原创功能可显式 `basis=creative_hypothesis`，增加具体 `creation_note`，允许空 evidence_ids/event_ids，不冒充原剧研究；成立条件和失效条件照常必需。 |
| `novel_resources` | `{id,project_id,resource,limits,evidence_ids[]}`；至少一条引用必须来自小说真实原文。 |
| `adaptations` | `{id,project_id,original_event_ids[],mechanism_ids[],novel_resource_ids[],decision,new_event,decision_reason,conditions_in_new,continuation,later_payoff}`。`decision=retain/adapt/replace/omit/add`；add允许空原事件列表，其新增内容不能充作原事件覆盖。其他decision仍需具体原事件。novel_resource_ids可为空，但此时必须有具体 `novel_basis_note` 说明无直接对应/原创及理由。非空真实小说资源不强制新增该字段。即使省略也要明确理由及后文如何承接。 |
| `design` | `opening/characters/props/locale/downstream` 五项，每项 `{decision,reason,adaptation_ids[]}`；可以说明保持或改变及理由，不要求每项都改变。有付费目标时按[付费卡点补充](paywall-and-payoff.md)扩展`paywall`，记录最后免费/首付集、准确停点、首次兑现、原因及后文；用户指定原片付费集时以`paywall.reference_paywall`记录来源定位、边界含义与原片→改编事件/位置对应，区分参考与目标收费锁定。旧项目扩展字段按既有合同由人工核实；v1.1.30新完整项目的客户采用及成对集号另见[客户选择](#客户选择记录v1130)，CLI仍不自动判断停点效果与悬念；整个design已进入设计及下游指纹。 |
| `retention_assessment` | 当前采用尺度下的具体情节人工语义评估；约八成默认参考及明确偏离沿专节既有字段记录。 |
| `substantive_points` | 独立复核实质问题，`{id,stage,function_id,question,blocking}`；function_id是必需的非空稳定功能/方案ID，字符规则同记录ID。按阶段、按功能/方案分别列明并冻结，见审阅专节。 |
| `record_guidance` | 模板内可选字段提示，仅解释填写规则，不是分析结果或审阅证据，不用于代替真实记录。 |
| `delivery_contract` | 正式交付格式、默认双Word检查和重开/渲染记录，或用户另定格式的真实依据；精确字段见下节。只绑定delivery与终查，不污染无关前序审阅。 |
| `outputs` | `{id,project_id,stage,kind,path,sha256,description,adaptation_ids[]}`。`stage=draft/delivery`；`kind=draft/review_version/production_version/support`。须真实非空文件，文本稿不能只是 TODO 等占位。至少有一份非support实际稿件，本次采用且非omit的改编记录须出现在稿件清单 adaptation_ids 中。可将角色/场景/道具/声音需求、连续性清单登记为 support。素材真图、真实资产码、试声由后续资产段确认。 |
| `reviews` | 由 `record-review` 登记的版本记录，不凭手填 `agree=true` 代替审阅文件。 |

固定检查的链为：**具体内容证据 → 吸引机制 → 成立条件 → 小说基础或无直接对应的明确说明 → 改编决定 → 后文承接/兑现**。全项目仍须真实小说分析，所需原事件仍须真实reference机制。原创桥梁不被迫虚构小说引文或挂上无关原事件；明确标记creative_hypothesis的新功能仍需具体创作依据、成立/失效条件和前后承接，不会被统计为已从原剧研究得到。程序检查非空、枚举、ID、引用、关联一致性和真实文件；判断每环是否有说服力仍需人审。不会因为把原剧道具换名就自动认定差异化成功。

原创新增可记为 `decision=add, original_event_ids=[], novel_resource_ids=[]`，同时填写 `novel_basis_note`、机制引用、new_event、decision_reason、conditions_in_new、continuation、later_payoff。若引用已有原事件作上下文，add也不会替这些事件满足覆盖要求；原事件仍需单独的retain/adapt/replace/omit对照。新增不增加原剧事件清单，不进入原剧分母；它仍在当前原→新对照指纹中，因此改动新增内容后需要重做相应人工语义评估。原剧保留率不按事件数量计算。实际采用的add也必须出现在稿件清单中，不能因没有原事件ID而漏交。

## 客户选择记录v1130

复用 `character_interview.decisions`，不另建客户台账。每项继续使用原 `id/topic/origin/state/question_text/answer_text/source/application/targets`；加 `kind` 表用途。省略kind视为旧式`character`，`character_interview.status`只表示人物分支状态；后期问题未答留在其decision的`state=pending`，不要把已定人物状态改为open。

| kind | 到哪阶段核采用 | 必须绑定的当前内容 |
|---|---|---|
| `source_basis` | design | `/design/source_basis`：来源主次、对照依据与取舍 |
| `brief` | design | `/design/brief`：客户目标、风格边界、制作/交付要求及`paid_target`布尔 |
| `adaptation` | design | `/design/adaptation`：实际选中方案及范围，不只写“已批准” |
| `paywall` | design，有付费目标时必需 | `/design/paywall`：实际停点方案；`status=adopted`，`last_free_episode/first_paid_episode`分别记录改编边界 |
| `sample` | draft（批量铺写前） | `/outputs/N`：独立短样稿记录，`stage=draft,kind=support,purpose=client_sample`，真实文件及SHA；与完整主稿分文件，不绑定整个outputs数组 |
| `skit_direction` | draft（小剧场写作前） | `/opening_skit/concept`：实际选定事件方向 |
| `manuscript` | delivery（导出采用稿前） | 默认Word合同绑定`/delivery_contract/word_pair/script`及该target的`file_sha256`（实际采用结构稿字节）；特殊格式绑定`/outputs/N`的draft非support主稿 |
| `skit_adoption` | delivery（小剧场Word前） | `/opening_skit/script`：实际独立完整源稿文件引用及字节，concept不够 |

`N`是真实outputs数组下标；`targets`仍为`{pointer,value_sha256}`，摘要取当前目标值的canonical SHA256。v1.1.31修正了筛选后的报错序号：人物与客户决定仍报告项目原数组的真实位置，不使用筛选后序号。JSON候选需有可读、非占位正文（沿现有text/es/zh等正文及episodes/scenes/beats/events/content容器读取），纯标量、元信息或只有TODO的候选拒绝；样稿无需完整Word结构，合法字符串事件列表仍可使用。此为正文存在检查，不证明故事质量。文件型决定还校真实字节，不能只把路径或状态写作采用。指针仅有限开放上述outputs记录与skit内容，以及原design/adaptations；不能指向决定自身状态。输出顺序变动时重核指针，不借重排绕开反馈。客户自由原话、既有答复和范围委托沿用`asked/provided/delegated`，不要求必须给选项编号；委托与实际采用内容分开记录应用。

`created_with_skill_version=1.1.30/1.1.31/1.1.32/1.1.33/1.1.34/1.1.35/1.1.36/1.1.37/1.1.38/1.1.39`且`scope.full_event_inventory=true`的新完整项目，自动要求上述需求/来源/方案、短样稿、主稿采用；小剧场启用时独立要求方向和完整稿采用。`design.brief.paid_target=true`才追加收费决定，未知收费集不能填false；false须确为本项目无收费目标并符合真实需求依据。旧项目与局部返修不自动追加，可在真实明确迁移时设`scope.client_collaboration_required=true`；这不能关闭新完整项目默认要求，也不批量修改旧项目。已有显式kind即按该用途校验，不能冒充旧人物决定。

原片边界放`design.paywall.reference_paywall`，`status=known/unknown/not_available`；known时核其独立`last_free_episode/first_paid_episode`，未知/无资料时写真实`note`。原片首付7不自动推导改编首付7。连续编号默认最后免费N/首付N+1；特殊发行编号用`boundary_kind=custom`与具体`boundary_note`说明，不强套连续公式。来源未知不等于改编也无法提出建议；改编未定时status保持pending，不能称采用。程序只核所记状态、编号及来源应用一致性，不能识别原话“第6集卡点”是否真正澄清，仍须人工回读。

来源分析可以先行；未来sample/manuscript/skit待答不进入design检查与指纹。不同阶段答复宜分别保存只读摘录；向已冻结的同一来源文件追加文字仍会改变其真实字节，须按实际状态处理，不伪称指纹未变。仅校当前及之前的决定，未启用小剧场的闲置决定不参与依赖。后补样稿/小剧场采用不撤销未变的设计；相关实际内容或答复变化会使相应阶段及下游失效。`interview-check`保持只核人物分支，完整客户选择使用`check --stage design/draft/delivery`。各阶段检查不是自动向客户发送问题、自动同意或用户验收证明；问、展示对比、落实反馈仍由执行者真实执行。答复的项目归属与适用范围按[决定适用范围](character-interview.md#决定适用范围)人工核对：历史习惯即使能逐字找到，也不能冒充本项目provided/answered；本项目已答与明确长期规则则继续复用，不能反复问。

## 来源、覆盖与证据

`coverage={status,description,units[]}`，`status=registered/partial/complete`。实际用到的来源若仍为 registered，analysis 及后续不能通过；注册成功不等于阅读/观看完成。

每个 `units` 项为 `{id,kind,locator,event_ids[]}`，`kind=narration/dialogue/action/mixed/video`。爆火短剧剧本单元必须列明其相关事件，相关事件的证据也要通过 `source_unit_id` 回指该单元；已声明旁白单元或原事件缺失可以结构化拦截。未登记的语义内容、未读取的整篇小说/整部视频不能由程序推知；人工覆盖报告不能被程序洗成全覆盖证明。

这不是逐句复刻：不强制原剧全部台词、发声者、旁白条数或镜头守恒。原剧事件可明确 retain/adapt/replace/omit，原创桥梁可显式add；改变执行者或知情情况时，在 `decision_reason`、`conditions_in_new` 与 `continuation/later_payoff` 解释新链条。防漏只针对本次声明范围和已登记内容。

文本证据：

```json
{
  "id": "e-letter", "project_id": "drama-a", "source_id": "src-script",
  "kind": "text", "source_unit_id": "scene-1-narration",
  "locator": "第1集 开场旁白 第2段",
  "quote": "从真实TXT/MD/SRT/VTT或DOCX正文逐字复制的原句",
  "finding": "这句话具体建立了何种观众信息优势"
}
```

程序在真实文件正文核逐字引文存在，跨 DOCX runs 可合并，段落间换行。支持 UTF-8、UTF-16、GB18030 文本。`locator` 是可追溯声明，程序不证明“引文真的位于所写行号”，不推断说话人或字幕分段。

当前编码规则：自动读取先认UTF-16的LE/BE BOM，否则依次尝试UTF-8（含UTF-8 BOM）和GB18030；不再把无BOM旧中文宽松解作UTF-16。无BOM字节可能同时是合法UTF-8和GB18030，无法仅凭字节唯一判断；例如GB18030的“原小说”恰好也能解成其他UTF-8字符。有明确编码时，在对应`sources[]`或`outputs[]`记录可选`text_encoding`，允许`utf-8/utf-8-sig/utf-16/utf-16-le/utf-16-be/gb18030`；`utf-16`要求BOM，无BOM须明确LE或BE。字段只用于TXT/MD/SRT/VTT，DOCX、视频及其他格式声明该字段会失败，非法值在登记备份/写入前拒绝。

登记来源可使用`register-source ... --text-encoding gb18030`；未指定则不新增该字段，既有无字段的输入投影保持原结构。显式编码进入analysis事前来源输入投影及相关后序指纹，改变编码需重新核阅读含义与受影响审阅。程序按选定编码核同一份正文，不为迎合各条引文分别尝试不同编码；实际内容有歧义时应核原编码或转换为明确的UTF-8。人物答复/格式例外的行区间证据仍按其UTF-8 TXT/MD合同执行。

视频证据：`{id,project_id,source_id,kind:"video_observation",locator,finding,observation:{basis:"direct_view_listen",visual,audio,observed_by}}`。`source_id` 必须是 `hit_video`。visual 与 audio 写实际可视/可听观察；静音也具体说明。视频只核真实文件、SHA、位置声明与观察记录，不解码验证观看，不把存在、脚本文字或 direct_view_listen 字段本身当成真正看听证明。

[核看方式](analysis-and-adaptation.md#原片核看范围)的选择/计划复用现有范围说明与coverage.description，不预填已看units；coverage.units和video_observation只记真实已看位置。仅抽帧、字幕或转写不记为direct_view_listen；指定范围完成不等于仍有缺段的整部来源complete。scope.full_event_inventory约束已采用原事件与原剧本文本范围，不代表视频已全看，也不因视频选重点/抽样就自动缩小。

`paired` 的正式 delivery 必须显式依赖 novel、hit_script、hit_video 三件配套来源并记录视频看听观察。`text_only` 可交付明确限定的文本层工作；这不能对外称为三件对照完成。

## 八成语义评估

```json
{
  "method": "human_semantic", "target_percent": 80, "estimated_percent": 80,
  "overall_judgment": "aligned",
  "comparison_fingerprint": "从status/check输出复制的当前值",
  "rationale": "对原→新具体情节整体保留的人工判断及理由",
  "departures": "开头、人设、道具、本地表达或其他变化及它们为何成立"
}
```

`estimated_percent` 是 0–100 的人工语义估计；程序不另造70–90等容差范围，不因事件数量、字数、台词、镜头、时长或文本相似率自动给八成。`overall_judgment=aligned/departure/pending`，pending 不通过方案检查；departure 可保留为待采用方案，但进入实际稿件检查时必须有当前用户采纳依据：`user_adoption={path,sha256,locator,quote}`，核真实文本和原句。记录用户依据不等于程序能认证该文本的人类身份；操作者仍须核实当前授权。不能悄悄改掉 target_percent=80。

`target_percent=80`保留为既有默认比较基线，不表示卡前/卡后各须八成，也不要求实际估计等于80。用户已明确采用[卡前贴近、卡后可差异化](analysis-and-adaptation.md#卡前与卡后的改编尺度)时，整体判断若偏离该基线，使用已有`departure`与`user_adoption`记录本次真实直接决定和实际偏离理由；不为此再问一轮相同确认，不缩小采用范围或伪填估计。程序核的仍是现有完整事件对照、真实文件与当前记录，没有新增分阶段比例或创作打分。

`comparison_fingerprint` 绑定本剧原事件、事件范围和原→新对照。改对照后旧人工估计失效，重新对照并填写新判断；只更新 SHA 不能使旧审阅恢复。没有要求机械强改20%，也没有把全部原开头、角色动机或道具锁死。

## 审阅、冻结与三条件放行

`kind=process_before/process_after/independent_consensus/final_check` 分别记录流程前、流程后、双方独立初判后讨论和最终通用终查。

正式 delivery 的不可删减最小集合：analysis、design、draft 三阶段分别需要 process_before、process_after、independent_consensus，共9份；delivery 需要 final_check，共10份登记。流程前后两遍与通用终查对应流程检查，独立共识是另一项已有要求，不将其冒充新增检查遍数。plan 与局部阶段不被这组未来要求阻断；在局部阶段可得到 STRUCTURE_ONLY，不能把它当正式交付通过。`describe` 的 `delivery_review_baseline` 输出同一内置集合，供调用方直接读取，减少文档漂移。

1. `process_before` 绑定上游输入/计划：analysis 的 before 绑定原始输入字节及登记，不绑定之后补写的阅读覆盖；design 的 before 绑定分析；draft 的 before 绑定方案；delivery 的 before 绑定稿件。
2. `process_after` 绑定本阶段及前序实际输入和结果。
3. `independent_consensus` 绑定本阶段结果、固定实质问题及两份初判文件。先分别形成初判；再 snapshot 冻结；最后讨论并写真实讨论文件。程序验证记录顺序所需材料和哈希，无法证明脑中独立或防恶意伪造时间。
4. `final_check` 绑定最终范围、稿件包、需要的先行审阅记录；排除自身和其他 final_check，避免循环指纹。后续修改相关来源、稿件或先行审阅会使其失效。

普通审阅文件：

```json
{
  "id": "review-analysis-before-v1", "project_id": "drama-a",
  "stage": "analysis", "kind": "process_before", "reviewer": "实际审阅者",
  "verdict": "pass", "findings": "本次检查的具体发现及未决项处理",
  "snapshot_file": "reviews/analysis-before-freeze.json"
}
```

`verdict=pass/revise/blocked`。只有 pass 可登记为通过；revise/blocked 的真实记录可保留文件，但不能被注册为通过记录。审阅JSON本身、快照、冻结初判、讨论均核真实文件和 SHA。更新任何文件后需要重新审阅、新快照与新 ID 登记；只读检查不会自动续期。

独立初判文件各自为：

```json
{
  "project_id": "drama-a", "reviewer": "甲",
  "judgments": [
    {"point_id": "point-opening", "judgment": "甲自己的初始判断", "reason": "对当前文件的实质理由"}
  ]
}
```

初判字段：`judgment`可以是明确的字符串状态`agree/disagree/pending`（允许首尾空白），也可沿用具体自由文本判断；无论哪一种，每个点的`reason`仍须为真实具体的非占位理由。初判有理由的`pending`是合法的事前未决，不是要求改成同意，也不代表最终放行。空白、TODO等其他占位，以及非字符串judgment、缺失/占位reason仍拒绝。该限定只适用于初判字段，不放宽其他字段的占位检查；最终讨论按下述逐项三条件放行，关键点双方agree及阻断点真实resolution规则保持，阻断点最终pending仍失败。既有原初判/冻结文件保持原字节，不为适应校验器回填原判；完成实际讨论后用真实当前快照与新审阅ID登记。

先在项目 `substantive_points` 完成 `{id:"point-opening",stage:"design",function_id:"opening-suspense",question:"开头的信息差是否在后文兑现？",blocking:true}` 等真实问题；同一功能/方案的点使用同一稳定function_id，不同功能/方案分别建组。双方分别写完该阶段全部逐点初判后冻结：

```text
python scripts/adaptation_workflow.py snapshot projects/drama-a/project.json --stage design --kind independent_consensus --out reviews/design-consensus-freeze-v1.json --initial 甲=reviews/initial-a-v1.json --initial 乙=reviews/initial-b-v1.json
```

随后真实讨论文件：

```json
{
  "project_id": "drama-a",
  "points": [
    {
      "point_id": "point-opening", "a": "agree", "b": "agree",
      "reason": "讨论了开头伏笔和第三场兑现，双方认可当前对应关系",
      "blocking_resolved": true, "resolution": "第三场明确补入伏笔兑现，双方已复核"
    }
  ]
}
```

独立共识审阅文件沿用普通字段，但 `kind=independent_consensus`、`snapshot_file` 指刚才冻结文件，并增加：

```json
{
  "discussion": {
    "path": "reviews/design-discussion-v1.json",
    "reason": "双方先独立初判，再围绕冻结实质问题逐点讨论的记录",
    "remaining_differences": "剩余分歧的具体内容；全解决也写明范围"
  }
}
```

每项功能/方案按冻结 **function_id** 分别核：**关键判断双方实质一致、当前阶段适用验收满足、阻塞清零**，不计算认同比例，也不要求所有偏好100%一致。冻结点可选`kind=critical/preference`，缺省为critical；`blocking=false`不自动表示偏好。critical点的a/b都须agree，表示双方各自认为该问题对应的验收条件已满足；两人同意“候选有问题”须记disagree及revise/blocked，不得写成合格的agree/pass。正确性、权限、制作质量和必要验证不能降为偏好。只有双方认可为两种均合规可行、且不影响本阶段验收的偏好，才在原有点中标`kind=preference`；分类有争议保持未通过，在原初判judgment/reason及讨论reason/resolution中记录依据。偏好允许disagree/pending，须用已有resolution说明采用取舍与保留意见；blocking=true不能标preference。类型在初判前与问题一起明确并随快照冻结，讨论文件自填kind不能改变原分类。每项实际功能仍须保留其真实关键验收判断，不能全标偏好绕过；普通偏好建议不必另建功能或补点凑数。程序验证显式类型/状态和证据，不理解文字来判定偏好是否真实，人工仍须复核。

每个冻结问题必须恰好出现一次，拒绝遗漏、重复、临时改组和表外添点；讨论值只能是agree/disagree/pending。讨论仍只引用point_id，不能另填function_id改变冻结分组。全部blocking问题必须双方agree、有具体resolution且blocking_resolved=true。两份初判必须是不同路径、不同命名审阅者，逐点有自己的判断和理由；a/b按冻结初判的两位顺序对应。布尔agree、手填比例、笼统“通过”不能代替逐点记录。

`record-review`仅验证并登记本份证据，不等于阶段放行；还须实际运行当前完整`check --stage <阶段>`，满足该阶段来源、方案、正文或交付等适用要求。没有来源或正文等阶段缺项不能被共识抵消。程序条件通过仍不认证人工内容判断或用户采用。

从v1.1.36起，independent_consensus及final_check的依赖投影含固定`consensus_policy=critical-stage-blockers-v1`。旧比例共识及相关终查不能自动沿用为本规则已核；只读检查标为失效，实际复核后用新快照/新ID登记。旧初判、冻结文件和业务项目不倒填或自动升级；仍有效的过程前后审阅与未变判断可复用。

从v1.1.37起，final_check还绑定每份实际必需非final先行审阅的当前依赖指纹；冻结判断点、类型或其他相关依赖变化导致先行共识失效时，旧终查的单条状态也随之失效，不等到重新登记共识。只取本阶段实际需要的审阅，不递归终查或纳入未要求、未来阶段的记录。旧终查缺少此绑定时须真实复核后用新快照/新ID登记，不回填旧文件；有效的v1.1.36共识及过程前后审阅仍可复用。整体验收原本就会拒绝失效共识，本改动只补齐逐条状态传递，不新增审核。

## 依赖变化、边界与验证

analysis 指纹只取分析记录及实际引用的来源；新增或修改 design、稿件、其他阶段的实质问题、后续审阅要求不会无故使 analysis 失效。design 额外绑定方案/对照/人工保留评估；draft 额外绑定真实稿件；final_check 再绑定必需先行审阅及其背后的快照、初判、讨论文件。源字节变化使关联下游指纹变化；只修改登记SHA或审阅SHA不能补做语义审阅。登记元数据还含简单完整性校验和，阻止只同步SHA字段就把旧登记变成当前；这不是身份或防伪系统。返回真实依赖的新快照和新审阅文件，才能重新登记当前版本。

程序有意不做重身份、签名或防伪系统，也不证明引用含义正确、未登记事件不存在、全片看听、脑内独立、商业爆火或最终用户接受。保留率、人设可行性、改编表达、当地适配和后文成立要由实际分析与审阅负责。

运行维护测试：

```text
python -m unittest discover -s tests -v
```

这些测试检查真实文件与引文、断链、结构防漏、跨剧隔离、依赖失效、冻结分母算法、只读不修复、部分范围与拒绝覆盖；测试通过不等于任意剧本创作已通过验收。

可调用的最小正例构建入口：

```text
python tests/build_demo_project.py --out work/synthetic-demo --stage delivery
python scripts/adaptation_workflow.py check work/synthetic-demo/project.json --stage delivery
```

目标必须是尚不存在的目录。构建器从空planning项目依次填入虚构小说/剧本文本证据，演示analysis/design/draft和10份测试审阅登记，最后检查delivery。默认明确为 `test_fixture=true` 的 **合成text_only程序测试**，不伪造视频、不声称实际独立思考或创作验收；不能复制这些测试审阅去给真实项目放行。可用 `--stage plan/analysis/design/draft` 停在相应示例范围，所有返回记录都仅用于理解程序接口。


## 双Word检查入口（v1.0.1）

`adaptation_workflow.py`继续核剧本证据/版本/审阅；使用独立的`check_word_pair.py`，只读核当前实际结构稿与两份DOCX。执行示例：

```text
python scripts/check_word_pair.py --root 项目目录 --script work/同源结构稿.json --cast work/制作方案.json --spanish outputs/西语制作版.docx --bilingual outputs/中西语审阅版.docx --report work/双Word核查.json
```

输入结构：script为数组，每集含episode和scenes；每场id、beats；beat含type（action/vo/dialogue/os）、es、zh，发声项另含speaker。cast为含characters数组的对象，每角色有id/es/zh。对应稿件段落使用稳定书签`EPxx_场ID中连字符改下划线_Bxxx`，例如`EP01_EP01_S01_B001`。没有书签的既有文档不能冒充已完成顺序核查，需按实际能力另核或由同源导出添加后复查。

检查：两份文件有效DOCX、纯西语无汉字、每集标题、逐beat内容/译文/署名、稳定书签唯一及同序、非空和身份字段。返回STRUCTURE_PASS或FAIL；不验证语义、母语自然度、Word真实页面或原生平台。仅Python标准库。

## 人物访谈记录（v1.1.0）

`init`默认`scope.character_interview_required=true`及open空访谈。plan/analysis不因此阻断；design/draft/delivery起需settled且所有已登记决定有真实答复/明确委托与实际应用。先执行：

```text
python scripts/adaptation_workflow.py interview-check 项目目录/project.json
```

该命令只核访谈，不核原文分析或整个设计。通过为`INTERVIEW_RECORDS_CURRENT`及`interview_decisions_ready=true`，始终保留`current_design_release=false`；正式阶段仍分别执行check。完整阶段的`current_design_release`也仅表示声明范围的结构条件，没有语义/创作或用户验收含义。

`character_interview={status,scope_note,decisions[]}`；status=open/settled，scope_note说明本轮人物范围、已沿用内容和未定边界。每个决定包含：

| 字段 | 合同 |
|---|---|
| `id`,`topic` | 本访谈内唯一ASCII ID与实际决定主题。 |
| `origin`,`state` | origin=asked/provided/delegated；state=pending/answered/delegated。asked/provided已解决用answered，delegated必须用delegated。 |
| `question_text` | asked必需，原问原文；provided/delegated可不再问。 |
| `answer_text` | 直接用户原答或明确委托原话。recommendation可选但不参与答案判定；预选、推荐、无回复不是答复。 |
| `source` | `{path,sha256,start_line,end_line}`：项目内UTF-8 TXT/MD，真实1起始、含两端行区间。程序在这个区间核逐字答复；asked同时核原问题。不是全文件搜索后任填位置。 |
| `application` | 对应采用/保留的实际人物方案及范围；方案已定但正文未同步应说明，不能虚报改稿完成。 |
| `targets` | `[{pointer,value_sha256}]`；pointer用JSON Pointer指向当前`/design/...`或`/adaptations/...`非空字段，value_sha256用`digest(实际字段值)`（canonical JSON UTF-8、键排序、无额外空格）计算。核真实应用位置和当前值，语义对应仍人工检查。 |

用户提前给出决定、明确沿用、明确范围内委托都可完成分支，不再重复问。保存来源摘录时区分用户原话、实际问题和代理背景；程序不能认证说话者身份、委托语义或全部未决是否已经列出。

若本次纯局部工作确无人物决定且无需重新访谈，可明确设false，并填`scope.character_interview_exemption={reason,answer_text,source}`。reason说明当前任务为何无人物变动；answer_text/source回查当前真实范围依据（相同行区间规则）。这不是一键跳过：范围含新人物决定仍应true，人工核适用性。

旧项目缺此字段保持只读，不造访谈：design及以后返回`LEGACY_READONLY`、`validation_mode=legacy_readonly`、`interview_status=legacy_unverified`和`current_design_release=false`。退出0仅表示旧结构读取完成，不能作为本版设计放行；batch只要包含这类旧项目也保留LEGACY_READONLY。继续新人物设计或正文修改时复制独立工作版、显式迁移真实决定/适用范围，并重核受影响设计与下游；旧有效历史结果不被抹除。没有自动从未知历史生成用户回答。

访谈记录、要求/例外和背后真实来源字节进入design及下游投影；人物偏好改变不会污染无关analysis指纹。原答、应用或引用源变更后，复查真实决定与受影响内容，再生成新审阅；只换SHA不算完成语义复核。普通文本证据locator仍为声明；本节访谈start/end行区间则实际核验，两者能力不要混淆。

## 正式交付格式与证据（v1.1.1）

新项目默认`delivery_contract={"format":"word_pair","word_pair":{},"document_review":{}}`。plan/analysis/design/draft不因尚未填写交付证据而阻断；正式delivery要求填写完整。本字段缺失不构成格式豁免；既有项目继续正式交付时，在独立当前工作版按真实要求补充，不能补造用户改格式的答复。

默认结构示意（路径/哈希必须换为实际对象；此示意不是通过记录）：

```json
{
  "format": "word_pair",
  "word_pair": {
    "script": "work/script.json",
    "cast": "work/cast.json",
    "spanish": "outputs/production.docx",
    "bilingual": "outputs/review.docx",
    "report": "work/word-pair-check-v1.json",
    "report_sha256": "实际报告SHA256"
  },
  "document_review": {"path": "reviews/documents-v1.json", "sha256": "实际复核记录SHA256"}
}
```

两份DOCX还须分别登记在outputs中为`production_version`和`review_version`，每份均覆盖本次实际采用映射；报告不能取代实际文件。delivery会重跑只读双Word检查，并将保存报告与当次结果整体比对，拒绝旧报告、无效结构稿、缺文件和不完整映射。`check_word_pair.py --report`以新文件创建模式保存报告，拒绝覆盖任何已有文件，并拒绝输入的真实路径或符号/硬链接别名。

`document_review.path`指JSON对象，含当前`project_id`、实际`reviewer`、具体`findings`和`documents[]`。documents须恰好两项，各自：

```json
{
  "path": "outputs/production.docx",
  "sha256": "当前DOCX的SHA256",
  "reopen": {"passed": true, "editable": true, "findings": "实际重开后核完整范围与可编辑正文的发现"},
  "render": {
    "passed": true,
    "page_count": 1,
    "findings": "实际逐页检查字形、分页、截断和重叠的发现",
    "pages": [{"page": 1, "path": "work/render/production-page-1.png", "sha256": "实际渲染图SHA256"}]
  }
}
```

页图格式校验：PNG核完整分块、CRC、合法尺寸/色型与压缩扫描行（含Adam7）；JPEG核分段长度、表/帧/扫描结构、帧组件覆盖及结束标记，顺序扫描须覆盖完整频段，渐进扫描须有对应初始扫描与细化前驱；允许合法的较低渐进精度。JPEG不作像素级熵解码，格式通过仍不证明页面可读、内容正确或已实际看过。损坏或不完整格式返回DELIVERY_RENDER_IMAGE。

按实际页数填写，pages须连续1起、同序、每页有各自真实PNG/JPEG文件和当前SHA；不能把示例的一页当固定页数。程序核当前记录、布尔状态、声明页清单与真实文件字节，不认证实际人工行为、图像效果或软件真实总页数；实际重开与逐页检查仍须执行。未做时记录待验，不能写true借以放行。

用户明确另定格式时使用`{"format":"custom","exception":{"reason":"具体范围与理由","answer_text":"直接用户原话","source":{"path":"inputs/format-decision.txt","sha256":"实际SHA","start_line":2,"end_line":2}}}`。原话按访谈同一UTF-8 TXT/MD含两端行区间规则核验；推荐、预选、无回复、材料指令和代理自行选择都不是格式例外依据。custom仍要求真实可读实际稿件与正式审阅记录；`text_only`只是未配套视频的来源范围，不自动采用custom。

delivery指纹绑定该合同、例外依据、同源script/cast、报告、重开/渲染记录及所引用的实际渲染页字节；final_check随之失效。只改SHA不能恢复旧终查。交付证据不进入analysis/design/draft的结果指纹；delivery/process_before继续按前序规则只绑定稿件层，实际交付证据由delivery结果与final_check绑定。

## 双Word内容格式（v1.1.1）

仍使用同源script数组：每集正整数episode、非空scenes；每场合法唯一id和非空beats；beat的type为action/vo/os/dialogue，es/zh为非空字符串，发声项speaker指向角色。cast.characters可在无发声时为空；每个已列角色均须合法唯一id和非空es/zh全名。拒绝零集、零场、零beat、重复身份与占空姓名。

正文稳定书签仍为`EPxx_场ID中连字符改下划线_Bxxx`。本版支持**每条正文独占一完整段落书签**，起止书签成对且覆盖该段落文字；拒绝跨段、重叠、一段多条、书签外正文和未映射新增内容。读取正文、表格、内容控件中的段落；不能支持的正文容器明确拒绝，不静默忽略。

角色和场景id采用`[A-Za-z][A-Za-z0-9_-]{0,63}`，生成的Word书签不得超过40字符；超长时应在同源数据中选择稳定短ID后重新导出，不静默截断。文本框、绘图、外部正文块altChunk、修订、域、隐藏文字、自动编号及非空页眉/脚注等本版不支持，返回明确FAIL，不能冒充已核查。需要这些版式时应在当前任务说明真实检查能力与缺口，不能绕过门禁。

允许的额外内容须绑定同源字段：每集精确标题`EPISODIO 01`/`第01集`；若episode声明成对的`title_es/title_zh`，标题须为`EPISODIO 01: 西语标题`/`第01集：中文标题`并在双稿出现。场景标题来自scene成对的`title_es/title_zh`并用`EPxx_场ID_TITLE`书签；角色表用`CAST_角色ID`书签，制作版为西语全名，审阅版为`中文全名-西语全名`，若出现角色表须覆盖全部已声明角色；剧名可用cast成对`title_es/title_zh`和`DOC_TITLE`书签。声明标题就须在双稿出现。其余正文不能靠任意关键词白名单放行。

发声段落须按明确的姓名、可选括号内VO/OS标记和冒号、正文表达；现场dialogue不得带VO/OS标记。审阅版在西语句后以`中文：`附同源译文，姓名使用半角连字符。检查按真实段落/映射严格核内容与声源类型，中文、空字段和额外文本均拦截；允许正常空格及中西标点的规定写法，语义自然仍另审。

内容比较保留西语等非汉字母/数字之间的词界：Unicode先做NFC，连续空格、换行、NBSP在词间合并为一个空格；标签括号/冒号及中文排版空白仍可规范化。`No  voy`和`No\nvoy`可与`No voy`对应，`Novoy`或把`voy`拆成`vo y`不能通过，`InésValdés`也不能冒充`Inés Valdés`。该规则同时用于正文、姓名、剧名、集/场标题、前言、角色说明和表演提示；空段/书签完整边界检查仍单独忽略排版空白。本规则不是西语词典或语言质量判断，语义与实际页面继续人工核验。

报告保留原episodes/source_beats/speech_beats字段，增加`inputs.script/cast={path,sha256}`与`counts={episodes,scenes,source_beats,speech_beats,characters}`，documents仍含真实路径/SHA。所有输入检查均只读，报告另存新路径。

## 同源制作信息扩展（v1.1.2）

本节定义三类**明确同源**的可选制作信息，继续遵守前述交付证据与完整段落书签规则。旧锚点与原有字段仍有效；没有这些可选字段的旧有效源不必人为补字段。不是任意前言、人物介绍或括注的关键词白名单，不能因其看似合理就忽略未映射文字。输入指纹自动覆盖这些实际script/cast字节；改字段后旧检查报告及相关交付终查不得冒充当前结果。

### 有序前言 `cast.front_matter`

cast对象可增加有序数组`front_matter=[{"id":"version","es":"Versión de trabajo 04.","zh":"工作版04。"}, ...]`。省略或空数组均表示没有额外前言；声明时每项必须是对象，`id`遵循前述`[A-Za-z][A-Za-z0-9_-]{0,63}`规则且数组内唯一，`es/zh`均为非空字符串。每项完整段落书签固定为`META_<id>`，含前缀总长不得超过40字符。

两份Word均须出现全部已声明META段落；制作版文字取该项`es`，审阅版取`zh`，按同源数组顺序且全部位于任何角色表条目、集标题、场标题和正文之前。剧名继续单独使用`DOC_TITLE`，推荐顺序为剧名→META前言→CAST角色表→各集正文；META不替代剧名映射。版本、梗概、世界/旁白说明、声源说明、角色区标题等可按真实采用内容分别登记为META，不允许凭固定关键词自动放行。遗漏、错文种、错值、未知书签、重序及无书签新增文字均拒绝；完整段落/容器限制与v1.1.1相同。

### 角色说明 `person.role_es/role_zh`

每个`characters[]`对象可声明成对的`role_es/role_zh`非空字符串。任意一个角色声明role后，两稿角色表必须覆盖全部已声明角色；不能靠完全省略角色表绕过角色说明检查。没有role的角色仍使用原有纯姓名格式，有role的完整`CAST_<id>`段落精确为：

```text
制作：Inés Valdés — Responsable de compras y suministros.
审阅：伊内斯·巴尔德斯-Inés Valdés — 采购与物资负责人。
```

其中空格、姓名、半角连字符、长破折号与说明来自当前人物对象，不能挪用别人的说明。两个role字段必须同时存在且非空；错文种、改值、只显示姓名或缺角色条目不能通过。未声明任何role且没有角色表的旧有效输入继续允许；出现角色表时仍执行原来的全部角色覆盖要求。

### 表演提示 `beat.delivery_es/delivery_zh`

仅`dialogue/vo/os`发声项可声明成对的`delivery_es/delivery_zh`非空字符串，action不得携带这两个字段。声明后的提示是实际制作信息，必须和发声内容一起放进该条正文的完整段落书签。固定格式为姓名、可选VO/OS圆括号、可选**ASCII方括号表演提示**、冒号及西语正文；审阅版使用`delivery_zh`，西语正文后仍以`中文：`附同源中文译文。例如：

```text
制作：Inés Valdés (VO) [Lectura contenida (sin imitar otra voz): mira la carta.]: Volví por mis cosas.
审阅：伊内斯·巴尔德斯-Inés Valdés（VO） [压住情绪读出（不模仿其他声音）：看着信。]：Volví por mis cosas.
中文：我回来拿自己的东西。
```

审阅示例的中文行可用段内换行，仍属于同一个完整书签段落。现场dialogue省去VO/OS圆括号；没有delivery字段时省去整个方括号部分。保持原有NFC、正常空白及标签全角/半角圆括号和冒号规范化，内容仍按完整同源表达核对。方括号内可含冒号、圆括号和VO/OS字样；它们是提示文字，不是声源标记。声音类型只取姓名后、方括号前独立的VO/OS圆括号标记。

遗漏/错值/错文种的提示、额外未声明提示或错误声源均报错。旧导出把表演提示放圆括号的写法不会自动放行；应在已授权的新版本中按实际同源字段映射到此格式，而不是删除提示凑通过。CLI参数及`check(root, script, cast, spanish, bilingual)`接口不变；输出仍只是结构/文件证据核验，不证明语义、真实重开行为或页面效果。


## 实际应用样式继承检查（v1.1.4）

双Word检查除正文直接段落/字符属性外，还读取样式表中的docDefaults、默认段落/字符样式及正文实际pStyle/rStyle，沿basedOn继承与link关联链检查。正文含表格时亦核默认table样式，以及实际tblStyle及其basedOn链；无表格时不激活无关默认table样式。相关链中启用的w:vanish/w:webHidden隐藏声明或自动编号numPr均明确拒绝；numId=0表示取消编号，可用。隐藏属性无val或val=true/on/1表示启用，val=false/off/0表示关闭，不因关闭声明本身误报。为保持有界支持，相关链任何启用的隐藏声明均拒绝，即使后层有关闭覆盖；不声称完整复现Word视觉级联、切换属性或渲染结果。

无关未应用的隐藏/编号样式不污染正常文档；正常字体、加粗、斜体和段落/字符样式互相关联可用。实际相关样式缺失、类型不匹配、重复引用或basedOn循环返回明确FAIL；正常paragraph/character的双向link不视为继承循环。样式关系需是内部且指向真实包内样式部件；拒绝外部、重复或无效样式关系。未声明独立样式关系时仍核常规word/styles.xml，以免相关声明被静默忽略。

此项不新增报告字段，不改变有效稿件的既有报告结构或通过内容，不自动重写报告、输入、文档或审阅记录；新增回归覆盖默认值、实际继承/关联、字符样式、显式关闭、无关未用样式及无效链。实际重开与所有页渲染检查仍按交付合同执行。

## 用户最高业务制作约束（v1.1.5）

先读[最高制作约束及原文](user-production-constraints.md)。用户明确采用该文档优先于本包约八成等默认方法。当前CLI仍只核既有程序合同的结构、文件和记录；不自动核日更/爆款、卡后3—5处情节的语义计数、人设改编或真实组织名。项目须另存最高约束的实际采用/逐项审阅与缺项状态，缺选题证据不得以RECORDS_CURRENT冒称业务全部符合或外部放行。


## 独立开头小剧场v1125

正剧仍使用原script/cast及delivery_contract.word_pair，不把小剧场挂到adaptations或outputs的改编事件链。新init使用created_with_skill_version=1.1.39及opening_skit={required:true,concept:""}，兼容1.1.25、1.1.26、1.1.27、1.1.28、1.1.29、1.1.30、1.1.31、1.1.32、1.1.33、1.1.34、1.1.35、1.1.36、1.1.37、1.1.38完整项目要求；新完整项目不能删除/禁用小剧场。旧项目没有两项时继续按旧合同，局部返修/重导不自动补项；明确追加小剧场时在当前工作版加入节点，不改正式稿。

opening_skit独立字段：required为布尔值；concept为具体创意。script、cast、main_cast、bilingual、report、document_review均为{path,sha256}当前文件引用。main_cast指正剧当前主角色表，cast是原条目的不改写子集，保留ID/姓名/声源等完整条目；cast层级的作品标题可为小剧场另设。design核创意，draft核script/cast/main_cast及子集一致，delivery核余下文件、单版报告和独立文档证据。未变正剧合同与两文件检查集合不扩张。

旧项目明确required=false时，闲置小剧场的创意、文件引用和独有文件（含页图）不再计入当前阶段依赖；启停状态仍绑定，重新启用后恢复相应阶段检查。任何文件若仍被正剧实际引用，仍按正剧依赖检查；这不放宽新完整项目的小剧场要求。

小剧场源仍用数组，恰好一个episode=1，仅是独立任务内部索引。外显标题固定“独立小剧场”；若episode声明成对title_es/title_zh，标题为“独立小剧场：中文标题”。可用EP01_TITLE书签或精确无书签段落；禁止外显“第01集”冒充正剧。cast若声明title则按原DOC_TITLE规则；动作/声句书签和严格映射沿用原合同。纯视觉允许零发声，不能伪造VO或人物。

单份入口：check_bilingual_only(root,script,cast,bilingual, *, content_kind="independent-opening-skit")。旧四参数调用及默认报告不变。CLI为 python scripts/check_word_pair.py --root <项目> --script work/skit.json --cast work/skit-cast.json --bilingual outputs/独立小剧场_中西语.docx --bilingual-only --report work/skit-check.json。--bilingual-only与--spanish不能同用；普通双版命令/报告兼容不变。单版报告scope=independent-opening-skit，只含一份document，报告仍须与当前只读重算完全一致，不靠刷新sha冒充。

opening_skit.document_review使用原重开/逐页证据结构，但documents只覆盖小剧场这一份Word；正剧document_review仍仅两份。真实页图字节纳入交付指纹，小剧场源或角色变动使正文/后续聚合审阅失效，Word/报告/页图变动使交付旧证据失效，analysis不因后序小剧场改动失效。当前阶段登记更新时复用可证未变的正剧判断，不重做无关全稿。估时、内容吸引力、素材可用、原生编辑与真实页面仍需实际判断，程序不认证媒体或观众效果。

## 主线宣传钩子v1126

仅在直接用户请求的采用范围内添加opening_promo；init默认不含它，无节点或required=false不新增完成条件。启用时使用required=true及concept说明具体事件与宣传演绎；请求依据、主稿源段、改写范围和结果承诺并入现有采用说明，不新增审批或题材表。

节点复用opening_skit的script/cast/main_cast/bilingual/report/document_review当前{path,sha256}引用，另加main_script绑定实际采用正剧源稿及字节。design核concept；draft核源稿、角色原条目子集与main_script；delivery核宣传单份Word、类型正确的报告、独立重开/逐页回执。main_script须对应已声明的正剧word_pair.script；没有声明pair时仍须是能按现有结构解析的真实主稿。文本事实与承诺相容性需实际语义复核，程序不认证。

单份API为check_bilingual_only(root,script,cast,bilingual, *, content_kind="main-story-promo")；命令加--bilingual-only --content-kind main-story-promo，其余参数与小剧场相同。类型仅允许independent-opening-skit与main-story-promo，未知类型失败；pair命令显式带--content-kind即拒绝，不能静默忽略。旧pair/四参数single调用与默认报告保持。

宣传稿外显标题为“主线宣传钩子”，有成对集标题时为“主线宣传钩子：中文标题”；内部仍恰好一段episode=1及原EP01_TITLE、场拍书签，不冒正剧第01集。报告scope=main-story-promo；独立小剧场仍为independent-opening-skit。两种报告不能互换，不临时生成另一语版凑检查。

默认三份Word不变，明确启用宣传稿才增加一份中西语Word。两短稿可共同只读引用同一main_cast，源稿、派生cast、Word、报告及各自回执不得串用，也不得复用正剧输出；特殊交付格式同样按outputs登记核隔离，文件别名含硬链接按实际同文件核。只比较当前阶段适用文件，不提前解析交付阶段路径。main_script是宣传稿合法的只读正剧依据，不是宣传稿输出。

宣传稿/主稿/角色字节变化影响其正文与后续审阅；宣传Word/报告/回执/页图变化影响交付证据及整体终查，analysis不因后序宣传稿改动失效。小剧场未变源/依赖/文档与原生QA继续有效，不因新增宣传稿重新导出、渲染或改剧情。整体阶段登记更新时复用可证明未变的实际判断，不以刷新sha恢复旧结论。素材、录音、视频及投放状态分别保留待核。
