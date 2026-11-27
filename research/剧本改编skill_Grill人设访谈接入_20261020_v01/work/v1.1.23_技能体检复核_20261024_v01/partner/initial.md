# v1.1.23 独立初判（讨论前冻结）

目标：仅 `current/hit-drama-novel-adapter`；版本1.1.23。未读取主代理初判、历史技能、备份或其他adapter；未修改候选、维护源、安装位置及正式项目。使用skill-reviewer；程序合同部分按ponytail full审查。

## 初判结论

新增爆款样本观察、原片开头轻改、卡前基本相似/卡后差异化、首付兑现和旁白减量规则当前一致；没有找到需要撤回这些新增文本的证据。确认1项首次入口说明缺口；另有1项局部原创增量的范围限制，已复现但按当前明确合同保留为待讨论，不直接定为bug。

## 固定判断点

| 点 | 初判 | 依据与限制 |
|---|---|---|
| A 输入与路由/可选要求 | disagree（局部入口缺口） | SKILL.md 首轮命令只列mode、analysis roles，遗漏冻结前event范围设置；默认false+空event_ids在事后补实际范围会令原事前冻结失效。详见F1。样稿只问一次、素材未齐时先讨论与可选研究分支本身明确。 |
| B 开头、卡前卡后、卡点兑现 | agree | 分析页15/47/73-77行保留真实事件、顺序、情绪和人物选择且重写对白；paywall页要求同一未决行动→首付有效进展、兑现实际许诺；统计不改变收费边界或强迫揭尽秘密。未发现新统计与现行约束冲突。 |
| C 旁白、双Word/程序合同 | agree（结构与文字） | 小动作/重复解释可删，关键动作、物件结果、因果须可听懂；连续对白可成立，不按条数补VO。程序只核声源字段和同源双Word，不冒充叙事质量。支持front_matter、role、delivery等源字段，格式限制有说明。未做业务稿/原生Word或成片验收。 |
| D 复核、迁移、局部续做可执行性 | pending（F1已确认；L1需界定） | 旧项目legacy_readonly、真实决定来源、迁移独立副本和受影响复核有可执行入口。61项相关合成测试通过。局部scope无法单独排除其他事件之后的add（L1）；合同又明确所有已采用add须交付，需判断是否实际支持“保留全项目记录但只导出局部片段”。 |
| E 冗余、硬要求和授权边界 | agree（当前约束下） | 三阶段各3+终查1的10份记录、两人独立初判与逐功能九成均明确声明为既有要求，不据数量认定冗余；新增样本/拆书/地域参考不新增字段、样段、轮次。外部生产边界明确，Grill上游的无限问答/再确认已由本包有界适配约束。 |

## F1：首次最小命令遗漏冻结前的事件范围设置（P2）

- **位置**：SKILL.md:27-36，尤其32；references/program-contract.md:34、54-55；scripts/adaptation_workflow.py:370-371、524、929-931。
- **触发**：新项目照首轮最小命令，仅设mode与analysis来源角色、登记材料并冻结analysis/process_before；默认`full_event_inventory=false,event_ids=[]`。实际读完后形成E1/E2事件并设置本轮event_ids；或此时再将完整任务改成full_event_inventory=true。
- **实际结果/影响**：补coverage/evidence不会改事前指纹；第一次设置实际event_ids会改事前指纹。设计必须有event_ids或full_event_inventory，因此沿该入口继续时原analysis-before不再当前。操作者只能回到范围声明/事前检查重走，容易形成额外返工或在完成分析后补“事前”登记。文中“先明确scope”能提示谨慎执行者，但最小命令没有给出会被永久冻结的两个关键字段。
- **最小修法**：无需删程序绑定；在首轮手改步骤明确：冻结前写实际scope.description；完整采用范围明确设full_event_inventory=true，局部范围在冻结前列已有真实event_ids；如果首次读后才确认范围，明确回到分析事前入口并实际重做该范围分析，不把新快照当补签。加一个从init空模板按公开顺序走到design的前向场景测试，不能先灌完分析字段才补before。
- **验证**：已运行最小反例，`runtime-observations.json.scope_onboarding`：same_after_read=true；same_after_first_event_scope=false。现有测试只验证补coverage不使before过期；demo在已有scope/分析结果后才登记before（tests/build_demo_project.py:33-45），不覆盖该冷启动过程。
- **限度**：这是首次入口/说明缺口；不是说所有新项目一定不能执行。事前已正确设full_event_inventory=true者不会触发。

## L1：局部范围仍要求交付所有add（已复现，暂不计必改）

- **位置**：scripts/adaptation_workflow.py:1030-1032、1061-1062；references/program-contract.md:73。
- **反例**：全项目保留E1/E2对照及E2后的独立新增A3；本轮scope只选E1、输出清单只覆盖A1/A2。draft报DRAFT_MAPPING_OMITTED:A3。
- **解释与影响**：expected对所有decision=add直接选入，不参考局部event_ids。若局部续做承诺包含“保留全项目记录但只输出指定片段”，当前无字段可将无原事件的add排除，必须带出A3或人工整理独立局部项目。若当前定义明确“项目内所有add均属于当前采用范围”，则这是有意防漏，而非bug。
- **建议**：只需先在局部入口说明这种范围语义/处理法；本轮不应为假定使用场景增加schema。若真实需求要求局部独立输出，再最小补充明确当前adaptation范围，并共同复用draft/delivery过滤。
- **验证**：已运行，见runtime-observations.json.local_add。因为合同明确要求已采用add不漏交，初判只记限制，等待讨论界定。

## 已运行与未运行

- 只读阅读完整SKILL及其相关业务引用、程序合同、两个程序和相关测试。
- 隔离合成运行：test_package_consistency、test_adaptation_workflow、test_character_interview共61项，全部通过，见focused-tests.log。
- 两个最小反例的脚本、材料临时目录与结果全部在partner目录；-B及dont_write_bytecode避免向目标包写缓存。
- 未运行正式业务制作、自然触发场景、全剧语义判断、原生Word编辑/逐页渲染或真实视听验收。统计来源的990样本底稿不在本轮授权读取范围，没有反向核数据。

