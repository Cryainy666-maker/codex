# 独立场景审阅

审阅基准：2026-10-23；独立于作者测试结论，未读包内 tests。仅在本 independent 目录写夹具与报告，未修改技能源码、专业包、真实项目、平台或媒体。

执行器安装/维护两份源码读取时 SHA256 均为 `79777fb21b14f905c632f77ec71dbdc9ac06128bbee72326390e9f1d8e497337`。安装版入口 SHA 为 `2cb42b98d82a2a0e116ecb1ef6a0c8b21240fe8c6854d0c4d7e3ada193ba32f9`，execution.md 为 `349a821b1b72743a88f9d6d3a35ca7fd111504e243937b0d2991969ad5895df7`，stages.md 为 `f53510ba92f536fd00608c01c1f9930658a7b6cd59da25fb4f909d253ce65201`。

## 结论

五阶段整批验收的外部节奏合理，应保留；执行者生成表格，用户不填表。不能把首检、修后复查、独审和终查机械解释成四次完整重做；当前 execution.md 已写明只是既有专业记录/导出视图。

存在一处明确的交付漏检、两处正常使用容易进入的恢复/衔接问题，以及一处用户自然答复误拒。资产候选→采用与专业 production 门存在值得主审优先解决的集成风险。

## 已复现场景

详情及原始返回见 `results.json`；复现脚本 `scenario_audit.py`。

1. **额外声明交付文件被整个忽略。** `submit` 仅遍历 `REQUIRED[stage]`（pipeline.py:157），不会遍历 manifest.deliverables 其余角色。夹具给 analysis 增加 `important_extra: [missing_delivery.pdf]`，该文件不存在且不在专业合同 outputs，仍返回 delivery_id / awaiting_user_review。这与 execution.md“全部实际输出都要纳入专业gate合同outputs”矛盾。最低修正：必需角色非空检查保留，再把所有声明角色中的文件统一核存在、纳入专业 outputs 和冻结；或显式拒未知角色，避免默默忽略。

2. **正常复用 current gate 文件导致上游重新验收。** analysis 已提交/通过，下一阶段使用同一 `work/current_gate/contract.json` 写 script 合同后，status=STALE；script submit 被 INPUTS_OR_ACCEPTED_VERSION_CHANGED 拦截，revise script 又报 REVISE_EARLIEST_CHANGED_STAGE:analysis。原因 pipeline.py:180–184 冻结原路径，但入口没有要求每阶段/版本独立 gate 路径。冻结机制本身应保留；宜在执行说明给独立不可变 stage/revision gate 路径，避免误导执行者复用 current 状态。

3. **明确缩小范围没有可执行的修改入口。** 两集原目录初始化，用户只要 EP01；新建选定目录并 `revise analysis --target 01.mp4` 后 scope 仍包含两集，video_input 未变。当前 CLI 的 --videos/--novel/--script 只在 init 消费；revise 只按原 video_input 重新扫描，不能接入新选定来源。直接改状态又被文档禁止。需要能绑定已授权的新输入/明确 scope，或给明确的新任务/映射承接办法，不能让执行者移动/删除原目录不选的集来凑范围。

4. **简短而明确的整批答复被误拒。** `整批通过`、`通过，继续下一阶段`、`分析全部通过，按这个方案继续写剧本` 均报 EXPLICIT_UNCONDITIONAL_WHOLE_BATCH_APPROVAL_REQUIRED；`全部通过` 被接受。入口已诚实说明保守解析，但实际增加用户重复确认。建议至少扩展常用明确短句，条件/修改/局部认可仍拒绝。不要截取“通过”或改写原答。

## 集成风险（静态交叉证据，未冒称完整资产场景实测）

总流程 stages.md 的 assets 段明确：全批作为候选、用户整批确认后才成为采用。资产专业包的 release-2.5.md:27–31 要求采用事实完成后执行 `asset_plan check --action deliver`，并 `export-handoff --mode production`；asset_plan.py:303 在 deliver 固定调用 check_assets(...,'production')，flow_core.py:417–419 生产门拒非 adopted（RESOURCE_NOT_ADOPTED）。候选仅能走 trial，需真实 trial_use 授权。

总流程目前未给“验收前候选交付采用什么专业门、验收后如何转 adopted”的确定衔接。直接采用 production 会在用户看到全批之前要求采用；提前把候选记 adopted 又违背事实。即使走 trial，验收后更新已冻结 resources.json 也会让 assets 过期，需要保留候选审查快照、另出 adopted 使用视图等明确承接方法。应由主代理核定最小桥接，保留真实专业检查及每阶段整批验收。

## 正常行为和覆盖边界

- 真实 doctor 返回 READY，真实 workflow_gate 正确拒绝空壳合同 CONTRACT_ID_OR_SCOPE_MISSING。
- 状态机 mock 成功门下，五阶段逐次整批提交/通过可达 COMPLETE；assets 定点返修保留 analysis/script 通过，只撤回 assets/prompts/bgm。
- 少一集 coverage 被拒；来源新增引发 STALE 并可从 analysis revise 重核；已通过上游成果变动被定位，不能从后续阶段假返修绕过。
- 含修改意见“通过，不过女主名字改一下”、局部“第1集通过”正确拒绝。
- `.txt` 放入 spanish_docx/bilingual_docx 角色在 mock 门下能通过，属专业内容/格式检查边界，未直接认定总流程程序缺陷；脚本已明确不证明内容/媒体质量。
- 成功路径的 gate 被显式替换为空操作，仅证明编排、文件冻结、回复解析和恢复行为；不证明真实专业检查通过。媒体是文本夹具，不声称看图、逐帧、听音、生图、真实用户验收或新剧稳定质量。
- 未跑作者套件，未扫历史/研发全树；未创建子代理。上述发现应由主审按最终源码版本复核，不能把本基准结论当成修复后结论。
