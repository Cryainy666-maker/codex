# 项目配置与一份任务记录

单项规划或提示词可以在回复中记决定，不强迫用户填表。多资产、生成、编辑、审图和交接用[空模板](../templates/project-record.json)在任务目录创建 work/任务记录.json；本包自身只读。一份记录可同时承接设计、调用、三阶段检查与当前清单，避免每步另建报告。

## 开工配置

| 字段/决定 | 写什么 |
|---|---|
| mode | plan / prompts / generate / edit / review，按用户当前授权判断 |
| profile | neutral-spanish / latam / spain / general；新西语用neutral-spanish表示国际化语言与双区域研究，故事/参考地域独立配置。已锁latam/spain分支保留，其他语言用general |
| localization_profile | 当前语言、故事世界、研究范围与市场依据的配置文件；按本地化模块填写，记录不重复维护同一值 |
| source_files | 当前剧本/设计要求、已有清单和反馈的真实可访问位置 |
| output_root | 使用者选择的任务根，downloads/work/outputs均相对此处；不靠不确定的当前目录 |
| required_independent | 当前项目是否强制独审；默认false，宿主或用户明确要求时改true |
| capabilities | 逐项可用/不可用/未知及依据；unknown不能当作可用 |
| naming / batch | 继承项目；无命名约定时用资产ID_名称_Cv01，默认每批最多5个独立新文件可调整 |
| scope | 可新增/编辑/仅审/保留的具体对象，暂停与预算 |
| checks | first方案、second真实结果、general交付终查，初始pending；不适用写理由 |

helper只辅助初始化和文件校验，不判断宿主能力、资产语义或图像审美。包的“文件完整”状态不能写入资产的实图通过状态。

## 每项资产保留什么

- entity_id持续表示实体；asset_id表示具体资产/状态；version表示候选修订；平台原生代号另列，不能混同。
- purpose及source_basis：剧情用途、角色性格/场景事件的真实依据；单项原创可使用明确设计需求。
- design：人物脸/体态/服装/识别锚点，动物结构与标记，道具正面/轴/连接，场景地域时代/固定锚点/允许陈设/动线及摄影方案。地域专项字段按共同设计和当前分支落实。
- planned_prompt、planned_inputs：拟提交的完整提示词及图像用途；与真正调用分开。
- research_references、required_reference_bindings、edit_sources、calls：按下节保留真实关系。
- output：实际结果位置、真实可得哈希、尺寸与格式；没有输出就null。
- visual_review：逐幅或场景的实际观察、缺陷及pending / usable_candidate / needs_fix / unverifiable。不以自填比例/相似度分数冒充测量。
- continuity_review：适用的母图和邻图关系；未做写not_tested。
- adoption：candidate / adopted / rejected / retained。未经选用授权不把候选标采用；保留问题图仍需visual_review=needs_fix并保留issue。
- issues：对象、当前版本、观察、原因已知或未知、修正与复查；只关闭实际已解决的项。

命名profile与平台来源类型、视图类型分开；若它们对同一字符串含义不同，记录映射，不强迫旧文件同时符合两套枚举。平台“一次性直写/不立号”等只在项目明确接入时执行；真实冲突留在对应项，不一边补图一边声称符合互斥政策。

## 研究、必用与实际输入

研究条目至少有 id、source（具体来源/图片位置）、observed（是否真看过与可见内容）、purpose、use / exclude（采用/排除）和design_change。来源页、图像内容、作者/使用范围与研究观察分别记；搜索摘要和纯文件名不是已看图。

采用西语研究流程的新主要角色按[共同设计](character-scene-design.md)逐人登记双来源。source_types用short_drama_role与latam_person（可兼具model/actor）区分，对应真实人物/角色、作品/平台、具体图/帧、热度与地域身份依据、观察及采用/排除。spain分支可以保留spanish_model来源类别；历史类别名不是新项目默认地域。

