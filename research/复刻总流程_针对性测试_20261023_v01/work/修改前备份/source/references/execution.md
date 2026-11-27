# 执行接口

Python3.9+标准库；若PATH无python，使用宿主提供的Python运行时，不安装重复环境。所有JSON由执行者生成，用户不填写表格。脚本只管理当前版本和阶段，不能执行创作、证明看听或认证回复来自人类；唯一写入者须核当前会话真实原答。专业检查仍使用工作区现有workflow_gate.py，不以本工具代替。

## 接收与续做

```text
<Python> -B <技能>/scripts/pipeline.py doctor
<Python> -B <技能>/scripts/pipeline.py init --root <本剧任务目录> --videos <原片目录或单文件> --novel <小说文件> --script <原片剧本文件>
<Python> -B <技能>/scripts/pipeline.py status --root <本剧任务目录>
```

init自动盘点全部原片（mp4/mov/mkv/webm/m4v/avi）、完整原文件指纹及scope，保留原文件，不复制大视频；创建downloads/work/outputs和work/pipeline.json。scope用源相对路径，含原文件扩展名，避免同名视频混淆；用户指定范围时先将实际选定原片放独立输入目录或按文件集合准备本剧输入，保留原路径映射，不误取其他剧。init不假称已探测媒体/读完小说。status只读，报告当前阶段、delivery_id、变化与下一步；COMPLETE只在五阶段均被当前验收后返回。

doctor核既有技能位置与九栏版本，返回READY仅说明这些依赖可读取；媒体看听、生图工具、登录和专业工具doctor在实际阶段另查。documents使用宿主当前已提供的文档技能。无需安装另一套小说改编技能。

## 每阶段提交

按现行workflow_gate的读取、first/second/general和专业证据合同完成本阶段检查。阶段manifest用下面结构，路径相对manifest所在目录或绝对；deliverables每个角色是实际文件路径列表，不能为空，全部实际输出都要纳入专业gate合同outputs。资产图等动态文件清单需展开列入对应角色，不只列一个清单掩盖缺实物。

```json
{
  "stage": "analysis",
  "coverage": ["01.mp4", "02.mp4"],
  "deliverables": {
    "source_analysis": ["原片分析.json"],
    "source_map": ["来源映射.csv"],
    "localization_proposal": ["本地化方案.docx"]
  },
  "reviews": {"first": "首检.json", "second": "复查.json", "independent": "独立复核.json", "final": "终查.json"},
  "open_issues": [],
  "gate": {"contract": "执行约束.json", "state": "检查状态.json"}
}
```

review指向实际审查记录，每份含status=PASS、reviewer、observation及真实审查内容/证据；四份不同文件，独审与作者不是同一身份。它们是当前专业检查的记录或导出视图，不新增四遍审查，也不只填三个字段冒充做过。全范围coverage与scope必须完全一致；程序核列名不证明实际内容覆盖，人工须逐源/逐集核。

各阶段deliverables角色：

| 阶段 | 必需角色 |
|---|---|
| analysis | source_analysis / source_map / localization_proposal |
| script | spanish_docx / bilingual_docx / asset_proposal |
| assets | asset_inventory / actual_assets / code_map |
| prompts | prompt_html / prompt_txt / segment_asset_maps / voice_design / bgm_direction |
| bgm | candidate_overview / tracks / emotion_cues / music_regions / candidate_json |

```text
<Python> -B <技能>/scripts/pipeline.py submit --root <任务> --stage analysis --manifest <当前manifest.json>
```

submit实际调用现行workflow_gate check --action deliver，要求该合同覆盖所有交付文件，冻结manifest、实物、审核与gate版本；返回awaiting_user_review和delivery_id。提示词专有delivery/verify和BGM专业检查报告仍按原技能产生，作为本阶段gate证据，不能伪造空壳通过。

## 记录真实验收

把用户对当前阶段当前整批版本的完整原答原样存独立文件，例如work/验收/analysis_<delivery_id>.txt，不复用可覆盖的同名回复文件。

```text
<Python> -B <技能>/scripts/pipeline.py accept --root <任务> --stage analysis --delivery-id <本次ID> --reply <真实用户原答.txt>
```

工具保守接受完整原答“通过”“继续”“按这个做”“全部通过”“验收通过”“通过，继续”等短句；条件、局部认可、询问、否定或修改意见不接受。较长原答保留全文，不截词或改写为短句；必要时请用户给明确整批结论。accept再次调用现行gate并核冻结版本。旧delivery_id、修改后的成果、源文件或旧验收原答都不放行。成功后当前阶段转accepted，下一阶段可执行；最后一阶段成功才COMPLETE。

## 定点返修

```text
<Python> -B <技能>/scripts/pipeline.py revise --root <任务> --stage assets --reason "第03集A段角色年龄图误用" --target "第03集/A段/第02镜/女主童年图"
```

stage为最早受影响阶段，target可重复且应定位到真实集段镜/文件。保留原验收/交付快照与返修原因，撤回本阶段及依赖下游的整批验收，不删除文件。实际只修受影响内容和必要边界；未变实物可复用，新的整批提交仍覆盖全scope。源文件或原片集合变化须从analysis重核范围和源事实，不能改hash继承旧通过。状态意外变更先status定位，不用手编辑状态文件跳关。

单写入锁在work/pipeline.lock，正常退出释放。异常退出遗留锁时先核没有活跃写入者，再备份状态、移除该锁并续做；不自动抢锁。状态原子替换，历史与当前状态同一次保存；失败不落半份验收。历史可追溯，不提供假验收或强制跳关选项。
