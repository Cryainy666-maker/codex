# 独立小剧场旧文档证据复用核验

已实际读取前轮`reviews/skit-document.json`及其绑定的Word、程序报告、源稿和一页PNG。本轮skit源/派生cast与前轮逐字节相等，本轮main-cast的相应原条目也相等，新增ANGEL不改变该子集。

- Word实际SHA256为`aa593ac228977d0b3eecf06cbab4804eb32741be2750894e9771f4e15a68a628`，等于前轮收据；页图SHA256为`fb26470709f7b0078cf961a5534b92ca05dbeca892817f9956327bdbf2f7ad7e`，也等于收据。
- 用当前1.1.26默认single对前轮实际Word及未变源只读重算，STRUCTURE_PASS，逐字段等于原`skit-check.json`。没有依靠刷新sha恢复检查。
- 本审阅者用python-docx实际重新读取了原Word完整段落，标题、两角色、四拍与两句西语/中文均齐；这是库重开，不声称桌面GUI打开。前轮已登记的“副本编辑、保存、读回”和LibreOffice渲染仍属于前轮执行证据，不冒充本人重做。
- 本审阅者实际查看了哈希匹配的完整一页PNG：字形、标题、姓名、动作、声句和译文可读，没有可见截断、重叠、缺字或额外空页。独立小剧场外显标题正确，没有变成正剧第01集。

结论：本次核到的旧Word及一页QA证据可以复用，源未改时无须重新导出/渲染。具体绑定检查结果另存`partner-skit-reuse-probes.json`。本轮`work/skit-document-review.json`映射文件尚待主审创建，必须引用这份Word与页图的真实路径和原hash；不能仅抄passed=true。录音、成片时长、实际素材与吸睛效果仍未核。
