# 执行接口

Python3.9+标准库；若PATH无python，使用宿主提供的Python运行时，不安装重复环境。所有JSON由执行者生成，用户不填写表格。脚本只管理当前版本和阶段，不能执行创作、证明看听或认证回复来自人类；唯一写入者须核当前会话真实原答。专业检查仍使用工作区现有workflow_gate.py，不以本工具代替。

## 接收与续做

新项目根必须在本release的projects目录下，每部剧独立一目录。规范路径会解析链接/目录联接。runtime.json不登记旧技能分支，废案不参与读取、续做或回退；不自动接管旧项目。状态含branch_id=controlled-remake、project_id和project_root，入口校验所有续做命令。旧忠实分支pipeline.json/旧lock混入时拒绝，不自动清除。不得把旧状态改名使用。

所有版本化manifest、专业合同/状态、审稿和验收原答保存在本项目内。实际采用图片可在核验后只读引用外部路径；其他成果进入本项目outputs。每个专业合同task_id采用“<project_id>:<stage>:<revision>”（真实值取status/state），防止套旧合同。

专业合同inputs要包含三份来源、references/adaptation-policy.md，以及required_inputs(state, stage)返回的已验收成果：script用analysis；assets用analysis+script；prompts用analysis+script+assets；bgm用analysis+script+prompts。沿既有专业门禁输入快照核验，不追加重复内容审查。

analysis/source_map由执行者维护为可读规范JSON，使用protocol=remake-source-map/1、当前project_id和带稳定id的entries，保留实际来源事实；用户不填写映射表。script必须派生并交付source_map，将源事件/源镜/完整句接到当前西语稿动作与发言。prompts映射的parent_maps数组须以role=source_map同时引用当前已验收analysis/source_map和script/source_map，两阶段均不可缺失或为空。父引用的path按当前映射文件目录解析，sha256须同时匹配总控accepted files快照和实际字节，不能换成同项目任意父表或旧版本。事件与源镜继承语义沿当前提示词包原生检查，不在总控复制。

analysis与script源表必须分别声明stage=analysis和stage=script。阶段提交及提示词父表回核均验证protocol、当前project_id和准确stage；缺stage、未知stage或把script伪标analysis均拒收，不能只凭manifest角色和路径判断阶段。

```text
<Python> -B <技能>/scripts/pipeline.py doctor
<Python> -B <技能>/scripts/pipeline.py init --root <本剧任务目录> --videos <原片目录或单文件> --novel <小说文件> --script <原片剧本文件>
<Python> -B <技能>/scripts/pipeline.py status --root <本剧任务目录>
```

init自动盘点全部原片（mp4/mov/mkv/webm/m4v/avi）、完整原文件指纹及scope，保留原文件，不复制大视频；创建downloads/work/outputs和work/adaptation-pipeline.json。scope用源相对路径，含原文件扩展名，避免同名视频混淆；用户另指定集数时可重复传`--episode 01.mp4 --episode 02.mp4`，只登记选中范围，范围外变化不误拦。init不假称已探测媒体/读完小说。status只读，分别报告内容变化、工具更新、制作版本和待交接步骤；默认终点bgm，需完整制作时用init --through sound。COMPLETE要求五阶段被当前验收且所选终点以内的内部交接均有效；工具更新仍以next_action=revalidate_tools要求复验，不撤回已通过的作品。

doctor核runtime指定的当前drama-prompt-generator与1.6.7-a契约，实际调用其scripts/doctor.py；未配置prompt_root时只定位相邻同名当前包，缺失则报告依赖不可用，不回退废案。从实际SKILL.md元数据分别报告采用提示词、安装提示词和资产版本/revision（缺项为null，不从目录名猜版本）。当前正式采用版先按便携包 setup 现行技能更新与衔接规则核实际启用入口及项目基线，资产及其他专业入口由runtime.json明确指定；execution_routes另列平台/剪辑/声音入口可读情况。READY仅说明核心依赖可读取，后续入口缺失会如实列出；登录、媒体看听、专业工具运行和付费能力在实际阶段另查。documents使用宿主当前提供入口。doctor不会改安装区或生产媒体。

## 每阶段提交

按现行workflow_gate的读取、first/second/general和专业证据合同完成本阶段检查。执行者自动采用`work/stages/<stage>/v<revision>/`存该版专业合同、状态、读取计划及审稿记录；成果亦使用版本目录。下一阶段不用相同current_gate文件改写前一阶段证据。阶段manifest用下面结构，路径相对manifest所在目录或绝对；deliverables每个角色是实际文件路径列表，不能为空，全部声明角色（包括额外角色）与实际输出都要纳入专业gate合同outputs。资产图等动态文件清单需展开列入对应角色，不只列一个清单掩盖缺实物。

