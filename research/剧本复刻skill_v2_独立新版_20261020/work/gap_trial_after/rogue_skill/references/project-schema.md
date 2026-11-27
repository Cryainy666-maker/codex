# 固定程序内部接口

这是给执行智能体的接口，不能让用户承担JSON编写。所有文件引用为`{"path":"相对路径","sha256":"实际64位指纹"}`；真实原文件和引用字节改变会阻断。指纹不是审阅正确性的证明。

## project.json

`schema_version:2`、`project_id`、`mode:faithful|reference`、`task_decision`（当前用户来源/采用决定原文文件引用）、`sources`、`source_priority`、`ledger`、`roles`；正文阶段另有`title_es`、`title_zh`、`draft`、`localization_profile`。源优先级是采用顺序，必须列出每个source ID一次；具体采用由实际任务决定。

sources每条包含id/path/sha256/kind。kind=text时按UTF-8行定位，docx按正文段落定位，media时另有transcript文件引用；媒体实听/转写真实性仍要实际核。共同本地化profile从localization/templates/project-profile.json建立，语言面向西班牙和拉美，故事地域另设。source不强加尚未进入的正文依赖；draft和compile用plan保留待核项，review和delivery用production核实当前采用项。没有采用实图设计时不造图片依赖；已声明采用的研究、概念和地域须真实核实。

可选payment_boundary：status=confirmed时有last_free_episode和first_paid_episode，必须是源账出现顺序的相邻两集；status=proposed不冒称采纳；not_applicable附reason。不把付费卡点和剪辑对拍混淆。

## ledger.json

`units`为按源出现顺序的对象列表。每条：唯一id、source_id、locator={start,end}（一基含端点）、quote（真实原话/事件，必须在定位区间可找到）、episode、kind=speech|action、speaker_id、channel=VO|OS|live|offscreen_live|phone|none、facts。

speech必须对应真实角色ID且声型不是none。action不配声音，speaker_id=null/channel=none。facts为需要机械保护的执行者、对象、方式、道具、数量、先后、条件、证据、结果等结构记录；按本源实际内容填，不造空词条凑数。参考改编的必须保留内容标protected=true。源账不是原件替代品。

## roles.json 与 draft.json

roles={roles:[{id,name_es,name_zh,...}]}。同一身份用同一ID，现场/电话/旁白不借画内听者身份；西语姓名唯一，审阅显示中文名-西文名。已有设定可保留extra字段。

draft={entries:[{id,episode,kind,speaker_id,channel,source_ids:[源ID],text_es,text_zh,facts}],adaptation_decisions:[{source_id,reason}]}。一个源长句拆多条时各条只指该source ID，显式split_part=1..N及split_total=N，均为真实整数，按实际出现顺序完整登记；顺读核未完句与情绪，不能把程序分块数量当叙事质量。reference的原创entry可以source_ids=[]并给creation_reason，未采用源单元写理由。faithful不默许新情节或改发声者。

## 当前审阅

project.review_scope明确列source_fidelity/localization_semantics/bilingual_semantics；project.reviews指reviews.json。reviews.reviews各条含kind、reviewer、status=PASS、evidence、initial_judgment、reviewed_inputs（file ref列表）、project_content_sha256及review_basis_sha256。check的content_inputs和project_content_sha256给出需覆盖的当前内容版本；review_basis_sha256为当前技能根manifest.json的指纹，绑定已登记的程序、规则及共同模块。按实际重开源稿/正文/设定后写审阅，不能直接复制检查输出伪造PASS。包变化后先判断受影响职责，实际补复核和当前记录再重跑；未变正文的有效语义观察可沿用，不要求无关改动也整剧重读，但不能只更新指纹冒充复核。

同一kind至少两位不同实际审阅者。reviews.consensus每种kind一条，含total_points、agreed_points、blocking_issues、agreement_evidence文件引用。分母先冻结，pending/disagree留分母；当前实质一致至少0.9且无阻塞。最初判断与最终观察分文件，留真实时序。程序只核记录，无法识别假名、伪造阅读或语义误判。

## 双版和Word交付

project.delivery指编译后的delivery-draft.json，production/review分别含text_file、docx_file、visual_review。页面记录必须有status=PASS、reviewer、docx_sha256、evidence文件及page_images=[文件引用]。实际渲染/逐页看图后才能写PASS；渲染工具不可用则保持UNVERIFIED，delivery仍阻断。Word文件先核可读OOXML和正文段落与当前同源视图一致，存在/结构通过不算页面验收。

CLI的source/draft/review/delivery只检查本阶段及必要前提；compile仅产生DRAFT草稿，不宣称语义或页面通过。--report使用外部新文件；--out为父目录已存在的新目录，不写技能目录、不覆盖原件或旧交付。Python3.10+标准库。保存失败或异常只报BLOCKED，不使用旧报告冒通过。
