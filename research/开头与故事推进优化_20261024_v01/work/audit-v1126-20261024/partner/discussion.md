# 讨论后的复核

独立初判已在 independent.md 保存之后才读取主审材料。本页区分原独立发现与讨论后新增复核，不倒称全部由我先独立发现。

## 1. 原独立发现：custom交付没有隔离正剧outputs与短稿

同意主审结论，建议作为有实际影响的程序边界遗漏报告。主审二次反例将custom依据改为明确的“主稿仅一份可编辑Word、小剧场仍分开”，正常对照与冲突样例均RECORDS_CURRENT；排除了我初版沿用Markdown格式措辞的样例歧义。合同明确custom仍需真实实际稿件（program-contract.md:306），两短稿不得复用正剧输出（:397）；_opening_document:1176-1189仅查word_pair，不查outputs。最小改法仍是在共享短稿检查中复用same/samefile与实际非support主稿登记比较，保留promo.main_script只读引用。默认word_pair分支正常无需扩改。

验证：我的原反例实际运行，主审独立第二反例有真实normal/collision/with-current-review结果；本次已读取其源和结果，不重复运行相同case。

## 2. 讨论后新增核项：已停用skit仍污染指纹

同意作为不必要复查bug报告。归属：主审先发现，我随后独立核程序/合同，并在partner/disabled-independent-case复制其合成case再运行。required=false节点不会进入_opening_document（adaptation_workflow.py:1134-1140）也不会增加当前交付要求，因而其旧源不是当前正式稿件的依赖；保留它们的字节依赖不能证明采用边界更安全，只会迫使无关draft结果审阅、独立共识和终查重建。

实际复现：恢复已停用源原字节，完整delivery为RECORDS_CURRENT；仅追加同一换行后FAIL，3个REVIEW_STALE。analysis/design指纹未变，draft/delivery变化。结果见disabled-independent-result.json，执行脚本disabled_independent_probe.py。最初复原时只删除LF漏掉Windows CR导致基线未恢复，改为删除实际CRLF后正常基线恢复，再观察相同触发；该夹具修正没有改程序。

根因：skit_projection:500仅对required!=true的opening_promo提前返回，opening_skit仍投影concept及script/cast/main_cast等实际字节；检查分支却对两者均直接跳过，失效范围与实际采用范围不一致。

最小改法：把早退条件推广为两短稿通用，即当node.required不是true时只返回required状态；false→true仍改变投影并重新纳入文件，不会绕过重新启用时的核验。保留新完整项目不得禁用skit的schema检查，不改业务要求。必要回归：disabled skit源/文档变化不影响指纹；重新启用后文件变化仍影响相关阶段。无需重跑全315来确认证据。

## 3. 拆书引文sha前8位

不作为阻断bug。review-and-release.md:36只是复核analysis-and-adaptation.md:36已有的“原句/真实位置/稿本版本”约束，是任务说明与审查检查表的就近重复。拆书整体可不采用，也没有增加字段、报告、审批或轮次；版本线索有追溯作用，缺乏具体误判或故障证据。若将来用户专门要求精简文字，可以将复核页改为引用创作页，当前没有必要为了去重改动。

结论：双方对2个具体程序遗漏认同；六步、必要创作检查、默认3Word/显式宣传4Word、旧局部不补短稿保留。不改目标，不安装，不制作业务稿，不跑创作或媒体。未实测自然触发、Word原生或真实内容质量。
