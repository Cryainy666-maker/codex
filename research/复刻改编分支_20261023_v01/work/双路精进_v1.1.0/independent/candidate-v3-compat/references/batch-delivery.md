# 批量恢复、局部复查与一份审稿账本

本件是当前批量执行主项。保留intake、连续性、源事实、原声与图音规则；不增加导演字段或检查遍数。所有自动产物保持pending，生成锚点不等于审核。

## 粗段→人物→细镜

图片码设计后，可先写batch.coarse_segments=[{id:"EP01_A",people:["本剧实体ID"]},...]。这里只记录全采用范围粗段及人物，不要求镜头、站位或动作细表。appearance-template优先从粗段生成待核人物表，实际阅读全稿确认coverage/full_adopted_script及依据后才能声音分流。单段人物不新建独立图音，已有采用资产照常可复用。细镜的可见/画外/实际发声人与盘点独立比较，漏/多段会阻断；粗段改动使盘点旧签署失效。实际人物没有全剧证据就保留未核，不从局部镜头猜单段。

## 一份当前审稿账本

推荐命令：
```
python scripts/prompt_workflow.py review-ledger --project 任务/project.json --out 任务/work/审稿_v01.json
python scripts/prompt_workflow.py review-ledger --project 任务/project.json --previous 任务/work/审稿_v01.json --out 任务/work/审稿_v02.json
```
protocol=prompt-continuity-ledger/2。evidence_pool每个目标只保存一份当前fields/bindings/rendered_text；六域通过anchor_ref及checked_fields指向它，工具自动填写。审稿者实读原件及实际正文后填status和有意义reason，顶层reviewer/status由真实终核填写；batch.reviews.continuity引用该文件当前摘要。旧review/1仍兼容，生产推荐/2，不要求抄六份全文。

refresh.retained是当前目标及锚点完全相同的原判断；包括原fail，不能刷新洗通过。recheck是新增/变更目标，默认pending。旧池错字节/缺字段/错映射/缺域或fail仍阻断，修改根subject不构成复查。全局first/second/general与独审责任继续保留，可引用同一账本实际阶段和双方独立依据；不能伪造不同审稿人或把机器PASS写成人答。

## 同址中断续做

```
python scripts/prompt_workflow.py resume-build --project 任务/project.json --out 任务/outputs/交付_v01
python scripts/prompt_workflow.py verify --project 任务/project.json --out 任务/outputs/交付_v01
python scripts/prompt_workflow.py record --project 任务/project.json --state 任务/work/state.json --out 任务/outputs/交付_v01
python scripts/prompt_workflow.py status --project 任务/project.json --state 任务/work/state.json
```
1.6.7-a的resume-build无正式目录时，在交付外版本化work/交付工作资料暂存区写出；旧布局在同盘隐藏.partial/files写出；journal绑定实际输入subject、当前编译计划、任务绝对路径，每个已完成文件重算实际摘要，不按存在跳过。中断不占正式出口，同命令可继续。旧暂存输入变更/坏文件/额外文件拒绝继续并保留证据，改用新版本目录，不覆盖或静默修坏记录。正式目录已存在时完整verify当前项目后只返回复用预览，不重写或冒生产放行。默认build仍拒绝覆盖正式目录；遇已中断暂存提示改用resume-build。

全部交付文件与清单（1.6.7-a存交付外工作区）准备完成、当前verify及末次输入摘要通过后，把同盘files目录rename发布；清单中仍标DRAFT_EXPORT_NOT_RELEASE，正式文字交付另需delivery/record。图音缺失保持待核，pre_generate仍阻断。一次任务/同一出口唯一写入者，由进程文件锁防并写，进程退出释放锁。

state等JSON先同盘临时文件写全/同步再原子替换。project/resources/batch三文件保存先写redo事务，逐个提交，下一次读取自动完成中断事务；预检每个文件只可属于事务记录的旧/新代，日志损坏、路径越界或人工改成第三代立即阻断且不覆盖。无法认证真实掉电/硬件行为；本包仅声明实际测试到的故障注入/子进程范围。

## 局部复查与整包边界

本段局部依赖覆盖本段、必要前后段、显式较早尾帧源的传递引用、同摄影单元整链、最近实际声句、实际使用的图音及当前规则。较早尾镜改动必须使所依赖段失效。observations按依赖镜的实际行和证据字节取片；无关段源注记不强迫所有段重审。相关人物出现表、码绑定和声路由取实际相关实体；新出现段数影响单段/反复的人仍失效。真实全局剧本/资产/决定/配置或规则变化仍会扩大复查。

局部指纹只供定位与复用判断，不是生成或正式放行许可；所有执行先跑当前全局结构/源摘要检查，未登记的源文件变化仍阻断，不得用局部内容片绕过来源FILE_CHANGED。整包指纹与共享页保留全部当前来源，目录/清单/根签署变化仍重核。status的段current不等于整包current，更不等于实片通过。

