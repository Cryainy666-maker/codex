# 批量恢复、局部复查与一份审稿账本

新普通旁白快推与redesign采用 [快推、镜头张力与旁白主导](fast-narration.md)：先自然完整旁白，后镜头与段界；常用0.6—1秒、普通≤1.2秒、必要辨识最高1.5秒，单镜与真实摄影单元均核；两项25%、严格源转译、采样与旧任务分别按该主项。

新init默认[音效决策子契约](sound-decisions.md)，原连续性账本quality根增加唯一声音区。review-bind默认预览，显式--yes事务登记pending/pass/fail文件；不自动签语义，rootpass先内存验证。新写与已授权旧稿优化须完成本次音效内容判断并落实必要正文修改；只审查、解释或提方案沿音效决策主项只读分流，不自动改稿。旧项目缺标记仅不启用该程序子契约，不豁免本次模型判断。需要该程序闭环时按授权范围在副本接入，不批量迁移；全局规则导致旧证据stale仍按真实影响处理，未启用不能冒称新闭环完成。

本件是当前批量执行主项。保留intake、连续性、源事实、原声与图音规则；不增加导演字段或检查遍数。所有自动产物保持pending，生成锚点不等于审核。

## 粗段→人物→细镜

图片码设计后，可先写batch.coarse_segments=[{id:"EP01_A",people:["本剧实体ID"]},...]。这里只记录全采用范围粗段及人物，不要求镜头、站位或动作细表。appearance-template优先从粗段生成待核人物表，实际阅读全稿确认coverage/full_adopted_script及依据后才能声音分流。普通单段人物不新建独立图音，已有采用资产照常可复用；总控已绑定主配角必需图片状态使用正式码，单段声音仍不新建。细镜的可见/画外/实际发声人与盘点独立比较，漏/多段会阻断；粗段改动使盘点旧签署失效。实际人物没有全剧证据就保留未核，不从局部镜头猜单段。群像场次先区分真正的叙事人物和普通路人/随行群体。普通群体在镜头中按区域、密度、前后层、遮挡和共同运动描述，不逐人加入粗段people或visible_ids；关键人物仍按实际出现段和本人资产核对。群体需要稳定视觉时，按[群像与路人](format.md#群像与路人)建立一项group群像参考需求并在需要的镜头统一绑定同一资源ID，不把它变成多人站位图或逐人图码清单。

## 无图先行与后补图片

空素材交接及pending_images走同一创作、分段、延续、声音和单HTML流程；正文正常用码；真缺图在接收时先确定统一规划名，段/集码表写“代号=同一规划名（待补）”，页末同名汇总需求；不伪造已存在文件、链接或实物。反复人物音色视频可用本人文字形象；单段仍只描述音色。正式分段后只核新增状态与人物出现段数差异。

原asset-add默认预览，--yes才保存。先按当前kind/entity_id/state_id精确接回唯一pending，保留原id/code/name（id不必等于state_id），原子移至items、写真实文件摘要并记candidate、清空实图审阅；reviewer/basis不自动证明图片采用或全表映射已核。实体已有待接项但类型/状态不符或多个匹配时拒绝；真实新状态先回需求盘点登记。全新实体沿原新增接口，默认candidate，分码同时避开items与pending预留码；已明确采用的输入仍按真实采用事实显式记录，不把文件到位当采用。相同文件路径/摘要、版本和归属重复接入不重写，也不按新默认降级或重签原选择/审阅；换图/换版本不静默覆盖，另按实际替换审核。无效绑定、伪pending文件或已存在报告路径在保存前拒绝。

接图后刷新当前码表和导出，只复查相关图片绑定、动作/空间/尾帧等真实依赖；未变正文不重写，未变审稿按原依赖机制复用。来源与包级签署仍需当前，不能用旧输入、旧预览或重复命令冒放行。实图与已采用文字冲突时留冲突并回修受影响内容，不自动改剧情或宣称已匹配。

## 返修分流与新设计

先保留当前采用源、三容器、旧稿和真实审稿记录，核本次授权范围。批量制作前先用本轮有代表性的受影响片段核来源、画内外代号、前后状态和声句，并回读原生九栏。共用输入有误时先修共用处。冻结前集中预演正文、镜末、后一镜及相关段界，写入时同步替换和新动作矛盾的旧三联理由。原片镜核对应源窗，设计镜核采用构图及空间参照，段界核两端。欠缺证据逐项指明，不用未生成效果替代文字判断。保留未受影响且证据仍有效的结论，合并后按原流程统一回读与正式二检，不增加检查遍数。

按改动选择一条路，不因缺原plan扩大授权：

1. 有与当前输入匹配的完整作者plan：改其真实raw，沿同一prepare、当前装包预览和compose输出新候选；已有segments时原生入口自动走recompose。
2. 没有匹配plan，且只改既有环境/摄影/空间/画面、镜末文字、转场、完整音效或实际可见嘴的名单，不增删镜、不改绑定或原声：沿下文column-apply白名单，保留备份、变更事实、实际投影和真实复查。转场用shot.set.transition完整替换并核真实两端；不以转场改剧情或重置状态，必要摄影/画面联动仍沿各自保护。音效用shot.set.sfx完整替换，取消某镜音效写“无”；只有段首声场与本次声音修改确有冲突时才同步segment.set.sound，不为音效返修重建全任务。

   摄影补丁同步已证实为原结构派生的angle_key、motion，以及非源转译镜中与原motion_text/原composition拼接逐字相等的camera/framing，避免正文保留旧相反摄影。独立记录、未知或source_transfer的camera/framing不猜改；摄影与动作/声句保护、实际差异和审阅失效照常。
3. 没有匹配plan，且需在同一段内增删镜、改可见/画外绑定或重排有源声画：优先沿下文segment-replace，只改授权目标段并保持源声、动作覆盖和两端状态。需要改变段界状态或跨段源归属时，从当前采用源、码表及全范围人物盘点建立授权范围内真实新设计，沿[执行模板](../assets/write-plan.md)构造；不叫恢复原plan，不拿旧plan只换input_sha256，不扩column-apply白名单。

整任务recompose仍要求覆盖target_episodes全部源声与动作，不用于代替单段替换。仅授权一段时，不能用init --episode偷换为重做整集；单段入口不满足源声或两端保护时保留具体冲突及原稿，不扩大授权。

已有batch、缺历史plan的整任务新设计接续示例（任务范围须已获授权，所有文件使用本次全新版本名）：

```text
scripts/run.cmd prompt_workflow.py compose-context --project 任务/project.json --report 任务/work/新设计_context_v01.json
```

实读返回的当前源、约束和真实输入身份，按执行模板新写并prepare/采纳plan，不能从旧batch摘要猜回原计划。随后：

```text
scripts/run.cmd prompt_workflow.py compose-context --project 任务/project.json --plan 任务/work/新设计_plan_v01.json --report 任务/work/新设计_packing_v01.json
scripts/run.cmd prompt_workflow.py compose --project 任务/project.json --plan 任务/work/新设计_plan_v01.json --out 任务/work/新设计_batch_v01.json --report 任务/work/新设计_construct_v01.json
```

两条命令之间须实读预览的真实段ID、首末镜和seconds，将返回packing_sha256及逐段真实continuations判断写回同一新plan；改镜链/源/秒数后重取预览。打包身份不含摄影design_review，审阅回填不改变分段身份，当前摄影审阅仍另核；旧版摘要须重新实际预览，不手工换值。成功应返回RECOMPOSE_CANDIDATE_NOT_REVIEWED，原三容器不被替换。候选放入独立任务，仍走sync、check --stage draft、实际九栏回读、原review-ledger刷新和fixed_export；已授权无声准备镜合并删除在原change_control按[原镜保护](source-boundaries-camera.md#摄影授权保护与当前事实报告)登记真实对应关系，不能只按重编号后的同号镜比较。变化项pending，旧fail保留，图片需求登记到真实pending_images，不造拟用码冒采用。正式文字交付继续完成原delivery/verify/record及单HTML，TXT或未验收预览不代替；只要求设计草稿时按实际交草稿。

无原plan接续回归实际演练整任务新设计、增镜及输入/覆盖/出口拒绝；它是合成程序试验，不证明历史C段自动嵌回、真实内容审阅或媒体通过。

## 受控单段结构返修

由执行者读取当前目标与完整原源并编写替换；用户不填写内部补丁。新入口不需要历史作者plan，先读模板与前后文，再预览，实际保存须全新备份路径：

```text
scripts/run.cmd prompt_workflow.py segment-replace --project 任务/project.json --segment EP01_C --report 任务/work/C段补丁_v01.json
scripts/run.cmd prompt_workflow.py segment-replace --project 任务/project.json --segment EP01_C --patch 任务/work/C段补丁_v01.json
scripts/run.cmd prompt_workflow.py segment-replace --project 任务/project.json --segment EP01_C --patch 任务/work/C段补丁_v01.json --backup 任务/work/C段恢复_v01.json --yes
```

模板的protocol为prompt-segment-patch/1；原三容器before、segment_id及before_segment_sha256保持真实值，replacement写完整当前九栏数据，reason写本次具体改动，source用相对任务根的path/sha256绑定真实当前授权文本（TXT/MD/JSON）。模板context仅辅助阅读，不能作为修改别段的通道。段ID、集号、源声字符顺序、本人路由、每条源声总可用窗口、动作首次出现顺序和覆盖、首镜起态与末镜终态受保护；同一动作分阶段跨镜合法，是否重做仍由动作历史及实际审稿核。段内continuity.from逐镜真实接回；多场段首header_context必须与新镜头和逐镜范围相符，旧摘要或漏上下文拒绝。

增删或重排带逐镜头部的单段时，作者为**新镜序的每一镜**明确提供一条包含`constraints`、`global_scene`、`sound`三个字符串的JSON数组；每条都来自该镜实际设计，不解析旧范围文案、不猜补或机械广播。先用下列公开入口生成未审补丁，再将生成文件作为上面的segment-replace补丁依次预览、保存和恢复：

```text
scripts/run.cmd prompt_workflow.py segment-prepare --project 任务/project.json --segment EP01_C --patch 任务/work/C段作者补丁_v01.json --header-values 任务/work/C段逐镜头部_v01.json --report 任务/work/C段待审补丁_v01.json
```

程序先验证当前段原头、三容器代次、真实授权及逐镜值数量，再按真实新镜链派生摘要和范围，并沿单段替换的原声、动作、两端、下一段和授权保护检查；准备不保存任务，也不签通过。值缺失、旧头损坏、输入变化或保护冲突均拒绝；仍需实际内容和相邻依赖审阅。

程序只允许目标段内容变更。增删镜导致下一实际首镜引用旧末镜时，仅将其continuity.from改到新末镜号，并在原header_context有效时同步该字段引起的摘要变化；下一段正文、声音、动作和状态不改。保存前核三容器代次及外部补丁/授权字节，事务沿原redo；复用同一补丁只有实际目标仍相符才幂等，后来人工修改不被覆盖。恢复沿原column-restore，第三代编辑仍拒绝。

旧change_control、原baseline、失败和审稿历史保留。新窄授权链引用完整原batch快照与补丁，先核此前保护再派生本次有效保护基准，不把目标改成initial冒通过；祖先快照、补丁及真实授权源的实际字节进入全局和段级指纹。新段摄影设计待审，变更的原内容/段界/质量审阅按实际依赖失效，外部账本不被重签。保存返回SEGMENT_PATCH_APPLIED_NOT_REVIEWED及真实全局draft_check：既有问题、新问题和待审均照实保留。随后按原check、九栏回读、review-ledger及delivery/verify/record完成文字验收，写入本身不是内容通过。

摄影变更报告和后续授权统一按[摄影授权与净差异](source-boundaries-camera.md#摄影授权保护与当前事实报告)：当前有效基准不抹除替换真实差异；结构无法对应的镜数明确待核。复用原production-template读取有效基准及安全兼容目标，不把原许可移给被替换或移号的镜头，也不自动补签摄影审阅。

## 一份当前审稿账本

推荐命令：
```
scripts/run.cmd prompt_workflow.py review-ledger --project 任务/project.json --out 任务/work/审稿_v01.json
scripts/run.cmd prompt_workflow.py review-ledger --project 任务/project.json --previous 任务/work/审稿_v01.json --out 任务/work/审稿_v02.json
```
protocol=prompt-continuity-ledger/2。evidence_pool每个目标只保存一份当前fields/bindings/rendered_text；六域通过anchor_ref及checked_fields指向它，工具自动填写。审稿者实读原件及实际正文后填status和有意义reason，顶层reviewer/status由真实终核填写；batch.reviews.continuity引用该文件当前摘要。旧review/1仍兼容，生产推荐/2，不要求抄六份全文。

refresh.retained是当前目标及锚点完全相同的原判断；包括原fail，不能刷新洗通过。recheck是新增/变更目标，默认pending。旧池错字节/缺字段/错映射/缺域或fail仍阻断，修改根subject不构成复查。全局first/second/general与独审责任继续保留，可引用同一账本实际阶段和双方独立依据；不能伪造不同审稿人或把机器PASS写成人答。

## 同址中断续做

```
scripts/run.cmd prompt_workflow.py resume-build --project 任务/project.json --out 任务/outputs/交付_v01
scripts/run.cmd prompt_workflow.py record --project 任务/project.json --state 任务/work/state.json --out 任务/outputs/交付_v01
scripts/run.cmd prompt_workflow.py status --project 任务/project.json --state 任务/work/state.json
```

正常续做不必另跑一次verify：resume-build已核验输出，record内部仍执行当前delivery与verify并保留报告及提交前复核。独立verify保留作单独检查或诊断，不以本示例精简删除内部验证。
1.6.7-a的resume-build无正式目录时，在交付外版本化work/交付工作资料暂存区写出；旧布局在同盘隐藏.partial/files写出；journal绑定实际输入subject、当前编译计划、任务绝对路径，每个已完成文件重算实际摘要，不按存在跳过。中断不占正式出口，同命令可继续。旧暂存输入变更/坏文件/额外文件拒绝继续并保留证据，改用新版本目录，不覆盖或静默修坏记录。正式目录已存在时完整verify当前项目后只返回复用预览，不重写或冒生产放行。默认build仍拒绝覆盖正式目录；遇已中断暂存提示改用resume-build。

全部交付文件与清单（1.6.7-a存交付外工作区）准备完成、当前verify及末次输入摘要通过后，把同盘files目录rename发布；清单中仍标DRAFT_EXPORT_NOT_RELEASE，正式文字交付另需delivery/record。文字默认Audio引用且不访问登记音频；明确实际包装才加`--package-registered-audio`。该选择随原journal/manifest/record恢复，resume省参继承，显式换选择在编译前拒绝；图片缺失/真实效果及生成条件分别待核，不因音频缺失阻文字。一次任务/同一出口唯一写入者，由进程文件锁防并写，进程退出释放锁。读取也会为三容器恢复短暂持同一任务锁，因此同任务check、verify等可能争锁；遇busy待当前调用结束，不把锁冲突判为内容错误。

state等JSON先同盘临时文件写全/同步再原子替换。project/resources/batch三文件保存先写redo事务，逐个提交，下一次读取自动完成中断事务；预检每个文件只可属于事务记录的旧/新代，日志损坏、路径越界或人工改成第三代立即阻断且不覆盖。无法认证真实掉电/硬件行为；本包仅声明实际测试到的故障注入/子进程范围。

## 局部复查与整包边界

局部返修优先保留原任务范围和细稿，只改授权目标并复核真实依赖，不为改一列重建整剧。确需独立局部任务时，project.target_episodes与当前batch.segments须同范围；story_units保留完整采用源，coarse_segments与appearances保留全剧盘点，不能从局部范围重判单段人物。先核所选段的真实顺序、首尾from、较早尾帧、连续摄影与最近声句依赖能否在当前任务完整表达；不能拼接不连续集、删from、伪开篇或割断声句来消错。范围外冻结原稿可辅助人工读上下文，不等于程序已绑定范围外前镜或尾帧；硬依赖无法在子集表达时，保留原同范围任务核对，不另造上下文字段或扩大修改授权。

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

`shots`键为本段从1开始的镜号；`unit_id/start/end`精确绑定当前speech片段，start/end仍为原稿Unicode字符区间[起,止)。`target_sha256`绑定实际source_unit、去掉performance的当前speech、发声者names项、完整voice_route及音频登记对象（含file.path/sha256），换Audio、路由、本人、声型或登记文件使旧补丁失效。文字标注不解析、查询或读取实际音频文件；摘要统一从`annotate --targets`派生，不手算，旧摘要应重取当前目标再审补丁，不手工迁移。`before`为修改前完整performance；`--targets`初始`performance`与before相同，执行者只改目标表达。自由自然语言不要求“恰一情绪一微表情”，不得改源句/发声者/声型或稳定voice/Audio。

应用先核项目、段镜、源单元、字符范围及当前目标指纹；目标源单元须与真实采用剧本重新规范化后的当前单元一致，不能拿未更新的batch自证。只核涉及的单元，不因调用前无关原句变化拒绝本条局部补丁。随后判断当前performance是否已等于目标值；未应用时比对before才改，不能用“已是目标值”绕过过期/错源绑定。补丁JSON在解析入口拒绝同一对象重复成员，防止前项被后项静默覆盖；不同段各自使用镜号1仍合法。整包预检有任何rejected、未知目标或未知字段均不保存；重复目标、同镜混用`speech_updates`与旧`performance_prefix`拒绝。剧本和姓名表仍读取实际字节并在提交锁内复核，变化则整包拒写；登记音频对象受三容器当前代保护，不把实际音频加入文字事务的外部输入。仅物理音频内容或存在状态改变而登记未变，文字阶段无法核验，留待明确包装或媒体核验，不宣称已听审。预览核拒绝项及计数后才`--yes`，不得部分成功照存。重复应用只有绑定仍有效时才幂等。

旧`performance_prefix`仅为兼容：本镜恰一声片、源为现场dialogue且发言者面部可见时可用；画外、offscreen、partial或多声片均须用精确更新，不能把一段前缀批量套给不同人物或不同声型。原`sfx_append`、`picture_append`保持既有内容与来源检查；sfx_append仅保留固定拟声词的兼容追加用途。完整音效选型、替换或取消走现有column-apply的set.sfx，不把完整音效退回固定拟声词菜单，不在错误旧声后继续追加。更新不得造成主体/声画/空间冲突。

应用后按真实依赖刷新同一账本并重审；段界修改无论追加、删除或改写，只要改变当前三联subject，都要求真实重审。`append_only_base`不能豁免status/reviewer/reason/state_keys/evidence或当前subject；`boundary-bind`不再自动放行，旧快照仅作历史比对。授权范围内重导才写出口，本次技能修订不自动重导既有任务或清除待核。

## 1.6.4 资产与媒体验收交接

中途新增素材用 `asset-add`（默认预览），绑定镜后按受影响段重导；代号表 pending 时不得声称素材已采用。生成后用 `media-review-template` 建逐段验收清单，实际视频/尾帧/听音/口型由人填并签署，模板本身不构成验收。

## 当前统一质量下限

局部变化后的质量判断复用、失效与受影响集连读按[质量一致性](quality-consistency.md)执行；未变fail保留，根签署仍须当前。

## 1.6.6-a栏目迁移与局部复查

只保留project/resources/batch中的事实、一套补丁、一份review-ledger和现有resume-build出口。先在独立任务副本生成一次候选差异，区分已有事实搬移、新增摄影/环境设计、真正缺失和来源冲突。每条跨栏搬移保留原事实及去向，手物起态移到画面开头，已完成结果和原声句不能消失。多场景约束与资源绑定不一致列冲突，不默认第一项；照片内场景允许明确引用实际来源图。

候选预填仅在已有事实唯一且相符时自动处理。新增mm/f/机高机距、构图及固定特征物属于设计候选，待实际复核后采用，不把查表结果自动写成已核。补丁默认预览，明确写入时核当前before摘要及目标白名单；过期补丁拒绝。重复应用幂等，中断恢复按当前事务状态核完后继续，不能覆盖用户第三代修改。唯一命令与补丁接口见下节，不另维护五套计划/缺口/应用/审查/差异数据。

新栏目必须显式采用`workflow_contract_version=1.6.6-a`或新任务的`1.6.7-a`；旧1.5.*和1.6.0—1.6.5任务不默升级。只升级版本不代表迁移完成：先核真实数据和镜头取景变化，再刷新受影响账本，当前签署须实际完成。集中登记不等于集中批准；旧fail保留、变更pending、缺证据不通过。

新增摄影参数、构图、环境来源进入保护与审稿依赖，不能以“只是换栏”绕过实际取景变化授权。实际使用的较早尾帧源变化、同摄影整链、最近声句及必要前后镜都进入局部复查；修改某集任一实际依赖，该集本任务范围完整连读重新核。无变化的非依赖目标可复用原判断。

试验先做当前任务首个实际采用集及多场景、照片回忆、过肩局部、跨段动作、较早尾帧引用风险片段；全部变更镜头及实际依赖覆盖后，完整连读受影响集。抽样用于质量一致性比较，不能代全覆盖。原技能、原任务和旧导出保留；完整采用范围的正式迁移另行明确采用，不与隔离试验混写。回滚须覆盖实际改动的数据和审稿引用，恢复前核当前字节，不覆盖后续人工修改。

### 栏目候选、应用与恢复的唯一接口

```
scripts/run.cmd prompt_workflow.py column-plan --project 任务/project.json --report 任务/work/栏目候选_v01.json
scripts/run.cmd prompt_workflow.py column-apply --project 任务/project.json --patch 任务/work/栏目补丁_v01.json --backup 任务/work/栏目备份_v01.json --report 任务/work/栏目预览_v01.json
scripts/run.cmd prompt_workflow.py column-apply --project 任务/project.json --patch 任务/work/栏目补丁_v01.json --backup 任务/work/栏目备份_v01.json --yes --report 任务/work/栏目应用_v01.json
scripts/run.cmd prompt_workflow.py column-restore --project 任务/project.json --backup 任务/work/栏目备份_v01.json
scripts/run.cmd prompt_workflow.py column-restore --project 任务/project.json --backup 任务/work/栏目备份_v01.json --yes
```

column-plan只读任务、写候选报告，不自动改原计划。候选不能直接冒已审补丁，执行者实际复核后建立`prompt-column-patch/1`补丁：绑定project_id与before三容器摘要；shots逐target及before_sha256，只允许set.environment/photography/space/picture/end_state/sfx/transition和`visibility.mouth_visible_ids`叶字段。后者是明确逐镜嘴部可见实体ID数组，只可包含本镜可见人物，须说明实际画面依据；不因此开放其他visibility、人物绑定或代替看图。transition为非空完整转场正文，沿原文本校验、设计和相邻依赖失效，不自动签通过；end_state只映射到既有continuity.end_state，须非空文字和具体fact_mapping，不开放continuity.from/mode、整个continuity、state_facts、绑定或源句；resources逐id及before_sha256，只允许set.anchors/embedded_environment。跨栏动作搬移必须给fact_mapping说明原事实去向；新增具体摄影设计补design_review，实际结构以当前程序帮助/候选为准，不批量造通过。

sfx为非空完整音效正文，支持任意实际选用的自然语言声音设计，不受兼容追加菜单限制；取消全部本镜音效用set.sfx="无"，只删除其中一个声音时完整保留其他必要声音后替换，不删除必需字段，也不用空字符串表示删除。段首声场确需联动时，同一补丁可加segments=[{"id":"实际段ID","before_sha256":"当前整段摘要","set":{"sound":"修改后的完整声场正文或无"}}]；段目标只允许sound，禁止改整段shots、绑定或源句。段摘要包含镜头，段与镜同时修改时均绑定修改前原件，程序先核段目标再改镜头，避免把本补丁的镜头改动误作外部并发修改。新增、替换和去声都沿同一预览/备份/事务/恢复接口，之后复核实际受影响的音效、声场、前后声音链及现有设计/三联签署，不自动签语义通过。段首sound参与本段镜头的design_subject，改声场可能使这些设计记录陈旧；复用仍有效的画面与摄影事实，实际核新声场及依赖后更新记录，不据此改摄影、重做未变素材或只换摘要。

涉及镜头的栏目变更先核原有逐镜header_context；有效时保留每镜三个原值并据新镜链重新派生摘要和范围，原头陈旧或缺少必要范围上下文时拒绝。单一声场可明确替换；原逐镜声场不同时，单条段首sound无法无损表达，拒绝该替换并要求逐镜实际设计，不把段首范围文字广播到各镜。

column-apply默认预览，显式--yes才写，并必须给备份；校验项目、三容器before及逐项before和白名单后，返回当前设计审阅findings，并沿原三容器redo保存未审候选。存在陈旧设计记录时不冒充已审；后续正常检查仍按当前设计与真实审稿判断放行。它不改外部审稿账本、不刷新通过或批准旧fail。design_review仅说明当前具体设计已审，不能冒全剧六域/质量验收。应用后刷新同一review-ledger并真实重审相关目标，原fail保留。

photography实际改变前，若旧非空angle_key逐字等于旧photography.viewpoint_key，仅将该镜像同步到本次明确选择的有效viewpoint_key；不推算新视点、不覆盖独立旧标签，不动旧framing或独立旧motion。它仍是未审局部修改，相关相邻摄影与实际依赖照常失效。原无变化补丁保持幂等，不借此修复已有失配状态。

纯机身层实际改变时，若旧motion逐字对应旧body、前后optics均none且time_mode均normal，且新body/方向通过现有运动层校验，同一受控补丁将该一致表示同步为新body。独立旧motion、光学/时间层变化或原已失配不猜；无变化补丁不借此修复旧失配。此同步与angle镜像一样只保持已明确设计的数据一致，不签摄影或语义通过；备份与恢复覆盖实际motion改动，必须重开实际运镜正文确认无待核占位。

column-restore默认预览，--yes才恢复备份覆盖的实际三容器；若当前字节不属于该次应用后的状态，拒绝覆盖后续修改。它不改外部ledger签署，恢复后按实际当前内容核对账本、根引用和出口。不能为回滚手动替摘要盖掉不相同的新版本。旧任务只有明确采用workflow_contract_version为1.6.6-a或1.6.7-a才启用新栏目，不存在第二隐式开关。


## 镜末文字的小补丁

沿同一prompt-column-patch/1，例如同一镜的set={"picture":"C4左手已经抽回，直接揪住衣襟。","end_state":"C4左手保持揪衣，右手仍在原位。"}；这是格式示例，事实和手别必须取本次实际原件。before三容器及逐镜before_sha256从当前对象取得，不照抄摘要。fact_mapping具体说明原事实怎样进入画面和镜末；不因字段名叫文字就允许改源动作或隐藏实际状态变化。原state_facts正确时保持，若事实本身需改则回真实设计分流。

执行者在已有Python环境中可直接从本次column-plan报告组装完整补丁；context_path、target_id、new_picture、new_end_state、fact_mapping和patch_path均取当前任务与已核修改，不让用户手抄摘要：

```python
import prompt_workflow as pw
context = pw.load(context_path)
row = next(item for item in context['entries'] if item['target'] == target_id)
patch = {'protocol': 'prompt-column-patch/1', 'project_id': context['project_id'],
         'before': context['before'], 'shots': [{
             'target': target_id, 'before_sha256': row['before_sha256'],
             'set': {'picture': new_picture, 'end_state': new_end_state},
             'fact_mapping': fact_mapping}]}
pw.write(patch_path, patch, fresh=True)
```

预览、明确应用、完整备份、redo及恢复沿原命令。应用后实际回读前镜/本镜/下一镜及小剧本；下一镜衔接由真实前镜末态派生。旧设计与真实依赖照常失效，补丁不签通过。幂等不重写，过期before、越权字段和回退前的后续人工修改继续拒绝。

## 执行包身份与正式登记

原生固定HTML通过现有`record --project ... --state ... --out ...`登记后，将同一project、state和`00_提示词.html`交接消费者。接收者运行`verify-delivery --project ... --state ... --out ...`，实际核当前全段登记、同项目与同一路径/字节、专业检查及导出、当前完整执行包和登记的音频包装模式；返回`NATIVE_DELIVERY_CURRENT`只代表原生文字交接当前，不代表看图、实听、平台绑定或用户验收。旧state可继续读取；要作为新版正式交接时重新通过原专业record，不改源码、源声或未变设计来凑登记。没有登记、手工HTML或只刷新清单不能冒充原生正式产物；真正外部来源保留明确采用事实和独立来源，不自动降级兜底。

构造/复核前用fingerprint或check现有报告的execution记录实际包绝对路径、入口、revision、CHECK_VERSION、RENDER_VERSION及manifest_sha256；当前修订号以SKILL元数据为准，检查/渲染身份取实际execution，不在本页另写固定数字。需要冻结副本时完整复制自包含技能并按bundle-manifest逐文件核验，不只搬脚本；doctor的READY只证明解释器可用。执行包身份用于复现，不能并入policy/ledger让新增测试也变成内容重审；原policy、项目/任务身份、目标变化和fail保留机制不变。

新split政策指纹仅对可无歧义识别的SKILL前置`metadata.version`和`metadata.revision`发行值做规范化；description、其他metadata、正文、写作方案、全部规则入口和CHECK仍按真实内容敏感。前置格式有歧义时保守使用完整原字节；legacy按原成员、顺序与原字节计算。执行身份和manifest始终登记实际版本与文件字节。这个新算法只使**同一新算法下**的后续纯发行值变化可按原机制保留未变化对象的pass和fail，根签署仍需当前复核；旧raw-policy与新政策不同，不手改旧账头或跨政策搬签。实际规则、正文、来源与图片变化仍按真实依赖核失效，代码语义变化按实际增量决定CHECK，不靠元数据规范化宣称兼容。

同一正式链使用同一完整包，不能中途热替代码。record起末核包成员和输入/已验证输出，发生变化拒绝写状态。status另列执行身份变化与变更包文件；未登记旧包身份时不猜差异。新规则需采用时实读差异、核适用性及受影响目标，不换hash搬签；项目兼容改动单列真实范围与来源，不复制项目例外到全局。

record在正式delivery前复用当前源/三容器引用、delivery阅读及账本header的预检；不把这些正式要求加入draft或内部未验收预览。预检/正式check失败立即停止后续verify和状态写入；独立verify与diagnose仍可按实际目的调用。成功时完整check、verify后才登记。

一次record的真实preflight、delivery、verify结果保存在任务work/record-reports的独立版本目录，返回reports引用（相对任务目录）；未执行的阶段标NOT_RUN，不造PASS。--report只保存简短登记结果，调用前须为全新、与输入/state分离且在正式出口之外；不为取内部报告重跑原检查。默认大报告落work，单HTML与媒体布局不加审计文件。记录仍只证明文字交付，不证明人类、媒体、平台或用户验收。

## 多任务隔离与合并（修订139）

先在整剧 canonical 任务锁定完整来源、全剧公共素材码表与声码、配置和盘点；`worker-init --project canonical/project.json --out 新任务 --episode 1` 可重复 `--episode`，从公共资源生成独立任务。每个 worker 独立 plan、制作与写入，维护本任务逐镜 observations；不可各自重新分配全局声音码或更改公共配置。任务有缺图仍按原占位规则写作；后续补图保留规划码并重新核受影响依赖。

各 worker 完成后，`merge-boundaries --project canonical/project.json --worker 任务1/project.json --worker 任务2/project.json --out work/边界.json` 生成待审记录，实际读两端、填写 reviewer、observation、decision 和 reviewed。记录绑定两侧完整段落字节内容，修改后重建并重审，不接受裸通过。随后 `merge-tasks` 使用同样 project/worker，加 `--boundary-review work/边界.json --out work/合并候选.json` 做结构预览；新路径再加 `--yes` 用既有任务事务保存 canonical。每个 worker 必须有按实际 shot target 与 source_fact_id 一一对应的独立 `prompt-source-facts/1` observations；合并检查项目、范围、事实和 ID 冲突、正文来源/配置/码表/声码一致及声片覆盖，复制重定位事实证据，形成新的合并事实文件。跨任务边界必须逐个实际审；结构合并不证明衔接、内容或音效通过，整包重新执行现有 check、审稿与声音决策和 build；总HTML由原编译器生成，禁止拼接各 worker HTML。合并前后的来源和结果指纹必须与总控交接；发现缺项、未知、冲突或源变化则停，不静默取舍。

创建 worker 改变目标范围会使外观盘点原签名过期；每位执行者基于完整采用源及全剧粗分段盘点实际复核其任务范围并重新登记，不把复制结果当通过。合并事实需每镜都有经过真实审阅的事实、稳定 ID/目标及当前证据引用；未审、缺失、冲突或证据变化阻断。

worker-init 根据完整集数范围生成独立摄影单元命名空间；各 worker 的摄影单元 ID 在合并时不得相撞。跨任务段界若实际上属于同一连续摄影单元，不凭改 ID 冒充延续；必须保留实际依赖并通过现有摄影和边界检查，当前隔离任务无法表达时阻断并交回同一任务处理。