在对应资产的design中同时保留剧本位置/事实与推断、剧情职责/性格/关系到可见设计的理由，以及与其他主要人物的区别；衣装逐款关联场合/动作依据、原创剪裁/面料/结构及跨视图不变量，不另开重复角色表。简记两类各关联哪些reference_id、不同人物合计多少、采用/排除及未决缺口；不要在整部剧总表里混算不同主要角色。两类必须实际研究，不代表自动把所有研究图设成must_pass_to_model=true；实际提交哪些仍按输入计划与真实调用分别记录。此覆盖对采用本轮西语研究流程的latam/spain新主要角色生效，通用项目、普通背景角色与已确认未变的脸沿用实际范围，空模板不预填已满足。

required_reference_bindings逐项说明要求：
- requirement：该来源必须解决什么；
- reference_id：对应真实研究条目；
- must_review：是否必须实际看过；
- must_pass_to_model：是否必须作为实际图像输入；
- reason：这些要求的依据及适用资产/状态。

“必须研究”不自动等于“必须传模型”。六张包内摄影学习图不默认属于actual_inputs。反过来，指定已确认母图若必须传入，研究表里有名字也不满足。

edit_sources说明编辑底图、允许变化及必须保留的不变量。底图真正传入时，同时列在该次calls.actual_inputs；这三种用途不是互斥集合。

每次真实calls记录：明确标为自建的trace_id、native_call_id或null及不可得原因、tool、完整prompt、actual_inputs（真提交的图和用途）、可得真实参数与输出标识。本地输入可记真实文件哈希；只有远程结果则记实际可访问标识，不虚构下载文件或哈希。实际模型输入只有调用发生后才能作为事实填写；计划阶段只填planned_inputs。

## 状态与依赖

能力unknown、必需参考缺失或尚未批准的生成分别列问题，不预填调用成功。用户只要方案时，generation_status=not_generated；第二遍检查真实方案文本，实图结果不适用并说明。仅审已有图也可填写真实观察，但不声称本轮新生成。

生成已返回不等于已保存，保存不等于实图可用，静图可用不等于连续性/平台/视频通过。确有必需工具缺口时交接可完成部分；缺独审且required_independent=true时不进入依赖该门的动作。

定向返修撤回受影响旧结论，保留未变的有效研究和检查。交付前核当前版本、所有未决项和最终结论，不为形式重复跑全部检查。

## 目录与交接

downloads放输入，work放这一份记录及候选/过程，outputs放当前实际资产和一份当前清单。需要浏览时增加一个总览即可。否定图不混入当前成果；旧图不为新命名重画或搬迁。包内模板没有既往项目成功状态，复制后按本次真实进展填写。

需求层、视觉偏好与已有实物的唯一落点见[剧本接收合同](script-intake.md)：在同一resources JSON内增加asset_intake、requirements和visual_decisions，不把无文件需求塞入items。已采用母版、未采用新方案和正文待同步状态分别保留。

连用或批量模式用[共同协议](flow-protocol.md)的任务JSON承接以上事实，`resources.items[].provenance`存研究/计划/调用，不再手写第二套采用表。原`project-record.json`可继续作独立设计记录；需要交接时明确从哪份当前事实转换，旧记录不自动等于新协议。专业adapter见[资产适配](asset-provenance.md)；初始化只建未完成记录，不预填能力或检查通过。

## 国际化西语与双区域元素检查

语言采用Español internacional / Español neutro，目标同时为西班牙本土与拉美；按共同模块concepts.md核八类元素的原义/剧情功能、双区域理解及资产文字一致。真实地名/机构/世界观不机械删改，已确认单剧与声音不自动迁移。项目本地化配置的target_readers含spain、latin-america，research_scope=spain-and-latin-america；concept_adaptations只登记实际条目。核源、文字初稿和试声设计用plan留真实未决警告，正式采用和生成前仍production严查必要依赖。语义复核覆盖全部实际源/稿，机器字段通过不代自然度、实图、试听或读者验收。
