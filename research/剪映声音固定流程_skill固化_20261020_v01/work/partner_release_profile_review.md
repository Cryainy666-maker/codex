# 发布profile及规则路由独立复核

发布候选manifest实际SHA256：a52a2e7f36dba06b7aa2ed2bfec883e1a73f4479d428487a4232ab5ac268120f。

已实际读取release_profile_delta.json、rule_update_plan.json、R09/R44拟发全文与当前主项差分、拟发catalog，并以新manifest同前次独立复验的隔离skill清单比较。结论如下：

- 技能有效载荷差异仅references/compatibility.json；scripts/sound_workflow.py、SKILL.md、执行说明及全部测试字节保持。代码回归可沿用5961a12a的作者26项与独立guard复验，不能把仅改profile说成新一轮媒体测试。
- 当前R09/R44字节吻合计划before指纹，候选正文吻合candidate指纹；profile中R09/R44新兼容SHA恰等于这两份候选正文指纹。
- R09只增加“固定化声音执行入口”段，固化唯一入口、兼容更新、原始证据guard、新类型采用、条件恢复及媒体/权限边界。既有音量、计数、强情绪、源身份、选材及原生控制标准未改。
- R44仅把直接旧CLI调用文字替换为新skill规范入口调用；后续密度算法、分组/余项/声画适配说明逐字保留。
- catalog只新增一个active的JY_SOUND_WORKFLOW条目，并在sound的stages及required_by_stage各增加同一ID。没有修改或删除其他entry及路由。

**A2 agree；B5 agree（执行代码和guard与已独立复验版本相同）；本次规则路由/profile修订agree。** 可以在主代理完成本轮正式首查后进入已授权的精确安装步骤，不需新增用户审批。安装顺序及失败回退由唯一写入者负责，完成后必须实际doctor及C盘入口/D盘实体回读，D4在此之前仍pending。

此结论不包括生产草稿返工、生产registry登记、GUI操作或真实听审；真实EP10采用原有阻断继续保留。
