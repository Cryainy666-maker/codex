# 单书如何建档和续做

在本技能目录运行 `python -B -X utf8 scripts/pilot.py`。每本书用对应项目的工作文件夹。示例变量代表实际路径、作者、审阅人和书中依据，运行前换成本次材料。所有写入命令只更新这本书的 `真人首集项目状态.json`。换聊天从同一个 `--project` 续做。

### 工作根与项目交接

新建项目默认将 `--project` 作为工作根。台本、素材和状态分放在同一本书的不同子目录时，在 `init` 上加 `--workspace-root 'D:\短剧\书名'`，`--project` 可以指向其中的状态子目录。工作根内的当前产物及其证据按相对路径和 SHA-256 登记。外部共享文件继续绑定原绝对路径，`status` 的 `external_sources` 列出仍在工作根以外的输入素材。交接时复制工作根并保留内部目录结构，然后在接收方执行 `status --project 新状态目录`。只读检查直接核对副本；文件缺失或内容已改会显示 `stale`，原目录中的同名文件不能补位。

工作根位置改变后，内含原路径的取材、冻结台本或剪映回执，以及附有审阅证据的阶段，须在新位置核实证据并用原 `stamp` 和 `submit --replace` 重新提交。以新版本完成相应岗位审查。历史记录保留原位置的证据。

旧版状态没有保存工作根。第一次使用新版时，明确指定原工作根，只在需要接续的那份项目上执行一次迁移。例如旧书根为 `D:\原书`，现复制到 `E:\交接\书名`，状态位于其中的“状态”子目录：

```powershell
python -B -X utf8 scripts/pilot.py bind-root --project 'E:\交接\书名\状态' --from 'D:\原书' --workspace-root 'E:\交接\书名'
```

项目原地升级时，`--from` 与当前工作根填同一绝对路径。迁移通过校验后，会在状态目录保留旧文件的逐字节备份 `真人首集项目状态.v1.json`，再发布新版状态。中断后可用同一命令重试，已有备份必须与旧文件完全一致。新格式需使用这一版或更新的首集命令读取；要用旧引擎回看，可将备份复制到独立目录并命名为 `真人首集项目状态.json`，旧引擎会按备份中的原绝对路径查找资料。

