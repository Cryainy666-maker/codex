# 方案：平台 slug 发现（第二批任务 v1，2026-10-16）

> 状态：**草案，待搭档讨论**。冻结输入：`原片链接核验/冻结输入_榜单行_20261015.json` + 今日侦察实测记录（见 §2）。

## 1. 问题定义

16/45 已集成后，剩余需"发现"的行（slug 未知，纯 ID 访问 404）：

| 平台 | 剩余行 | 卡点 |
|---|---|---|
| netshort | 4 | 纯 ID 404；/hotseries 目录仅 20 条且不含这些作品；搜索页是 SPA 壳 |
| shortmax | 5 | 同上（且有域名迁移问题，见 §2.3） |
| dramawave | 5 | URL 形态未知；JS bundle 在 static-v1.mydramawave.com |
| freereels | 5 | URL 形态未知；JS 为 loader 壳 |
| goodshort | 2 | 纯 ID 404；#3 是 SPANISH 版（已登记公开接口固定 ENGLISH/POPULAR） |
| reelshort | 1（#5） | 无适配器；需自建最小流程 |

## 2. 今日侦察实测（2026-10-16，全部 GET 公开页）

1. **shortmax 域名迁移**：`www.shortmax.app` → **301 → `www.shorttv.live`**（Nuxt SSR，346KB，可直接读到剧集链接）。链接形态：`/drama/<slug>-<数字ID>`（如 `/drama/blood-harvest-28673`）。⚠️ 但 `rankings.mjs` 的 `OFFICIAL_HOSTS.shortmax=['shortmax.app']`，白名单不含 shorttv.live → 迁移后新发现的 URL 过不了 `nativeEntryUrl`。
2. **dramawave**：`mydramawave.com` 首页 200 但为 SPA 壳（9KB），主 bundle 在 `static-v1.mydramawave.com`。
3. **freereels**：`free-reels.com` 首页 200 但为壳（1.4KB），主 JS 为 loader（1.4KB，需追 chunk）。
4. **netshort**：`/episode/<纯ID>` 404；搜索页 200 但无 SSR 结果。
5. **dramabox 对照**（已成功先例）：`/drama/<纯ID>` 直接 SSR，无需 slug。

## 3. 候选策略（按平台）

| 平台 | 首选策略 | 备选 |
|---|---|---|
| shortmax | 用 shorttv.live 官方 SSR 目录/搜索页定位作品 → 拿 slug | 现有适配器 `readShortmaxWork` + 目录遍历 |
| netshort | 从其公开 JS 提取站点自用搜索接口（无鉴权、有界 pageSize）→ 拿 slug | 用其站内 redirect / 分享短链 |
| goodshort | 尝试公开 POST `genres/search` 的 keyword 形态 | 目录页逐页推进（有界） |
| dramawave | 解析其公开 bundle 得到路由/接口 → 发现 slug | 人工经浏览器搜索 + `verify-row` 接入 |
| freereels | 同上 | 同上 |
| reelshort #5 | 公开 shelf / full-episodes 集合里找 slug | 人工 + `verify-row` |

统一约束：**只读公开页/公开接口**（不登录、不带凭据、不分页枚举超出必要范围、403/429 不绕过）；每个候选 URL 仍须过"作品页三重断言（work_id+标题身份+语种）→ 首集页断言"；查不到留空并入清单。

## 4. 待搭档裁决的边界问题

- **B1 接口边界**：使用"平台官方站点自身调用的公开接口"（无鉴权、有界 pageSize、非枚举全站）是否属于 AGENTS「官方正常公开页面/可见内容」范围？还是只允许纯页面 HTML？
- **B2 域迁移**：shortmax 迁移到 shorttv.live 后，新条目 URL 应存哪个域？若存 shorttv.live，需扩 `OFFICIAL_HOSTS`/`WORK_PATHS` 白名单——这是改既有语义（`rankings.mjs`），是否越界？替代方案：仅存 shortmax.app 形式的等价 URL（若存在 301 前的原始形态）。
- **B3 平台范围**：AGENTS v5 记"dramaWave、FreeReels 保留真实未接入原因"（针对**采集/排名**）。为它们补**观看入口**（排名仍来自漫剧有数快照）是否越界？审计 JSON 已计划显式标注"排名来自漫剧有数，入口为独立核验"。
- **B4 人工兜底**：若某平台确实无公开发现路径，允许"人工浏览器搜索 → `verify-row` 单行接入"作为兜底吗？（工具已具备，含同一套断言）

