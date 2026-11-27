# 粗剪到声音制作的画面交接 v1 / v2 / v3

研究候选包不要求此记录。进入实际声音prepare时，每集必须引用一份不可原地重写的`roughcut_sound_handoff`。它证明本批使用的版本、映射和文件身份一致，不认证人类声画判断或原生适配器声明的真实性。没有真实保存回读不能填SAVED_READBACK；本轮测试不会访问实际草稿。

## 叙事说明与素材缺口

制作方在现有剪辑说明中保留本段必要信息、对白已交代的信息、相关反应的刺激/知情依据、删留理由、真实源时码/段号、物件去向及未决素材缺口。声音方在允许范围引用该说明，实际进入制作时可作为现有scene_review.sources的path/SHA来源；源时码仍须按下述画面映射换算，不能混成locked_edit秒点。

不新增一套交接表或schema字段；四份资料及v1/v2/v3原有身份/映射检查继续有效。叙事说明不替代真实保存回读，结构通过不证明剧情因果、断点兑现或实际看听合格。只获声音权限时，对缺反应/画面连续问题定向反馈，不借交接修改画面或上游。

例如，文字设计包含接触，实际片中却未见接触时，记录真实视频版本、位置和现象，再核素材、提示词、生成结果或剪辑覆盖中的原因；未查明先保留待核，沿现有反馈职责回传，不直接归因某个资产码，也不自动删画面或重新生成。

## 制作方提供的四份资料

1. `inventory.json`：当前源素材盘点，含sources各自的duration_us及来源身份，来自实际粗剪输入。
2. `roughcut-plan.json`：当前已审删留计划，target_timeline_name、唯一segments.id、source_id/source_in_us/source_out_us、数值speed=1、未决项。时间均整数微秒。
3. `mapping.json`：粗剪edl.py真实输出，含inventory_sha256、plan_sha256、STRUCTURE_PASS、for_write=true、segments的源/目标微秒区间与总duration_us。只有准备写入的EDL还不代表已保存。
4. `saved-picture.json`：经当前已验证适配器从实际保存草稿重新解码、核镜像后整理的工作记录。字段如下：

```json
{
  "kind": "saved_picture_snapshot",
  "status": "SAVED_READBACK",
  "review_method": "实际适配器/回读方法、范围和未验项",
  "project_id": "实际项目ID",
  "episode": 1,
  "timeline_id": "实际GUID",
  "timeline_name": "实际显示名",
  "draft_root": "实际草稿绝对根目录",
  "picture_version": "本次实际保存版本ID",
  "duration_us": 6000000,
  "fps": "25/1",
  "native_files": [{"path": "实际内容镜像绝对路径", "sha256": "实际全部字节SHA256"}],
  "segments": [
    {"id": "s1", "source_id": "A", "source_in_us": 0, "source_out_us": 2000000, "target_start_us": 0, "target_end_us": 2000000, "speed": 1},
    {"id": "s2", "source_id": "A", "source_in_us": 4000000, "source_out_us": 8000000, "target_start_us": 2000000, "target_end_us": 6000000, "speed": 1}
  ]
}
```

数值只说明例子，必须以实际保存投影替换；不能复制mapping充当真实原生回读。native_files列出与本集plan.timeline_files完全一致的内容镜像，均须在draft_root内。元数据/布局登记和全树CAS仍由原编译器流程核验，不被此列表替代。已在声音制作前完成字幕修改时，取字幕保存后的真实镜像基线。

没有经过本包粗剪的新任务，也须依据当前已保存画面制作真实映射和交接，不能虚构粗剪历史；可使用已审的一倍速全保留计划，明确identity mapping及实际来源。本版只支持连续一倍速投影，不处理变速、复合、多层混合或任意帧量化；出现这些情况保留阻断，先建立并验证对应适配器/协议版本，不按1倍速猜算或篡改已保存画面以适配检查。

## 交接生成

粗剪包的`scripts/sound_handoff.py`接受上述四个显式路径，创建新的包外交接文件。它核mapping源指纹、已保存投影、总时长、帧率与native_files当前SHA，不写入草稿、不自动编解码或操控剪映。输出必须在草稿目录之外，已有输出拒绝覆盖。

```text
python -X utf8 -I -B scripts/sound_handoff.py --mapping work/mapping.json --saved-picture work/saved-picture.json --inventory work/inventory.json --roughcut-plan work/roughcut-plan.json --output work/picture-handoff-v1.json
```

生成的schema_version=1交接记录将四个资料的path/SHA，以及项目、集数、GUID、显示名、draft_root、picture_version、duration_us、fps、timebase=locked_edit一起冻结。声音包读取交接和四份资料时，同份字节用于解析与哈希，并在返回及准备后复查原身份；不同版本不能只换SHA继续。

