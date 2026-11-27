# 独立针对性测试报告

测试输入为交换结论前冻结的唯一技能1.1.10，未读旧技能、未动Don项目、未写原技能。`independent-initial.md`先行保存独立初判，`version-fingerprint.json`保存全部当前输入SHA。两个执行脚本指纹：adaptation_workflow.py=5b95a174806a96403c3f31194341ba4baadeb970ce1e9fdbe8d8d53505a5d544；check_word_pair.py=e5117f7d4d42ee476d746a8bca10e1158994c55f9dfedf49112e15e71ad2bf91。

## 实际结果

- 隔离副本现有测试242项全部通过；日志`existing-tests.log`。
- 额外独立36条执行/状态/故障探针，程序与实际输出在`probe.py`、`probe-results.json`；另3个真实子进程编码探针在`encoding_probe.py`、`encoding-probe-results.json`。计数是探针记录数，不冒充全部都是独立单元测试。
- 新建项目通过真实CLI依次init→声明scope与analysis角色→登记真实小说/剧本文本→冻结analysis事前；缺角色/缺来源拒绝冻结，登记但未读的analysis失败；非法ID登记与init覆盖都拒绝，非法登记未修改项目/未新建备份。
- 完整合成双Word及10份合成登记可得到RECORDS_CURRENT。status/report/interview-check前后项目目录全部文件SHA相同，只读行为通过。
- 既有缺字段项目design返回LEGACY_READONLY；独立局部副本按真实范围行区间明确false例外后design返回STRUCTURE_ONLY。碰撞项目ID的批量执行失败。
- 同源双Word正例通过；额外未映射段落、缺译文、错误VO/OS、增加否定词均FAIL。未把自然西语、中文翻译准确性或旁白/收费语义假冒机器检验。

## 依赖失效实测

| 仅改变对象 | analysis | design | draft | delivery |
|---|---|---|---|---|
| stage=delivery的Word包注释重导字节 | 不变 | 不变 | 不变 | 变化 |
| stage=draft正文措辞字节 | 不变 | 不变 | 变化 | 变化 |
| 重开/渲染记录文件 | 不变 | 不变 | 不变 | 变化 |
| 人物原答文件字节 | 不变 | 变化 | 变化 | 变化 |
| 当前hit_script来源文件字节 | 变化 | 变化 | 变化 | 变化 |

5个变更项目的正式delivery均退出1/FAIL。以上为各阶段指纹变化实测，并非推断要重读整个项目；未更改登记SHA伪装审阅。

## 确认编码漏洞（交换后独立复现）

相同的合法双Word与Unicode文件路径`outputs/producción_😱.docx`，真实Word CLI子进程在PYTHONIOENCODING=utf-8时退出0；ascii及gbk时退出2/stdout FAIL。然而这3次各自新建的保存报告都为STRUCTURE_PASS。原因是CLI打印Unicode报告受宿主编码影响，异常被作为校验失败包裹；程序完成与命令报告不一致。确认主代理所提仅CLI入口stdout/stderr重配置UTF8并添加成功/失败子进程回归是最小充分修复，不需要改库接口或业务条件。

## 状态诊断缺陷（独立发现，供修复判断）

最小复现已保留`cases/malformed-review/project.json`：从有效10审阅项目仅将第一份审阅JSON内容改成合法JSON数组`[]`，原登记SHA保持不动。`check --stage delivery`会正确失败；但`status`退出2，仅输出`{"status":"ERROR","error":"'list' object has no attribute 'get'"}`，全部5阶段和其余9份审阅状态丢失。

合同承诺status总是输出逐阶段/逐审阅，且退出0仅表示状态读取完成；建议把坏审阅顶层类型作为单条REVIEW_FILE诊断，以有效JSON格式返回该条无效状态并保留其他条目。即使将其按文件输入错误退出2，也应保留可得到的阶段/其他审阅信息；这不是内容放行绕过。执行证据位于probe-results.json的malformed-review-status。

## 未计入漏洞与未验证边界

对无效OOXML在w:t后添加裸XML尾文本，pair仍STRUCTURE_PASS；这不证明文本会在Word显示，当前合同明确不是完整schema验证，故不升级为已确认正文漏洞，也不建议为此扩大机器语义合同。

所有来源、问答、审阅、DOCX与1像素页面占位均为明确标记的合成程序夹具。未实际看听原片、未开MSWord、未真实渲染逐页检查、未判断市场表现或用户验收。记录通过不等于这些效果通过。未调用网络、未生成更新包。