## 5. 验收与产物

- 每条：作品页断言 + 首集页断言 + 审计 JSON；失败/受限一律留空并记录原因。
- 交付：`daily` 命令在支持平台上的自动化率提升（目标：可分平台分批验收，非一次性宣称全通）。
- 不发布、不改受众、手机端仍暂停；5195/原目录零接触。

---

## 6. 搭档讨论结论（2026-10-16，独立座谈 25 次实测，含对方案的实测反驳）

**总判断：需修改后实施。** 搭档用实测推翻本方案两处事实/策略（均已采纳）：

1. **shorttv `/drama/<slug>-<id>` 不可达**：实测本机 15s 超时（HTTP 000，重试 3 次；对照 `GET /drama-blah` → 404/1.4s），故 §2 把它当作"可直接读"是错的。**可核形态是 `/episode/<slug>-<id>-1`**（200 / 1.85s，h1「… - Episode 1」+ Nuxt payload `shortPlay-<id>` 齐全），且正好匹配 `officialUrl('shortmax',…,'episode',id)` 与 `readShortmaxWork`。
2. **shorttv 站内搜索接口需签名**：`POST https://shortweb.shorttv.live/app-api/app/search/searchPage` → **500「非法请求」**（两次关键词均如此）；`/search?keyword=` 页面 200 但 SSR 无结果。→ **逆向签名 = 绕过反爬，红线禁止**；"从公开 JS 提取搜索接口"策略对 shorttv 判不可用。
3. **goodshort keyword 路放弃**：公开 POST `hwycreels/genres/search` 可用但 **payload 无 keyword 字段**，且 `parseGoodshortApiPage` 的 payloadCheck 强制固定查询（改了过不了自身校验）→ 剩 2 行走作品页 SSR 或人工兜底。
4. **shortmax 首页目录覆盖 3/5**：首页 SSR 命中 3 条英文行（id 与漫剧 hint 逐一相等，已实测），2 条印尼语作品在首页任何 locale 均不出现（本机实测 `/id`、`/id-ID`、`/id_id`、`/in` 全无）→ 如实留空。

**边界裁决**：B1 接口可用性条件 = 无鉴权**且无签名**，需签名即判不可用（不逆向）；B2 **确认库内不一致**（`source-registry.mjs` 已是 `shorttv.live` 且 hosts 含之，而 `rankings.mjs` 白名单只有 `shortmax.app`）→ **必须修**，采纳"双 host"（保留旧域兼容历史条目）；B3 补观看入口不越界（红线：不得改 `enabled`）；B4 人工兜底（`verify-row`）允许但非默认、须入审计。未取得实测证据的策略（netshort/dramawave/freereels/reelshort）**不计入共识**。

另：搭档指出 CLI 的 `verification_version` 写死为 `official-entry-v2` 与项目 `entryVersion()` 不一致 —— 已改为调用项目真实函数。

## 7. 实施记录（按共识落地，2026-10-16）

| 变更 | 内容 |
|---|---|
| `app/lib/rankings.mjs` | `OFFICIAL_HOSTS.shortmax` 由 `['shortmax.app']` → `['shortmax.app','shorttv.live']`（跟随官方域迁移，保留旧域） |
| `scripts/manju-links.mjs` | 弃用写死 `ENTRY_VERSION`，改用 `entryVersion(platform)`；新增 `discoverShortmax`（首页 SSR 目录 → `/episode/<slug>-<id>-1` → `readShortmaxWork` 断言）；`discover`/`daily` 路由支持 shortmax |
| 自身 bug 修复 | 发现结果早期无 `work_page` → 身份映射缺 `evidence_url` → 被 `resolveEntry` 拒收（status 显示 `identity_mismatch`）。已改为 `evidence_page \|\| work_page \|\| first_episode`，并重跑覆盖 |