```json
{
  "stage": "analysis",
  "coverage": ["01.mp4", "02.mp4"],
  "deliverables": {
    "source_analysis": ["原片分析.json"],
    "source_map": ["source_map.json"],
    "localization_proposal": ["本地化方案.docx"],
    "adaptation_plan": ["改编方案.md"]
  },
  "reviews": {"first": "首检.json", "second": "复查.json", "independent": "独立复核.json", "final": "终查.json"},
  "open_issues": [],
  "gate": {"contract": "执行约束.json", "state": "检查状态.json"}
}
```

reviews直接引用当前专业记录，不要求另造包装文件：支持原有PASS/reviewer/observation记录，workflow_gate原生items/observation证据，以及提示词原生小写pass/subject_sha256/findings/evidence和functions独审。同一JSON账本内的检查可用`{"path":"batch.json","pointer":"/reviews/first"}`等JSON Pointer引用；四项需为不同记录节点，允许同文件不同节点。独审与作者身份分开；functions中的root_initial、buddy_initial、discussion须在本项目内并核当前指纹，subject须一致。一般evidence可以只读指向外部真实源材料，不能把旧采用/审稿结果伪装成来源证据。包含失败item的记录不能靠顶层PASS放行。全范围coverage与scope必须完全一致；程序核列名不证明实际内容覆盖，人工须逐源/逐集核。

入口只补轻量容器错误兜底：Word须实际DOCX文档包、实图须图像容器、HTML须真实HTML文档、BGM JSON须现有候选schema；不把文本重命名当实物。完整解码、Word页面、逐镜文字、复制交互、BGM内容/试听仍复用专业工具与实际审阅，不重复造一套艺术检查器。

资产manifest默认asset_mode=production，实图仍必需。用户已明确主要人物暂不生图时选asset_mode=cast_plan，character_plan指本版真实HTML，deferred_images列待补角色/服态身份，actual_assets只列已有实图（可为空），不写假路径。其他角色及所有已列文件继续核真实容器、专业审稿及整批采用。

各阶段deliverables角色：

| 阶段 | 必需角色 |
|---|---|
| analysis | source_analysis / source_map / localization_proposal / adaptation_plan |
| script | spanish_docx / bilingual_docx / asset_proposal / source_map |
| assets | asset_inventory / actual_assets / code_map；cast_plan另交character_plan，deferred_images列真实待补，actual_assets可为空 |
| prompts | prompt_project / prompt_html / segment_asset_maps / voice_design / bgm_direction |
| bgm | candidate_overview / tracks / emotion_cues / music_regions / candidate_json |

新prompts提交在同一manifest增加`prompt_delivery_state={path,sha256}`，绑定当前唯一prompt_project和实际prompt_html；由当前专业`verify-delivery`核原生正式登记及同一文件。该state进入原阶段版本快照，accept再次核验，登记或正文变化不能沿旧delivery_id验收。旧阶段状态可读，不静默补签；统一总控路线仍用同一个总控状态和相同专业验收，不另建一套生产账。

```text
<Python> -B <技能>/scripts/pipeline.py submit --root <任务> --stage analysis --manifest <当前manifest.json>
```

submit实际调用现行workflow_gate check --action deliver，要求该合同覆盖所有交付文件，冻结本分支政策及执行入口、manifest、实物、审核与gate版本；prompts同时冻结runtime指定的当前提示词包的实际规则、执行代码和模板；返回awaiting_user_review和delivery_id。提示词单总HTML、分集媒体实物与双语纵向完整话轮/动作小剧本（展开逐句对应）由当前提示词包的原生build/verify/record接口交接，不新增审批；verify报告作为现有专业门禁证据。BGM专业检查报告仍按原技能产生，作为本阶段gate证据，不能伪造空壳通过。

## 记录真实验收

把用户对当前阶段当前整批版本的完整原答原样存独立文件，例如work/验收/analysis_<delivery_id>.txt，不复用可覆盖的同名回复文件。

```text
<Python> -B <技能>/scripts/pipeline.py accept --root <任务> --stage analysis --delivery-id <本次ID> --reply <真实用户原答.txt>
```

工具接受完整原答“通过”“继续”“按这个做”“整批通过”“这一阶段没问题，继续下一阶段”等明确短句；条件、局部认可、询问、否定或修改意见不接受。较长原答保留全文，不截词或改写为短句，语义确有歧义才澄清。submit已运行现行gate并冻结其规则/输入/输出/证据、机器报告和工具依赖；accept核同一冻结版本即可，不重跑未变gate。旧delivery_id、修改后的成果、源文件或旧验收原答都不放行。同版本同原答accept重试不重复写历史。成功后当前阶段转accepted，下一阶段可执行；最后一阶段成功才COMPLETE。

