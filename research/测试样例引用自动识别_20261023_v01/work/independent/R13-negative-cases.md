# R13 冻结候选定向反例清单

以下预期针对“扫描外层源码”，不是执行该源码。只对静态可证明数据边豁免。

1. `self.assertTrue(publish_config('[[LIVE_ASSERT]]'))`：保留未知 ID；assert 祖先不能吞掉未知业务实参。
2. `value='[[MIXED]]'; self.body(value); publish_config(value)`：保留原 literal，双用途不能当纯样例。
3. `value='[[MIXED_ATTR]]'; self.body(value); runtime.rule=value`：保留原 literal，逃逸到实际配置属性。
4. `self.body=publish_config; self.body('[[LIVE_REBOUND]]')`：保留；若不能证明绑定未变则不认 helper。
5. `self.source=Path('D:/real/config.md'); self.source.write_text('[[LIVE_DEST]]')`：保留；测试方法不使固定真实目标成为临时目标。
6. `self.source=self.root/'D:/real/config.md'; self.source.write_text('[[LIVE_ABSOLUTE_RHS]]')`：保留；绝对 RHS 不再继承临时根。
7. `def test_x():\n def render_prompt():\n  return '[[LIVE_RENDER]]'`：保留；最近普通函数边界。
8. `def mock_renderer(): return '[[LIVE_MOCK]]'`：保留；名字不能证明样例。
9. `def test_x():\n """[[LIVE_DOC]]"""\n self.body('[[FIXTURE]]')`：仅保留 docstring token。
10. 同行 `self.body('[[FIXTURE]]'); rule='[[LIVE_SAME_LINE]]'`：仅豁免精确 literal 区间，不能按行 mask。
11. `self.body(f'[[{unknown}]]')`：不能把 JoinedStr 内 Constant 范围误判普通纯字面量；保守检查可见候选。
12. 非法 AST 中 `self.body('[[LIVE_INVALID]]')`：保留。
13. 同一临时测试源字符串含 `# real [[NESTED]]`：外层作为已证测试输入可豁免；生成后的内层文本 `# real [[NESTED]]` 仍须报错。
14. `self.body` 只有名字、未在当前测试类或可解析基类源码证明其临时写入/扫描用途：保留。
15. 中文先缀与 CRLF 混合同行 fixture/live：按 UTF-8 AST byte 列转字符 offset 后分别处理，不能吞掉紧邻 token。

冻结前不运行被扫测试源；冻结后可导入审计器运行这些纯文本探针，输入源码仅 ast.parse、不执行。