**结果**：shortmax **3/5 集成**（2 行印尼语留空）；全榜累计 **19/45**。5196/5197 双实例复验通过。
**运维注意（实测踩到）**：修改白名单等模块后**必须重启运行实例**，否则内存中的旧模块会继续丢弃新域入口（CLI 是新进程所以能立刻看到新规则，实例不能）。

**仍待做**：netshort（先探是否存在公开 SSR 目录页，不碰签名 API）、dramawave/freereels（同上）、reelshort #5（自建最小流程）、goodshort 2 行（作品页 SSR 或人工兜底）。

## 8. 第二批实施记录（2026-10-16，slug 发现全面铺开）

| 平台 | 发现路径（全部公开 GET，无签名/无鉴权） | 结果 |
|---|---|---|
| **netshort** | 首页 / `/hotseries` / **`/es` 西语目录** 的 SSR 含 `/episode/<slug>-<id>`（含 locale 前缀）；`flightData` 断言 `shortPlayId`+标题+语种 | **5/5** |
| **reelshort** | **标题 slug 构造** `/full-episodes/<slug>-<id>`（200 且标题相符）→ 页内 SSR 列出全部分集 → 取 `/episodes/episode-1-…-<token>` | **5/5**（4 新 + 1 种子） |
| **goodshort** | **标题 slug 构造** `/drama/<slug>-<id>`（`[Doblado]`→`doblado-`、撇号→`-s-`）→ SSR `BookInfoModule` 断言 → `/episode/<slug>-<id>/001-<chapterId>` | **5/5**（2 新 + 3 种子） |
| **shortmax** | 首页 SSR 目录（en）→ `/episode/<slug>-<id>-1` | **3/5**（2 条印尼语作品不在任何公开目录/locale） |
| **dramabox** | `/drama/<bookId>` 纯 ID SSR | **8/10**（2 行标题不符 → 出待裁决证据包） |
| **dramawave** | 各形态（`/drama|video|episode/<id>`、带子路径）**全部返回同一个 SPA 壳（9157 字节）** | **0/5** 无 SSR 证据 → 留空 |
| **freereels** | 同上（壳 1443 字节） | **0/5** 留空 |
| **tiktok** | — | **0/5** 按 AGENTS v5 未接入，留空 |

**累计：26/45 已集成**（身份映射 25 条）；`daily` 实跑：复用 22 行 / 待发现 18 行。

**本批踩坑与修正**（均自测发现并向用户披露）：
1. **规则不一致**：项目 `officialUrl()` 的 netshort 分支不接受 locale 前缀，而真正生效的 `WORK_PATHS.netshort` 接受 → 西语行被漏。已改为**以 `nativeEntryUrl`（运行时真正生效的白名单）为准**构造候选。
2. **自身 bug ×2**：`hrefs(...).map(...).find(u => new URL(u))` 对 null 调 URL 抛错 → 加 `filter(Boolean)`；shortmax 结果缺 `work_page` 导致身份映射缺 `evidence_url` 被 `resolveEntry` 拒收 → 改为 `evidence_page || work_page || first_episode`。
3. **Sitemap/搜索页全部为 SPA 壳**（dramawave/freereels/goodshort/reelshort 实测），故"目录发现"必须落到**具体 SSR 路由**：netshort 首页、reelshort `/full-episodes/`、goodshort `/drama/`、dramabox `/drama/<id>`、shorttv 首页+`/episode/`。

**新增待裁决**：`原片链接核验/待裁决_dramabox标题不符.md`（漫剧「换夫派对」43 集 vs dramabox 同 ID 页现名 "Love Is A Dangerous Game"，同为 43 集且简介即换夫派对剧情 → 疑似平台改名；未自动放行）。

**剩余 19 行**：dramawave 5、freereels 5（客户端渲染，无 SSR 证据 → 需人工/浏览器兜底 `verify-row`）、shortmax 2（印尼语未公开列出）、dramabox 2（待裁决）、tiktok 5（规约留空）。

## 9. 第三批修正与收尾（2026-10-16，累计 30/45）