较长且无歧义的真实回复如“分析全部通过，按这个方案继续写剧本”，由执行者实际核当前语境并保存原答，不因解析器限制再次问用户。另存以下小型判断记录，经`accept ... --approval-review <判断.json>`接入：

```json
{"decision":"approve_whole_batch","stage":"analysis","delivery_id":"当前ID","scope":["01.mp4","02.mp4"],"reply_sha256":"完整原答文件的当前SHA256","reviewer":"实际执行者","rationale":"原答明确通过当前全部分析并要求进入剧本，没有局部或附带修改条件。"}
```

判断绑定原答字节、阶段/版本和整批范围，随验收冻结；不修改原答、不填推荐为用户答复。明显条件、局部通过和问句不能借此放行。工具不理解任意自然语言或认证原答身份，执行者对判断负责；这份记录不是另一遍专业审查或用户表格。

“全部通过，不用再改了，继续下一阶段”等明确无须修改的长答也走上述绑定判断；完整独立的“不用／无需／不需要再改（了）”子句不因“再改”字样误拦。同句修改对象、其他修改要求、条件、局部通过或问句仍拦截，不跳过语境判断。

## 定点返修

```text
<Python> -B <技能>/scripts/pipeline.py revise --root <任务> --stage assets --reason "第03集A段角色年龄图误用" --target "第03集/A段/第02镜/女主童年图"
```

revise为来源/政策变化或无法可靠缩小范围时的保守后备入口，会撤回该阶段起后续验收，保留历史和实物。普通补图、本人音频、字幕等先用[衔接接口](coordination.md)的impact/repair，只重开实际消费者；不能默认用revise扩大返工。target可重复并定位真实集段镜/文件。整批重交仍覆盖全scope。源文件或原片集合变化须从analysis重核，不能改hash继承旧通过。状态意外变更先status定位，不手编辑状态跳关。

用户更正来源或缩小范围时，同一revise可传`--videos <新目录或文件>`、`--novel <新小说>`、`--script <新原片剧本>`及重复的`--episode <原片相对ID>`，仅analysis允许。未提供的路径沿用；新videos未列episode表示采用其全部原片，显式episode只取指定集。错误或空范围拒绝且不保存半份状态；旧验收留历史，未变的实物不重生。

单写入锁在work/adaptation-pipeline.lock，正常退出释放。异常退出遗留锁时先核没有活跃写入者，再备份状态、移除该锁并续做；不自动抢锁。状态原子替换，历史与当前状态同一次保存；失败不落半份验收。历史可追溯，不提供假验收或强制跳关选项。


## 政策变更与专业依赖

状态分别绑定政策内容和执行工具。政策/来源/采用成果变化进入内容返修；执行入口、检查工具及专业技能更新列为tool_updates，阻断新执行但保留作品验收。完成绑定当前作品和交付ID的真实定向复验后，revalidate-tools只更新工具基线，原制作版本留档，不洗白已改作品或原答。改编方案改动仍核相关上游和下游，不能按纯工具更新处理。

适用技能从runtime.json明确登记的当前入口读取。剧本主入口为hit-drama-novel-adapter的适用方法，本地化采用当前资产包内1.4.0入口，documents采用宿主当前提供版本。资产可按用户已选范围使用main或cast-plan。BGM由当前jy-sound-workflow直接查选；通用情绪库仅作该技能允许的辅助，不作为总控必装前置。doctor给真实依赖路径与哈希，不保证媒体工具/服务或试听可用。

BGM沿当前声音主入口读取来源、数量和模板，不在本分支复制曲库配额。分镜提示词沿本项目已明确的1.6.7-a当前修订双路和采用的栏目格式；runtime.json指定当前提示词包，不复制旧包、不把安装升级自动当作项目采用。新项目不要求TXT，旧工程不迁移。后续平台、生成和剪辑交接及版本/返修格式见[衔接接口](coordination.md)。

本包安装为独立的drama-remake-adaptation-pipeline，旧忠实技能已退出安装发现并归入废案。调用本包或其完整路径，不能用旧的drama-remake-pipeline入口代替。旧入口已归入废案，不再调用；新入口仍拒绝混入旧状态。此隔离不能阻止任意外部程序写文件。

提示词manifest的prompt_project是当前项目内部真实project.json交接，不由用户填写。必须绑定workflow_contract_version=1.6.7-a和remake.protocol=remake-routing/1，remake.source_map={path,sha256}指向当前项目内已核实际映射；project.json与source_map的project_id均须等于当前总控project_id。提交时同时冻结项目和映射，旧项目或映射变化拒收。内容和实物仍由当前提示词包原生verify覆盖，不新增审批。
