# 剧本段固定程序合同 v1

本程序只管总流程 **剧本 → 资产 → 提示词** 中的剧本段。`design` 指剧本差异化方案；`delivery` 指本次范围的剧本交付记录就绪。它不表示图片、素材码、试声、逐镜提示词、平台绑定或媒体效果已经完成。

Python 3.9 及以上，仅标准库，离线，不读本机专用路径。所有项目内文件引用使用相对项目 JSON 所在目录的正斜杠路径；拒绝绝对路径、向上越界与通过符号链接逃出项目。整个项目目录搬走后，记录仍可验证。不同剧必须独立项目、独立 `project_id`；不能借用另一剧的记录或审阅。

## 命令与退出码

在技能目录运行，`python` 指运行环境实际可用的 Python 3.9+：

```text
python scripts/adaptation_workflow.py init projects/drama-a/project.json --id drama-a --title "剧名"
python scripts/adaptation_workflow.py register-source projects/drama-a/project.json --id src-novel --role novel --path inputs/novel.docx
python scripts/adaptation_workflow.py register-source projects/drama-a/project.json --id src-script --role hit_script --path inputs/hit-script.md
python scripts/adaptation_workflow.py register-source projects/drama-a/project.json --id src-video --role hit_video --path inputs/hit.mp4
python scripts/adaptation_workflow.py check projects/drama-a/project.json --stage plan
python scripts/adaptation_workflow.py status projects/drama-a/project.json
python scripts/adaptation_workflow.py snapshot projects/drama-a/project.json --stage analysis --kind process_before --out reviews/analysis-before-freeze.json
python scripts/adaptation_workflow.py record-review projects/drama-a/project.json --file reviews/analysis-before-review.json
python scripts/adaptation_workflow.py check projects/drama-a/project.json --stage delivery
python scripts/adaptation_workflow.py batch projects/drama-a/project.json projects/drama-b/project.json --stage design
python scripts/adaptation_workflow.py report projects/drama-a/project.json --stage draft
python scripts/adaptation_workflow.py describe
```

`check`、`status`、`report`、`batch`、`describe` 只读；不会偷偷更新文件 SHA 或替旧审阅续期。`init`、`snapshot` 拒绝覆盖已有文件。`register-source` 明确登记真实文件 SHA，拒绝已有记录 ID；只登记为 `registered`，不会自动宣称读过、看过或听过。`record-review` 明确登记真实审阅文件及依赖指纹；同 ID 不覆盖，复审使用新 ID。两个登记命令在项目 JSON 旁保留带时间戳的旧版备份。没有隐式下载、网络或生产操作。

退出码：`0` 表示本命令按记录合同完成，`1` 表示指定阶段或批量中有项目未通过，`2` 表示命令、输入或文件操作错误。`status` 总是输出逐阶段与逐审阅明细，退出 `0` 只表示状态读取完成；不能只看退出码宣布交付通过。

`plan` 可没有材料，结果明确为 `PLANNING_PARTIAL`。analysis/design/draft 通过仅为 `STRUCTURE_ONLY`，允许局部分析、讨论和未验草稿；delivery 通过才是 `RECORDS_CURRENT`：本次声明范围的正式剧本交付所需结构、证据和版本记录当前有效。两者都不证明内容质量或商业效果。失败项目在批量中逐项保留，任何一剧失败会令批量失败，不平均分、不跨剧补数。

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
| `sources` | `{id,project_id,role,path,sha256,coverage}`。coverage 见下节。 |
| `evidence` | 具体原文/观察证据，见下节。 |
| `original_events` | `{id,project_id,summary,content_type,evidence_ids,mechanism_ids}`。`content_type=narration/dialogue/action/mixed`；每个原事件要有爆火短剧剧本文本证据。 |
| `mechanisms` | `{id,project_id,attraction,conditions[],failure_modes[],evidence_ids[],event_ids[]}`；默认 `basis=reference`，事件与机制必须双向一致。原创功能可显式 `basis=creative_hypothesis`，增加具体 `creation_note`，允许空 evidence_ids/event_ids，不冒充原剧研究；成立条件和失效条件照常必需。 |
| `novel_resources` | `{id,project_id,resource,limits,evidence_ids[]}`；至少一条引用必须来自小说真实原文。 |
| `adaptations` | `{id,project_id,original_event_ids[],mechanism_ids[],novel_resource_ids[],decision,new_event,decision_reason,conditions_in_new,continuation,later_payoff}`。`decision=retain/adapt/replace/omit/add`；add允许空原事件列表，其新增内容不能充作原事件覆盖。其他decision仍需具体原事件。novel_resource_ids可为空，但此时必须有具体 `novel_basis_note` 说明无直接对应/原创及理由。非空真实小说资源不强制新增该字段。即使省略也要明确理由及后文如何承接。 |
| `design` | `opening/characters/props/locale/downstream` 五项，每项 `{decision,reason,adaptation_ids[]}`；可以说明保持或改变及理由，不要求每项都改变。 |
| `retention_assessment` | 原剧具体情节约八成保留的人工语义评估，见专节。 |
| `substantive_points` | 独立复核实质问题，`{id,stage,function_id,question,blocking}`；function_id是必需的非空稳定功能/方案ID，字符规则同记录ID。按阶段、按功能/方案分别列明并冻结，见审阅专节。 |
| `record_guidance` | 模板内可选字段提示，仅解释填写规则，不是分析结果或审阅证据，不用于代替真实记录。 |
| `outputs` | `{id,project_id,stage,kind,path,sha256,description,adaptation_ids[]}`。`stage=draft/delivery`；`kind=draft/review_version/production_version/support`。须真实非空文件，文本稿不能只是 TODO 等占位。至少有一份非support实际稿件，本次采用且非omit的改编记录须出现在稿件清单 adaptation_ids 中。可将角色/场景/道具/声音需求、连续性清单登记为 support。素材真图、真实资产码、试声由后续资产段确认。 |
| `reviews` | 由 `record-review` 登记的版本记录，不凭手填 `agree=true` 代替审阅文件。 |

