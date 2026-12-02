# 已安装方法与本流程的取舍

安装位置为本机线索，跨电脑重新确认；不要求把所有包全文装入上下文。

| 来源 | 采用 | 不直接采用 |
|---|---|---|
| film-video-editor | 按叙事负重、情绪、表演反应判断删留；保留有作用的停顿 | 固定丢弃比例、案例片长或把每个场景均匀缩短 |
| video-editing-maxazure | `scene_boundaries.py`的真实PTS切点候选，按需对白检索/重复和静止区间检查 | 整套口播五段式、自动丰富、短片平台模板；`reference_story_formula.py`和`sequence_handoff.py`不是自动成片粗剪器 |
| jianying-editor与项目适配器 | 可编辑素材/字幕/轨道结构，草稿读写参考 | 默认覆盖初始化；标为headless但实际用Windows UI Automation的MP4导出 |
| ffmpeg-skill | 真实媒体probe、机械裁切/拼接/探测与只读检查 | 自动缩字幕、按音量找剧情高潮、默认加ducking；关键帧流拷贝不当作帧精确裁切 |
| video-use | 局部画面＋波形＋逐词标记检查、EDL思路 | Scribe云转写不是本流程默认前提；统一接点淡化、字幕默认和成片样式不直接套用 |
| Qwen video-edit | 带时间码拆解原片、整体到局部观察、声音边界与反应剪法、对应效果窗复核 | 所有参考效果必须复刻、固定镜长/能量配额/设计槽和HyperFrames全链；缺perception MCP不能自称已用完整视听工具 |

本机D盘来源库：`C:/example/workspace/短剧/02_技能/01_运行技能`及`03_补充技能`。以上三个新增包于2026-10-19通过系统skill-installer下载，含实际脚本。video-use局部timeline工具与ffmpeg probe已用真实素材执行。Qwen局部timeline工具原版存在Windows临时文件句柄未关闭问题，已在`mkstemp`后关闭句柄，留原文件备份及修复复测；安装记录在本次技能整合任务，不把该状态推广到云端全套能力。

优先用本地已有词锚/ASR，按语种核正确原句。若使用faster-whisper时PyAV解码API不兼容，可用FFmpeg得到16kHz单声道PCM WAV，再以`wave`读取为float32数组传入模型；不要为此擅自更新全局依赖或把识别文本当定稿。

来源：

- https://github.com/browser-use/video-use
- https://github.com/kajisho5/ffmpeg-skill
- https://github.com/QwenLM/Qwen-MM-Plugins/tree/main/src/capabilities/video-edit/skill

这些来源是方法和工具输入；用户当前规则与授权决定实际流程。
