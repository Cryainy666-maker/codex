# v1.1.26 文档独立复核

实际重读三份新增/改动Word及复用skit的可编辑OOXML段落，用当前checker对实际文件和本轮源重算三个报告；pair、promo、skit均STRUCTURE_PASS且逐字段等于本轮保存报告。正剧两版各49拍，宣传5拍/2声句，小剧场4拍/2声句，标题与正文类型没有串用。promo报告scope为main-story-promo，skit为independent-opening-skit，正剧pair原scope保持。详细只读复算与重开记录在`partner-document-probes.json`。

本人实际查看的本轮新增页图仅两页：`work/render-main-bi/page-6.png`与`work/render-promo/page-1.png`。未声称独立看过全部12页。

- 正剧审阅版末页：EP17整段可读，长西语角色署名/VO/对白及中文译文未见截断、缺字、重叠，末句完整。取梳动作已采用当前修订，正文对应文本初判。
- 宣传整页：标题及范围/估时说明、角色表、独立“主线宣传钩子”标题、场景与五拍完整。一页内有足够留白，未见字形、分页或重叠问题。宣传演绎与三兽聚焦的边界明确，没有写成正剧第01集，也没有遗漏两句中文译文。

已核本轮`work/skit-document-review.json`映射：project_id为beast-v1126-trial，Word路径和hash实际匹配，重映射的一页PNG实际hash与原收据相等，page_count=1。结合前份`partner-skit-reuse.md`的原Word/旧页图实际核验，可复用该旧文档证据。其继承的render.findings还含正剧BI页说明，属于前轮通用文字，不改变实际documents仅一份skit/单页绑定；可以保留原证据，不将这段文字当本轮新看12页的依据。

在本人核到的文档与两页范围内无阻断必改。本人只作python-docx库重开及只读结构/映射检查，没有在桌面Word进行编辑；新文档编辑副本保存/回读及全部12页图检由主审另行提供证据。没有实录/视频、完整项目终查或用户验收结论。

## 讨论后闭合

实际读回修订的skit收据：render.findings现只陈述未变小剧场单页原证据复用，并明确不覆盖主剧BI页，原Word/PNG字节及路径绑定仍匹配。又核`documents-verification.json`绑定的三份文档收据和实际节点报告hash全部匹配；报告记录3份新文档/12页及1份旧文档/1页，默认3份与显式promo4份均无节点错误，故意串用skit报告被类型重算拒绝。主审的3份编辑副本保存回读/12页图检与本人文本、实物映射、两页独立查看共同闭合P4本轮隔离试跑要求；执行者与实际范围分别保留。录音/视频/真实资产/投放依然未验证，不因P4关闭而改成整剧生产验收。安装同步仍待完成后核一致。
