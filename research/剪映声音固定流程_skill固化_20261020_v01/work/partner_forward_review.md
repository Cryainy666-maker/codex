# 独立前向与代码审阅：当前候选5961a12a

## 当前结论：B5修正已独立复验

当前冻结manifest实读SHA256：5961a12aced8ac1a980e8bc91f7d803c31d69a34b119c825454a4ab862a12f1d。已重开新代码，确认STAGED事务绑定原review、两份原引用、context输入闭包、workflow_state、skill manifest及全部skill字节；COMMITTED重试拒绝不同guard；提交后复核原引用并按原引用入证据。编译器before/files/binding没有为此改写。

独立在independent_guard_review内用自己的测试代码重现原失败并验证新行为：

- 引擎实际提交结束后、外层写证据前变更candidate引用：exit1，COMMITTED_VERIFICATION_BLOCKED，真实事务COMMITTED，target_draft_written=true；不生成workflow_commit_evidence伪造新身份。恢复引用后安全回退，全基线恢复。
- 首个文件实际写入时变更引用：exit1，SOURCE_INPUT_CHANGED，事务ROLLED_BACK，write_attempted=true、self_writes_rolled_back=true、target_draft_written=false；独立目录扫描等于before。
- 正常提交后相同guard重复commit返回noop，guard不变；改用另一个review文件即使内容相同也拒绝，不回填历史guard。
- 隔离原policy变更后recover仍成功，full_baseline_restored=true。

证据：independent_guard_review/partner_review/guard_retest_result.json。作者tests_v03/results.json也已实际读取，26/26 PASS绑定上述5961a12a。

**当前意见更新：B5 agree，D1 agree；A1—A5、B1—B4、C1—C5、D2/D3/D5原agree维持；D4仍pending实际安装入口回读。** 当前没有代码/测试阻塞。以下旧候选发现保留历史，不抹去失败证据；下方旧状态表仅描述fb44a09a，不作为当前版本结论。

## 旧候选审阅记录（已被上述定点复验更新）

当前候选manifest：fb44a09afb9b628d1134231ffb207453c4ba74fea5cfd6ab4899a1186be61b52。此报告暂不放行：B5存在已复现的引用证据版本竞争缺口，等待指定写入者修正后定点复验。

## 已实际执行

在independent_forward内，先只读SKILL.md、execution.md、ownership.md、测试授权和原始input，不读作者测试或实现，按说明自行完成：doctor→prepare→重开候选/原始草稿与完整音源核验→生成真实隔离结构review→commit→同run重复commit→recover。

- doctor确认固定入口/编译器/依赖和兼容规则。
- prepare返回TRIAL_MEDIA_PENDING，原树未变，媒体/比较/正式资格仍待验。
- 独立候选核验：三镜像相等、原轨道/时长/60fps保留、4个新增cue、BGM4个真实首尾量点，CUT/CLOSE/SHORT零量点、完整源副本hash一致。
- commit返回SAVED_NATIVE_PASS_MEDIA_REVIEW_PENDING，7个映射文件实际写入隔离草稿，重新读回一致；所有听审/GUI/用户认可标记为false。
- 同run重复commit返回retry_noop=true，未叠轨。
- recover返回ROLLED_BACK、self_writes_rolled_back=true、full_baseline_restored=true、remaining_differences=[]。

证据：independent_forward/partner_review/candidate_check.json、partner_run/workflow_readback.json、partner_run/transaction/transaction.json。测试是5秒合成原生结构任务，不是实片试听。未操作真实草稿或GUI。

## 代码和额外负例

完成以上前向后再读实际脚本及作者24项报告/测试实现。

