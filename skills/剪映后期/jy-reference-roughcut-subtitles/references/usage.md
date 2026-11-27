# 独立运行方法

将整个技能文件夹交给支持SKILL.md的代理，或放到其skills目录。脚本使用Python3.9+；媒体盘点需要当前FFprobe，视频帧/声音检查需要FFmpeg；字幕测量需要Pillow和可读字体。脚本不会联网安装或上传，不带用户素材、模型、字体、专有编解码器。包内没有作者机器的必需路径。

所有输出指定到技能包外的新任务目录。已有输出拒绝覆盖，保留原材料/旧记录。以下名字是调用者提供的文件，不是包外私有依赖：

```text
python scripts/preflight.py --reference reference.mp4 --source A=target.mp4 --ffprobe /current/ffprobe --output work/inventory.json
python scripts/edl.py --inventory work/inventory.json --plan work/plan.json --for-write --output work/mapping.json
python scripts/captions.py --input work/utterances.json --profile work/profile.json --output work/captions.json --srt work/captions.srt
python scripts/native_captions.py --base work/decoded-draft.json --captions work/captions.json --scope work/scope.json --output work/candidate.json
```

`preflight`绑定真实输入SHA256、视频时长、fps流参数；不证明完整CFR或理解剧情。`edl`检查保留区间、词锚与保护区间；不决定该不该删镜头。图示/语义复核由代理依据实际材料完成。

EDL最小结构（时间均整数微秒）：

```json
{"schema_version":1,"target_timeline_name":"2","segments":[{"id":"s1","source_id":"A","source_in_us":1000000,"source_out_us":4000000,"speed":1,"reason":"保留完整问候与反应"}],"speech_words":[{"id":"w1","source_id":"A","start_us":1500000,"end_us":1900000,"text":"Hola","decision":"keep"}],"captions":[{"id":"c1","text":"Hola","word_ids":["w1"]}],"pending_questions":[]}
```

保留词必须完整映射一次，删除词需实际不在保留区间并说明原因；当前只支持数字1倍速。无讲话需实际复核无讲话说明，不能因ASR漏识就填无讲话；疑义用户决定未返回时for-write拒绝。

字幕输入使用**映射后的实际发声锚**：

```json
{"duration_us":3000000,"utterances":[{"id":"u1","text":"Hola, pequeña.","template_segment_id":"old-caption-id","lead_us":80000,"tail_us":100000,"anchors":[{"id":"a1","text":"Hola,","start_us":500000,"end_us":900000,"break_after":false},{"id":"a2","text":"pequeña.","start_us":1100000,"end_us":1700000}]}]}
```

profile至少有`font_path,measurement_size_px,max_line_width_px,max_lines,fps`，可从本包示例复制后按真实模板填写。无真实内部时码的多词短语是一个原子；太宽时返回ANCHOR_REFINEMENT_REQUIRED，不伪造内部边界。`break_after:true`只应标在经复核的语义停顿。lead/tail是本次上下文候选，不是通用标准；默认0时仍需执行者补合理前显后消/复核。

native scope为`{"segment_ids":["old-caption-id"]}`，字幕layout每条以`template_segment_id`引用范围内模板；不会缩字号。plaintext候选不是已写草稿；后续按原生方法编码、往返和白名单提交。若没有native适配器，只交计划/SRT并明确原稿未改。

事务示例：

```text
python scripts/transaction.py stage --root /draft --file Timelines/ID/draft_content.json=/work/encoded-content --work /work/transaction-v1
python scripts/transaction.py commit --work /work/transaction-v1
```

先把该版本实际使用的内容镜像、登记等全部审好并逐项列入，不照例只写一个文件。stage保存原文件和全稿指纹，commit核CAS；并发变化拒绝。`FILES_COMMITTED_NOT_NATIVE_OR_MEDIA_VERIFIED`还需真实源解码和保护核查。不要把此工具当自动退出剪映或格式适配器。

后续进入声音制作时，另按[画面交接](sound-handoff.md)从实际保存回读创建新交接记录；EDL的STRUCTURE_PASS不是保存证明。生产入口为`scripts/sound_handoff.py`，固定包内验证为`tests/test_sound_handoff.py`。交接不增加BGM写入授权，也不要求仅研究/仅交计划的任务提前提供草稿。
