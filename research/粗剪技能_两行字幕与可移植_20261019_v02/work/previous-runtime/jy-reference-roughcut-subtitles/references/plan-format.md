# 输入盘点与一倍速EDL帮助器

两个脚本只读原素材，写调用者指定的新报告；已有报告路径会拒绝，另用新文件名保留版本。

```text
python scripts/preflight.py --reference 原片.mp4 --source A=素材A.mp4 --source B=素材B.mp4 --output inventory.json
python scripts/edl.py --inventory inventory.json --plan plan.json --output mapping.json
python scripts/edl.py --inventory inventory.json --plan plan.json --output checked-for-write.json --for-write
```

`preflight.py`自动寻找本机可用ffprobe，也可显式`--ffprobe 绝对路径`。结果绑定原片和所有源的SHA256、视频时长、流参数与帧率；流帧率相同不被宣称为全片逐帧验证CFR。

plan的最小结构如下。所有时间为整数微秒，原生时间线帧量化在当前适配器处理，并复查其实际误差；本帮助器不冒充帧精确渲染器。

```json
{
  "schema_version": 1,
  "target_timeline_name": "2",
  "segments": [
    {"id":"s1","source_id":"A","source_in_us":1000000,"source_out_us":3000000,"speed":1,"reason":"保留问候","reference_purpose":"原片对应人物确认"},
    {"id":"s2","source_id":"B","source_in_us":2000000,"source_out_us":4000000,"speed":1,"reason":"承接反应","reference_purpose":"原片对应人物反应"}
  ],
  "speech_words": [
    {"id":"w1","source_id":"A","start_us":1200000,"end_us":1500000,"text":"Hola","decision":"keep"}
  ],
  "captions": [{"id":"c1","text":"Hola","word_ids":["w1"]}],
  "protected_source_ranges": [{"source_id":"A","start_us":1200000,"end_us":1500000}],
  "pending_questions": []
}
```

`segments`按成片顺序排列；每段必须有具体删留理由。输出计算连续成片起止与真实源映射，拒绝非一倍速、越界/空区间、源字节变更或未知源。原片仅绑定为研究参考，不进入目标轨道。

`speech_words`采用正确原句与实际词锚；每个keep词必须完整且只映射一次。真正删掉的复说词需`decision: remove`并提供`reason`，且不能仍出现在成片。无词锚时普通检查明确报告未核语音；`--for-write`要求词锚，或显式`reviewed_no_speech`说明实际无讲话，不能因模型没识别就填无语音。

字幕通过`word_ids`关联保留词，输出剪后语音起止；最终前显后消和语义拆条由执行者结合上下文处理。单条字幕的词跨镜但仍连续保留时可以映射；删除的词、重复映射、倒置词序或不存在的词引用会失败，不用句子字数比例猜时长。保护区间必须完整且只保留一次。待用户决定的位置不能在`--for-write`下放行。

输出`STRUCTURE_PASS`仅说明源身份、数值及已声明词锚/区间的结构约束成立，不证明这些词锚真实、没有漏识、场景应该删、原片节奏已复刻，或字幕原生显示/听感通过。原生关联与保护另按当前草稿适配器核验。