批次按集建立任务可隔离失败，采用完整剧本与共享冻结码表/全范围人物盘点后用init --episode选择实际范围；不在共享三容器安排多写入者。已依赖段失败就停依赖步骤，独立任务可继续，最终总入口只汇总实际已核结果。程序不自动创作镜头或恢复丢失的模型上下文，续做的是已保存计划/审稿/导出。

新任务段界handoff推荐protocol=prompt-triad-review/2，subject_sha256用triad_content_subject(前末,本首,下一镜,实际observations对象)计算；它绑定相关事实行，无关行说明变更不迫使本段重签。status/reviewer/reason/state_keys仍由实际核稿填写。旧不带protocol的记录继续保守按完整来源摘要核，迁移须真实复查，不自动将旧签署换hash。
进程直接退出留下的本程序原子复制临时文件，会保留到外置工作区interrupted-files（旧布局为.partial/interrupted-files）后重新核源续做；任意额外文件仍阻断，不能按存在跳过。

ledger/2根绑定project_id、任务project.json绝对身份和当前规则/关键脚本实际字节摘要。刷新只在三者相同才复用未变目标；换剧、同项目异任务、迁移路径或规则变化均重置pending。验证也核三者，不能手改顶层当前subject继承别剧判断。

## 展示变更与迁移（1.6.0）

1.6.*任务区分semantic、渲染及规则身份。只有确认不改变事实/审阅要求的纯渲染变化，才可沿用未变语义判断；真正改变要求的规则仍使相关判断失效，无法确定时重新审阅。`render-diff`只辅助观察展示差异，不能自动认定追加不改变含义。旧1.5.*保持旧格式；显式迁移先在独立任务副本补数据、复核实际受影响目标，再登记当前审阅，不能批量换hash默认带签。

## 内容标注交接

补写逐片表达、拟声或特效走`annotate`，不要手写batch。先只读取得当前目标，再保存一份补丁，仅修改所需声片的`performance`。`--targets`与`--patch`二选一，读取目标不代表已审稿。

```text
scripts/run.cmd prompt_workflow.py annotate --project 任务/project.json --targets --report 任务/work/表达补丁_v01.json
scripts/run.cmd prompt_workflow.py annotate --project 任务/project.json --patch 任务/work/表达补丁_v01.json
scripts/run.cmd prompt_workflow.py annotate --project 任务/project.json --patch 任务/work/表达补丁_v01.json --yes
```

Unix用`run.sh`。第一条输出可编辑补丁`project_id+segments`，保留真实目标定位和摘要，不另造status或其他字段。以下仅示意结构，项目/段/镜/源片及摘要须取实际`--targets`输出，不能照抄示例指纹：

```json
{
  "project_id": "当前真实项目ID",
  "segments": {
    "EP01_A": {
      "shots": {
        "1": {
          "speech_updates": [
            {
              "unit_id": "当前原稿单元ID",
              "start": 0,
              "end": 8,
              "target_sha256": "从targets原样保留的当前目标摘要",
              "before": "该声片原有完整performance",
              "performance": "压低声音追问，重音落在句尾"
            }
          ]
        }
      }
    }
  }
}
```

`shots`键为本段从1开始的镜号；`unit_id/start/end`精确绑定当前speech片段，start/end仍为原稿Unicode字符区间[起,止)。`target_sha256`绑定实际source_unit、去掉performance的当前speech、发声者names项、voice_route、音频资源及实际音色文件字节，同voice_id替换音色也使旧补丁失效；摘要统一从`annotate --targets`派生，不手算，`before`为修改前完整performance；`--targets`初始`performance`与before相同，执行者只改目标表达。自由自然语言不要求“恰一情绪一微表情”，不得改源句/发声者/声型或稳定voice/Audio。

应用先核项目、段镜、源单元、字符范围及当前目标指纹；目标源单元须与真实采用剧本重新规范化后的当前单元一致，不能拿未更新的batch自证。只核涉及的单元，不因无关原句变化拒绝本条局部补丁。随后判断当前performance是否已等于目标值；未应用时比对before才改，不能用“已是目标值”绕过过期/错源绑定。整包预检有任何rejected、未知目标或未知字段均不保存；重复目标、同镜混用`speech_updates`与旧`performance_prefix`拒绝。预览核拒绝项及计数后才`--yes`，不得部分成功照存。重复应用只有绑定仍有效时才幂等。

旧`performance_prefix`仅为兼容：本镜恰一声片、源为现场dialogue且发言者面部可见时可用；画外、offscreen、partial或多声片均须用精确更新，不能把一段前缀批量套给不同人物或不同声型。原`sfx_append`、`picture_append`保持既有内容与来源检查，更新不得造成主体/声画/空间冲突。

应用后按真实依赖刷新同一账本并重审；段界修改无论追加、删除或改写，只要改变当前三联subject，都要求真实重审。`append_only_base`不能豁免status/reviewer/reason/state_keys/evidence或当前subject；`boundary-bind`不再自动放行，旧快照仅作历史比对。授权范围内重导才写出口，本次技能修订不自动重导既有任务或清除待核。

## 1.6.4 资产与媒体验收交接

