# 独立单项原创设计的接收示例

没有整部剧本也可接单项设计：先实际读取用户给出的设计说明及当前决定，把原文保存为来源。`source_kind: existing` 可以表示已有的用户设计说明原文，不表示已有成品，也不新增来源类型。范围、目标和本地化配置按真实要求登记：语言、受众、故事地区与时代、保留或调整的决定需有依据，不由语言推断地区。用户没有明确决定时，先解决影响本次创作的未决项。

来源完整核查与付费边界按 SKILL 的统一接收执行。`paywall.status: not_applicable` 只在用户真实明确本次无付费边界时使用，引用其决定；未找到不等于不适用，不因单项设计自动填此值。`asset_plan` 只涵盖已授权的设计、图提示词和计划；生成或编辑须有真实 `image` 授权及相应检查，记录本身不赋权。不要把示例中的假设当作实际用户决定。

以下是**虚构测试**：把下一段原文以 UTF-8 无 BOM、无末尾换行保存为同目录 `假设用户说明.txt`；再把 JSON 保存为 `假设接收记录.json`。同一原文在此假设中同时包含设计需求、本地化、无付费边界与纯方案授权，真实任务须引用实际证据并计算其 SHA-256，不能照抄哈希。

```text
假设案例：设计一位原创成年角色，仅出文字方案，不生成或编辑图片。面向中文读者，中文输出，故事设定为虚构国度、当代；保留该设定。本次独立设计无付费边界。
```

```json
{
  "authorization": {
    "evidence": {
      "sha256": "b14c878728a869be71aaba0e900d50f97da24d76875a5351a27e0248e1b82da0",
      "path": "假设用户说明.txt"
    },
    "actions": [
      "asset_plan"
    ]
  },
  "source_kind": "existing",
  "scope": {
    "description": "假设：一位原创成年角色的文字方案"
  },
  "paywall": {
    "status": "not_applicable",
    "decision": {
      "sha256": "b14c878728a869be71aaba0e900d50f97da24d76875a5351a27e0248e1b82da0",
      "path": "假设用户说明.txt"
    },
    "basis": "user"
  },
  "project_id": "synthetic-single-design",
  "sources": [
    {
      "role": "primary",
      "path": "假设用户说明.txt",
      "sha256": "b14c878728a869be71aaba0e900d50f97da24d76875a5351a27e0248e1b82da0"
    }
  ],
  "localization": {
    "target_readers": [
      "中文读者"
    ],
    "mode": "preserve",
    "setting": {
      "country": "虚构国度",
      "period": "当代"
    },
    "decision": {
      "sha256": "b14c878728a869be71aaba0e900d50f97da24d76875a5351a27e0248e1b82da0",
      "path": "假设用户说明.txt"
    },
    "production_language": "zh"
  },
  "goals": [
    "assets"
  ],
  "protocol": "workflow-intake/1"
}
```

在本技能目录执行（`/测试目录` 换为上述两个文件所在目录）：

```text
python scripts/workflow_intake.py --record /测试目录/假设接收记录.json --action asset_plan
python scripts/workflow_intake.py --record /测试目录/假设接收记录.json --action image
```

第一条应为 `READY`，第二条应为 `BLOCKED`，原因是 `AUTHORIZATION_ACTION_REQUIRED:image`。接收器核记录、引用与权限声明，不证明已读懂原文、用户身份或设计质量。真实来源变更须重新核实，不能只改哈希掩盖变更。

需要正式图片命名时，独立资产先为本次实体/状态建立 `code_design.bindings` 并登记对应资源与正式码，按[图片命名](image-naming.md)填写计划；提示词接续时继承该绑定，逐镜视频稿在对应提示词阶段编写。无实图不创建图片实物项；用户原图及既有项目代号按原事实保留。含场景时仍按[统一场景昼夜判断](script-intake.md#统一场景昼夜判断默认)执行。
