# 项目规则读取与检查门禁

本包提供现行 `rule_reader.py`、`workflow_gate.py` 和引用审计器，使用 Python 3.10+ 标准库。首次安装把技能写入项目 `.agents/skills` 后，安装器必须以项目配置指定的 Python 执行：

```text
python -B -X utf8 <项目>/.agents/skills/novel-video-workflow-setup/scripts/governance/governance.py init --project <项目>
```

`init` 读取项目 `novel-video.config.json` 的 `project_root`、`skills_root`、`temp_root`、`cache_root`，核项目根和实际技能路径，在 `.novel-video/rules/当前规则清单.json` 创建以项目为 `scope_root` 的清单及引用登记表。其内置清单对已核实的包内专业方法及逐项引用固定路径和内容哈希，研究资料与模板保持资料身份；初始化前核实际安装内容，没有匹配即阻断。相同配置重复执行无变化；清单或登记表已有不同内容时阻断并保留现有文件。迁移或更新后，先备份、核对本地定制和新路径，协调清单与登记表，再重建计划和受影响回执；不能覆盖差异冒充完成。`init` 不创建合同、不代做检查、不代填通过结论。

下面命令中的 `G` 表示项目 `.agents/skills/novel-video-workflow-setup/scripts/governance`，`C` 为本项目清单的**绝对路径**，其余路径均指本次任务中的真实绝对路径。从项目内执行时读取器会向上寻找项目清单；也可设置 `NOVEL_VIDEO_RULE_CATALOG=C`。显式 `--catalog C` 最清楚，合同必须显式绑定此清单。默认找不到清单时门禁失败关闭；指定不存在的环境变量路径也不会回退其他清单。路径和规则变化须重新生成计划、读取回执并重做受影响检查。

## 规划并读取

在任务 work 创建独立计划、回执和报告。首次用 `startup`，并按实际任务组合以下阶段：`controller`、`prompt`、`asset`、`cast-plan`、`platform`、`edit`、`update`；每个阶段可重复 `--stage`。计划必选 setup、core 和 checks，其他实际适用的专业入口按阶段选入。按入口继续读取其真实引用的适用专业方法，不把入口冒充完整方法。

```text
python -B -X utf8 <G>/rule_reader.py route-check --catalog <C> --report <路由报告.json> --compact
python -B -X utf8 <G>/rule_reader.py plan --catalog <C> --stage startup --stage prompt --report <读取计划.json> --compact
python -B -X utf8 <G>/rule_reader.py read --catalog <C> --plan <读取计划.json> --id <计划中的单个规则ID> --receipt <读取回执.json> --report <该规则读取报告.json> --compact
python -B -X utf8 <G>/rule_reader.py check --catalog <C> --plan <读取计划.json> --report <计划检查.json> --compact
```

对计划中每一项逐条 `read` 并实际阅读；同一计划共用其回执，每条使用独立正文报告。适用的其他方法通过清单对应 `condition:<规则ID>` 阶段选入计划。`plan` 只选来源，不证明已读；`read` 保留路径、版本、区域及动作，也不能证明理解。引用变更、技能/规则维护时，还须在交付前运行 `corpus-check --catalog <C> --report <语料报告.json>` 并把真实结果作为机器项登记。默认豁免表为空；新增引用必须逐项核实身份、用途和来源后登记，未登记或无法核实的引用保持阻断，不添加宽泛豁免。

## 合同、真实检查与交付

任务创建以下合同，示例字段的路径、引文、流程、要求与授权须按实际填写；不能把示例本身当作通过证据。`rules` 登记本任务实际使用且计划覆盖的规则，`source_quote` 必须逐字摘自当前来源。量化要求用 `machine` 和真实 `machine_report`；确只能人工判定的量化引用要填 `manual_quantified_reason`。`authorized_actions` 只登记已获授权动作，暂停如实登记。

