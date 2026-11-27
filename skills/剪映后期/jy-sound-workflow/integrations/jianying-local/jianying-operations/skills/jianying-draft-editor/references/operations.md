# 命令与输入格式

`$ops` 表示本Skill的 `scripts/draft_ops.py` 绝对路径。PowerShell设置该普通变量后执行 `python $ops ...`。命令输出JSON；失败退出码为2。传入时间均为秒，原生时间为微秒。

## 查看和验证

```powershell
python $ops doctor --self-test
python $ops inspect --project 'D:/剪映工程/我的工程' --out 'D:/工作目录/检查.json'
python $ops verify --project 'D:/剪映工程/我的工程'
```

多时间线传 `--timeline-id`。默认选择 `Timelines/project.json` 的 `main_timeline_id`，只有ID相符的主草稿副本才同步，不能将其他时间线覆盖进主草稿。

新版草稿可能没有顶层 `fps`：`inspect` 和 `verify` 仍可检查，并返回 `fps: null`、`fps_source: unresolved` 及视频时间戳网格对应的 `fps_candidates`。候选值不是实际工程帧率的证明，例如同一组时间点可能同时符合30和60fps。需要新建或调整时间边界的 `prepare-subtitles`、`prepare-video` 及含 `start_s`/`end_s` 的 `prepare-patch`，须先核实帧率，再加 `--fps 30`（也接受 `30000/1001` 等分数）。该参数只用于对齐和记录，不会写入原生草稿。已有帧率的草稿若传入冲突值会拒绝执行；有足够视频时间点时，明显不符合时间网格的指定值也会拒绝。只改文字或样式且保留时间时不需要帧率。

## 导入字幕

```powershell
python $ops prepare-subtitles --project 'D:/工程' --srt 'D:/字幕/最终稿.srt' --style 'D:/样式/字幕.json' --track-name '本次英文字幕' --out 'D:/工作目录/字幕01'
python $ops apply --prepared 'D:/工作目录/字幕01'
```

可选 `--offset 2.5` 平移字幕时间；`--font` 指定字体。省略 `--style` 使用本机默认样式。SRT要求有序、无重叠、非空；保留文字和行内换行，不能超出当前时间线。非空同名字幕轨道不覆盖，修正已有字幕用补丁。

## 修正已有字幕

```json
{
  "preserve_words": true,
  "edits": [
    {
      "segment_id": "原字幕片段ID",
      "expected_text": "record before\nretiring not his total",
      "expected_start_us": 52866667,
      "text": "record before retiring",
      "end_s": 54.033333
    },
    {
      "segment_id": "下一条字幕片段ID",
      "expected_text": "number of fights",
      "text": "not his total\nnumber of fights",
      "start_s": 54.033333
    }
  ]
}
```

以上时间仅说明格式，实际边界使用当前音频逐词证据或用户确认。`expected_duration_us` 可校验原时长。`preserve_words` 检查轨道前后词序，适合纯断句；明确修正识别文字或名称时可设false，并说明文字变化。共享素材采用写时复制，保留其他片段。

```powershell
python $ops prepare-patch --project 'D:/工程' --patch 'D:/工作目录/修正.json' --out 'D:/工作目录/修正01'
```

## 提取或应用样式

```powershell
python $ops export-style --project 'D:/参考工程' --segment-id '字幕片段ID' --out 'D:/样式/参考字幕.json'
python $ops prepare-style --project 'D:/工程' --track-id '字幕轨道ID' --style 'D:/样式/参考字幕.json' --out 'D:/工作目录/样式01'
```

`--segment-ids ID1 ID2` 可缩小范围。保持文字、时间和轨道ID，修改选定的原生样式与必要引用。复杂动态逐字字幕不在当前支持范围内。

## 视频导入和剪辑

```json
{
  "operations": [
    {
      "type": "append_video",
      "path": "D:/素材/片段.mp4",
      "track_name": "本次视频",
      "source_in_s": 1,
      "source_out_s": 5,
      "target_start_s": 0
    }
  ]
}
```

```powershell
python $ops prepare-video --project 'D:/工程' --plan 'D:/工作目录/剪辑.json' --out 'D:/工作目录/剪辑01'
```

素材用其实际绝对路径并记录指纹，不移动或删除原文件。需要自包含工程时，先整理明确授权的素材副本，再传入副本路径。

已有视频片段支持：

```json
{
  "operations": [
    {"type":"trim", "segment_id":"片段ID", "source_in_s":2, "source_out_s":5},
    {"type":"move", "segment_id":"片段ID", "target_start_s":10}
  ]
}
```

`trim` 使用素材内入出点，限定在原片段源区间内，默认保留时间线起点；可传 `target_start_s`。支持恒定1倍速、无倒放和片段关键帧的情况。

按保留区间重排并接紧：

```json
{
  "operations": [
    {
      "type":"sequence",
      "track_id":"视频轨道ID",
      "keep":[
        {"segment_id":"片段A的ID", "timeline_in_s":0, "timeline_out_s":2},
        {"segment_id":"片段B的ID", "timeline_in_s":5, "timeline_out_s":8}
      ],
      "retime_text_tracks":["联动字幕轨道ID"]
    }
  ]
}
```

这里的入出点是修改前时间线位置，不是素材内时间。`keep`顺序决定新顺序，可对一个片段选多个区间；未列出的片段不进入新序列，必须核对用户的内容保留要求。其他轨道保持原样，独立配音和音乐不会自动联动。字幕须完整保留、未被拉伸或重排，否则停止修改。

## 写回、恢复和证据

每次准备用新的工作目录，保存原稿、候选结果、输入指纹和范围。写回后有 `backup/` 和 `receipt.json`。加密文件先编码回读，再替换主草稿及对应时间线。时间线总长改变时，同步已有且可解析的项目时长字段。

```powershell
python $ops apply --prepared 'D:/工作目录/操作01'
python $ops restore --prepared 'D:/工作目录/操作01'
```

`apply`完成后重复运行仅核对回执。`restore`要求当前文件仍是本次结果，按原始字节恢复，并额外保留恢复前版本；后续人工修改不会自动覆盖。

有 `intent.json` 而无完成回执时，保留原目录、备份和实际文件进行对账，不删除记录重试。
