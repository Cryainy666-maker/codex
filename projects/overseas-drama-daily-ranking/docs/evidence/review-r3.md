**r3 本轮受影响范围通过，未发现剩余 P1／P2 阻断。** r2 留下的 queued／partial 被替代后总队列卡住问题已修复；撤回快照也已退出成功读取次数和增量基线。本结论用于冻结代码的当前修正范围，支持主代理继续已授权的最终打包、源码保存及上传准备。网站发布和手机端设计仍保持暂停。

输入为 `C:/example/workspace/开发/海外短剧每日榜单/work/v5_多平台_20261014/review-r3-input`。独立核对 frozen-manifest.json 的 53 项 SHA256，53／53 匹配。和 r2 相比只变更 `app/lib/owned-engine.mjs`、`app/lib/owned-store.mjs`、`scripts/verify-platforms.mjs`；源适配器、桌面界面和文档均未变化。哈希结果保存在 [manifest-check.json](C:/example/workspace/开发/海外短剧每日榜单/work/v5_多平台_20261014/review-r3-report/manifest-check.json)。

本次独立运行 12 项定向检查，12／12 通过。所有数据库为 SQLite 内存实例，HTTP 返回均由测试函数提供，不访问源站；没有浏览器、生产库写入或实际视频播放。沿用 r2 独立执行的 verify-owned 26／26、verify-platforms 22／22，以及当轮受影响复现结果；本轮未重跑不变的全部测试。主代理报告 r3 内建测试 26＋24＝50 通过，该数值属于主代理执行证据。

恢复边界的实际复现结果：

- queued、partial、running 三种旧子任务分别被新 writer 替代后，旧任务结束为 failed，总队列到 cursor＝5、得到 5 个来源结果，并继续执行后续 4 个来源。新 writer 的 lease token 和 active 指针全部保留，既有成功快照指针全部保留。
- 无替代 writer 的过期 running 能退出并推进总队列。旧 token 后续 renew 返回 false；旧页面回调再调用 saveLinksOwned 被拒绝，现有入口缓存保留。
- token 和 active 仍属于自身的 idle queued／partial 即使旧 lease 时间已过，仍可 claim 并续跑。有效 running 不会被错误结束。
- 额外在“过期预读”与 atomic batch 之间注入一次健康续租，SQL 重新检查有效 lease 后保留 running；在同一时隙注入新 writer，旧任务结束，但新 writer 的 lease、active、queued 状态完整保留。这两项证明保护发生在 SQL 执行时。

对应实现为 [owned-engine.mjs:103](C:/example/workspace/开发/海外短剧每日榜单/work/v5_多平台_20261014/review-r3-input/app/lib/owned-engine.mjs:103) 和 [owned-store.mjs:108](C:/example/workspace/开发/海外短剧每日榜单/work/v5_多平台_20261014/review-r3-input/app/lib/owned-store.mjs:108)。后者的 batch 在更新旧 job 时重新校验 status、lease、active，并在清 lease／active 时限定旧 token／旧 job ID，避免预读和写入之间的新 writer 被覆盖。

源撤回统计的实际复现结果：

- 撤回当前快照后，榜单返回 0 行，recent.successful_reads＝0；历史记录仍保留 invalid_reason，便于审计。
- 有效整数基线的对照实验得到 20 行，每条观测增量均为 10。撤回该基线后，最新累计榜仍为 20 行，growth_1h.value 全为 null，一小时榜为 0 行，recent 仅计 1 次有效观测；两次历史记录均保留，其中撤回项带原因。

对应实现为 [owned-store.mjs:78](C:/example/workspace/开发/海外短剧每日榜单/work/v5_多平台_20261014/review-r3-input/app/lib/owned-store.mjs:78) 和 [owned-store.mjs:89](C:/example/workspace/开发/海外短剧每日榜单/work/v5_多平台_20261014/review-r3-input/app/lib/owned-store.mjs:89)。撤回版本既不能成为展示结果，也不能贡献增量基线或“最近成功读取”数字；审计档案继续保留。

可复现实验脚本为 [recheck-recovery-and-retraction.mjs](C:/example/workspace/开发/海外短剧每日榜单/work/v5_多平台_20261014/review-r3-report/recheck-recovery-and-retraction.mjs)，结果为 [targeted-rechecks.json](C:/example/workspace/开发/海外短剧每日榜单/work/v5_多平台_20261014/review-r3-report/targeted-rechecks.json)。从冻结输入目录用 PowerShell 执行：

```powershell
& 'C:/Users/your-name/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node.exe' '../review-r3-report/recheck-recovery-and-retraction.mjs'
```

主代理的真实采集证据为 296 个候选（ReelShort 120、DramaBox 45、GoodShort 24、NetShort 20、ShortMax 87）和当前 Top100 官方入口身份核对。本次独立复核没有重复真实采集、逐页请求或播放，不能把主代理证据写成本复核的实际播放结果。已接入来源只证明当前公开页面集合，不能称平台全集或全网播放量；GoodShort／DramaBox 保持展示约值榜且禁增量，NetShort 保持官方热门目录顺序且不造计数。DramaWave、FreeReels、TikTok 仍属于数据能力待接入项。

后续深度优化优先级建议如下，不构成本轮新阻断，也未在本轮实施：

1. 把最近有效缓存、最近尝试时间／错误、候选集合范围和版本放在可一起查看的位置，便于识别“正常保留旧成功版”与“刚完成更新”。
2. 在独立环境验证无 Codex 的本机启动、SQLite 备份／导出／恢复和中断后续跑，保留一次迁移证据。
3. 用真实长期档案测量历史翻页和基线查询性能，再决定索引或存储优化；保留逐次观测和来源证据。
4. 三个待接入平台继续先补官网公开目录、稳定身份、真实入口与指标语义证据，满足条件后启用，不为了出现 20 行而填充其他来源数据。

机器可读结论见 [review-summary.json](C:/example/workspace/开发/海外短剧每日榜单/work/v5_多平台_20261014/review-r3-report/review-summary.json)。本报告只写入 review-r3-report，冻结输入和网站源码未修改。