| 项 | 处理 | 结果 |
|---|---|---|
| **shortmax 印尼语 2 行** | 从首页 `hreflang` 找到本地化入口 **`/id`**；候选提取改为"hrefs + SSR 原文正则"双通道（`/id` 页链接在 SSR payload/正文中）；`officialUrl` 的 shortmax 分支不收 locale 前缀 → 同样改以 `nativeEntryUrl` 为准；本地化页无 h1 → 新增等价断言 `verifyShortmaxLocalized`（payload 四断言：code/ID/原名/计数/首集 + 页面标题标签含原名与 Episode 1） | **5/5** |
| **dramabox 2 行（标题不符）** | 独立搭档裁决 → **成立**（dramflx 页把同一 workId 挂在本标题下 + 多目录交叉 + 主动证伪排除近同名 `The Husband Swap Game`）。采纳其保守版本：记为**别名**而非"已改名" | **10/10** |
| CLI 新增 | `verify-row --alias-adjudicated --evidence-url <https> --reason <文本>`：标题不符时，须提供可读取（200）的裁决证据页且 native/路径/第1集断言全过，落库带 `platform_alias_titles`/`adjudication` 注记 | — |
| **dramawave / freereels 10 行** | 各形态路径、sitemap、搜索页全为同一 SPA 壳；公开 bundle 中仅见接口主机（`api.mydramawave.com`、`apiv2.free-reels.com`）与动态拼接路径（`/frv2-api`、`/free-app/${path}`），继续还原属深度逆向（超出共识："需签名即判不可用"） | **留空**（有据） |
| **tiktok 5 行** | 按 AGENTS v5 未接入 | 留空 |

**累计 30/45 已集成**（身份映射 28 条）。逐榜：ReelShort 5/5、NetShort 5/5、GoodShort 5/5、ShortMax 5/5、DramaBox 10/10（含 2 条别名裁决）、DramaWave 0/5、FreeReels 0/5、TikTok 0/5。

**工程教训（本批）**：连续用 shell 内联字符串替换编辑同一源文件会把文件搞出重复块与控制字符污染（`\s`/`\b` 被吞）→ 已改用"独立修复脚本 + `node --check` 语法门禁"重写；此后凡多次编辑同一文件，先 `node --check` 再运行。

## 10. 第四批："寻找解决办法" —— DramaWave / FreeReels 打通（累计 40/45）

**结论：两家 10 行全部集成。** 通路是**平台自己的公开分享接口**（无鉴权、无签名、无伪造头，裸请求即 200）：

| 项 | 内容 |
|---|---|
| 接口 | `https://api.mydramawave.com/dm-api/drama/share/series_info?series_id=<ID>`（DramaWave）· `https://apiv2.free-reels.com/frv2-api/drama/share/series_info?series_id=<ID>`（FreeReels） |
| 发现方式 | 从其公开前端 bundle 找到调用点（`c.get("dm-api/drama/share/series_info?series_id="+a)`）；FreeReels 侧同一代码的 baseURL 重写 `-api → /frv2-api` |
| 返回 | `series_info{id,name,desc,episode_count,original_audio_language,episode_list[{id,...}]}` |
| 身份断言 | `code===200` + `series_info.id === hint.work_id` + `titleIdentity(name) === titleIdentity(行原名)` + `languageCode(original_audio_language) === languageCode(行语种)` —— **10/10 全部通过**（如 `ico5tD77Pb`→"Married to the Hidden Dragon King"/`en-US`、`4rsOfsssTW`→"Apocalipsis…(Doblado)"/`es-MX`） |
| 入口形态 | 取自**平台自身前端代码**：`window.location.href = location.origin + "/series/" + drama.id + "/" + drama.episode.id` → 入口 = `https://<官方域>/series/<seriesId>/<firstEpisodeId>`（首集 id 来自 `episode_list[0].id`） |
| 白名单更新 | `rankings.mjs` 的 `WORK_PATHS.dramawave / .freereels` 增加 `series` 路由（保留 drama/video/episode）；依据即上面这段平台自有跳转代码 + 逐条实测 |
| 验证 | 隔离库与运行库各写入 5+5；5196/5197 双实例 API 实测 `dramawave-play 5/5`、`freereels-collection 5/5` |
| 边界声明 | 未使用任何 token/device-id/加密开关头；未触碰 `source-registry` 的 `enabled:false`（该字段约束的是采集/排名，非观看入口）；审计 JSON 已标注"排名来自漫剧有数快照，入口为独立核验" |

