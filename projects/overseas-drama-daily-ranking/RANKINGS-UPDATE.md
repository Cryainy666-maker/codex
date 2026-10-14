# 官方独立采集契约 v5

仅/api/owned/*。启用reelshort、dramabox、goodshort、netshort、shortmax；dramawave、freereels、tiktok保留缺口。旧/api/update写入410，旧自动化暂停，未创建新云端自动计划。

GET /api/owned/contract查能力。POST /api/owned/jobs提交{"platform":"all","mode":"manual"}或精确已启用source.id。202返回job.id，GET /api/owned/job?id=…读状态；partial时写入者POST /api/owned/resume提交{"job_id":"返回的准确ID"}。409已运行继续读状态，429冷却稍后操作。总队列completed可含failed_sources，逐源results为准。平台各有独立job、lease和成功指针，失活进程安全结束，不影响其它源。

GET /api/owned/board?platform={id}&sort=cumulative读前20；sort=1h/24h仅可比公开整数有效。NetShort cumulative保留官方主目录顺序，GoodShort/DramaBox约值排序均禁增量。observation是实际历史ID，search覆盖本次候选，limit最高200。GET /api/owned/history?platform={id}&before={ms}&limit=80读更早历史；撤回测试榜有invalid_reason，不能展示为正式榜。

GET /api/owned/overview?platform={id}读8源状态、权限、后台任务和最近一小时真实读取次数。所有GET不触发外网，只按真实时点幂等导入冷库；已有真实记录不重初始化。源失败、缺页、语种/ID/原名不符、ShortMax首页缺第一集均保旧。

保持原生custom受众。原生站长或已有服务写入头与secret运行hash匹配才可启动，跨站Origin拒绝。密钥仅安全内存/stdin或运行密钥环境，不能进URL、源文件、日志、GitHub、浏览器、计划提示词。不改变受众或发布。

本地Node24+SQLite仅127.0.0.1，默认手动。POST /api/owned/scheduler仅本地支持{"enabled":true/false}，30分钟更新全部已接入源，关闭窗口停止。本地与D1各自积累。

1h容差±10分钟、24h±30分钟，按真实逐作品读取时点返回实际间隔；无基线、新作、回退null。约值保留原串/display_step/并列标记，不能反推整数增长。ShortMax row_times保存每作品读取；checkpoint超5分钟重读、冻结集合读齐才capture。只显示已核官方作品或第一集，媒体播放分项验收。
