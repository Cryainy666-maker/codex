# 交接给声音制作

统一客户入口先问任务。粗剪本身不要求BGM候选；后续BGM/声音精剪（添加BGM、音效、声音衔接）必须先完成或复核项目候选包及选曲依据，并且同时具备本页已保存画面交接。研究时间轴不直接充当实际剪辑时码。没有后续声音意图时不自动进入下一步；已授权完整串行任务不重复询问。

粗剪包继续独立运行：新增生产入口sound_handoff.py及纯校验picture_contract.py都在本包内，不依赖其他技能、FFmpeg或专有编解码器。它们不会帮你保存或解码草稿；必须先由当前已验证适配器完成真实保存回读，才能声明SAVED_READBACK。测试全用内存资料，不接触真实项目。

输入四份资料：当前inventory.json、roughcut-plan.json、edl.py输出mapping.json，以及实际保存回读后整理的saved-picture.json。mapping须为for_write=true且无未决项，绑定inventory_sha256/plan_sha256；源/目标区间只支持连续数值一倍速整数微秒，不猜变速和复杂复合。saved-picture包含：

```json
{
  "kind": "saved_picture_snapshot",
  "status": "SAVED_READBACK",
  "review_method": "真实适配器及回读范围、未验项",
  "project_id": "实际项目ID",
  "episode": 1,
  "timeline_id": "实际GUID",
  "timeline_name": "实际显示名",
  "draft_root": "实际草稿绝对根目录",
  "picture_version": "实际保存版本",
  "duration_us": 4000000,
  "fps": "25/1",
  "native_files": [{"path": "实际内容镜像绝对路径", "sha256": "实际全部字节SHA"}],
  "segments": [{"id": "s1", "source_id": "A", "source_in_us": 4000000, "source_out_us": 8000000, "target_start_us": 0, "target_end_us": 4000000, "speed": 1}]
}
```

实际保存投影须与EDL保留段一致，不能复制EDL伪造原生回读。本版不会把未适配的帧量化/变速静默当一倍速通过。native_files列出目标时间线全部内容镜像，均在draft_root内；字幕在最后保存时的变动已包含其SHA。project/layout等登记和保护仍按原生流程检查。

```text
python -X utf8 -I -B scripts/sound_handoff.py --mapping work/mapping.json --saved-picture work/saved-picture.json --inventory work/inventory.json --roughcut-plan work/roughcut-plan.json --output work/picture-handoff-v1.json
```

入口解析与哈希同一份输入字节，核四份资料、原生基线、版本/时间线/时长/fps和映射后生成schema_version=1、kind=roughcut_sound_handoff、timebase=locked_edit的交接。输出在草稿目录外，已有文件拒绝覆盖；不修改、复制或解码native_files。交接文件及四个来源path/SHA交给声音方；它们是身份记录，不是试听或授权证明。

例如保留源4—8秒映射到成片0—4秒，源5秒对应成片1秒。声音方须按segment_id和start/end端点语义算微秒，再严格除以1000000得到计划秒值；重复源段要区分发生位置。起点/终点或起点＋时长的实际plan字段均要绑定，不能把规划/源片时码直接充当成片时码。粗剪或实际保存版本变化时重做受影响交接，不改旧run。

固定验证：`python -X utf8 -I -B tests/test_sound_handoff.py`。它只用本包合成资料和内存文件。与声音包的消费方验证联合运行时，应另核两包picture_contract.py字节一致，不自动导入另一技能的实现。真实编解码、界面和听审仍待实际授权和环境验证。

## v2：已保存原生整数微秒舍入

v1仍严格要求源/目标时长相等。对真实保存的一倍速原生段，若整数微秒时长相差1微秒，使用显式`schema_version=2`交接；不得改源出点或原生草稿来满足v1。`saved-picture`、`mapping`、`roughcut-plan`均设`mapping_mode="native_us_rounding_v1"`；每段保留真实源/目标起止，新增`native_segment_id`与整数`native_rounding_delta_us`（目标时长减源时长，只允许-1、0、1）。roughcut-plan的目标起止也必须显式保留，不再累计源时长重建。

inventory每个source补充实际`native_material_id`。saved-picture新增`native_readback_source`，其path/SHA必须与native_files中的一项完全相同；它记录本次解码的真实原生输入。额外传入当前已验证适配器生成的不可变解码JSON：

```text
python -X utf8 -I -B scripts/sound_handoff.py --mapping work/mapping.json --saved-picture work/saved-picture.json --inventory work/inventory.json --roughcut-plan work/roughcut-plan.json --native-readback work/native-decoded.json --output work/picture-handoff-v2.json
```

producer冻结该JSON的原始字节SHA于`native_readback`引用，并核完整单视频轨所有段的ID、素材ID、源/目标timerange、总时长与fps；段速度和引用speed素材只能为数值1或原生默认1，曲线/变速记录拒绝。v2仍要求连续目标、精确整体时长及合法源范围。该协议核验已冻结的适配器回读投影与原生输入身份，不自行证明解码器正确、真实观看或听审；解码与原生文件对应关系仍由已验证适配器负责。

源入口映射实际target_start，内部点保持1x偏移，源出口明确映射实际target_end。-1微秒段最后一个不能表示为目标起点的源微秒会报`SOUND_SOURCE_POINT_UNREPRESENTABLE`；不得截源、跨入下一段或插值成任意变速。须在真实已锁画面复核后改用有依据的locked_edit落点。v2数值与边界固定测试为`tests/test_native_rounding.py`，其中EP2只读数值fixture不含生产写入或媒体验收证明。
