# 小说直出资产交接（novel-direct/1）

只在 `project.settings.novel_direct_profile` 等于字符串 `1` 时启用场次和总控约束，命名规则由新任务 `settings.image_code_schema=compact/1` 单独启用；复用 drama-flow/1 的 project、resources、batch 和现有 check / export-handoff。交接新增 `producer`：skill、version、interface 和 profile；其与实际执行模型无关。所有记录均为声明和证据，不能证明程序看过图片、用户采用或真实服务调用。

## 场次、需求与素材

- `resources.asset_intake.scene_occurrences` 是来源场次盘点，不是第二套资产清单。每项含唯一 `id`、真实 `entity_id`、`location_alias`、`alias_scope`、project 已有 `source_id`、`source_locator`、`time_of_day`（day/night/dawn/dusk/unknown）、`time_basis`（explicit/inferred/unknown）及明确或推断的 `time_evidence`。同一实际空间的别名人工归到同一 entity；alias_scope 区分不同场所同名房间，不能根据名称相似自动合并。未知不以文件名猜测。空列表必须经实际盘点，程序无法从正文证明盘点完整。
- 场景 `requirements` 按所需实体与状态登记 `scene_occurrence_ids`、`time_of_day`、既有 `entity_id`、`state_id`、`source_ids` 与 `resource_ids`。每个场次恰映射一个需求，明确的时段必须对应；只建立真实需要的状态，不默认昼夜两套。精确复用写 reuse 并映射真实 import；实际文件、实体、状态、采用和来源仍按原协议核验。场次未定的状态可规划，生成和交接前须解决。
- 需求的 `producer` 为 user 或 system；人物的 `role_tier` 为 lead、major_supporting 或 other。主角和主要配角所有需要的年龄、衣装和其他状态由用户制作，尽早交人物定位与所有需图状态码；用户素材的反馈由用户修改，既有素材记 import，不允许系统生成、编辑或转为系统生成计划。系统负责其他人物、动物、场景和道具，声音交对应技能。未来需图码作为计划记在需求，`items` 仅登记真实保存图。
- 系统图原始一次加最多两次同设定定向自动返修，由总控唯一预算账统一决定；资产模块继续核当前授权、预调用回执和实际输入，不另建次数账。用户资产不由系统重生。保留真实调用与旧图，达到预算或无法继续时列未决，不冒充通过。

## 正式码与文件名

新任务统一按[图片代号与命名](image-naming.md)；总控负责检查正式码与提示词唯一清单的绑定。

## 母图、检查与交接

场景变体 requirement 的 `parent_resource_id` 必须与 `plan.inputs[].resource_id`、`plan.identity_lock_resource_ids` 一致，且为同一实体已完成视觉检查的真实母景；既有调用核验进一步检查母图真实进入相应调用。母景完成并审阅后派生，门窗、路径、楼梯、固定锚点、全景及背景几何需实际开图比较。

本 profile 不允许用 legacy 的人物/道具视觉跳审例外放行。每个交付图的 `item.novel_direct_review` 包含 `status=pass`、`observed=true`、实际 `observation`、`author`、不同的 `independent_reviewer`、`file_sha256` 和带路径及摘要的 `evidence`。对场景变体还要 `item.structure_review`：`status=pass`、`observed=true`、具体观察、当前 `parent_sha256`、`file_sha256` 和实际审阅 `evidence`。记录问题或不可判断时不能写 pass。作者先自检；总控主与同模搭档各自独立复核当前冻结版本，再讨论并按逐项条件放行。模块中的作者与独立审阅声明仅记录证据，不为每位执行者增设搭档，也不代替总控核查完整双审；人审和证据真实性由执行者负责。

`asset_plan.py check --action plan` 检查规划；`pre_generate --requirement ID` 检查具体生成前置；`deliver` 和 `asset_flow.py export-handoff --mode trial|production` 检查对应交接。程序只验证结构、关联、摘要及声明，不替人看图，也不证明源文提取完整。原 profile 和历史任务不自动套用此要求。

新创作前无论是否从总控进入，按 SKILL 的统一接收与创作前门槛核 `workflow-intake/1`；资产目标不要求九栏或声音。读取该配置的实际语言、受众和故事设定，不将西语视觉参考套给其他项目。