**最终累计 40/45**（身份映射 38 条）：ReelShort 5/5、NetShort 5/5、GoodShort 5/5、ShortMax 5/5、DramaWave 5/5、FreeReels 5/5、DramaBox 10/10（含 2 条别名裁决）；**TikTok 5 行按 AGENTS v5 未接入 → 留空**（唯一剩余缺口，且属规约性留空而非能力缺口）。

**其余"无解"路径记录（避免后人重复踩坑）**：
- 漫剧有数详情接口（`/api/os-wangwen/workbench/{work,drama,detail…}`）**需登录**（401）→ 匿名不可用，不绕。
- dramawave/freereels 的 sitemap / robots / 搜索页 / 各形态剧集路径：全部返回同一个 SPA 壳，无 SSR 可断言。
- 本次改白名单后仍需**重启运行实例**才生效（复用第二批判定）。

## 11. 第五批：TikTok 实测定性 + 独立复核采纳（终态 40/45）

### 11.1 TikTok 5 行：**实测证据缺口**（不只是"规约留空"）

| 尝试 | 实测结果 |
|---|---|
| 漫剧原始 payload 字段 | 只有 `id(19 位数字)/title/original_name/计数`，**无账号名、无平台链接**（`account`/`company` 均为 null） |
| 行 ID 结构 | **裸 19 位数字，非 base64 漫剧 ID**（其他 7 榜均为 `base64(platform\|id\|lang)`）→ 无 `lang` 可对齐 |
| `https://www.tiktok.com/video/<id>` | 200 但实为 **/404?fromUrl=/video/<id>**（无此路由） |
| `https://www.tiktok.com/drama/<id>` | 同上，404 |
| TikTok oEmbed（公开分享接口） | 本机连接失败（000）；TikTok 站内搜索需签名（`X-Bogus`/`msToken` 类）→ 红线禁止逆向 |
| 公开搜索引擎检索片名 | 未命中任何对应 TikTok 视频页 |

**结论：留空（有据）**。`daily` 队列已按实测写明理由；两处口径（v5 未接入 + 不可验证）都成立。

### 11.2 独立复核（第二轮，覆盖 7 平台新通路）

复核搭档结论：**40 条可判定「集成正确、可交付」**。要点：
- 抽样 9 条（7 平台，含 dramawave/freereels/shortmax 印尼语/netshort 西语/goodshort 西语/reelshort #5/dramabox 别名行）——两键字段与冻结快照**逐字节一致**；入口 URL 实测全部 200；身份均可由**平台自身** SSR 或公开接口独立复现。
- 全 45 行独立复算 = **40/45**，非 tiktok 不符项 **0**。
- 结构扫描（identity 38 + own:link 258）：键值/跨键/重复/孤儿/语言段 **零异常**。
- 审计一致性：抽 4 份，均与实测一致，无"记录成功但实测不符"。
- 别名裁决件：注记完整，搭档**接受**该处理；保留意见 = 平台侧未直证（证据主要来自第三方目录）。

**采纳的两条返工建议（已完成）**：
1. **条目增加证据分级字段**（`proof`）：
   - `identity_proof: "platform_share_api:series_info"`（dramawave/freereels 10 条）
   - `page_proof: {http_status:200, kind:"spa_shell", render_verified:false}`
   - `route_template_evidence`：dramawave = 平台自身 bundle 字面量 `location.origin + "/series/" + drama.id + "/" + drama.episode.id`；freereels = 同名系列页 chunk `series-page-*.js` + 其 chunk 内 `fr-api/drama/share/series_info`（**其 `/series/` 路由无字面量，如实标注"未在 bundle 中复现"**）
   - 字段已写入 10 条目的两处键（`own:link` 与 `manju5:identity`），两个库同步。
2. **freereels 路由复现尝试**：已尽力（其 bundle 逐块检索）；结论如实记录，未强行断言。

**唯一未做的验证**：浏览器端首集播放探针（需用户授权启动浏览器）；`playback_verified` 全库仍为 `false`，口径一致，不冒充已播放验证。





