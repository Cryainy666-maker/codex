# 搭档独立初判

范围：仅当前维护源 scripts/adaptation_workflow.py 与 opening_skit/opening_promo/delivery 相关测试；未修改技能。

1. 确认缺口：_opening_document 当前只与 delivery_contract.word_pair 比较，未遍历正剧 outputs，因此 custom 格式下短稿自有文件可与正剧 outputs 混用；现有 same() 已有 Path.samefile，可直接复用识别硬链接。
2. 确认缺口：skit_projection 对 required=false 的 opening_promo 已早退，对 opening_skit 未早退，闲置 concept、源文件、报告、页面仍进入阶段指纹。最小修复应对两个节点一致早退，保留 required 本身使重启约束可见。
3. 边界：正剧 outputs 以及当前阶段已适用的短稿自有文件应隔离；main_cast 可共享，opening_promo.main_script 为只读正剧引用可共享。比较不得预先读取/校验尚未到阶段的文件。
4. 现有测试已有三Word/四Word、必需小剧场、共享角色表、两短稿硬链接碰撞、来源漂移、阶段指纹隔离；缺 custom outputs 碰撞（包括硬链接）、停用旧小剧场指纹及重新启用和仍实际使用的主剧依赖漂移。

静态初判：上述两点可在共享函数内完成最小修复，无需改变六步/交付数量/新完整项目必需小剧场。
验证状态：已独立阅读；尚未运行冻结候选外部探针或全回归。正式业务文档和其他技能未读取、未改写。
