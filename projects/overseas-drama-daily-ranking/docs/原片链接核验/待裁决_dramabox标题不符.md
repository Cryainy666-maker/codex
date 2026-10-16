# 待裁决：DramaBox 标题不符（2 行 / 1 个作品）

> 状态：**未自动集成**。按 AGENTS「不猜 ID、独立证据」红线，标题身份不符一律留空待人工裁决。本文件只呈证据与选项，不做结论。

## 涉及行（冻结输入 `冻结输入_榜单行_20261015.json`）

| 榜/日期 | 排名 | 漫剧中文名 | 漫剧原名 | 语言 | 集数 | 漫剧行 ID | 详情页 |
|---|---|---|---|---|---|---|---|
| dramabox-play 2026-10-15 | 1 | 换夫派对 | The Husband Swap Party | en | 43 | `ZHJhbWFib3h8NDIwMDAwMjgxNzN8ZW4` | https://www.manjuyoushu.com/dramas/ZHJhbWFib3h8NDIwMDAwMjgxNzN8ZW4 |
| dramabox-play 2026-10-14 | 2 | 换夫派对 | The Husband Swap Party | en | 43 | 同上（同一作品跨两日快照） | 同上 |

## dramabox 平台侧实测（2026-10-16，公开 SSR 页 GET）

- 作品页：`https://www.dramabox.com/drama/42000028173`（`drama/<bookId>` 形态，200）
- SSR `bookInfo`：`{"bookId":"42000028173","bookName":"Love Is A Dangerous Game","language":"ENGLISH"}`
- 首集：`chapterList[0] = {id:"701673570", index:0, indexStr:"001"}`
- 页内简介（原文）：**"Olivia is dragged by her husband Ryan to a couples-swapping getaway—only to be paired with Jake, the husband of her closest friend Mia…"**
- 页内集数：**43 Episodes**
- 漫剧行 tags：情感言情 / 反转揭秘 / 豪门都市；漫剧 total 5840.00万（发布方数值）

## 一致项与不符项

| 维度 | 漫剧行 | dramabox 页 | 判定 |
|---|---|---|---|
| work_id | 42000028173（hint 解码） | `bookId` 42000028173 | ✅ 相同 |
| 语言 | en | ENGLISH | ✅ 相同 |
| 集数 | 43 | 43 Episodes | ✅ 相同 |
| 剧情 | 中文名「换夫派对」 | 简介即为"换夫派对"剧情（夫妻交换派对） | ✅ 高度吻合 |
| **标题** | The Husband Swap Party | **Love Is A Dangerous Game** | ❌ **不符** |

## 选项

- **A. 认定为同一作品被平台改名** → 可建立映射并集成。落库口径建议：身份映射与 own:link 条目的 `original_title` 一律用**漫剧行原值**（`The Husband Swap Party`，这是 `resolveEntry` 的硬要求），并在映射里加注 `platform_title_at_check: "Love Is A Dangerous Game"`、`title_variant_reason` 与本次证据 URL，供日后审计；条目 URL 为 `https://www.dramabox.com/video/42000028173_<slug>/701673570_Episode-1`（首集，需再按流程断言一次）。
- **B. 判定证据不足，维持留空** → 该行继续 `entry_url=null`，进每日待发现清单；等平台标题恢复或漫剧侧标题更新后自然匹配（映射与条目均不含平台侧标题，届时可自动通过）。
- **C. 先不定** → 保持现状（与 B 等效），下一轮再议。

> 说明：`resolveEntry` 的运行时校验**只比对漫剧行原值**（identity/original_title/language 必须与快照行逐字段相等），并不比对平台页标题；平台页标题断言是发现流程我方可控的"更严自律"。因此选项 A 在技术上无需改动任何既有校验逻辑，只需人工确认这一步身份判断。

**当前状态**：**已裁决（2026-10-16）→ 采纳选项 A 的保守版本，已集成。**

## 裁决结果（独立搭档，2026-10-16，亲自 8 次 GET）

**结论：成立**（该平台作品 = 该榜单行作品）。关键新增证据（不依赖 base64 线索）：

- `https://dramflx.com/drama/the-husband-swap-party/`（200，亲自取回）在**以 The Husband Swap Party 为主题的页面**上，把 DramaBox 链接指向 **同一 workId 42000028173**、slug `Love-Is-A-Dangerous-Game`、首集 `701673570`；并写明 "…appeared under the alternate title **Love Is A Dangerous Game**"。
- 交叉印证：多个独立目录（shortdrama.com / kiligdrama.com / dramacatalog.com）把两个标题绑到**同一段逐字简介、同一 43 集、同一平台**；`firstShelfTime 2026-09-22` 与目录记载的上线日/榜首日吻合。
- **主动证伪**：排除近同名陷阱 —— `The Husband Swap Game` 是 **NetShort** 出品、79 集、不同主角（dramflx 明确"should not combine"）。平台搜索页非关键词驱动（无法枚举），标"未核实"但不构成否证。
- 平台页全文 0 次出现 Husband/Swap/Party/换夫 → 平台侧当前实名确实只有 "Love Is A Dangerous Game"。

**保留项（搭档提出，已照此落库）**：
1. **改名方向未核实** → 落库记为**别名**（`platform_alias_titles: ["The Husband Swap Party"]`），不写成"平台已改名"。
2. "平台不存在第二部 THSP"未核实（搜索页不可关键词枚举）。
3. 若要推到不可争议：需 DramaBox App 内搜索回落到该书 id，或 dramaboxdb.com 文章可访问（当前 403，未绕过）。

**落库内容（两个键，可审计）**：
- `own:link:dramabox:en:42000028173`：`method='alias_adjudicated_manual_identity_v1'`、`platform_title_at_check='Love Is A Dangerous Game'`、`platform_alias_titles`、`adjudication{by,decided_at,reason,evidence_urls}`、`episode_number=1`
- `manju5:identity:dramabox-play:ZHJhbWFib3h8NDIwMDAwMjgxNzN8ZW4`：同上注记，`evidence_url` = 裁决证据页
- 审计：`原片链接核验/work/审计_row_*.json`

