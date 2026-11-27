# 已有声音的续作与恢复

普通批次按编译器生成并成功登记的 `ownership_receipt.json` 做新方案的 `replace_receipt`。只认真实原生track/material全部字节和引用安全；用户改过就停，不能按名称或“这是我加的”猜。

## 只返修短音乐并保留当前其他声音

已登记普通COMMITTED批次经剪映再次保存，原生默认字段、占位路径或已保存声音参数可能变化，普通旧回执不能直接替换。当前用户明确要求只重做SHORT、其余声音保持当前状态时，可走`adopt-current-short --compiled-run 原成功批次 --request 本次范围.json --runtime 本机runtime.json --out 新外部审计目录 --register`。这不是认定保存前后语义相同，也不授予全音频替换。

范围记录为`kind=current_short_revision_request`，填写真实`project_id`、`draft_root`、完整`scope_episodes`、`replace_roles=["SHORT"]`、按字典序排列的`preserve_owned_roles`（所有既有非SHORT角色），以及本次用户原话文件的`user_request={path,sha256}`。程序认证旧登记及COMMITTED事务、全部镜像、相同轨道/片段/素材/关键帧ID和引用，核完整源文件SHA，冻结当前整目录，完整保留差异。未知对象、引用变化、源变化、镜像分叉或审计中变更均拒绝。新类型`audited_current_short_revision`回执和证书明确绑定本次要求、当前状态及仅SHORT替换范围。

后续完整plan只修改SHORT，非SHORT原方案字段原样保留；加`preserve_owned_roles`并用新完整回执作为`replace_receipt`，context填写同一保护角色列表且绑定同一用户要求。固定编译器将非SHORT原生track和materials直接保留，只编译SHORT；当前声音坐标投影到normalized方案，SHORT可按新回执`current_cues`中的实际现有CUT/CLOSE重点安排锚点。提交前后均要求保留对象完全相同，不能事后编辑编译候选。旧声音仅核身份和原生保留，不重新宣称其峰值、密度、听感或音量已通过新制作认证；新SHORT仍走正常源范围、关键帧、画面关联和节奏检查。成功返修生成的回执继续限制为SHORT，不能借此扩大后续替换范围。

此新类型另支持一种已核实的保存镜像同步：主版固定为`Timelines/<GUID>/draft_content.json`且同目录`template-2.tmp`必须与其相等，其余镜像只接受当前主版或其对应路径的已认证旧COMMITTED staged原生对象。证书逐路径记录写前SHA、主版、旧提交来源及`reconciled_mirrors`；未知分叉仍拒绝。prepare只有在此证书及当前完整目录仍一致时，才用当前主版编译并同步这些已证明的旧备份。当前主版的非SHORT对象保持完全相同，旧备份会更新，不能宣称所有备份字节不变。

《萌宝》第10集首次试剪使用了任务适配事务。它的 `actual_adapter_receipt.json` 明确 `not_registered_as_old_program_commit=true`，不能直接伪造普通程序历史回执。统一入口提供范围很窄的采用路线，只有确实有原隔离编译、实际事务和严格映射证明的单时间线适配才支持；不是任意旧草稿的自动导入器。

## 只读采用候选

```text
python sound_workflow.py adopt-adapter --receipt <原任务目录>/work/actual_adapter_receipt.json --compiled-run <原任务目录>/work/compiled_v02 --mapping <原任务目录>/work/adapter_mapping_v02.json --out <新任务目录>/work/adoption01
```

实际核查包括：源隔离编译的绑定与原生所有权对象、仅允许的根目录路径改写、实际COMMITTED完整事务及备份/候选、项目与时间线身份、当前完整目录、所有原生镜像、完整源SHA和移除助手对象后基线相等。编译时使用的旧规则字节变更单独留证，不把旧政策重新当当前创作标准；其他编译输入变更则拒绝。

候选和基线不以mapping自己提供的JSON作为独立证明。固定入口从已核原编译事务的`staged`读取并核SHA后解码候选；基线依据事务`before`的SHA，在已核事务目录内定位原始字节并解码，不猜备份文件名、不回退到当前草稿。适配事务的真实原备份也须与原编译基线相等；完整写入文件集合、原目录文件集合及其他文件的字节身份须一致。各镜像、metadata和mapping中的候选/基线只允许同一根路径替换（含根路径本身及子路径），任何其他改动或缺失证明均阻断登记。原生解码前后复核源SHA，完成比对后复核两个事务的备份及候选。

JSON证据在首次读取时，以同一份原始字节解析并计算SHA；引用的适配事务还必须匹配原回执登记的SHA。编译prepared、事务、方案、runtime和requirements先冻结再认证，认证结果必须等于冻结对象。候选、原备份、映射引用源、原生镜像及音频的已核SHA也纳入本次`audited_inputs`。同一路径第二次出现不同SHA即阻断，不能在审查结束时重算哈希替换原身份。

适配回执中的事务SHA是必填值，必须为64位ASCII十六进制字符串。`null`、缺字段、空串/空白、数字、布尔值、数组、对象、长度不符或非十六进制内容均报`EXPECTED_SHA256_INVALID`，不读取事务内容、不输出采用结果、不登记。格式合法但与事务字节不符时仍报`REFERENCED_INPUT_CHANGED`。十六进制大小写均可，仅在内存中规范比较，不改回执原文；回执自身的证据哈希仍绑定其原始字节。无关联JSON快照只有在调用方完全省略`expected_sha`参数时才允许不核预期哈希，显式`None`不能代表省略。

回执与证书的`evidence`始终使用首次读取的身份，二者同时保存一致的`audited_inputs`。完整目录末次检查后、输出审计文件后，以及实际登记前均复核输入；只读审计同样复核。复核失败时不输出ready报告，输出目录中可能保留的中间文件不能视为成功采用。登记读取既有证书后还会再查输入，避免把比较期间变化的材料登记。这里保留的是本次审查的身份与检查点结果，不持有外部文件锁，也不保证返回后外部文件继续不变；后来变化应与原SHA比较，不能重新认定为已审字节。

输出是 `AUDIT_CANDIDATE_READY_NOT_REGISTERED`，不写草稿、不写登记。它不能被当成“已启用replace_receipt”。实际对象被用户修改、删改源证据、映射含额外变动或归属不清时应阻断并向用户说明具体缺口。

## 明确登记

当前任务确需返修该已审定版本时，在同一命令添加`--register`并使用新的输出目录。此动作只写编译器独立state中的新类型证明，不改草稿或旧历史。输出 `REGISTERED_ADOPTION` 后，才可在后续新方案中引用该次输出的 `ownership_receipt.json` 及SHA。

新回执和证书都保留 `kind=audited_adapter_adoption`、原适配/编译/事务/映射依据及 `historical_program_commit_claimed=false`。旧编译器仅按已核证书形状兼容使用；类型和证据语义由本技能的固定入口检查，不能宣称旧引擎本身理解新类型。

当前这一轮技能开发只读测试真实EP10，未登记生产采用；保留用户对样段说“可以”的本次反馈，不改旧媒体待验记录。未来是否已登记，实际查`adoption_report.json`和registry，不从本页推断。
