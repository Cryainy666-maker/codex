# MASTER独立初判（修改前）

范围：独立release 1.2.0总控及使用入口；不改安装区、旧包、COMPAT，不启动实际制作。

1. 总控旧基线是1.1.0，提示词r6引用在SKILL.md和stages.md；应切到实际冻结1.6.7-a revision10，交付语义同步为按原稿顺序纵排完整双语话轮/动作的小剧本，展开逐句对应。
2. 当前已安装drama-asset-workflow/SKILL.md实读metadata.version=2.5.2。继续按安装入口只读调用，不复制旧资产包，不扩大生图授权。
3. pipeline doctor现有逻辑只识别1.6.7-a子串和依赖可读，返回不含实际资产版本与提示词revision。最小改动读取这两个SKILL的metadata并报告；缺失元数据返回null，不能把预期版本冒充实测。不改变READY的工具/路径语义，不代替内容质量。
4. 保留五阶段整批验收、analysis/script已接受父映射、source_transfer/redesign全部既有校验。无需改stage/manifest结构或新增审批。
5. execution.md示例把source_map写成.csv，与JSON接口不符，改source_map.json。
6. 验证：现有master unittest；新增一项doctor真实元数据与缺失场景断言；skill结构校验和实际doctor；证据仅说明结构/逻辑，不宣称剧本、生图、媒体或用户验收。

写入者：sync_r10_master；root是COMPAT唯一写入者。先将本初判交主控交换讨论后实施。
