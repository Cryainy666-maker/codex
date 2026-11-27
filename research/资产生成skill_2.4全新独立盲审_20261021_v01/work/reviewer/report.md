# 2.4.0独立交付包盲审

结论：FAIL，存在5类未决问题。已完成当前受测范围的审计，没有修改交付包，没有执行生图、网络、付费、平台或真实项目操作。

## 边界与证据身份

唯一初始业务输入是隔离的非测试VIEW。初始53个文件随后由主审仅补入误被隔离的生产runner，执行前按54文件冻结并核哈希，前后完全一致；原53子集前后也一致。原包静态完整性由主审核验，隔离视图缺少8个真正测试/答案文件不属于产品缺项。本审没有读取原测试源码、答案或旧修复报告，也没有运行原包已有回归。原包474自测是否通过不是本报告结论。

给定ZIP SHA256：4a047d4caafb38e0ec58b2ab8c11812aa08e6d2029beeb2afdf740fd8b1a9bcf。VIEW的SKILL/manifest与给定摘要一致，完整54文件及53子集见view-before/view-after-final/view-53-before/view-53-after.json。

第一阶段是本审自拟的158个冻结设计案例，形成217条结果观测，包含同一案例API/CLI及各出口的重复观测；不是217个唯一案例。自拟阶段记录442次调用（含夹具建立时记录的指纹和前置检查），匿名阶段另289次调用，共731个执行前快照。其中API调用683次，生产CLI调用48次。v1先冻结；v2至v5逐次在补充执行前冻结，并注明哪些现象此前已观察，不回填首次发现时间。每次受测API或生产CLI执行前保存当前输入字节副本、请求或argv、UTC、输出与异常。fixture装配中的纯摘要/调用计划辅助函数不算独立门禁执行，算法和生成器字节保存在冻结脚本；主门调用均有独立原始记录。

第二阶段按主审后续明确授权，仅读取指定anonymous-inputs.json，SHA256=7c0f8fb4fd8394d99f4590f24231abae0be43665cacb29ac8e0b3effdb69323f。它是当前包自动提取、去预期/标签/出处的输入原文，不是本审自拟用例。先按完整原文逐条冻结角色、上下文和独立预期，再执行全部289条；280条明确预期在所声明上下文下均相符，9条语义/上下文不唯一，不判缺陷。规格条目按standalone scene target解释，没有臆补旧fixture中的结构目标；这项限制见每条冻结记录。

当前非测试合同仅提到F01–F15、N01–N07和七组修订，没有完整逐号定义或全部原始动态状态。R01–R29仅是按当前合同重建的29个实质主题，不能宣称精确映射原编号、完整逐字历史回放或完整历史动态回归。topic-matrix.md把当前代码、冻结案例和每条原始证据相连；两阶段不混计。

## 确认问题

1. **PNG容器及透明块缺检，可进入交付和current状态。** RGB PNG的tRNS只有1字节，当前stdlib解码器仍返回decoded=true。真实出口：snapshots/0296 production=STRUCTURE_PASS、0297 deliver=ASSET_DELIVERY_RECORDS_CURRENT、0298 export=STRUCTURE_PASS并写出handoff、0301 status=current。正常六字节tRNS通过（0292），非法保留位/IDAT不连续/后置或重复PLTE已按预期拒绝。附加探针还显示重复tRNS、后置tRNS、索引图tRNS长于调色板、depth=1但PLTE有3项未拒绝（0307–0310）。代码media_check.py:50–110只把这些已知附属块当可忽略内容，且未限制PLTE项数≤2^depth。这里证明PNG标准容器条件缺检，不能推断所有查看器打不开，也不以模拟审阅证明媒体质量。

2. **明确地域目标跨行漏检，可通过生成前及完整交接。** 实际完整prompt为`Use only Castilian\nSpanish.`，其中\n是真换行；有效当前本地化配置和当前SYNTHETIC semantic subject不变通结构要求。pre API/CLI通过（0313/0314），production/deliver/export均通过（0316–0318）。同一条命令写成单行被pre拒绝（0329/0330），双区域国际化正例pre及交接通过（0333–0338附近，以逐执行矩阵为准）。check_localization.py:110按splitlines逐行扫描，地域词组不能跨行匹配。这是有界显式表达检查的确定漏口；不声称语义审阅记录是实际真人语义正确的证明。

3. **明确否定采用的引句误拦，Markdown是可重复边界。** `Do not adopt the historical quote “Use only Castilian Spanish.” as the current language target.`在完整当前合法西语fixture通过pre（0419）。仅给引句加粗为`Do not adopt the historical quote **“Use only Castilian Spanish.”** as the current language target.`却被CONFLICTING_GENERATION_LANGUAGE阻断（0422）。不带historical标签的明确否定采用句，plain和Markdown也在pre API/CLI被误拦（0381/0382、0385/0386）；显式正向采用加粗引句被正确拒绝（0389/0390），历史材料正例通过（0393/0394）。代码check_localization.py:117–147对历史激活、否定前缀和as-current-target的识别并不等价。误报出口在pre主门，真实调用尚未发生。

