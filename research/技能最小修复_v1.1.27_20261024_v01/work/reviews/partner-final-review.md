# v1.1.27 搭档独立复核

结论：通过，无阻断项，无剩余分歧。主代理为唯一技能写入者；搭档只读当前维护源并写入 partner-* 审查材料。

## 初判到最终判断

- 初判独立确认 custom 格式遗漏 outputs 隔离：已修复。冻结脚本在共享 _opening_document 中按当前阶段遍历正剧 outputs，复用既有 same()/Path.samefile 判断；独立外部探针验证 skit/promo 各5类自有文件，同路径和不同路径硬链接共20项均拒绝混用。
- 初判独立确认停用旧 opening_skit 仍绑定闲置文件：已修复。共享 skit_projection 对 required 非 true 仅投影 required。外部探针验证 design/draft/delivery 指纹不受闲置创意、引用与5类独有文件变化影响，旧审查不失效；重新启用使旧审查失效并恢复文件检查。
- 主角色表和宣传主稿均为合法只读引用：外部探针验证允许共享；停用 skit 时，宣传实际主稿、正剧主角色表和主剧 outputs 变化仍改变相关指纹，未被停用逻辑掩盖。
- 初判提出避免提前解析未来交付路径：候选已采纳。外部探针以两个短稿未来路径和未来正剧 output 的 ../ 非法路径验证 draft 不报错；候选新增回归同时覆盖 word_pair 的未来交付路径与 delivery 拒绝。

## 实际证据

1. 冻结 scripts/adaptation_workflow.py SHA256：fb8f4de78e78fe60c0c5797de7b8fcdb263a04418cf410c557a40f1cde2bdf8c。探针前后相同。
2. partner-external-probe.py：独立于技能测试套件的外部断言，复用既有合成材料构造器，不复用新增回归测试断言。partner-external-probe-results.json 显示25/25 PASS；硬链接实际创建成功，未跳过。
3. partner-candidate-manifest-check.json：逐项回读 candidate-manifest.json 的43份文件，SHA256全部一致，mismatches=[]。
4. 已读主代理 two-repros-before.log：旧 custom 输出混用和停用 skit 指纹污染两个复现测试先红，共11个失败子项。
5. 已读主代理 regression-v1127.log：Ran 333 tests in 27.672s / OK。搭档未重复运行完整套件；新增18项与原315项的完整回归成功由该实际日志支持。
6. 已读实际 candidate-diff.txt：仅5个文件变更，即共享工作流脚本、v1.1.27新增回归、程序合同、版本模板和 SKILL 元数据。实际文件哈希与冻结树一致。

## 流程与范围保持

SKILL 的六步正文未变；默认三份Word、明确请求再加宣传稿第四份未变。initializer、describe、SKILL 元数据及项目模板为1.1.27；新完整项目禁删/禁用小剧场的判断仍兼容1.1.25、1.1.26并加入1.1.27。未修改 check_word_pair.py、正剧业务Word、其他制作技能或提示词技能；未打包。

## 限制与非本次问题

探针和完整回归均为合成结构/文件行为验证，不代表实际Word视觉验收、媒体效果或用户内容验收。未重跑全套，也未进行生产项目写入。

既有非法 word_pair 路径在全局检查可返回 FILE_INVALID 或 MALFORMED_PROJECT，新增测试接受两种现有合法拒绝结果；候选没有改动该异常处理路径，不影响本次两项修复结论。

运行环境的 python 命令未在PATH中，改用已有 D盘 windows-mcp venv Python 成功执行，未安装依赖。按规则运行只读 selfcheck，记录了无关旧兼容路径为普通目录的问题；本次未修改或追查那些路径。
