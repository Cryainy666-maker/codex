# 官方独立采集契约 v7

仅/api/owned/*。启用reelshort、dramabox、goodshort、netshort、shortmax；其余三源保留具体缺口。旧/api/update写入410，旧自动化暂停，网站本版仅保存不部署。

GET /api/owned/contract返回version:6、来源能力、分析版本official-evidence-rules-v2、真实计数口径及本地备份约定。POST /api/owned/jobs提交{"platform":"all","mode":"manual"}或精确启用source.id；202返回job.id。GET /api/owned/job?id=…读取，partial时写入者POST /api/owned/resume传准确job_id。429短冷却，复用正在运行的准确任务。总队列completed可以含failed_sources，逐源结果为准。

GET /api/owned/board?platform={id}&sort=cumulative读取Top20；sort=1h/24h仅使用可比公开整数。limit最高200，search只搜索当前排名资格为真的候选，observation传真实历史ID。发现-only、invalid试验和旧口径不进入增长基线。ReelShort新TOP200单独排序，另99个首页作品仅发现；保留备选原值与出处。DramaBox/GoodShort约值禁增量，NetShort保留官方主目录顺序。

GET /api/owned/history?platform={id}&before={ms}&limit=80读取真实更早历史。撤回试验有invalid_reason，不展示为正式榜，不计成功次数。GET /api/owned/overview分开展示最近成功数据、最近尝试状态、后台任务与权限。失败和空目录保留成功版：当前GoodShort仍是10月14日19:55的24候选，最近失败是10月15日01:27，不能称刚更新。

冷库幂等导入实际采集版并保留原始时钟；已有真实记录不重初始化。计数内容版本、简介证据版本及链接身份核对各自独立：所选observation的evidence_refs绑定作品ID/原名/语种及原文来源。分析用当前规则版本重新解释所选历史原文，不重放当时的旧规则输出。同计数而简介变更保存新证据但不造增长；历史回看所选原文。分析只展示有逐字原文依据的线索与待验证问题；书架摘要不作完整剧情、平台公司不作作品制作方。

所有GET只读、不触发外网。POST须原生站长或既有服务授权，跨站Origin拒绝。凭据不进URL、源文件、日志、GitHub或计划提示词。托管custom受众不变。云端新版尚未部署，云端冷启动、计划运行和真实发布另行验收。

本地Node24+SQLite只绑定127.0.0.1，默认手动。可选POST /api/owned/scheduler {"enabled":true/false}；精确整数源每10分钟，目录每日北京时间13:10，首次开启观测当前数据。关闭窗口停止，普通重启保留明确启用的新计划；恢复/导入关闭自动。POST /api/owned/scheduler/tick {}为受授权保护的新计划触发入口，旧第三方任务持续停用。server/collect/backup/restore对同一规范路径共享排他锁。恢复撤销旧job写入权、保留审计、自动关闭；不是全部崩溃点无损续游标的承诺。

备份使用Node内置SQLite backup，离线运行。文件和manifest必须一起；备份/恢复都上限2GiB，校验版本、SHA256、字节数、记录数、SQLite完整性与项目schema。原库保留before-restore副本，替换阶段失败回滚，旧WAL/SHM隔离。活跃writer、坏备份和错误目标拒绝。

1h容差±10分钟，24h±30分钟，168h容差±60分钟，按真实逐作品读取时点与同来源字段语义比较，返回实际间隔；未知/回退null，相同有效计数才0。逐页超过5分钟重读。官网计数不保证真实观看事件；入口已核身份不代表免费全集或实际媒体播放。

用户新成品目标和下一轮日/小时/周计划见GOAL.md，168h算法与入口已实现，真实24h/168h和云端计划仍未完成成品实跑。

默认GET board为24h；sort可为24h/1h/168h/cumulative。响应comparison包含实际可比N、候选M、top_count/20与容差；不足20不填充，不回退累计。history/recent仅元数据，内部基线回读永久原始观测。每周Top20进入入口核对并集。

存储version7、content-index-v1；counter/collection原键序重建，动态source_fields保留。静态主体、有序引用索引和evidence-set不可变去重；错顺序、错引用、错完整指纹或缺证据整版拒绝，旧full/thin兼容。所有观测写入与成功指针在同事务中检验当前job/token，迟到writer不能写入新观测。

自动目录失败的退避受当前writer保护，10/20/40/60分钟封顶，手动不受退避限流但仍受权限/lease/冷却。next_retry_at与next_due_at分列，目录每日时段不变。创建计划、触发一次、持续稳定与生产发布分别验收。