## 声音秒点校验

scene_review每集新增字段：picture_handoff的path/SHA、picture_version、timebase=locked_edit、sound_plan_object_sha256、plan_timing_paths、sound_points。完整plan内容摘要使用本包`picture_contract.object_sha(plan)`：UTF-8、ensure_ascii=false、sort_keys=true、紧凑JSON、拒绝NaN/Infinity；prepared仍另冻结计划文件字节身份，不改变编译器schema。

每个`plan_path`是到实际plan字段的明确路径，形如`["episodes",0,"实际声音列表",0,"实际起点秒字段"]`。执行者按当前真实编译器schema审计并列齐本集所有目标时码字段，`plan_timing_paths`与points路径集合必须相等、无重复且不跨集。程序不猜不认识的编译器字段名，因此不能用该集合检查声称自动发现了所有隐藏时间字段；字段清单的完整性须在候选复核中另核。缺少字段适配依据时不能临时挑无关数字来凑映射点。

source模式点填写唯一id、basis=source、source_id、明确segment_id、source_us、target_us、edge=start/end、plan_path。入口按该段算`target_us = target_start_us + source_us - source_in_us`；起点使用左闭右开、终点左开右闭。被删源点不能映射；同源重复使用须用段ID区分发生位置。计划的秒值必须严格等于target_us/1000000，不能混微秒、字符串、布尔或非有限数。

绝对起点/终点默认value_kind=absolute。若编译器存“起点＋时长”，终点point可设value_kind=duration和from_point_id，引用本列表中之前已验证的起点ID；计划时长秒必须等于两目标点之差，不能拿终点秒当时长。源音乐的in/out和音量不是目标时码，仍按原音源范围与编译器检查。

直接在已锁画面新选的落点可用basis=locked_edit，必须给真实画面复核reason，target_us仍核范围和计划秒值。它不宣称来自源片、规划时码或自动换算；未知起点不得进入实际制作。帧率记录须一致，秒点使用实际保存微秒值；本检查不自动四舍五入或移动入退点。

## 冻结、返修与边界

准备和STAGED提交前检查实际原生镜像SHA；prepare调用编译器后再查一次，变化时不写成功workflow_state。交接、映射、保存记录、盘点和粗剪计划作为不可变inputs冻结，提交保护沿用原逻辑。原生镜像是事务目标而不是不可变输入；COMMITTED后由原事务与原生回读核声音修改，不再要求其字节等于写前SHA。未获授权的外部修改仍由完整树CAS和保护检查处理，不能把skip-baseline当作跳过原生回读。

粗剪改变删留、顺序、时长或帧率时，创建新picture_version与交接，重算并复核受影响声音点，重新prepare；不覆写旧run或直接把source/planned秒点当locked_edit。不为曲库更新改动已锁画面，库记录/资格/试听与此交接独立。

例如，画面删留变化使原声音落点漂移时，按新保存版本及源到锁剪映射重定位；只重核受影响声音及必要邻接衔接。不能原样贴回旧规划秒点，也不因此重选整部BGM；若局部音乐功能随剧情改变，再按该处实际依据处理。

原外部集成测试的旧scene夹具也必须补新交接；本次不读外部编译器，未运行这些集成测试，不据此声称真实编译/保存已通过。当前目录内入口见`tests/test_picture_handoff.py`，粗剪生产方入口见其`tests/test_sound_handoff.py`。

## v2原生微秒舍入适配

v1保留严格源/目标等长。只有真实原生一倍速保存存在整数微秒舍入时，采用`schema_version=2`与`mapping_mode="native_us_rounding_v1"`；mapping、saved-picture、roughcut-plan必须同样标记。每段显式保留真实源与目标起止、`native_segment_id`、整数`native_rounding_delta_us`（目标时长减源时长，只允许-1、0、1），不累计源时长覆盖真实目标。inventory.source记录实际`native_material_id`。saved-picture.native_readback_source必须为native_files中的真实path/SHA之一。

v2交接额外含`native_readback`path/SHA：由已验证适配器生成的不可变原生解码JSON。消费方同字节解析与哈希，冻结并复查该来源；核其timeline ID、fps、整体时长、唯一视频轨、完整有序段、素材ID和真实源/目标timerange，段速度及引用speed素材只允许数值1或原生默认1。多视频混合、变速、曲线和超出1微秒的差值仍拒绝。原生加密字节到解码JSON的对应关系由已验证适配器负责，本契约不替代编解码验证。

