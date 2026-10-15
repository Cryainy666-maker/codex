冻结v10 r1存在1个P2（3条独立复现），本版不能标为完成或发布通过。所有结论按最新用户规则逐项比较证据和实质结论，不计算“十项通过九项”，也不伪造共识百分比。

输入SOURCE-MANIFEST SHA256 cc899b275d5d0b20a6d97bdc5e88a62183cc41da0e62595829f6df46ec6658e4；220文件执行前后均匹配，4份既有组件代码未变。主侧已明确接受P2及返修方向，修复设计一致不等于实现通过。

| 工程项 | 本搭档状态 | 实质结论 |
|---|---|---|
| E1 冻结输入与已审组件一致性 | 通过 | 只读输入可追溯；组件先前有效复核可继承。 |
| E2 GoodShort reader固定POST、原始字节与时钟 | 通过 | 固定pageSize12/ENGLISH/POPULAR；请求/响应hash和三本地读取时钟准确；异常状态/编码/体积正确拒绝。 |
| E3 目录、partial、通用租约与20分钟边界 | 通过 | 分页并集/精确余数、来源漂移、通用writer/CAS、分段续跑及过期保护通过；质量依赖中途撤回单列E4未通过。 |
| E4 回归质量reference的有效来源与撤回并发 | 未通过 | 当前/继承/partial三路径使用撤回阈值，需返修并重验。 |
| E5 正式archive、同步backup与旧数据兼容 | 通过 | 新正式/partial闭包、原文重建、非Top20篡改拒绝、实际离线backup/restore、旧full与已有多平台数据读取通过。 |
| E6 AI r2四轴门禁和空产品registry | 通过 | 四轴/精确身份/版本/入口、unknown聚合不误放行；产品registry0真实成员，关键词/普通剧/动画/横片不补主榜。 |
| E7 整cohort先分类、GET/cache/history口径 | 通过 | 分类先于Top20，分母保留；内容筛选避用旧20行投影；registry/policy进入projection规则；历史说明当前核验集合；GET不写。 |
| E8 桌面UI范围隔离与实际CSV函数 | 通过（代码/离线函数范围） | 默认AI竖屏；content进入请求/显示/cache key，旧范围行和导出有隔离；实际CSV函数31列，整数、基线refs、分类、未核链接留空及公式前缀通过。 |

P2定位：owned-engine.mjs第66行直接读meta当前snapshot/observation作为质量reference，没有排除撤回；继承原anchor与partial冻结refs也不检查后续撤回。三个顺序分别为100→撤回→90、100→90excluded→撤回100→95，以及100→90page1partial→撤回→resume。均保留实际raw值，但错误继续继承撤回100阈值；第三条还封存旧measurement。复现JSON见同目录withdrawn-*.json。

标准脚本已实际独立运行：GoodShort11/11、AI8/8、durable29/29、goal23/23、owned26/26、platforms24/24；每个fetch trap均0。另写9项有界集成检查6过、3条同一P2失败。测试数量只描述执行证据，不是业务共识率。所有计数/小时/日/周测试均合成时钟，不是源站真实时间窗。

| 未完成目标/验证项 | 状态 | 保留条件 |
|---|---|---|
| R1 真实AI真人竖屏叙事短剧20候选与原片入口 | 未通过 | 冻结输入没有真实合格成员；Nuvelle503与其它来源研究不能充作接通。 |
| R2 合格主榜的真实最近1h增长 | 条件待验 | 真实合格AI竖屏cohort及两个真实字段时点未形成；测试不能改时钟充验收。 |
| R3 合格主榜的真实24h增长 | 条件待验 | 需要真实持续采样与±30min覆盖证据。 |
| R4 合格主榜的真实168h每周入口 | 条件待验 | 需要真实七天数据、±60min覆盖和实际入口；合成weekly逻辑不替代。 |
| R5 真实桌面端到端交互与云端持续计划 | 条件待验 | 需主侧相同最终构建的真实E2E与持久官方调度证据，旧任务仍应停用。 |
| R6 关闭Codex运行及他人电脑完整独立交付 | 条件待验 | 需真实脱离Codex进程树/启动任务、来源手动与定时采集、重启持久和跨机验收。 |
| R7 现行逐项九成共识文档同步 | 条件待验 | 下一冻结核对根/website AGENTS与README等纠正文档。 |

CSV通过来自冻结OwnedDashboard实际exportCsv函数的离线执行：31列，原始整数/基线refs/当前分类保留；未核URL留空、公式前缀和北京时间文件名正确。UI选择/缓存为代码契约检查，没有浏览器操作。

修复A/B/C方案已讨论一致：只用未撤回且闭包有效的同通道质量ref；中途撤回使measurement失效并保留旧group审计；最终staging后校验、epoch CAS与随机publication latch同batch防迟包。仍需验证触发器完整、原owner/lease/generation/schedule守卫、owner=null失败检测以及无新回归。

只写本复核目录。冻结源、主website、生产库、浏览器、云与正在采样的进程均未操作。
