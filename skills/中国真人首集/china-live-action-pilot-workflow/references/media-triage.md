# 原片剪救、重生和审批交接

按缺陷逐项记录本剧、段卡、采用版、原任务、原片版本和实际时码。先核采用台本要保的原句、信息、动作、结果和反应，再对照已存提示词、绑定及参数。先修文字的项只报对应文字，须有明确批准。只有转写、帧图或波形时，按时码实听原声和实看动作再判。优先核同版同集采用素材及可授权替代的真实来源，核清紧邻镜头的动作、时空和开口人。

| 审查栏 | 成立条件与处理 |
| --- | --- |
| 确认旧片空镜，强制重写并重生（rebuild_wordless） | 同版纸面无词与所对应原片的连续无词已经实证且原片超过 2.000 秒。单列原片和最小对应剧本、提示词、重生段，给纸面和原片时码与对应。按段内、跨段、片头、片尾分别核。先请示并核报价，批准后重写两项并独立复审，最后重生原段。不可用剪切、补字、补声、音乐、环境声或转场结案 |
| 可剪救（edit） | 有可用原片或真实替代，已看听验证，拟剪顺序能保住必要动作和结果、剧情信息、必听原话与对手反应，且整集模拟通过。提交可执行交接单等待批准，剪后再实看实听 |
| 明确必须重生（regenerate） | 核实缺关键动作或结果、缺可用机位、缺可懂原话，或重要连续性无法用现有真实素材恢复。写明排查过的源和具体失败依据、正确上游与最小受影响段。单独给重生清单 |
| 条件候选（conditional） | 有可能的镜头或音轨方案，尚需核源、动作可见性、音质、采用权、合成条件或整集声窗。列剩余验证，暂不进入执行清单 |
| 待实听或证据（needs_evidence） | 实听、实看、时间线、采用稿或来源未核到。标时码、预期原句与声主、缺哪项证据 |
| 未生成或失败（no_media） | 确认未提交或失败无片。给原任务、平台回读、错误与实核扣点。待回读和报价，另列重试请示 |
| 文字或参数（upstream） | 原因在剧本、提示词或平台保存值。先按实际证据请示修上游。纯参数跑错版另列，修正并核回后再单独请示该段重跑 |

正常必要停顿达到 2.000 秒仍可保留。仅有画面瑕疵、转写猜疑、纸面先报警但原片仍待实听、未生成或失败无片，都不能代替已确认旧片空镜的证据。多类问题可分项登记，任何已确认的空镜范围都以强制分支处理。强制分支不附带对任何生产条目的批准。

**错侧别和错手。** 分清演员的左/右手与画面左/右侧，按两侧的真实动作轨迹、方向与持物核对。能剪要给合格镜头的源区间，证明同一关键动作、物件或伤口侧别和实际结果仍看得清，或有已核真实替代。仅裁去关键动作、反转既定侧别、镜像改变字样或道具方向、用反应遮住应看见的结果都会破坏因果。

**画面内乱码。** 先查采用原句、真实可用画面或替代镜。只有合法可用来源、可定位和稳定追踪的承载面、原视角及透视相容、遮挡处理可行、原字可辨和停留够读时才提请画面内补字。列实际字、出处、位置、跟踪方式和检查时码。必要动作、结果、可懂原声、既定口型和新剧情事实仍靠其真实证据。

**剪辑交接。** 一条缺陷一行。写源任务与原结果、路径或可打开引用及版本（有本地文件附 SHA-256），源入点出点、正片位置、片段顺序与上下两侧镜对，音轨、源声窗、拟剪后的声窗以及对白怎样接。逐条标必须保住的对白、信息、动作和反应及其最终位置。只以已核素材在纸面重排，模拟完整成片。实际可懂对白与采用独白取并集后求空档，跨镜、卡、场、首尾的连续默戏最多 2.000 秒。随片和后配心声取并集，以拟剪完整片长为分母，最多 20%。音乐、环境声、字幕或尚未交付的音轨不能顶真实对白。用户批准范围后才动剪辑，另存新版，核相邻镜对和全片实看实听。实际成片按 `dialogue_intervals` 和实测独白账本复核，再交用户指定的剪辑交接入口。

**重生清单与报价。** 每项写当前剧、采用版本、原任务／卡、时码、必要动作／原句／机位、现有替代为何无效、拟重跑的最小一段及保留段。先修用户获准的上游文字或参数再核报价。用目标卡当前 480p 单段真实预览点数，写取得时间、模型、时长档、画质和证据。采用其他规格须另给实际报价，按该明确批准的规格执行。未生成／失败、纯参数、文字问题分别列，避免计入明确必须重生。确认已提交或队列状态未明时只对账。实际扣点前复核本次范围，缺当前报价或未经用户明确批准，保持待批准。

**可运行校验。** 用 `python scripts/media_triage.py --file <处置.json>` 做只读检查。JSON 使用 `china-pilot/media-triage/1`，顶层填 `project_id, segment, adopted_version, defect, location, evidence, disposition`。可剪救和明确重生给 `source_task, viewed, heard`；剪救再给整集 `duration`。`sources` 用 `id, task, ref, basis, duration`，`clips` 按成片顺序写 `source, source_in, source_out, timeline_in, connection`，`voices` 给 `source, source_in, source_out, start, end, track, kind, speaker, line`，`kind` 为 `dialogue` 或 `monologue`。`retain` 写 `kind, required, proof, start, end`（类型为对白 dialogue、信息 information、反应 reaction 或动作 action），再给 `sound_join, continuity`。错侧别、错手给 `original_side, edited_side, action_retained`。画面内补字填 `in_frame_text` 的 `original_text, approved_source, rights, tracking, perspective, occlusion, readability, start, end`，确认 `rights_checked=true` 及 `replaces_missing_action_or_audio=false`。明确重生填 `missing_essential, alternatives_checked, cannot_recover, minimal_range, locked_upstream`。条件或待证据填 `missing_evidence, next_check`，失败填 `source_task, task_status, next_check`，上游填 `layer, next_check`，参数矫正后重跑另记 `resolved=true` 和 `source_task`。脚本核时轴、字段、版本和范围。实际看到听到什么由审查岗位以源片核证。

强制空镜回执令 `defect=confirmed_wordless`、`disposition=rebuild_wordless`。`adopted_version` 填问题稿的旧段稿 `stamp`，`previous_script_stamp` 填旧采用剧本对应产物 `stamp`（小说走 script，已有定稿走新版采用 source 和依赖的 direction，保留原始文件）。填 `script_range, prompt_range, minimal_range`，纸面 `paper_gap` 与原片 `actual_gap` 均给 `scope, ref, mapping, duration, start, end`；scope 为 internal / boundary / head / tail，跨段再给 `left_source, right_source`。实际提交核剧本和段稿已真实换版并独立通过，整集采用稿故事与连续性两岗同版已审。保留旧稿、旧票和旧片。
