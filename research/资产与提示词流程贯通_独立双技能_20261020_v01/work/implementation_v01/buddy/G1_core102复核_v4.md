# G1 core1.0.2实际复核 v4

已实际读common/flow_core.py的变更区域及三对象接口1.0.2；SHA6167658994b5796f21af964d17caee8d59b19de06ea5a7086e0e4500eaf902df。verified_digests仅同一次check内复用真实已读摘要，task_fingerprint only_task_id只生成该任务和递归真实依赖，未跳过本依赖实物；不以跨运行缓存替代当前文件读取。原任务来源/资源/真实依赖和core版本仍在指纹中。

我原始remote负例在完全同输入下重跑1.0.2仍BLOCKED，原1.0.0失败及1.0.1修复结果分别保留。源/协议身份、候选/采用、同码字节与新码retained、图声/平台边界未放宽。G1当前三点3/3，实际批量性能与两包同步/forward仍由真实执行另验，未拿代码阅读或22作者回归冒充独立forward。
