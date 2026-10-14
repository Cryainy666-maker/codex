# DramaPulse · 海外短剧观察台 v5

读取平台官网，保存自己的候选、原始字段、内容版本、真实观测时间与官方入口。本轮已验证5个平台各20条，另3个来源保留未接入原因。网站暂不发布，手机设计暂停。核心程序可在电脑独立运行，不需要Codex、ChatGPT、模型或收费API。

| 平台 | 本轮候选 | 前20入口核对 | 口径 |
|---|---:|---:|---|
| ReelShort | 120 | 20/20 | read_count公开整数，自有排序 |
| DramaBox | 45 | 20/20 | 官网书架及目录前2页，展示量约值排序 |
| GoodShort | 24 | 20/20 | 官网热门目录前2页，展示量约值排序 |
| NetShort | 20 | 20/20 | 官方热门主目录顺序，没有可验证公开计数 |
| ShortMax | 87 | 20/20 | 本次完整官网首页候选，逐页playNum公开整数排序 |

这些是当前公开采集范围中的前20，非全平台全集或统一全球日增播放榜；ShortMax的87不是永久库规模。ReelShort中6个互动入口为官方作品/预告页，其余本轮前20入口为第一集。身份核对与媒体播放、免费全集分开。

DramaWave、FreeReels尚未取得20条真实官方目录身份和指标。TikTok授权账号视频接口不能替代全平台短剧榜。三源显示具体缺口，默认不采集；不使用Manju或第三方榜单回退。

## 本地运行

安装Node.js 24（含npm），解压源码包，双击“启动本地版.cmd”。首次联网安装开源依赖并构建，随后访问http://127.0.0.1:5173。默认手动，更新当前平台或全部已接入平台时仍可浏览；可开启/暂停30分钟全平台观测，关闭窗口停止。接收者不需要Codex或网站账户。

命令：npm ci → npm run build:local → npm run start:local。npm run collect更新全部，npm run collect -- goodshort更新单源。数据库data/dramapulse.sqlite；DRAMAPULSE_DATA_DIR指定目录，DRAMAPULSE_PORT指定端口。Node24内置SQLite，无需Python。本地与云端数据库各自积累，不自动同步。

## 口径和证据

整数公开字段、缩写展示值、官方目录顺序分别展示。GoodShort/DramaBox保留viewCountDisplay原串、精度、并列规则和未核实原始整数，不能反推精确播放；并列按稳定ID，禁1h/24h增量。NetShort只采marketingList主目录，须与DOM的ID/顺序一致。ShortMax只取匹配ID的root.data，不采Pinia开发样例；英文目录与未知原音语种分开。

整数增长按同作品、语种、来源、字段、口径和精度比较真实基线。1h容差±10分钟，24h±30分钟；首采、新作、缺测、回退为null，相同有效计数才为0。逐作品读取时间与整轮保存时间分别保留和导出，分段超过5分钟重读。公开整数可能受平台运营调整，不等同真实观看事件。

离榜保留历史与发现池，旧值不冒充当前；失败、缺页、身份不符保留成功版。每次真实读取有独立观测，已有记录不得重复初始化。原始数字及备选展示出处进入不可变内容版本，核对时钟和入口缓存不改变计数指纹。NetShort初查推荐组件误定位的本机测试记录已撤回榜单展示，保留审计。

中文名为人工参考译名，按平台/ID/原名/语种匹配，新未知作品保留原名。平台、发行账号、制作公司分别核证，不能混同。

## 任务和权限

source-registry.mjs登记8源能力，source-adapters.mjs、platform-adapters.mjs、shortmax-adapter.mjs采集，public-page-data.mjs仅解析JSON、不执行第三方脚本。owned-store.mjs保存与计算，owned-engine.mjs管理授权、分段和总队列。本地Node后台与Worker使用同一引擎。

全部更新串行协调，各平台独立job、lease与成功指针；失活子任务撤销旧token、结束单源并推进下一源，迟到请求不能覆盖新缓存。托管后台有时间预算，partial由写入者继续。只读GET不触发外网采集。

本机仅127.0.0.1并检查Host/Origin/Sec-Fetch-Site。托管保留custom受众，仅原生站长或现有服务写入授权可启动；密钥在运行环境，不进源码或GitHub。旧第三方写入返回410、旧云端任务暂停，原雷达只读。

## 检查与指南

node scripts/verify-owned.mjs验证26项原有引擎回归；node scripts/verify-platforms.mjs验证新来源定位、精度、证据、完整集合、分段、初始化和失活恢复。合成输入仅隔离内存测试，不进真实榜。public/guide.html可离线阅读，站内授权查看者也可访问。LICENSE为自写程序许可，THIRD-PARTY.md说明平台数据及资源；AGENTS.md登记十点规则，RANKINGS-UPDATE.md登记当前契约。源码包不含node_modules、运行数据库或账户令牌。