源入口严格映射target_start；内部仍按1x偏移；source_out的end端点使用真实target_end。缩短1微秒后不可表示为目标start的源点明确报`SOUND_SOURCE_POINT_UNREPRESENTABLE`，不会截改源出点、跨段或按比例插值。必要时依据真实已锁画面重新选择locked_edit落点并写reason。起点＋时长仍取已核真实目标点之差，累计误差不能改总片长。

固定测试：`tests/test_picture_handoff.py`；历史项目数值夹具未随分享包提供。

## v3 用户帧率依据与不展开复合片段

只有显式 `schema_version=3`、四份画面资料与交接的 `mapping_mode="native_picture_v3"` 才启用本分支。v1/v2保持既有校验；未知mode拒绝。交接生成器额外传 `--native-readback` 和 `--fps-basis`。声音plan额外填写 `picture_protocol="native_picture_v3"`、与交接相同的 `fps_basis={path,sha256}` 和 `fps_picture_binding`；每个plan episode显式提供真实 `timeline_name`、当前 `picture_version` 和有效数值 `fps`。

`fps_basis` 固定原始用户记录字节，其 `kind=user_reported_project_fps`、正有理数fps、project_id、draft_root、非空source/user_quote以及无重复GUID的scope均须有效。原scope按GUID与显示名精确覆盖当前批次；记录中的原剧情episode允许在拆分条目重复。另以 `fps_picture_binding={fps_basis,project_id,draft_root,scope:[{timeline_id,timeline_name,episode,picture_version},...]}` 绑定本次内部episode与画面版本，精确等于当前plan整批。该对象放在plan、saved-picture和交接中，随其文件身份冻结，不修改原始用户记录。handoff/saved均标 `fps_origin="USER_REPORTED"`，不能写成原生FPS已验证。

原生fps缺字段时允许使用上述用户依据；存在的fps必须是正且有限的真实数值并与依据完全相等。null、布尔、字符串、冲突数字和非有限值均拒绝；当前只识别 `function_assistant_info.fps={}` 为辅助空值，其他辅助表示拒绝。有效fps仅用于合同和时码计算，不补进原生before、candidate或保存结果。wrapper和编译器分别读取同份证据字节核SHA并独立核scope，冻结expected SHA；STAGED、COMMITTED重试和提交保留原完整树CAS及输入冻结。

每个v3 mapping/saved/rough-plan段沿用v2真实微秒、原生段ID和±1us差值，再加 `source_kind="media"|"opaque_compound"` 与完整原生父段 `native_segment_object_sha256`。inventory对应source标同kind和真实父video `native_material_id`。opaque source的duration_us是实际子draft时长，另有 `compound_binding={draft_material_id,child_timeline_id,draft_material_object_sha256}`，最后一个SHA覆盖完整materials.drafts wrapper及完整child。父段extra_material_refs须唯一引用该draft material，拒重复、歧义、遗漏、孤儿draft及嵌套复合。父段源裁尾必须落在真实child时长内；父段仅接受 `V3_PARENT_FIELDS` 显式支持的身份、1x控制及当前已支持的视觉字段，source/target timerange仅允许start/duration，未知父段字段即使重绑完整SHA也拒绝，新增控制须先扩展并验证协议。子原声的100ms偏移、1us差值与未知字段按完整对象保留，不重算、不展开；父段白名单不应用到opaque child内部。保护复用编译器现有deep preservation和保存后完整对象相等。

opaque段只能使用有画面理由的 `basis="locked_edit"` 声音点；明确拒绝对其进行 `basis="source"` 内部源坐标映射。普通media沿用1x源点规则。

v3的 `picture_contract.timing_paths(plan, episode_index)` 从当前编译器输入schema列出目标路径，points及plan_timing_paths必须与它精确一致：cue的start_s/end_s/emphasis_s/target_frame、rhythm.target_s、sound_tasks.target_s、picture_cuts.frame、emotion_segments及protected_ranges的start_s/end_s。源in/out、局部有效主体/余尾和淡入淡出时长不属于目标坐标。未知时间字段拒绝；policy episode_overrides中的protected_ranges必须与plan显式字段相同，不能暗中引入未映射保护区。

两个帧路径必须标 `value_kind="frame"`，非布尔整数零基帧，`target_us=round(Fraction(frame*1000000)/fps)`，采用最近值且正中间取偶。60fps的frame1为16667us，frame60为1000000us；picture_cut还须严格早于实际片尾。编译器v3的CUT/CLOSE重音目标使用相同微秒换算，继续检查实际峰值前滚及余尾。其余目标秒字段为absolute，v3不接受duration冒充绝对终点。本说明不替代独立编译器边界测试；测试通过不等于真实媒体试听或生产验收。
