# 主审补充观察（SYNTHETIC）

对象仅为交付的 drama-asset-workflow 2.2.0。本文件记录主审自己的补充验证；独立智能体的报告及用例另存于 outputs/、work/，不得将本文件冒充其独立结果。

未修改被审包。复用新版包内 Fixture 构建明确标为 SYNTHETIC 的本地测试资料，不调用图像服务，不付费，不接触平台。

| 用例 | 应有结果 | 实际资产主入口结果 |
|---|---|---|
| mapped_missing_receipt | 阻断缺少 pre-call receipt 的已映射 generate 资源 | check / deliver / export 均阻断 |
| joint_missing_receipt | 联合流程仍需阻断同样的缺回执资源 | check 通过，deliver 返回 ASSET_DELIVERY_RECORDS_CURRENT，production 交接实际写出，record/status 为 current |
| unmapped_generated_corrupt | 任务实际使用的 generate 损坏图片不得逃过回执和解码检查 | check 通过，deliver 返回 ASSET_DELIVERY_RECORDS_CURRENT，production 交接实际写出，record/status 为 current |
| valid_import | 合法已有导入正常放行 | check / deliver / export 正常通过，record/status 为 current |

根因线索：scripts/asset_flow.py:251 与 :257 仅在 settings.workflow_focus == assets 时进入接收、生成回执、实际媒体及本地化门。scripts/asset_release.py:111-112 只核有 requirement owner 的生成资源；:172-175 只遍历 requirement.resource_ids 解码，未覆盖任务中额外使用的资源。scripts/asset_plan.py:170-175 只检查需求映射能进入任务，没有对任务额外资源做反向覆盖。

另：相同 mapped_missing_receipt 用例直接经公开的 flow_core.py handoff 能写出 STRUCTURE_PASS 交接。其专业边界是否应阻断由独立复核结合新版文档判断，不能只凭核心结构检查通过就声称完整资产门通过。

补充交叉复现（additional_probes.py）：

- 同一份存在另一待处理需求的资料，全量 production check 正常拦截，选中 TASK1 的局部 check 正常放行；但同样带 --task-id TASK1 的 export-handoff 实际导出包含全部范围的 production 交接，遗漏全量专业检查。三个步骤的原始输出均保留在 cases/scoped_export_pending_other/。
- plan.target_specification 明确写 3200x1800，plan.target_spec 同时写 16x9 时，实际 16x9 图仍能 production check 通过，未报两种目标冲突。原始输出保留在 cases/conflicting_target_fields/。
- 函数级语言对照（language-probe-results-v2.json）：有 language 提示词时英文排他目标被拦，省掉这个额外提示词时同样明确的英文排他指令漏检；中文否定句加“”或「」或 Markdown 加粗标记后误报。production/主入口证据由独立智能体另行设计并保留。

完整命令、stdout/stderr 和写出的交接/state 保存在 cases/*/*-process.json 与 cases/*/process.json。四个初始检查摘要见 spotcheck-results.json，18 个跟进步骤摘要见 followthrough-results.json，4 个补充步骤见 additional-probe-results.json。上述检查仅证明确定性门禁行为，不证明真实审阅、语义、服务执行或用户采用。