固定检查的链为：**具体内容证据 → 吸引机制 → 成立条件 → 小说基础或无直接对应的明确说明 → 改编决定 → 后文承接/兑现**。全项目仍须真实小说分析，所需原事件仍须真实reference机制。原创桥梁不被迫虚构小说引文或挂上无关原事件；明确标记creative_hypothesis的新功能仍需具体创作依据、成立/失效条件和前后承接，不会被统计为已从原剧研究得到。程序检查非空、枚举、ID、引用、关联一致性和真实文件；判断每环是否有说服力仍需人审。不会因为把原剧道具换名就自动认定差异化成功。

原创新增可记为 `decision=add, original_event_ids=[], novel_resource_ids=[]`，同时填写 `novel_basis_note`、机制引用、new_event、decision_reason、conditions_in_new、continuation、later_payoff。若引用已有原事件作上下文，add也不会替这些事件满足覆盖要求；原事件仍需单独的retain/adapt/replace/omit对照。新增不增加原剧事件清单，不进入原剧分母；它仍在当前原→新对照指纹中，因此改动新增内容后需要重做相应人工语义评估。原剧保留率不按事件数量计算。实际采用的add也必须出现在稿件清单中，不能因没有原事件ID而漏交。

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

视频证据：`{id,project_id,source_id,kind:"video_observation",locator,finding,observation:{basis:"direct_view_listen",visual,audio,observed_by}}`。`source_id` 必须是 `hit_video`。visual 与 audio 写实际可视/可听观察；静音也具体说明。视频只核真实文件、SHA、位置声明与观察记录，不解码验证观看，不把存在、脚本文字或 direct_view_listen 字段本身当成真正看听证明。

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

`comparison_fingerprint` 绑定本剧原事件、事件范围和原→新对照。改对照后旧人工估计失效，重新对照并填写新判断；只更新 SHA 不能使旧审阅恢复。没有要求机械强改20%，也没有把全部原开头、角色动机或道具锁死。

## 审阅、冻结与九成算法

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

程序按冻结点里的 **function_id** 分组，每个功能/方案以自己的冻结问题数为分母，统计 **a与b都为agree** 的问题数，各组独立计算是否≥90%，且每组阻断问题必须关闭；stage只有全部组通过才通过。一个功能9点全agree、另一个功能1点disagree时，总体虽为90%，仍拒绝第二功能，不能用平均数掩盖。单功能10点里9点双方agree、余下1点非阻断pending，可达到该功能90%。

每个冻结问题必须恰好出现一次，拒绝遗漏、重复、临时换分母、改分组和表外添点；讨论值只能是 agree/disagree/pending。讨论仍只引用point_id，分组只能取冻结点，不能通过在讨论文件另填function_id改变它。全部 blocking 问题必须双方agree、有具体 resolution 且 blocking_resolved=true。两份初判必须是不同路径、不同命名审阅者、逐点有自己的判断和理由。a/b 按冻结初判列表的两位审阅者顺序对应。布尔 agree、手填90%、笼统“通过”不能代替逐点记录。这是讨论一致比例，不能冒充质量评分或八成情节保留率。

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

`adaptation_workflow.py`继续核剧本证据/版本/审阅；本次新增独立的`check_word_pair.py`，只读核当前实际结构稿与两份DOCX。执行示例：

```text
python scripts/check_word_pair.py --root 项目目录 --script work/同源结构稿.json --cast work/制作方案.json --spanish outputs/西语制作版.docx --bilingual outputs/中西语审阅版.docx --report work/双Word核查.json
```

输入结构：script为数组，每集含episode和scenes；每场id、beats；beat含type（action/vo/dialogue/os）、es、zh，发声项另含speaker。cast为含characters数组的对象，每角色有id/es/zh。对应稿件段落使用稳定书签`EPxx_场ID中连字符改下划线_Bxxx`，例如`EP01_EP01_S01_B001`。没有书签的既有文档不能冒充已完成顺序核查，需按实际能力另核或由同源导出添加后复查。

检查：两份文件有效DOCX、纯西语无汉字、每集标题、逐beat内容/译文/署名、稳定书签唯一及同序、非空和身份字段。返回STRUCTURE_PASS或FAIL；不验证语义、母语自然度、Word真实页面或原生平台。仅Python标准库。