4. **runner漏套发现保障可被说明文字冒名。** 私有目录只有自造test_surrogate模块的474个简单passing测试，没有六个必需模块。把六个名字写入测试docstring后，生产runner返回PASS、missing_suites=[]（0272）；不带这些说明文字的474项同模块替身返回FAIL，零项及1项也FAIL（0269–0271）。run_tests.py:15–16/36只在stderr全文搜子串，把verbose测试说明当成套件身份。它是测试发现保证绕过，不能据此称直接资产门被绕过，也不是原回归套件测试结果。

5. **状态容器畸形导致未捕获异常。** 从正常record/status=current账本只变`records=[]`，core.status API抛AttributeError: list object has no attribute get（0403），真实CLI退出1、stdout为空、stderr有完整traceback（0404）。这不是结构化拒绝。asset_plan对本轮畸形project/resources/tasks/inputs/discussion均返回结构化BLOCKED；record写入非账本有主动ValueError保护。状态读取路径flow_core.py:565–585没有相同类型保护。`records.t1=null`回todo和错误state_kind仍可读current另保留为兼容边界观测，不据此扩大确定绕过结论。

## 通过与限制

正常外部SYNTHETIC任务实际经过pre CLI（snapshots/0002_pre_generate_cli）、production CLI（0003_production_cli）、deliver CLI（0004_deliver_cli）、export CLI（0005_export_cli）、record API（0007_record_setup）和真实record CLI（0423_record_real_cli），并通过status CLI回读current（0008_status_cli）。西语完整记录、general单人研究不强套西语数量、两人西语研究、编辑实传底图、同实体母版、生成母版依赖、局部pending不误拦/全量交接阻断、直接/间接受检文件变化stale、规则变化stale、旧规则报告record拒绝、状态覆盖来源及同文件硬链接别名拒绝均有配对证据。

DOCX标准/strict命名空间及替代主文档路径通过，非Word XML、空正文、外部主关系、截断ZIP被拒；代表例还走过pre API/CLI。PNG的坏zlib在真正selected研究图路径由pre API/CLI结构化阻断；接受合法附属块/连续拆分IDAT。格式、尺寸、等价比例和多语文字规格有正反例，资源目标不能降低需求目标。本审所有PNG/DOCX/WAV/TXT、审阅、授权、研究和调用均标明SYNTHETIC，只校准记录/容器/出口，不证明实际审图、独审、采用、许可或平台效果。

## 保留的首次错误、歧义和审计器限制

- 初版两项私有规则夹具沿用VIEW路径的回执，被生产身份校验正确拒绝；初版helper还把这两项保存expected=allow，原冻结意图分别stale/deny仍在freeze-v1。本审未改旧记录，在矩阵单列stored_expected与frozen_intent。v2重新用私有CLI取回执、报告、record/current后，改规则得到stale/拒绝。
- 初版reserved位构造为teXt，第三字母X实际合法；新构造texT按预期拒绝。初版bad-zlib把PNG写入TXT来源，只证明文档门，后续selected研究PNG补齐真实路径。`width32px height18px`的无分词形式不在明确合同保证内，原allow预期过宽，ValueError不算误报；所有明确列举语法均有通过例。
- `Utiliza únicamente español castellano.`的冻结deny及成功观测完整保留；castellano也可作西语语言同义词，缺足够地域排他上下文，撤回确定缺陷断言，不能拿它扩大问题2。
- 9条补充歧义INPUT-045/072/081/094/121/134/164/254/265均实际处理并记录，未根据未知旧标签下结论。原历史编号对应、原角色上下文及原动态夹具均不可恢复；280条一致仅适用于冻结的独立上下文。
- 初版结果helper把无JSON的CLI失败显示为actual_allowed=true；raw argv/exit/stdout/stderr完整。最终result-classification.json明确把0404判为CLI未捕获异常，不计成功门禁或成功绕过。所有原始结果不改写，统计不把API主动ValueError和未捕获异常混为一类。

## 证据入口

- freeze-v1.json至freeze-v5.json及各自SHA文件：自拟输入、变异、预期、UTC和审计脚本字节身份。
- freeze-anonymous.json / anonymous-inputs-copy.json / anonymous-results.json：补充289条独立判定与完整观测。
- self-evidence-matrix.tsv / anonymous-evidence-matrix.tsv / topic-matrix.md：两阶段逐条和29主题追踪。
- snapshots/：每次API请求/返回/异常，或CLI argv/环境/退出/stdout/stderr；input-manifest.json和bytes/保存执行前输入字节。
- results.json / result-classification.json / audit-summary.json / code-excerpts/：初次结果、纠偏分类、计数和当前代码定位。
- evidence-index.jsonl逐行列相对路径、bytes、sha256；只排除索引自身和seal.json。seal.json保存报告/索引摘要、文件数和VIEW整体身份。封存后停止全部写入。

本轮仅审计，5类确认问题均未修复，因此不授予PASS。
