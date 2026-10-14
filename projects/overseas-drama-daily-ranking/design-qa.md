# Design QA

Source visual truth: ../downloads/参考资料_20261014/TikTok短剧播放增量日榜_20261013_用户截图.png (1080 × 1970 px).

Implementation: ../outputs/v1_20261014/Top20_桌面.png (1080 × 2186 px), 榜单入口_精简.png, Top20_手机375.png, 最近一小时_新版.png. Local URL http://127.0.0.1:5173/.

State: TikTok complete Top20, 2026-10-13, desktop light table. Same actual content and metric/date as the supplied source. Independent DramaPulse brand, interactive platform/range/search/history/update controls, link actions and source caption are intentional additions. Publisher logo/QR promotion is retained only in the original evidence image, not impersonated as this site's identity.

Density: deviceScaleFactor 1. Desktop browser CSS viewport 1095 × 1970 with 15px scrollbar, effective captured content width 1080. Source is a 1080px poster without browser chrome. No density upscaling. Full page is taller because of requested app controls, source/date notice and data links; table itself is 982px wide at x49 with 66px header and 72px rows. Source table is about984px wide with matching header/row rhythm. Full source and implementation were passed together in one comparison input before and after the fix. The top three rows and rank/title/metric columns were readable in that input and explicitly inspected as the focused regions; no synthetic mock was used.

## Comparison history and findings

- First comparison: P2 desktop type was too small at the1080 breakpoint (31px heading,13px work names,16px metrics); side margin38px diverged from48px source. Result blocked.
- Fix: desktop >=980px uses40px heading,16px work names/table headings,14px tags/accounts,18px metrics and48px side padding; TikTok column widths were adjusted. Captured and compared the revised screenshot against the same source again.
- Latest comparison: no remaining actionable P0/P1/P2 issue. P3: standard MIT Tabler crown differs slightly from the publisher illustration; long account name may wrap while staying within a72px row. Both are legible, and the standard icon library avoids raster table content or a custom imitation logo.

## Required fidelity surfaces

- Typography: actual Arial/Microsoft YaHei/PingFang fallbacks checked visually. Work names, source quantities and emphasis sizes now fit the source hierarchy. App controls use compact smaller type and remain separate from the main values.
- Layout rhythm: same white table, colored66px header,72px rows, aligned columns and thin row rules. Extra controls explain the taller page and are requested functionality.
- Colors: TikTok purple and seven platform accent colors match the supplied reference direction; podium gold/silver/bronze preserved. Hover/loading/success/failure states have distinct feedback.
- Image quality: no screenshot used as the main table; native HTML text, buttons and links were observed. User original evidence is unchanged. Standard Tabler Icons3.49.0 supplies crisp vector icons with its license retained.
- Copy/content: all eight actual rendered boards showed20 rows and2026-10-13; play and collection headings differ correctly. Current public5 and history20 are separate. Unknown hourly amounts are explicit; source-page links are not fallback viewing links.

## Browser interaction evidence

- All8 platforms rendered20 native rows,6 play/2 collection column sets.
- Search“真千金”returned1 row; FreeReels Spanish language filter returned8 rows, all Spanish.
- Work dialog opened and closed, with date/metric/source visible.
- ActualCSV download parsed as20 records, ranks1–20, date2026-10-13.
- Actual manual read succeeded; complete20 view and date stayed unchanged. Hour view showed1 successful read,0 changes and no invented hourly amount.
- Latest ReelShort public board rendered5 real official episode links with original/Chinese titles.
- Mobile CSS viewport375 ×812 (15px desktop scrollbar,360px content clip); page scrollWidth360 equals clientWidth360, while the table scrolls inside its container. Separate device-style observation also measured375px content without page overflow. The screenshot API's fixed-window scaling was corrected by an explicit360 ×812 clip; the inaccurate scaled capture was replaced.
- Console error inspection returned0 errors. Respecting reduced motion is implemented in CSS; no real-device or assistive-technology session is claimed.

Evidence: ../outputs/v1_20261014/界面功能核验.json and TikTok_完整20名.csv. Source acquisition of today's missing15 entries remains a separate data limitation, not a fabricated visual result.

final result: passed

发布前独立复核发现自动详情补链路径遗漏。已统一校验对应平台官方域名及作品/视频路径，过滤会员资料页、官网首页和跨平台链接；20项隔离回归通过。现有19条链接通过新校验，界面数据与此前截图一致。

v3交互补丁：线上发现切换榜单范围时标题先变、旧行仍等待GET替换。现跨范围清空旧数据、显示载入中、禁用无快照的导出；同范围刷新保留正确表格。搭档另发现重复点击当前平台会清空而没有新请求，已加同值保护；切换平台同步使旧请求序号失效。独立目录的浏览器用1500ms临时网络延迟实测：等待期0行及正确加载徽标；返回公开5行/2026-10-14；连续范围切换最终完整20行/2026-10-13；重复点当前平台仍20行。网络设置已恢复。证据：../outputs/v1_20261014/榜单切换补丁核验.json。后端未变化，继承20项有效结果。