```json
{
  "schema_version": 1,
  "task_id": "本次唯一任务ID",
  "scope": "真实任务和对象范围",
  "authorized_actions": ["work", "deliver"],
  "paused_actions": ["platform", "generate"],
  "reading_plan": {"catalog": "实际清单绝对路径", "plan": "实际计划绝对路径"},
  "rules": [{"id": "SETUP_CHECKS", "path": "本项目 checks.md 的绝对路径"}],
  "workflows": [{"id": "W1", "inputs": ["真实输入绝对路径"], "outputs": ["本次产物绝对路径"]}],
  "requirements": [{"id": "C1", "source_rule": "SETUP_CHECKS", "source_quote": "从当前规则逐字摘录", "target": "具体输出", "verification": "具体核对方法", "check_type": "manual", "workflows": ["W1"]}]
}
```

`读取与应用.json` 如下，哈希为实际回执文件 SHA-256，`applications` 覆盖合同中每个规则 ID 并写出本任务实际应用：

```json
{"schema_version":1,"applications":{"SETUP_CHECKS":"对本任务实际如何应用"},"read_receipt":{"path":"读取回执的绝对路径","sha256":"实际回执SHA256"}}
```

每遍单独保存证据 JSON；`first`、`second` 的 `workflow` 为对应流程 ID，`general` 为 null 并包含全部流程的 `workflow_coverage`。按本遍实际结果填写 `PASS`、`NEEDS_FIX`、`NOT_VERIFIED` 或允许且说明原因的 `NA`，不得自动生成或猜测人工 PASS；每项覆盖本阶段要求、具体观察与真实证据。附件与各证据必须可读。独立审阅、交换前初判、分歧与决定另留真实记录，并纳入适用证据，宿主不能完成独审时保持阻断。

```json
{"phase":"first","workflow":"W1","reviewer":"实际检查者","method":"实际核查方法","attachments":["真实附件绝对路径"],"items":[{"requirement":"C1","status":"实际结论","observation":"针对真实对象的具体观察","evidence":"真实证据文件绝对路径"}]}
```

```text
python -B -X utf8 <G>/workflow_gate.py init --contract <合同.json> --state <状态.json>
python -B -X utf8 <G>/workflow_gate.py prepare --contract <合同.json> --state <状态.json> --summary <读取与应用.json>
python -B -X utf8 <G>/workflow_gate.py record --contract <合同.json> --state <状态.json> --phase first --workflow W1 --evidence <第一遍.json>
python -B -X utf8 <G>/workflow_gate.py check --contract <合同.json> --state <状态.json> --action work --workflow W1
python -B -X utf8 <G>/workflow_gate.py record --contract <合同.json> --state <状态.json> --phase second --workflow W1 --evidence <第二遍.json>
python -B -X utf8 <G>/workflow_gate.py record --contract <合同.json> --state <状态.json> --phase general --evidence <通用终查.json>
python -B -X utf8 <G>/workflow_gate.py check --contract <合同.json> --state <状态.json> --action deliver --report <交付放行报告.json>
```

多流程各自记录 first 和 second；有依赖在 workflow 的 `depends_on` 中明确登记。对实际问题用 `issue --issue-id ... --description ... --workflow W1 --requirement C1 --target <精确输出>` 登记，实际修正并重开复查后用 `resolve --issue-id ... --evidence <修正复查.json>` 关闭；修正证据须包含问题 ID、PASS、具体 correction、retest 和可读 attachments。`work` 只受本流程、实际递归上游及未能确定归属的问题影响；无依赖的流程可继续。`repair` 按问题和精确输出授权修正，整批 `deliver` 仍查所有问题。暂停、授权和当前证据照常核验。需要机器报告时，`machine_report` 绑定真实报告路径和其已允许的 `pass_status`，有适用哈希字段时也绑定实际产物及工具；报告含 warnings 时逐项复核。不同遍不得直接复用同一份证据 JSON；有充分理由复用时按工具要求记录涉及的检查键和本遍实际观察。以上命令只核记录，不执行生产动作或代替人工专业判断。

离线合成自检：`python -B -X utf8 <G>/test_governance.py`。检查 init、计划和读取、缺 first 拒绝 work、真实状态记录流程、未决拒绝 deliver、缺清单失败；该测试不验证平台、实际素材、成片或用户验收。
