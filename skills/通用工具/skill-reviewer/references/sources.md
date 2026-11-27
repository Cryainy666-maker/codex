# 来源与许可

本技能的中文说明、检查顺序和交付方式为本项目独立编写。下列项目用于对照设计思路，不是运行依赖；不自动加载或安装它们。制作版本：2026-10-23。

## 对照来源

### b1rdmania / claude-skill-auditor

- 固定提交：`a9a2679c680870d9f77663fa3dc4f77d893f9b76`。
- 目录：[插件版 skill-auditor](https://github.com/b1rdmania/claude-skill-auditor/tree/a9a2679c680870d9f77663fa3dc4f77d893f9b76/plugins/skill-auditor)。
- 对照范围：流程可执行性、重复、过度设计、无效内容、依赖与证据的检查角度。
- 该提交的已检查材料中未找到明确复用许可。原始材料仅保留在项目下载目录，不随本技能安装或打包；没有复制其英文正文或评分模板。

### softaworks / agent-toolkit / skill-judge

- 固定提交：`3027f20f3181758385a1bb8c022d4041dfb4de84`。
- 目录：[skill-judge](https://github.com/softaworks/agent-toolkit/tree/3027f20f3181758385a1bb8c022d4041dfb4de84/skills/skill-judge)。
- 对照范围：信息是否影响决策、按需加载，以及约束强度是否符合任务风险。
- 许可：MIT；保留原始许可于 [MIT 许可](../licenses/softaworks-MIT.txt)，作者署名以许可文件为准。
- 本技能自行编写适用检查项，不采用其 120 分评分、知识比例门槛或强制禁止事项清单。

### anthropics / skills / skill-creator

- 固定提交：`dbd4588f9e1033efb41dad4bef2f7947c8993d44`。
- 目录：[skill-creator](https://github.com/anthropics/skills/tree/dbd4588f9e1033efb41dad4bef2f7947c8993d44/skills/skill-creator)。
- 对照范围：真实任务验证、可观察验收条件，以及条件一致的修改前后比较。
- 许可：Apache License 2.0；保留原始许可于 [Apache 2.0 许可](../licenses/anthropic-Apache-2.0.txt)，Copyright 2026 Anthropic, PBC.
- 本技能独立编写按需验证指引；未捆绑其运行器、评分器、网页评阅器或自动迭代脚本。

## 本地制作工具

创建格式、界面配置与基础校验采用当前本机 `skill-creator`；原始参考通过当前本机 `skill-installer` 获取。二者仅在制作时使用，不要求使用者安装额外工具来阅读或执行本技能的静态审查。

## 文件证据

完整原始文件、下载 URL、固定提交、Git blob 值及 SHA-256 记录在随交付提供的 `source-manifest.json`；它是项目来源证据，不参与技能运行。后续更新上游参考时重新固定版本并更新该记录，不能仅改版本文字。
