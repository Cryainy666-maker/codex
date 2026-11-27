# R13 独立初判（未读取 root 初判）

时间：2026-10-23。按 ponytail full 只读四份当前源；本文件为首次独立意见，生产改动由 root 执行。

## 结论

最小安全修复是增加一个供 refs 使用的 AST 测试数据区间识别器，在 resolve_refs 候选收集处只排除有测试数据用途证据的 literal 原区间；不能复用 wiki_occurrences 的全 Python 非 docstring 字符串遮罩，也不能直接复用 format_surface 的整 test 函数字符串遮罩。

## 实际误报来源

- test_rule_reader.py:304-393 直接 resolve_refs 输入及预期断言包含 unknown、history、坏锚点、中文非法 ID，以及故意损坏或不闭合 JSON。这些错误是被测内容；扫描外层测试源码时应分类为样例，实际调用 resolve_refs 时仍须产生错误。
- :428-536 同类内容放入 cases/list/tuple、for 循环、JSON 序列化、字符串拼接，包含 JS/YAML/HTML、转义括号。识别器只支持 call 的直接常量会漏掉真实样例来源。
- :539-568 的 samples 字典通过循环 write_text 落在临时目录，然后 ref_report 批扫。外层样例分类不应改变生成后文件的扫描结果。
- :710-714 的 self.clean 位于 unittest.TestCase.setUp；:729-753 在测试中 replace 注入坏锚点或历史 ID。不能把 setUp 缺省认作普通生产函数而留下基础夹具误报。
- :1108-1115 的 script.write_text 包含“# explicit rule reference [[R99]]”。该字符串在外层是脚本测试内容；生成后的 tool.py 中真正注释必须报错。
- test_reference_audit.py:141-149 self.body 直接写入未知中文页/未知 ID；:425-451 self.python_source 中内嵌 docstring/注释，证明两层源码语义必须区分。外层传入的字符串是测试输入，内层被测源码的 docstring 和真实注释仍要扫描。

## 窄规则建议

1. 不以文件名 test_、路径 fixture、函数名 mock 单独证明测试数据；至少要求 AST 可解析，最近函数边界是实际 test_/selftest 或 unittest.TestCase 生命周期，且 literal 流向断言、被测审计输入、已核实的测试夹具构造/临时写入。项目目前已经有 unittest 类、self.body/self.python_source、write_text 等数据边。
2. 可以先以本地同作用域 def-use 复用 AST：直接 sink 参数中的字符串、赋给局部值后经拼接/容器/循环传入 sink 的字符串，以及 self.clean 这类测试生命周期夹具；不要做跨过程执行推断。遇到无法证明的数据流，保守保留诊断。
3. 最近函数边界不可跨越：test_ 内嵌 render_prompt 的 return 字符串仍是生产/未知用途，保持检查；同一测试函数中用于实际配置的 RULE_TEMPLATE、CURRENT_REFERENCE、module attribute 写入不能因邻近 fixture 输入一并消失。
4. module/class/function docstring、真实注释、模块级普通常量、普通 render/mock_renderer/fixture_builder 字符串、运行路径配置均保留。不要把测试类和测试文件整体抹掉。
5. 保持 resolve_refs 的公开二元组返回、错误码、raw offset 与原始文本不变；只用区间过滤候选，不改 array/JSON 严格解析，不改变 ref_report 的 11 后缀、显式文件和报告输出排除逻辑。
6. 原始候选和 decoded_strings 扩展候选必须用同一区间过滤，否则 \u 转义样例在第二条候选支路回流；fixture 内部代码仍作为数据，不能对字符串内容二次 AST 推断成真实函数边界。

## 必要反例与证据

- 源码同一 test 函数：self.body('[[bad_fixture]]') 应不报；CURRENT_TEMPLATE='[[bad_live]]' 或写入实际全局配置的内容仍报。
- 测试类 setUp 基础夹具、test_ 的 cases 容器经循环、expected/assert 常量应分类；module/class/test docstring 和真实注释中的相同 token 仍报。
- test_ 嵌套普通 render 返回值、普通 mock_named 函数、仅文件名 test_x.py 的模块普通常量均报；非法 AST 不豁免。
- [[unknown]]、history ID、坏锚点、中文 malformed 四类真实错误在 .py 字符串及 .python 扩展都保留，目录与显式文件报告一致。
- 真正二维数组、数字 ID 字符串、JSON unicode 转义、中文 UTF-8 AST 列偏移、CRLF、相邻真实引用、重复 roots 与输出报告排除不退化。
- 两份真实测试源码做修改前红/修改后绿；在复制源码末尾添加真实坏注释/模块常量后仍红，排除靠全文件跳过取得绿。

本轮未执行被扫源码，未运行 suite，未改生产、registry 或 allowlist。后续只对冻结候选做定向审查与独立反例，完整 suite 由 root 负责。
