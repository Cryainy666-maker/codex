# 候选 v1 独立行为核验

冻结输入：candidate-v1.json；审查在independent/candidate-v1-compat与candidate-v1-pipeline自有副本中进行，未修改release。

结论：当前不放行。独立初判与主代理方案一致，但实现仍有结构边界漏检。

## 阻断项及证据

1. 源摄影顺序：跨entry源秒点倒序仍errors=[]；last_by_video在每个entry内重置。
2. 源镜复读：另一event重复同source_shot_id及相同position仍errors=[]。
3. 秒点非法：start=NaN/end=Infinity仍errors=[]。
4. 源引用缺摘要：source_position.video仅path无sha，仍errors=[]，依赖收集跳过该引用。
5. 血缘继承：parent_maps有真实且摘要正确上游表，但child的source_event_ids指不存在ID，仍errors=[]；未核声明的mode继承。
6. 采用设计：redesign decision={}仍errors=[]，非真实采用file-ref。
7. 摄影分层：source_camera不改，photography.time_mode改slow_motion或optics改rack_focus并填写焦点端点，刷新设计后errors=[]；编译正文出现新增慢动作/移焦。

可复现脚本：probe-v1.py、probe-more-v1.py；机器结果：probe-results-v1.json、probe-more-results-v1.json。

## 正控制
- 当前已带摘要的嵌套证据被改实字节，check报FILE_CHANGED；全局及局部snapshot均变化。
- 既有r6柱状/真实cut/时长/句界等门禁已在候选源码保留；本轮未把既有测试全跑伪装为独立反例检查。

## 本轮环境
裸python不在PATH，使用已存在的uv Python 3.12.15执行。按AGENTS触发只读selfcheck，发现6项旧路径为普通目录的静态问题；未搬移或修复任何环境，也未影响本次自有D盘测试目录。

限制：未读取真实项目、媒体、网络或UI；所有夹具均SYNTHETIC。尚未对后续修复版本放行。