中途新增素材用 `asset-add`（默认预览），绑定镜后按受影响段重导；代号表 pending 时不得声称素材已采用。生成后用 `media-review-template` 建逐段验收清单，实际视频/尾帧/听音/口型由人填并签署，模板本身不构成验收。

## 当前统一质量下限

按[质量一致性](quality-consistency.md)在原五步、一份账本quality中逐段核六项、每段一次具体综合观察；按本任务每集实际范围完整连读并首中尾比较。任段fail/pending或连读未过均阻断delivery/pre_generate，旧协议同样强制。独审functions包含quality，变化重审实际依赖，未变fail保留。无真实认可样稿不伪造；软件记录不证明真实创作或媒体稳定性。

## 1.6.6-a栏目迁移与局部复查

只保留project/resources/batch中的事实、一套补丁、一份review-ledger和现有resume-build出口。先在独立任务副本生成一次候选差异，区分已有事实搬移、新增摄影/环境设计、真正缺失和来源冲突。每条跨栏搬移保留原事实及去向，手物起态移到画面开头，已完成结果和原声句不能消失。多场景约束与资源绑定不一致列冲突，不默认第一项；照片内场景允许明确引用实际来源图。

候选预填仅在已有事实唯一且相符时自动处理。新增mm/f/机高机距、构图及固定特征物属于设计候选，待实际复核后采用，不把查表结果自动写成已核。补丁默认预览，明确写入时核当前before摘要及目标白名单；过期补丁拒绝。重复应用幂等，中断恢复按当前事务状态核完后继续，不能覆盖用户第三代修改。唯一命令与补丁接口见下节，不另维护五套计划/缺口/应用/审查/差异数据。

新栏目必须显式采用`workflow_contract_version=1.6.6-a`或新任务的`1.6.7-a`；旧1.5.*和1.6.0—1.6.5任务不默升级。只升级版本不代表迁移完成：先核真实数据和镜头取景变化，再刷新受影响账本，当前签署须实际完成。集中登记不等于集中批准；旧fail保留、变更pending、缺证据不通过。

新增摄影参数、构图、环境来源进入保护与审稿依赖，不能以“只是换栏”绕过实际取景变化授权。实际使用的较早尾帧源变化、同摄影整链、最近声句及必要前后镜都进入局部复查；修改某集任一实际依赖，该集本任务范围完整连读重新核。无变化的非依赖目标可复用原判断。

试验先做当前任务首个实际采用集及多场景、照片回忆、过肩局部、跨段动作、较早尾帧引用风险片段；全部变更镜头及实际依赖覆盖后，完整连读受影响集。抽样用于质量一致性比较，不能代全覆盖。原技能、原任务和旧导出保留；完整采用范围的正式迁移另行明确采用，不与隔离试验混写。回滚须覆盖实际改动的数据和审稿引用，恢复前核当前字节，不覆盖后续人工修改。

### 栏目候选、应用与恢复的唯一接口

```
python scripts/prompt_workflow.py column-plan --project 任务/project.json --report 任务/work/栏目候选_v01.json
python scripts/prompt_workflow.py column-apply --project 任务/project.json --patch 任务/work/栏目补丁_v01.json --backup 任务/work/栏目备份_v01.json --report 任务/work/栏目预览_v01.json
python scripts/prompt_workflow.py column-apply --project 任务/project.json --patch 任务/work/栏目补丁_v01.json --backup 任务/work/栏目备份_v01.json --yes --report 任务/work/栏目应用_v01.json
python scripts/prompt_workflow.py column-restore --project 任务/project.json --backup 任务/work/栏目备份_v01.json
python scripts/prompt_workflow.py column-restore --project 任务/project.json --backup 任务/work/栏目备份_v01.json --yes
```

column-plan只读任务、写候选报告，不自动改原计划。候选不能直接冒已审补丁，执行者实际复核后建立`prompt-column-patch/1`补丁：绑定project_id与before三容器摘要；shots逐target及before_sha256，只允许set.environment/photography/space/picture；resources逐id及before_sha256，只允许set.anchors/embedded_environment。跨栏动作搬移必须给fact_mapping说明原事实去向；新增具体摄影设计补design_review，实际结构以当前程序帮助/候选为准，不批量造通过。

column-apply默认预览，显式--yes才写，并必须给备份；校验项目、三容器before及逐项before、白名单和当前设计审阅后，复用原三容器redo提交。它不改外部审稿账本、不刷新通过或批准旧fail。design_review仅说明当前具体设计已审，不能冒全剧六域/质量验收。应用后刷新同一review-ledger并真实重审相关目标，原fail保留。

column-restore默认预览，--yes才恢复备份覆盖的实际三容器；若当前字节不属于该次应用后的状态，拒绝覆盖后续修改。它不改外部ledger签署，恢复后按实际当前内容核对账本、根引用和出口。不能为回滚手动替摘要盖掉不相同的新版本。旧任务只有明确采用workflow_contract_version为1.6.6-a或1.6.7-a才启用新栏目，不存在第二隐式开关。
