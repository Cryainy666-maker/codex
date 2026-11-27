# 原片证据与覆盖

分析中先用现有媒体探测及候选边界建立未验的初步 source_map，再显式执行 `scripts/source_evidence.py prepare`。安装 FFmpeg 技能，并使 `ffmpeg`、`ffprobe` 可在 PATH 找到；受管项目须核其实际路径与当前配置一致。Python 用当前执行环境，`--ffmpeg-skill-scripts` 指向当前 FFmpeg 技能的 `scripts` 文件夹：

```text
python source_evidence.py prepare --map <分析source_map.json> --work <已有工作目录> --version <新的单层版本目录名> --ffmpeg-skill-scripts <FFmpeg技能scripts> [--shot-id <源镜id> ...] [--video <原视频文件> ...]
```

命令读取分析表现有 `entries[].source_shots[]`，在 `work` 下创建不存在的新版本目录；每个视频生成 `probe.py` 报告、`scenes.py` 候选场景、`look.py` 接触表，以及从所选源镜用 `cut.py --accurate` 提取的片段。默认每个有源镜的视频只取首个源镜；可重复 `--shot-id` 选择，每个有源镜的视频至少选一镜。没有源镜的视频可用 `--video` 加入提取，以便结合实际决定记录整段排除；尚未记录决定时无法通过覆盖校验。生成的新证据不标为已审、已采用，不改分析表和观察记录。接触表、片段需实际查看，候选场景不自动等于真实切点；后续由执行者在当前未验分析表的 `source_evidence` 接回命令输出的 file-ref。失败会保留新目录供排查，换新版本名重试，不能覆盖已有证据或原片。

## 协议与范围

file-ref 是 `{"path": "文件路径", "sha256": "64位摘要"}`；相对路径相对于持有引用的 JSON 文件。`source_evidence` 引用的 JSON 是：

```json
{
  "protocol": "remake-source-evidence/1",
  "project_id": "当前项目ID",
  "videos": [{
    "video": {"path": "原视频", "sha256": "实际摘要"},
    "probe": {"first_pts": 0, "duration": 2, "duration_basis": "video_stream_duration", "time_base": "1/10240", "avg_frame_rate": "10/1", "r_frame_rate": "10/1"},
    "probe_report": {"path": "探测报告", "sha256": "实际摘要"},
    "artifacts": [
      {"kind": "scene_candidates", "file": {"path": "候选场景", "sha256": "实际摘要"}},
      {"kind": "contact_sheet", "file": {"path": "接触图", "sha256": "实际摘要"}},
      {"kind": "selected_clip", "source_shot_id": "源镜ID", "start": 0, "end": 1, "file": {"path": "片段", "sha256": "实际摘要"}}
    ],
    "exclusions": []
  }]
}
```

示例中的摘要为说明占位，不能作为有效引用。实际 `probe` 由程序生成，禁止手填模拟通过。源镜时间按视频流起点为零的秒数记录，半开区间 `[start,end)`；所有源镜合并加经决定明确排除的区间应覆盖整个视频流。排除区间按 `{"start": 数值, "end": 数值, "reason": "具体原因", "decision": file-ref}` 提供真实决定文件；执行者须核决定内容确实授权该范围，引用完整性检查不能理解或代替决定。仅文字声明“范围已采用”不自动排除任何未覆盖部分。修改排除项后写新证据版本并更新引用，不覆盖已采用文件。

逐集核对[片尾处理](adaptation-policy.md#原片片尾定格与收尾特效)。若末镜后半段只剩收尾包装，在分析表按实际边界记录保留的源镜，余段记入该视频的 `exclusions`，附具体原因及决定引用；两者时码首尾相接。若最后一句台词或剧情揭示跨进特效，保留该部分的来源和声窗，在分析与剧本的对应事件绑定局部重设计决定。片尾排除适用于实际识别出的纯包装区间，不按固定秒数截尾。

## 只读接口

`validate_source_evidence(mapping, map_path, *, project_id=None, expected_videos=None, required=False)` 不写文件，不自动标记审查。`expected_videos` 是真实原视频 file-ref 列表，调用方应先把其他文件夹基准下的引用解析为绝对路径。校验真实摘要、项目、探测结果、视频集合、所有证据及决定文件、所选片段的源镜对应，以及源镜和排除区间的头中尾缺口、重叠、重复和越界。返回 `status`、`coverage_verified`、`content_review_performed`、`videos` 及所有依赖的绝对路径 `files`。缺证据且 `required=False` 返回 `LEGACY_UNVERIFIED` 和空 `files`，不是通过；`required=True` 抛出 `ValueError('SOURCE_EVIDENCE_REQUIRED')`。其他失败抛出以 `SOURCE_EVIDENCE_` 开头的稳定错误码。

`probe_video(path, ffmpeg_skill=None)` 返回真实视频流 `duration` 等元数据，供复用；可选参数保留接口兼容，当前需要系统 PATH 的 `ffprobe`。优先读取视频流自身时长与时间基；流未提供时长才从容器末端附近读取真实帧时间和末帧时长。无法可靠读取时直接报错，不用名义帧率估算 VFR。每次完整校验仍须读取所有相关文件以核摘要，且无视频流时长时需要尾部帧解码；不默认逐帧扫描整片。区间浮点容差最多半个时间基且不超过 0.0001 秒，最低 0.000001 秒用于探测输出精度，不是允许忽略一帧。

该检查证明所引用文件未变和源镜时间区间的机械覆盖，不证明人物动作、镜头切点、声音、片段视觉内容、决定含义或用户验收；合法镜内 continue 分片仍由原有 `remake_contract` 验证。
