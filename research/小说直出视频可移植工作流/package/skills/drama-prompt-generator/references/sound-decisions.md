# 音效决策与程序闭环｜plot-sound-decisions/1

本项是r106内部接口唯一主项，选型方法见[音效主项](sound-effects.md)。当前写作模型判断语义，独立审阅模型查漏与滥用，标准库程序核覆盖/落实/当前性，不接模型服务，不新增评分、配额或第七项质量标准。

## 开启与流程

新init默认config.sound_decision_contract为`{"protocol":"plot-sound-decisions/1","scope":{"type":"task"}}`，task按target_episodes。旧任务缺标记仅表示未启用该程序子契约，不豁免本次模型内容判断，也不表示必须改稿或已经通过程序闭环。沿本次实际授权使用原入口：

|当前任务|原有处理与证据边界|
|---|---|
|只审查、解释或提方案|原任务保持只读，直接核采用源、project/resources/batch、当前完整逐镜正文、已有账本及必要上下文；交付当前建议与具体依据，不为审查改标记、迁移任务或重签。|
|已授权声音小改|保留改前版本，按[返修分流](batch-delivery.md#返修分流与新设计)复用匹配plan或column-apply，完整替换sfx、局部去声或写“无”，核必要段首及前后声音链、实际投影；建议、已写入与正式采用分开。|
|明确授权接入子契约或按其正式交付|先冻结本次范围副本，沿原绑定、审稿与交付检查接入，不批量迁移其他任务。|

局部scope仍用`{"type":"segments","segment_ids":["实际段ID"]}`。该子契约的source_context/context/subjects为None，或readiness的program/model为not_enabled，只说明未启用程序子契约，不证明没有声音节点或模型已审。直接复用真实文件和已有上下文即可开始内容审查，不把专用视图、程序接入或测试变成前置。报告不能自行缩小范围，必要前后镜与声音链只作上下文，不冒额外范围已审。

1. 完整实读当前采用源、声音/风格要求、表演动作和必要前后文。compose-context/prepare提供source_sound_decision_context；reference_only仅是引用，有_path时才可验证要求全文。源视图不含作者选效结论，也不替代完整prepare阅读。
2. 作者以源场次与重要节点记录add/natural_only/continue/stop/omit_emphasis和具体理由；整场结论不得覆盖其中不同作用的重要节点，同镜设计强调按主项择优，避免对同一节点重复叠加。只有确无另需判断的重要节点时，才集中说明整场自然声/留白。十栏当镜音效写shot_design.effects，无词人兽声写shot_design.vocal，场次持续声场仍归soundscape。旧九栏声音按原sfx/soundscape与picture处理。使用已有触发点和声窗，不另造毫秒/Hz/dB精度。
3. 独审先看源形成独立节点初判，再对照完整逐镜正文和作者决定；查被整场情绪覆盖的局部节点、同节点设计强调重复叠加、漏加、滥用、错型、新事件、抢对白、提前揭谜、错误起止和无理由全无。问题进入issues，不只填sound_rhythm=pass。独审发现作者未登记的重要节点时，先在现有issues记真实源单元、实际镜号与所缺判断，作者补充选用或留白决定并更新真实节点后，再刷新对应findings并复核受影响证据，不为尚不存在的节点虚构node_id。
4. review-ledger生成同一账本声音区；完成实际判断后绑定文件，修本次授权声音及其依赖再复验。可暂存pending草稿，但未审完不能报检查通过；不通过改原声、镜长、摄影或增剧情来掩盖声音冲突。

## 唯一内部记录

quality.sound_decisions是唯一声音决策区；各段沿原sound_rhythm和六项标准，无每镜必填理由。程序从可信源自动导出场次/单元覆盖，不取作者nodes并集来代表应审范围。

上述原生记录适用于已启用该子契约的任务；只读审查的旧任务在现有审阅结果中标明一份当前建议结论，不伪装成原生绑定。初判、讨论、失败及分歧留作历史依据，报告、清单、数量和状态从当前结论及实际正文派生，不平行手抄同一决定或重复维护统计。明确区分建议、已写入、已采用与媒体待核；正文实际改过就更新当前状态，不能把候选冒充完成，也不把已落实项继续报成待补。

- 顶层：protocol/project_id/task_identity/scope、input_sha256/source_sha256、status/pending、author、decision_sha256、review、refresh。
- author：reviewer、coverage（episode/scene_id/unit_ids/decision/reason）及重要nodes。
- node：id、source_unit_ids、kind、开放purpose_tags、decision/reason、placements；可带声音event。库外标签/声音合法。
- placement：target用`shot:EP01_A/shot01`，field可选sfx/soundscape/picture。十栏把无词人声或动物声落在 `field=vocal`，`expected_text` 填该镜「人声与动物声」栏的实际文字，发声记录的 `source_id` 须属于该节点的 `source_unit_ids`。旧九栏沿用原三个字段。核当前字段和原生姓名/代号映射后的实际对应行，不用模糊语义匹配。add不能以“无”充数；stop可真实落在“无”。
- event：id、phase（start/continue/end/retrigger）、from，可带incoming/outgoing。continue/stop要求对应continue/end和当前落点；场次add不能由omit节点代替。可隔多镜承接，不强迫每镜登记节点。
- incoming可用真实前缀锚对象`{"target":"shot:EP01_A/shot01","field":"sfx","expected_text":"此前实际音效","basis":"真实承接依据"}`。十栏延续同一声响时沿原from或incoming挂接。incoming可取 `field=vocal`，以实际前镜的发声记录、源单元及其文字核对。引用必须真实、顺序正确，不能任意文字绕过未起先承。outgoing可说明范围外继续，不强制本段结束；是否仍响由模型审。
- review：status/reviewer、source_sha256/decision_sha256、observation、author_initial/source_initial/discussion三个真实file-ref、issues、scene_findings/node_findings。场次finding用episode+scene_id，节点finding用node_id，各有当前subject_sha256/status/observation。不同名字/文件不能证明心理独立，执行者仍须真实独立判断和讨论。

用sound_decisions.subjects(api,project_path,data)获取局部摘要。输入摘要显式含当前sfx、对应镜号范围解析声场、画面动作、原声/声窗、源单元、实际视觉资源状态/文件登记/材质依据、采用要求正文及声音规范字节。十栏摘要也绑定当镜shot_design.vocal发声记录及其公开文字，发声人、源单元或落点变化后按受影响的节点和场次重新审签。无图可pending，不查Audio文件。摄影design_subject未直接含sfx，不能替代声音摘要。

decision_subject再绑定作者coverage/nodes/理由/期望落镜；add改omit也撤回旧独审。摘要排除review状态、自身hash、账本文件hash、batch.reviews；不得把账本加到project.sources。新视图独立于canonical segment_sound_context，不使摄影采用被审阅元数据循环牵动。

相同局部输入与作者决定保留原真实finding（含fail）；变更项pending、根签署重核，缺旧局部摘要不凭空继承。全局规则更新可能使旧policy/根证据stale，不能只换hash续签。声音层可独立核验，全局几何/媒体pending不会被洗过。

## 原生绑定和检查

```text
scripts/run.cmd prompt_workflow.py review-ledger --project 任务/project.json --out work/审阅.json
scripts/run.cmd prompt_workflow.py review-bind --project 任务/project.json --review work/审阅.json
scripts/run.cmd prompt_workflow.py review-bind --project 任务/project.json --review work/审阅.json --yes
scripts/run.cmd prompt_workflow.py check --project 任务/project.json --stage draft
```

模板不签语义；作者/审阅者实际完成后填写当前摘要与真实证据，不批量自动造pass。review-bind默认预览，--yes核同批三容器、来源及并发代次后沿事务登记，pending/fail可绑定。rootpass先在内存放拟绑定记录，通过原完整根校验和声音校验才保存；错误不写入，不覆盖并发审阅。

新契约draft/delivery/pre_generate拦未覆盖、未决定、未兑现、坏引用/栏目、起止矛盾、陈旧和未决独审。音效验证直接读同一账本子区，不以continuity根pass为前提；原正式交付/生成前其他关口继续有效。

readiness区分program/model/media；技术记录、模拟评审与合成测试不证明艺术、实际混音、波形连续、平台绑定或用户接受，未听看保持待核。