1. **B5缺口已复现**：commit前checked_ref两份引用，但commit后只核review文件自身哈希；随后重新ref引用文件取得新哈希。当candidate_review_reference内容在真实引擎commit结束后变化，命令仍exit0、SAVED_NATIVE_PASS_MEDIA_REVIEW_PENDING。workflow_commit_evidence采用新哈希fd065dca...，原review声明哈希4c97dd6f...，两者不一致。位置：sound_workflow.py commit函数。证据independent_forward/partner_review/evidence_race_result.json。独立测试钩子仅在隔离进程调用已冻结旧引擎后改测试依据文件，不修改skill代码，测试完成已恢复全基线。
   修正建议：提交前冻结review及原引用ref，加入本次事务inputs；提交后再次checked_ref原始ref并记录原始ref。若已经写入后才发现证据变更，返回COMMITTED_VERIFICATION_BLOCKED及真实事务状态。不能把变化后的新身份写成旧审查依据。
2. **C2原编译规则漂移/非规则输入区分实测通过**：修改原compiled plan声明的合成rule_source，adopt-adapter返回AUDIT_CANDIDATE_READY_NOT_REGISTERED，记录compiled_policy_drift且applies_as_current_policy=false；恢复rule后修改合成music.wav一字节，返回BLOCKED/ADOPTION_NON_RULE_COMPILATION_INPUT_CHANGED。两项测试改动均已还原。证据independent_forward/partner_review/adoption_policy_proof.json。不写生产登记。
3. **C4恢复路径审计通过**：current_rules=False跳过今天创作政策，但仍核package/core完整性、冻结context身份及recover授权、事务root/binding，随后用旧事务备份和当前文件身份条件恢复。自身实际恢复完整；作者另有规则变化、用户后改保留负例。
4. **提交后回读错误表述审计通过**：main异常处理读真实事务；COMMITTED明确返回COMMITTED_VERIFICATION_BLOCKED及target_draft_written，避免说未写。作者已测真实commit后更改目标再verify的负例。
5. **真实EP10采用未完成**：主代理报告当前树有后续用户保存，被ADOPTION_CURRENT_TREE_CHANGED阻断。我未重复读取真实生产树，不把此报告当采用完成；需按真实最新基线重判，不能越过阻断。

## A—D当前实质意见

| 项 | 当前意见 | 理由 |
| --- | --- | --- |
| A1 | agree | 前向可从单一skill抵达固定入口；实际安装另待回读。 |
| A2 | agree | 当前active来源、兼容字节、compiler实际文件同时核；无关清单更新不强制失效。 |
| A3 | agree | 强制源资料和scope，文档准确区分绑定与真实审查；无自动语义认证承诺。 |
| A4 | agree | 本批分支和已有复用仍交编译器检查；来源真实性需执行者回查。 |
| A5 | agree | 固定入口和不绕过约定清楚，边界承认非全宿主拦截器。 |
| B1 | agree | 复用既有1.2核心且字节未改。 |
| B2 | agree | 前向真实候选/保存核首尾4KF与其他零点。 |
| B3 | agree | 同时运行rhythm与sound，CLOSE独立，不以结构替代适配。 |
| B4 | agree | 三镜像、完整源及元数据真实读回，原画/时长/fps保护有效。 |
| B5 | disagree | 引用审查/状态依据在commit期间改变可被换成新hash而成功，需修复。 |
| C1 | agree | 精确对象+引用安全守护未放宽。 |
| C2 | agree | 新类型保留历史事实，独立规则漂移/非规则漂移实测符合；真实EP10采用仍被正确阻断。 |
| C3 | agree | 现有全树CAS与单写入者边界清楚，不自动重基。 |
| C4 | agree | 前向幂等、回退成功；政策变化不阻止旧事务恢复。 |
| C5 | agree | 本轮实际仅隔离写入/恢复，无生产登记和草稿操作。 |
| D1 | pending | 24项作者测试与独立负例有效，但B5新失败需纳入并复验后才放行。 |
| D2 | agree | 已在读实现前按文档完成独立前向；另一位更小上下文使用者另有独立目录，本代理未读取其内容。 |
| D3 | agree | 媒体/原生/GUI/用户反馈状态分开且没有虚报。 |
| D4 | pending | 当前是冻结候选和隔离技能副本；生产安装尚待真实入口回读。 |
| D5 | agree | 能力边界和未来版本风险描述准确，没有绝对无错承诺。 |

本报告待B5修正及新版本指纹确认后追加复核，不抹去本次失败证据。
