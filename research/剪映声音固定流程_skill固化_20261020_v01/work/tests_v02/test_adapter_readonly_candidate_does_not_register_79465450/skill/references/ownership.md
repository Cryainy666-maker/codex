# 已有声音的续作与恢复

普通批次按编译器生成并成功登记的 `ownership_receipt.json` 做新方案的 `replace_receipt`。只认真实原生track/material全部字节和引用安全；用户改过就停，不能按名称或“这是我加的”猜。

《萌宝》第10集首次试剪使用了任务适配事务。它的 `actual_adapter_receipt.json` 明确 `not_registered_as_old_program_commit=true`，不能直接伪造普通程序历史回执。统一入口提供范围很窄的采用路线，只有确实有原隔离编译、实际事务和严格映射证明的单时间线适配才支持；不是任意旧草稿的自动导入器。

## 只读采用候选

```text
python sound_workflow.py adopt-adapter --receipt D:/原任务/work/actual_adapter_receipt.json --compiled-run D:/原任务/work/compiled_v02 --mapping D:/原任务/work/adapter_mapping_v02.json --out D:/新任务/work/adoption01
```

实际核查包括：源隔离编译的绑定与原生所有权对象、仅允许的根目录路径改写、实际COMMITTED完整事务及备份/候选、项目与时间线身份、当前完整目录、所有原生镜像、完整源SHA和移除助手对象后基线相等。编译时使用的旧规则字节变更单独留证，不把旧政策重新当当前创作标准；其他编译输入变更则拒绝。

输出是 `AUDIT_CANDIDATE_READY_NOT_REGISTERED`，不写草稿、不写登记。它不能被当成“已启用replace_receipt”。实际对象被用户修改、删改源证据、映射含额外变动或归属不清时应阻断并向用户说明具体缺口。

## 明确登记

当前任务确需返修该已审定版本时，在同一命令添加`--register`并使用新的输出目录。此动作只写编译器独立state中的新类型证明，不改草稿或旧历史。输出 `REGISTERED_ADOPTION` 后，才可在后续新方案中引用该次输出的 `ownership_receipt.json` 及SHA。

新回执和证书都保留 `kind=audited_adapter_adoption`、原适配/编译/事务/映射依据及 `historical_program_commit_claimed=false`。旧编译器仅按已核证书形状兼容使用；类型和证据语义由本技能的固定入口检查，不能宣称旧引擎本身理解新类型。

当前这一轮技能开发只读测试真实EP10，未登记生产采用；保留用户对样段说“可以”的本次反馈，不改旧媒体待验记录。未来是否已登记，实际查`adoption_report.json`和registry，不从本页推断。
