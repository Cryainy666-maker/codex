# 交换意见后的审查重点

主写入者方案：锁定 `.md .markdown .json .py .python .js .ts .yaml .yml .html .htm`，目录自动纳入；保持逐文件解析语义；按规范路径去重；`ref_report(..., report_path=None)` 只跳过本轮明确输出；CLI拒绝输出与显式输入重合。

同意以上方向。支持范围应以用户本轮承诺为准，不再按最初猜测缩窄 `.markdown/.htm`，也不扩展 CSV/XML/TXT。必须保留当前源测试夹具的诊断，不能为合计清零改变解析器。

当前源实证（current_source_probe.json）：正式工具目录12个支持格式文件，旧Markdown目录扫描4稳定引用、4绝对路径、1问题；现有逐文件34稳定引用、1154绝对路径、169问题。新增诊断主要在测试夹具（148+16）与实现示例（4），不代表本轮发现层解析退化；最终说明须保持这一边界。

输出保护：规范化比较要覆盖相对/绝对/大小写/符号链接；只排除当前 report_path，其他JSON报告照扫；CLI输出与显式文件root重合须在写报告前终止。当前main即使except后也写args.report，因此单纯raise不能保护输入。另向主写入者建议防 report覆盖catalog，是否纳入以其最小完整边界判断为准。

独立红测存 red_original_probe.json，旧代码10项中7项失败；冻结后使用同一 verify_candidate.py 定向复核。
