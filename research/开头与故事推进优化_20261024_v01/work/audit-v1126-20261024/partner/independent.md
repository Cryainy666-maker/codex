# 独立初判（先保存后交换）

范围：仅当前已安装 hit-drama-novel-adapter v1.1.26、指定维护源；未读取旧技能/备份，未改目标或正式业务稿。使用 skill-reviewer 与 ponytail full。

已核：完整读当前 SKILL.md、review-and-release.md；程序合同相关接口、冻结、双Word、小剧场、宣传稿；两程序全部相关分支及现有对应测试。流程为来源→方案/访谈→正文→同源Word→阶段/终查→交接。六步与分析/方案/正文真实复核有具体作用，不以篇幅判冗余。

初步结论：未发现默认3Word、显式宣传第4Word、旧项目不自动补短稿这几个主路径的确定性冲突。程序把语义边界留人工审阅，声明也作相应限定；约10秒/同关系同卖点另编事件未被误变成自动时长/语义认证。程序的结构通过不等于内容合格说明一致。

待验证疑点（未确认为问题，不预设必须有bug）：
1. _opening_document只排斥word_pair中的正剧文件，未查outputs正剧稿件清单。若用户合法另定custom格式、短稿路径同时登记为正剧output，可能绕过“不得复用正剧输出”的结构边界。需最小合成反例确认。
2. init对所有项目默认required小剧场，但最高描述只要求新完整项目。局部项目可显式停用，当前不将此默认提示视为bug，因init起点与进入新完整项目的使用场景相容。

版本核验：安装与维护源逐文件SHA已记录fingerprint.json；两程序与SKILL相同。未读主审意见，未重跑315项；本独立初判仅静态及当前文件对照，不冒称复用其测试结论。

## 最小反例结果

已运行 custom_collision_probe.py，仅当前测试夹具，在本目录的临时子目录内生成并归档 custom-collision-case；使用Python -B，不写技能包。

确认一个结构边界遗漏：
- 依据：references/program-contract.md:397规定两短稿不得复用正剧输出，:306明确custom仍有实际稿件及正式审阅。
- 代码：scripts/adaptation_workflow.py:1176-1189只排斥word_pair脚本/Word/报告；:1042-1083的outputs稿件检查不识别短稿路径；:1090-1098的custom交付不会额外核两者隔离。
- 触发：合法custom格式交付，同时把opening_skit.bilingual的同一个DOCX登记为唯一正剧outputs（保留真实adaptation_ids等结构）；小剧场和正剧实为同一文件。
- 实际结果：正常对照RECORDS_CURRENT；共享短稿后include_reviews=False也RECORDS_CURRENT；补当前合成10份审阅后正式check仍RECORDS_CURRENT、errors=[]。详见collision-result.json。合成审阅/页面只为验证程序结构，不声称真实Word重开/人工审阅或业务验收。
- 影响：custom支路下可把独立小剧场误登记成正剧，程序未拦截宣称的文件隔离边界；主要默认word_pair路径有现有防护，无证据指向默认3Word坏掉。
- 最小改法：在共享_opening_document中，增加短稿自有文件与当前outputs非support正剧稿件的同文件比较（复用same/samefile），main_script只读合法引用仍豁免；一个正常custom+独立短稿以及一个共享反例足够。是否按“output登记本身是正剧”认定为问题需主审讨论，不以语义判断失误冒充结构bug。

未运行315全套，无新增代码改动；未测试自然触发、真实创作、Word原生或媒体。