提交产物后，用下面的命令取本版的独立审阅任务，岗位、文件指纹、相邻镜段和当前阶段的验收条件都在返回的 `message` 里。下例是整集文字的故事岗，同一版还要给另一位审阅者发连续性岗的任务。总控按[回执登记办法](reviews.md#收回执)收两份意见。

```powershell
python -B -X utf8 scripts/pilot.py brief --project $项目工作目录 --item text --role story
python -B -X utf8 scripts/pilot.py brief --project $项目工作目录 --item text --role continuity
```

纸面审稿发现相邻两段应合卡时，用 `segments --project <工作目录> --merge A B`。左段号 A 留用。原两段和原整稿的稿件登记、已签意见及旧段序留在项目历史。用 `timing --project <工作目录> --plan A=实际估演秒数` 登记新估时，再交合段稿和新整稿送审，原文件保留。已有实片或草稿的项目沿原制作记录续做。

每个生成段最多 30 秒。填写 `timing --plan`、提交十栏以及代填前均检查这一上限。旧已审稿超限时，状态显示具体段号和时长，原审核记录可回查。按真实剪口移镜或调段，再交受影响的分镜和整稿。

新版 `prompt-job` 返回本次生成段数和是否达到五段复查线。连续性岗的 `brief` 列出本版要读的库、逐镜引用和相邻段；带这些证据登记审稿。

## 三个起点

```powershell
$ctl = 'scripts/pilot.py'
$proj = 'D:/飞书/示例书/工作文件夹/首集测试'

# 从网上读到原著，保留来源网址与手头真实可读的阅读记录
python -B -X utf8 $ctl init --project $proj --title '示例书' --entry novel --goal text --source $阅读记录 --url $原文链接
python -B -X utf8 $ctl choose --project $proj --route synopsis --why '开头只有进村介绍，第五章当面追药才出现选择和代价，故选演绎简介。'

# 已采用第一集剧本时，在另一本书的独立工作目录建档
python -B -X utf8 $ctl init --project $剧本工作目录 --title $书名 --entry script --goal text --source $采用剧本 --segments A B

# 已有本次要剪的实际片段。每个输入单列一个 --source
python -B -X utf8 $ctl init --project $剪辑工作目录 --title $书名 --entry footage --goal final --source $场一视频 --source $场二视频
```

本地小说可直接传原文文件。只有线上阅读时，把书名、已读章节、原句和测试状态写进阅读记录，保留网址。截图只证明看见其显示的内容。飞书「测试人」填写当前项目获准的人员，可把名字设为进程环境变量 `CHINA_LIVE_ACTION_TESTER`，「开头测试日期」为实际开测日。确认开测并获准登记后，回读同一行两项；`status.expected_tester` 只显示配置的预期人员，未配置时为 `null`。CLI 不连接飞书。

`episode` 表示拍剧情第一集，`synopsis` 表示拍真人演绎简介。已确定拍法可在 `init` 同时传 `--route` 和 `--why`。否则在写小说改编稿前用 `choose` 记录决定。改拍法时保留书源并撤回受旧决定影响的审核。

### 拍前锁原书范围

同一份原文、取材记录、当前剧本和分镜都交给独立审阅者。只有按章的小说，剧情首集先读第一章开头、章末及下一章起点。把起止原句、原章位置和范围内情节留在取材记录中。严格转写时逐个记录已有情节，保持原先顺序。有已采用的分集稿或已经指定起止，沿用该范围。显式跨章改编要能回查依据，真人演绎简介逐场列所取原章；先在纸上核清范围，再排导演和资产。

按[剧本转换规则](production.md)走「短剧写作」(`short-drama-write`) 的小说真人入口，先通读完整采用范围，再写演员正文。剧本每场写角色、动作、逐字原话、发声角色与[逐场心声分析](../templates/首集内部剧本.md)。取材记录附每场和原话的可查位置、章界、缺项和获准改动的依据，供故事岗逐场对照。

从小说交剧本时，用 `submit --item script --scope $取材记录` 一起交。下例只展示一条记录的字段。按采用范围填齐事件、动作、结果及发话，逐条对到剧本实际动作或对白行。

```json
{
  "source": "D:/飞书/示例书/工作文件夹/原文.txt",
  "basis": "first_chapter",
  "bounds": [2, 8],
  "basis_evidence": "第2行是第一章标题，第8行收在女主把钥匙收回，第9行是第二章标题",
  "beats": [{"event": "林夏追要钥匙，母亲把钥匙收回", "lines": [3, 5], "scene": "1-1", "script_lines": [4, 5]}],
  "dialogue": [{"script_line": 4, "speaker": "林夏", "lines": [4, 4], "column": 2, "source_text": "钥匙给我。"}]
}
```

`specified_episode` 用于已指定的分集；原文没有分集标题时，把指定范围的用户原话或已定分集说明写入 `episode_instruction`。`synopsis` 用于真人演绎简介。获准的跨章剧情另列 `cross_chapter_authorization` 的原话和 `authorized_ranges` 的行号区间。线上原著可用同一份已登记且可复核的本地阅读记录；页上只看见一段时保留范围缺口。

取材记录和场号复用一份。原文和剧本行号及对白起始列均从 1 起算，Word 原文按正文段落计。按剧本原话顺序填 dialogue。句子跨原文行时给起止行和首行起始列，source_text 照原字标点、合并换行。重复句各自回指当次出现。简介或已获准的改编有意再用同一处原话时，在该句的 `change` 写明用意，由故事岗对照采用范围复核。确实没有对白填空列表。逐场留出哪个动作改变了局面、结果能从何处看出来的具体依据。

严格转写逐项核采用范围。对背景文字或已获准省略的材料，可在 context 登记对象列表，每条给 lines 和 reason，写清在本稿怎么交代或具体省略依据。对白有改写时逐句给 change。剧情首集另须在 adaptation_authorization 登记实际改编授权，并由故事岗逐项对照所有删减、调序和新增。真人简介沿本次选定拍法核各场取材。不能确定的原句、声主或动作在 unresolved 登记对象列表，每条给 lines 和 reason。程序指出未覆盖行与待核项，独立读审核原文是否还有漏写或错认声主。旧采用稿仍可按原版读取及续接。明确按新版重审时用原 stamp 传 --replace，并附新版取材记录。

### 演员正文接入

新小说转写使用 [首集内部剧本模板](../templates/首集内部剧本.md) 的 UTF-8 MD 或 TXT，以「第1集」起头、真实场号排戏、最后单列「（本集完）」。每场单列人物，▲ 是可见动作，角色短演法跟在人名后，OS 是实际画外对白，内心OS 是本人未出口的心声。附记顶层给实际试读 duration_seconds、该正文的 source_sha256，scenes 按实际场号排序，每场给 scene、analysis。标准稿直接读取正文人物表；附记已有 cast 时应一致。没有心声用「无｜具体怎样演清」。采用的心声用原有六段式，按序逐条对应本场内心OS的声主及原句，注明随片或后配、全剧声窗、来源和理由。附记无需另抄对白。故事岗对照原稿判定发声类型、必要性与场内信息兑现。

已采用的 EP001-SC… 正文沿原入口读取，附记继续提供 cast，与旧标签 [VO] 心声、[OS] 画外对白一致。收到其他已定格式按其来源和附记接入。

从小说用 submit --item script --file 正文 --scope 取材记录 --scene-thoughts 逐场附记。取材沿实际 EP001-SC… 和正文动作或对白行。已有同格式剧本从 script 入口将演员正文登记为首份来源，再在 submit --item direction 时附同版 --scene-thoughts。新版演员正文有改动就重新核正文摘要和实际试读。已有 1-1 内部剧本继续直接读原稿中的估演及心声行。

### 已有剧本和冻结台本

从 `--entry script` 新开工时，原剧本用旧 1-1 内嵌估演和心声的制作格式可直接读取，EP001 演员正文按上一节接入。其余旧格式用 `submit --item direction --file $导演稿 --scene-thoughts $逐场附记`。每场按原顺序给已登记的来源、行范围、人物、心声决定和对白。对白列从 1 起算的原文行号、声主和逐字原句，同一句里的标点照原稿。确实无对白写 `"dialogue": []`。Word 行号按正文段落计。故事岗对照原稿确认场次和对白全量，保留原剧本的格式。旧项目已有通过记录照原状态显示。续交新版分镜或整集稿时，旧交接如缺对白清单，先给同一导演稿补逐场附记并送审。

```json
{"duration_seconds": 60, "scenes": [{"source": "D:/飞书/示例书/工作文件夹/采用剧本.txt", "lines": [1, 12], "cast": ["林夏", "母亲"], "analysis": ["无｜母亲把钥匙收回掌心，林夏把手放下，两人都看见了这个决定。"], "dialogue": [{"line_number": 6, "speaker": "林夏", "text": "钥匙给我。"}]}]}
```

保留心声的 analysis 项沿剧本模板六栏，剧本审时核归属、依据和占比，后续分镜/后配按同一版核对。

已有通用总控冻结结果时，用 `init --entry script --source <回执 readable_script.path>` 建真人档，其他初始化参数照上文。导演稿同时传 `--scene-thoughts <逐场附记> --frozen-script <原始 series-freeze 回执 JSON>`。沿总控回执读取实际 master 和可读台本，以绝对路径、文件摘要、冻结标识和正文核相符。只选第1集，附记沿冻结 TXT 的真实行号逐场覆盖。对白与画外对白从冻结台本的有标记行读取，`dialogue` 可省略。故事岗核冻结场次及动作依据、真人试演、原有心声的去留和保留依据。发现叙述旁白、联合声主或来源不符，标明原文位置，待可排演稿明确后再拆镜。新真人项目的提交、审阅和进度都由本技能登记。

## 整集目标、分段估时和实测

新项目整集默认允许 60–90 秒，含两端。戏和声音在区间内自然收住就直接采用实际时长。整集文字通过时核分段估时合计，成片通过时核首视频流实长。草稿阶段登记原生轨道的实际时长及剪辑判断。用户给范围时用 `--range-seconds 60 90`，只给上限时用 `--max-seconds 90`，给出单一时长目标时用 `--target-seconds 75`。三者择一，可用于 `init` 和 `timing`。每次 `status`、`submit`、`review` 都带本项目的 `timing`，供总控给下一岗派工。

导演用每秒 5.5 个发音单位估普通话的纸面净台词，再按每个角色已采用的语言试读，给气口、语义重音、走位、反应、切点与完整句尾留足时间。按照该书实际拆分登记各段估时，下例仅示范两段。

```powershell
python -B -X utf8 $ctl segments --project $proj --segments A B
python -B -X utf8 $ctl timing --project $proj --plan A=26 B=35.5
```

按 `timing.target_range_seconds` 或 `timing.target_max_seconds` 读取整集约束。范围档保留 `target_seconds` 供旧调用兼容；仅上限档的 `target_seconds` 为空。`segment_plan_seconds` 是逐段纸面估时，填齐有效段后 `planned_total_seconds` 才有合计。`segment_actual_seconds` 取对应已提交样片首视频流实测，`roughcut_actual_seconds` 取粗剪视频流或本版草稿有效视频轨的结束时间，`roughcut_duration_basis` 标明依据；草稿有片段缺时码时留空。`export_actual_seconds` 只取已校验导出。单段和整集分别评估。按实际计划只改一段可用 `timing --plan B=34`；更改整集目标会清空旧估时、撤回依赖它的当前判断，按新版复核。一个完整单元可用 `main` 作为段名。

旧档读取时 `target_basis` 为 `legacy_unrecorded_current_default`，显示的 60 秒是旧版参考。已登记的原目标与已审状态照原档读取。历史结论仍按原档查看。需要改稿时可以在工作文件夹另建新版；若在同一档接新要求，先用 `timing` 明确本次目标或本次计划，再重核受影响的结果。实际故事板卡片依照本版有效段号交接，旧卡留在原处并标明不执行。场号与生成段号分开，按项目当前采用稿登记段号。

## 先定终点和段号

| 本次做到哪 | 选项 | 达成条件 |
|---|---|---|
| 全集文字 | `--goal text` | 交资产需求与仍缺的图、全部已定分段稿及整集连读件，故事与连续性两人各审一次。到文字结束。 |
| 单段实片小样 | `--goal sample --pilot-segment B` | 指定段的真实原片及完整看听结论。小说或采用剧本进来的，生成前须按该段镜稿核齐必需实图及原生引用。 |
| 可编辑剪映草稿 | `--goal draft` | 复用采用的分段素材。原生时间线后台回读顺序、时段和引用，编辑岗核本次草稿回执。 |
| 剪映成片 | `--goal final` | 小说或采用剧本新做的首集，收齐本版已采用各段的指定规格实物。已有实片入口沿用已登记来源。粗剪通过、实际导出和剪映回执校验通过并有独立审阅。 |

未拆段时默认 `main` 代表整条作为一个单元。导演拆明白之后，在首个分段稿、样片或粗剪提交前，用 `segments` 记下全部段号。若已知道，直接给 `init --segments A B C`；试片段未另选时沿用第一个。`status` 的 `terminal` 告诉你本轮终点，`goal_complete` 为真才算达成这个终点。某一段通过、用户明确采用、平台实际测试反馈各有各的证据。

```powershell
python -B -X utf8 $ctl segments --project $proj --segments A B C --pilot-segment B
python -B -X utf8 $ctl status --project $proj
# 用户把终点从文字扩到小样时
python -B -X utf8 $ctl extend --project $proj --goal sample --pilot-segment B
# 从小样获准继续做完整成片时
python -B -X utf8 $ctl extend --project $proj --goal final
```

## 交一个、审一个

| 阶段名 | 交回的主文件 | 独立审阅岗位 |
|---|---|---|
| `script` | 小说改成的当前首集剧本。已有采用剧本从后一步进 | `story` |
| `direction` | 同版剧本的导演稿 | `story` |
| `assets` | 本集资产情况及可用提示词。按[公共角色库选角与衣装](production.md#公共角色库选角与衣装)记新角色选用的 2–3 张真人图及各自用途、实际采用的角色图和衣装沿用／小改／另制。已有定稿按项目记录接续。新生图按[人设与场景生图规格](production.md#人设与场景生图规格)记录来源场次、人设四视图或场景实测宽高。用到的实际图、身份和状态另列引用 | `continuity` |
| `shots:A` 等 | 该段完整真人镜稿。按段登记用到的母图和相邻交接位置 | `continuity` |
| `text` | 包含全部正式分段的整集连读件，或能逐项定位到全部分段的交接清单 | `story`、`continuity` 各一人 |
| `sample:A` 等 | 用户只要原片小样时，主文件为实看原片。新生成段交剪时登记已验高清主文件，附该段的平台增强和下载回执。 | `continuity` |
| `roughcut` | 草稿目标交后台 `verify-draft` 出具的实际草稿回执；成片流程也可复用同项目的后台原生草稿回执，或交有首视频流的粗剪预览、约定的原生活动视频轨快照 | `edit` |
| `final` | 剪映导出视频，另带同项目、同批实片的剪映回执 | `edit` |

已有实片进剪辑时，脚本直接认已登记的真实视频，省去上游文字阶段。小说或剧本新做成片时，粗剪须接齐整条文字和每段本轮通过的指定规格主文件。整件采用后另存版本，避免后续剪辑覆盖粗剪或之前的送审稿。

```powershell
$job = python -B -X utf8 $ctl prompt-job --project $proj | ConvertFrom-Json
# 执笔前打开 job 返回的专业技能与采用台本；局部返修可加 --segment A。
$item = 'shots:A'
$s = python -B -X utf8 $ctl submit --project $proj --item $item --author $本段执笔人 --file $本段分镜 --shot-assets $逐镜素材 --ref $实际用到的母图 --ref $前段末态文件 | ConvertFrom-Json
python -B -X utf8 $ctl review --project $proj --item $item --stamp $s.stamp --role continuity --reviewer $独立审阅人 --note $逐镜具体意见 --evidence $独立意见文件 --decision pass
```

每个 `--ref` 只挂该件实际依赖的文件。例如 B 段引用 A 段出门时的道具位置，可把交接位置记为独立小文件，再挂入 B；仅 A 中段表情调整时保留 B。审阅引用具体章节、图名、镜号或实际时间码，按[审阅岗位](reviews.md)执行。分镜使用图片代号时，`submit --item shots:A` 同时传 `--shot-assets $逐镜素材`，一旦具体镜的实际用图改变，连同该段一起重审。本版 `--note` 用「位置｜预期｜实见｜处理」，定位到章、场、镜或时码；没有看听的项目按实际待验。作者与本件审阅人须不同。整集文字的两个岗位须由不同的人审核。两人各带本次试读合计、节奏及收尾的具体说明，整集文字通过时 `review --item text` 各加 `--pacing fits`。因时长或节奏返修用 `--decision revise --pacing revise`。

需要返修时给 `--decision revise` 保存审查结论。按[返修批准](repair.md)请示同版同范围，批准后才改对应产物和必要接点，再以当前 `stamp` 和批准记录提交新版。`status` 出现 `stale` 时只读追到最早可证的原因，获准修复后再按新版复核下游。上游文件被别人改了或文件遗失时，状态会指出受影响的项目，其他好段保留通过状态。

```powershell
$current = python -B -X utf8 $ctl status --project $proj | ConvertFrom-Json
python -B -X utf8 $ctl submit --project $proj --item 'shots:A' --file $已修分镜 --shot-assets $逐镜素材 --author $本段执笔人 --ref $实际用到的母图 --replace $current.items.'shots:A'.stamp --repair-approval $用户批准回执
```

小说或已定台本换稿时，用 `--file` 给新正文。原有附件按原顺序继续跟踪；新增附件或采用附件的新内容时传 `--ref`，明确移除某份旧附件时传 `--remove-ref`。两个选项都可重复。旧附件丢失或发生未声明的变化时，这次换稿会停下，原记录保留。

```powershell
$current = python -B -X utf8 $ctl status --project $proj | ConvertFrom-Json
python -B -X utf8 $ctl submit --project $proj --item source --file $二稿 --author $编剧 --replace $current.items.source.stamp --repair-approval $用户批准回执
```

已有实片项目换来源时，`--file` 给第一段，其余采用的视频按本次顺序逐个给 `--ref`。用 `status` 查看 `blocked_by`、`review_roles`、`needs`、`changed_files` 或 `changed_inputs` 确定接下来是补文件、重交还是找谁审。状态保存使用项目级锁和原子替换。遇到写入碰撞，重新读取当前版本再提交。

## 整集文字和独白时长

先运行 `prompt_guard.py pace --file 当前版` 复核每句计划声窗。短于净说话时间、缺完整起止或含需核念法的数字及外语，回到整句试读后按实际需要调整。新版原片稿用 `prompt_guard.py check --shot-timing --file 当前版` 核声明的镜头时码与本镜实际台词。纯反应镜在十栏「镜头」里标「纯反应：…」。只查旧稿的已采用版本时用 `--legacy-shot-dialogue-read-only`，该选项不用于放行新稿。通过机器核验后，再由独立审稿对照画面设计判断是否确有实际切镜。逐镜核正长度的现场对白或随片独白；没有可用声窗的采用默戏按下节逐镜提交依据。独白在起声镜写明确起止。两类台词都可原声跨镜，分别核原句、声主和时钟。只看原片时，块外后配账本不补本镜随片声音。普通镜超过 2.00 秒或纯反应镜超过 0.80 秒时，在「镜头」栏写 `留镜至“……”`，逐字引用本镜「画面」尾端的可见变化。连续摄影跨编号及跨段按总长核，标记与引文都取末镜。跨段时把相邻两段放进同一份整集稿，按下方整集命令带上 `--episode --shot-timing` 复核。单独一张卡没有后段画面可核。独审在该镜已有 `cut` 写同一画面引文和等到这里才切的理由。独立审阅者逐镜判定是否为纯反应，记录触发这下反应的原话或事件。已采用旧稿以其当时记录回查。

交 `text` 时把实际最终复制正文文件作为主文件提交，必须与已核准分段正文逐段同版。审阅说明、音色候选、绑定和版本备注另存。段首和声栏用本剧已登记的项目音频代号，语气、停顿和速度跟当句。正式通过票的 `copy_identity` 绑定最终文件、每个复制块、正式模板和执行门禁。重新导出后须重检实际交件。

直接交本地纯复制版时，对实际要发送的文件运行 `python -B -X utf8 scripts/prompt_guard.py delivery --file FINAL.md --silence 本版默戏.json`。有计划后配账本加 `--ledger`，无必要默戏省略 `--silence`。返回 `format_checked` 后，故事岗与连续性岗各自核同一实际正文、采用台本和当前模板的全段。故事岗核逐字原句、声主和采用语言。连续性岗核续镜承接、项目音频代号及交接的实际用途。每份 JSON 写 `schema=china-pilot/copy-review/1`、`role`、`reviewer`、`decision`、同一 `copy_identity`，并在 `observations` 按段写 `segment`、整数 `shot`、实际镜内 `quote` 与具体 `observation`。对同一文件再次运行该命令，加 `--author 作者 --review 故事岗.json --review 连续性岗.json`，见 `approved` 后交同一份文件。文字两岗验证与实际视频的嘴瓢、尾音、口型和声画同步分开签收。若导出重新排过行或挪过文字，必要默戏的授权和画面证据都须核到新正文，重新登记真实块指纹。

```powershell
python -B -X utf8 $ctl submit --project $proj --item text --author $负责人 --file $整集稿或清单 --ledger $计划独白表
```

计划表的 `basis` 填 `plan`。每条独白在 `intervals` 里列段号、随片或后配、声主、原句及段内起止秒，例如 `{"segment":"B","mode":"post","speaker":"小安","line":"再等一下。","start":2,"end":3.5}`。后配时生成块对应镜写「独白：无」，原句只进块外的交接；仅在后配发声的角色在表里另填 `voice` 记录固定文字音色。整集零独白写 `{"basis":"plan","intervals":[]}`。合并重叠区间后按完整本集时长计算，恰好 20% 可通过，局部试稿没有整集分母就记「整集待核」。审阅者另核原句能自然念完、独白确为当下心声。

### 必要默戏

有原声合适就接原声。连续无词（含有角色但无可懂对白或当前随片心声的动作、停顿）按 2 秒硬上限核，切镜、转场、切段都不清零。按有词声窗取补集并报最长空档的起止；无止声或只写声音占位不能计为覆盖。必要默戏证据只解释保留短镜的理由，不豁免时长；独白仍按整集 20%。项目明确采用的短默戏复用同版台本和现有采用记录，逐镜记录触发、实际画面和结果。在分段 submit、离线 check、prepare、fill 或 saved 用 --silence 带同一 JSON。正片文字审自动继承通过的分段证据。

该 JSON 的 schema 为 china-pilot/necessary-silence/1，project_id 取本项目 pilot status。authorization 含采用记录的绝对 path、文件 sha256 和其中明确授权的 quote。segments 按实际段号列，每段的 sha256 取以换行统一为 LF 后的实际复制块 UTF-8 文本（使用 prompt_guard.single 的输出），shots 每条给正整数 shot、触发 trigger、该镜画面栏实引 picture、结果 result。一句原声还在持续、条目属于别稿或范围对不上时先核实际正文。平台只在采用和独立本版审阅完成后接相同证据；实际 fill 和 saved 另在该 JSON 的 platform 填已回读的数字 project_id 和 series_id，与本批填写清单核对。旧稿的只读分支保持现有用途。

## 原片投喂与保存后回读

项目卡的返修、填已经保存过的卡、改绑定及参数先过[返修批准](repair.md)。CLI 的 `fill apply` 必带 `--pilot-project`，明确返修空卡用 `--repair-card 平台项目:集:卡`，返修另带 `--repair-approval`；`--yes` 是操作确认。UI 和专业 CLI 同样须在写入前过门。保存稿与采用稿的差异先记录，获准后再改。

每个新交或返修的 `shots:<段>` 提供一个 UTF-8 纯文本复制块，可用单段 TXT 或带一个代码块的 Markdown。整集交带复制块的正式稿时，块的内容、段数和顺序要对应全部已核分段；只交交接清单时仍从每个已核段的实际正文复查。既有冻结件保留原有结论。`prepare` 输出新的单段 TXT，用 `line` 取固定末行。

```powershell
python -B -X utf8 scripts/prompt_guard.py line
python -B -X utf8 scripts/prompt_guard.py prepare --file $单段稿 --out $新段TXT
python -B -X utf8 scripts/prompt_guard.py pace --file $单场试稿
python -B -X utf8 scripts/prompt_guard.py check --file $单场试稿
python -B -X utf8 scripts/prompt_guard.py check --file $整集可复制稿 --episode --ledger $计划独白表
python -B -X utf8 scripts/prompt_guard.py fill plan --manifest $实际绑定清单 --shot-assets $逐镜素材 --state-dir $本批记录目录
```

查 v1.2.0 的历史文字样式时，可在 `check` 加 `--legacy-voices` 只读核对。新交分镜和平台投喂均用当前真人十栏格式。

剧梦各生成卡都用默认智能时长。分镜内的段长和时码用于排戏。发送前按卡核实际设置，费用以实际报价为准。

本专线通过 `fill` 调用当前安装的 `jumeng-storyboard-operator`。`plan` 在本地逐卡读实际采用正文。在已有本次写卡授权时按该专业入口原参数执行 `fill apply --manifest ... --state-dir ... --cli ... --yes`，先检查所有段，再在写前复读。`fill check` 沿该技能只读回查；需绑定的目标卡保持待处理。成功保存或核得原样时，自动逐卡读取本批回执里的实际 `videoPrompt`、`extraJson.workspaces.omni.prompt` 和卡级引用。可单独复核已取得的回读。

```powershell
python -B -X utf8 scripts/prompt_guard.py saved --manifest $实际绑定清单 --shot-assets $逐镜素材 --report $本批回读JSON
```

逐镜素材清单由冻结镜稿与实际资产用途生成，独立于代填正文。示例 `{"D":{"01":{"场景与站位":["C1","C2"],"画面":["P1"]},"02":{}}}`。每镜都要列，无应引用实图的镜填空对象。代码应在该镜指定的视觉栏出现。每镜再核一遍有无串入别镜的演员或道具。对白和心声的角色称呼保留自然语言。仅段首作为全局参考的人员或道具按该段的 `_仅段首` 明列代号及可核理由；仅回查没有逐镜清单的旧回执时用 `--legacy-assets-read-only`，不能用于新卡放行。

办理整集批次时，给 `fill` 和 `saved` 同时加 `--episode --ledger $计划独白表`；只做一个片段时核该段，把全片占比留给整集。整集示例的分母取各段不重叠的正片时长，导演的纸面目标和实际导出各有自己的记录。

同一批次核项目、集、卡、稿件指纹、实际十栏正文、两条段尾和原生引用。已绑定的角色沿用本剧已采用的项目音频代号，保留声主、原句和当句演法。脚本批填的映射用已确认用途的音源 kind=audio 和 recovery_url，回读有效正文位置、原生节点、映射身份和已采用的用途。批填入口不能取证的角色自动挂载沿专业入口实际回读；未绑定仍用固定文字音色。图片要同时对上采用的图片 ID、所属资产 ID 和类型。有真实保存回读才可登记平台已核；本地 `fill plan` 或离线构造的保存回执只验证交接工具。拿到原片后再看片听声，按具体时码核是否烧字。剪映按该项目需要配字幕。

### 生成前核对本段实图

对同版采用剧本和逐镜稿，按集、段、镜把必要人物、衣装状态、场景及关键道具列在已有资产清单。打开已有图按镜中用途核实，缺的在已授权范围补齐后回读本地实图，再对目标卡原生图片身份。在已有 `shots:<段>` 的 `--ref` 挂该段实际补图及对应依据；换版用当前 `stamp` 提交并复核该段。共用资产确实变化再更新整集 `assets` 并查受影响引用。只有文字目标时交缺项表，停止在文字审。实图或绑定尚缺时仅留相关卡待补，补齐并有生成授权、预算后再提交。

把共用图作为整集 `assets` 的 `--ref` 登记；提交分镜时，只把本段实际用到的图片和交接文件列入该段的 `--ref`。例如 A、B 用客厅图，D 用走廊图，三个段各自登记相应的原图。换客厅图时先更新并审核整集资产，再看 `status`：A、B 要重审，D 沿用原来的签审。改用新文件名时，在新版整集资产中用新图替换旧图，返修 A、B 时也换成新路径。

有图片码时优先用能一一对应的文件名，例如 `C1_角色_v01.png`。用非标准文件名时，逐镜核全图片，再给 `submit --item shots:段号` 加 `--image-refs-complete` 并传齐实际图片。逐镜用图清单说明各镜用哪个代号，实图路径和指纹来自 `--ref`。无法确定用图范围的段继续按整集资产重审。历史分镜可在核清实图后用原 `stamp` 重新提交并签审，之后按段跟踪。整集资产正文、共用非图片资料有变化时，相关段重新核准。

## 从原片小样接到高清交剪

本专线的生成画质默认 480P。总控把 `status.generation_resolution` 作为每段原片的明确参数传给剧梦代填，提交前回读卡片画质。用户另指规格可在新建时加 `--source-resolution 720P`，或用 `quality --project $proj --source-resolution 720P` 更新后续生成。已有实片直接沿其物理文件。

生成结果先按[专业高清与分段下载的接法](production.md#采用后高清与下载)核原任务、实际看片和采用结果。交草稿或成片时在平台看听原片，保存实际原结果定位、采用和看听依据。仅做原片小样并需要下载时另记实际本地文件路径和 SHA-256。仅做小样就用 `submit --item sample:B --file $原片 --ref $本段原片看听记录` 的方式登记，另带常规 `--project`、`--author` 参数并独立审阅。做草稿或成片，剧梦在本次授权预算下只对选定段增强，真实高清完成才下载到本书 D 盘工作文件夹。沿原集段清单核每个独立文件的来源、可解码画面、实际分辨率、预期音轨、时长及 SHA-256。仅缺下载或校验的段，从同一结果补该步。

新制成片登记仍用 `sample:<段>`。现有剪映验收按每段 `--file` 的实际内容核来源。首次登记把已验高清作为主文件。用 `--hd-receipt $本段高清回执` 传交件身份 JSON（`segment` 为本段名、`status` 为 `completed`、`selected_source` 为采用原结果定位、`hd_result` 为关联的实际高清结果定位、`sha256` 为下载高清文件散列）。由代填回读和下载校验记录填这五项，本地登记核对应段和实物指纹。附本段平台审片记录与真实增强、下载回执供独立审核。原片小样已登记的段，先看当前状态，用同一项目、同一段、当前 `stamp` 替换为高清版本。保留原片、原审阅及历史记录，由独立审阅者核这个高清文件和来源后再通过。示例为已登记 B 段的情况，首次登记同段省去 `--replace`。

```powershell
$state = python -B -X utf8 $ctl status --project $proj | ConvertFrom-Json
$hd = python -B -X utf8 $ctl submit --project $proj --item 'sample:B' --author $负责人 --file $本段已验高清 --hd-receipt $本段高清回执 --ref $原片看听及采用记录 --ref $本段增强下载回执 --replace $state.items.'sample:B'.stamp | ConvertFrom-Json
python -B -X utf8 $ctl review --project $proj --item 'sample:B' --stamp $hd.stamp --role continuity --reviewer $独立审阅人 --decision pass --note $本段实片与回执核对结果 --evidence $本段独立审阅 --seen-heard
```

按采用稿顺序逐段核齐后，剪映回执的每个 `--input` 均取相应高清主文件。旧小样显示通过时，仍核当前实际主文件和增强下载证据。已有实片入口的 `--input` 继续使用 `source` 登记的实片。暂停或中断后先查 `status` 的当前版本和工作文件夹里的剧梦持久记录，按[采用后高清与下载](production.md#采用后高清与下载)从实际断点续做。

按[批次与可编辑分轨](editing.md#批次与可编辑分轨)更新本书在总表的五个证据位置。旧粗剪原生回执用于证明实际铺轨。draft 的 goal_complete_scope 只覆盖该草稿验收。精剪分轨用对应原生音轨的保存回读另核，分离原声后的轨道用专业剪映分轨证据验收。

## 生成前放行

重生、补生、失败重试或修复性重跑高清先查上一笔真实结果及费用，再向用户请示。使用 `generation-check` 核返修时另给 `--repair-action regenerate|retry|repair-hd`、`--repair-target <卡号或任务号>`、`--repair-approval`。原片的重生或失败重试再加拟修范围带指纹的 `--media-plan`。同卡回读附当下 `quote`，给报价证据、时间、`model`、`duration_mode`、`resolution`、`runs`（单段一次）及实际 `points`，检查与用户明确批准的配置和上限一致。详见[老片处置与报价](media-triage.md)。

本专线的原片新提交走下列逐卡入口。先在平台实查同卡任务、队列、保存参数和扣点记录，无法确认的只读对账。`--platform-readback` 提交 `china-pilot/platform-generation/1` 证据，包括本地 `pilot_project_id, segment, shots_stamp`，实际 `card.project_id, card.series_id, card.storyboard_id`，`observed_at`、`task_state` 及已有 `task_id`。从未提交填 `never_submitted`，实际失败或完成分别填 `failed`、`completed`，运行中或未知不得提交。总控交本剧实际工作目录、已回读的剧梦项目／集／卡、段号和本批回执给剧梦执行者。执行者在预算预留和点击生成前执行，只有退出码 0 且返回 ready 才能提交对应卡。网页逐卡与获准的单卡 CLI 都使用同一检查。已提交的任务按原记录查队列和结果；保存、高清、下载沿各自原入口。

先按导演选的高风险段生成。即便项目终点是草稿或成片，高风险段也可先用原片送审，不必等它做完高清。一段一条状态。`--pilot-original` 只用于该指定试段，后来从同一条替换为高清。试段的稿、资产、片或审阅证据变化时重新核。

```powershell
# 已授权、确为单剧或单段时
python -B -X utf8 $ctl generation-check --project $proj --segment B --platform-readback $同卡任务读回 --standalone
# 已授权且属于批次时，包括本批每部的高风险试段
python -B -X utf8 $ctl generation-check --project $proj --segment B --platform-readback $同卡任务读回 --batch-preflight $本机分轨回执 --editor-exe $当前剪映Exe
# 实际原片回来后先审原片，后续交剪时按上节换高清
$trial = python -B -X utf8 $ctl submit --project $proj --item 'sample:B' --file $试段原片 --pilot-original --author $负责人 | ConvertFrom-Json
python -B -X utf8 $ctl review --project $proj --item 'sample:B' --stamp $trial.stamp --role continuity --reviewer $独立审阅人 --decision pass --note $本段实际看听 --evidence $本段独立审阅 --seen-heard
```

## 剪映交件

草稿终点用 `init --goal draft`，从较早终点接续时用 `extend --goal draft`。按[后台草稿交接](editing.md)在受支持的现有工程和时间线完成写入。用 `scripts/jianying.py verify-draft --draft $实际草稿目录 --project-id $项目ID --input $采用A --input $采用B --out $草稿回执` 读取实际草稿。按本次清单逐项传文件，再用 `submit --item roughcut --file $草稿回执` 登记、交 edit 岗复核。仅生成预览或只看到加密草稿文件有变化时，保留待回读。

视频阶段从真实首视频流取画幅和时长，以微秒记在 `video_streams` 里。工具先用环境变量 `FFPROBE` 指定的可执行文件，再查 `PATH` 和本机已有 FFmpeg。纯文字阶段无须准备它。

```powershell
$editing = python -B -X utf8 $ctl status --project $剪辑工作目录 | ConvertFrom-Json
$editing.project_id
# 按剪映说明用上面的固定项目 ID 做两份现场快照和完整看听记录
$v = python -B -X utf8 $ctl submit --project $剪辑工作目录 --item final --author $剪辑人 --file $实际导出 --receipt $剪映回执 --ledger $实测独白表 | ConvertFrom-Json
python -B -X utf8 $ctl review --project $剪辑工作目录 --item final --stamp $v.stamp --role edit --reviewer $独立审片人 --note $具体时码意见 --evidence $实际审片记录 --pacing fits
python -B -X utf8 $ctl status --project $剪辑工作目录
```

实测独白表填 `basis: measured`、`export_sha256` 和 `intervals`，起止秒改取导出正片的全片绝对时码。实际听出全片零独白时 `intervals` 填空数组。分母以本版导出首视频流实长为准。按[剪映交接](editing.md)核歌曲实际版本与使用区间，单独记录用途和授权范围。主控续读成片状态时重查回执、导出、项目身份及采用源片。换导出就按新时码复核。
