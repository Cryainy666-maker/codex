# 统一工作流：采用剧本保真提取 1.1

TXT、Markdown 或 DOCX 采用剧本可经真实审阅后整理成提示词/资产专业接口的 `episodes/scenes/beats` JSON。此操作只整理，不能翻译、改写、增删剧情或改变声型；三方实际逐处比对原文、目标、说话者和完整范围。仅登记 derived、文件存在、程序通过或合成记录都不证明保真或用户验收。

```text
python -B skills/hit-drama-novel-adapter/scripts/unified_text.py extract --project PROJECT --handoff HANDOFF --action prompt
python -B skills/hit-drama-novel-adapter/scripts/unified_text.py extract --project PROJECT --handoff HANDOFF --action asset_plan
python -B skills/hit-drama-novel-adapter/scripts/unified_text.py extract --project PROJECT --handoff HANDOFF --action analyze
```

Python 为 `validate_extraction(project_path, handoff_path, action)`。`project` 只要求当前项目 ID 与 workflow-intake 引用，可为总控或专业项目；文件路径以相应 JSON 所在目录解析。`prompt`/`asset_plan` 验实际行动授权与卡点；`analyze` 仅复验已存在成果，保留原手稿、范围、真实三方审阅和来源等检查，不授权创建或修改。成功返回 `status=PASS`、`operation=extract`、`output_path`、`output_sha256`、实际校验 action 与原 `extraction_action`、`content_review_performed_by_tool=false`、`user_accepted=false`。调用方须将 output 实际路径/SHA 与所采用的专业 script 精确比对。intake 的 sources 必须以 derived 引用相同规范稿；所有 primary 与标为 text_source 的来源有逐字覆盖，其他 reference 仍作为依据引用。

只允许 intake 的 source_kind=script、localization.mode=preserve 或 not_applicable，手稿 `source_language` 必须等于当前 `production_language`。迁移地域/改编走已授权对应创作，不用提取绕过。TXT/MD 用 UTF-8；DOCX 逐段提取正文、页眉页脚、脚注尾注，文本框内段落独立抽出。图片内文字、排版阅读顺序及无法提取内容由人工真实核；不能伪称程序已识别。字符位置由 `text_content(path)` 返回文本的 Unicode 字符偏移确定。

## handoff 和映射

文件引用 `{path,sha256}` 相对所在 JSON 解析。`handoff.json` 为：

```json
{
 "protocol":"unified-extraction-handoff/1", "project_id":"项目ID", "scope":{"description":"真实范围"},
 "action":"prompt", "source_language":"fr", "production_language":"fr", "adopted_version":"v1",
 "intake_snapshot":{"path":"frozen-intake.json","sha256":"..."},
 "output":{"path":"script.json","sha256":"..."}, "mapping":{"path":"mapping.json","sha256":"..."},
 "adoption_evidence":{"path":"adoption.json","sha256":"..."},
 "reviews":{"author":{"path":"author.json","sha256":"..."},"main":{"path":"main.json","sha256":"..."},"buddy":{"path":"buddy.json","sha256":"..."},"discussion":{"path":"discussion.json","sha256":"..."}}
}
```

`mapping.json` 的 `protocol=unified-extraction-map/1`，含相同 project_id/scope/action、`sources`、`target_units`、`entries`。`sources` 每项包括真实 intake `source` 文件引用、实际提取 `projection` 引用与按顺序完全覆盖投影文字的 `units`：每项 `{id,start,end,role}`，从 0 起左闭右开、连续无重叠；role 为 content、marker、layout。layout 只能是空白；有含义的标记必须原文对应。projection 与 source 不同文件时，另给真实 `extraction_evidence`；参考材料没有实际作正文来源时不强加到正文。

目标 JSON 使用专业技能的 episodes/scenes/beats 数据，非西语剧集须写相同 production_language，每个 beat 含真实 `type`、`speaker` 和生产语言文本（`text` 或对应语言字段）。`target_units` 每项 `{id,pointer,voice,speaker}`，pointer 是规范 JSON Pointer，如 `/episodes/0/scenes/0/beats/0/text`；voice、speaker 与实际 beat 完全一致。集标题/场景标题写 voice=heading、speaker 空串；原片中不进入制作正文的原始标记可保存在顶层 `source_annotations` 的字符串中，由对应 pointer 引用。目标的全部实际标题、场景文字、beat 正文、语气和相关语言字段均需逐项映射；不能添加未追溯的文字。

每项 `entries` 含唯一 id、`source_units`（恰好一个原文 ID）、`target_units`（原文字面内容/标记对应恰好一个目标 ID，layout 为空）和具体 `reason`。原文内容须与目标字符串逐字相同，空白分隔另作 layout；不以翻译、润色或无依据内容充提取。所有原文字单元依序且恰好出现一次、所有目标单元恰好出现一次。源中的说话者标签和声型信息须保留可追溯标记并由审阅者比对；程序比较标签与声型字段，不能独立从任意小说语义推断发声者。

## 当前采用与三方审阅

内部采用、作者/主/搭档独立审阅与随后讨论的共用字段为 `project_id`、`goal=extraction`、`purpose=prerequisite`、`mode=extract`、`paywall_sensitive=false`、handoff 的原 `action`、`scope`、`output_sha256`、`mapping_sha256`、`intake_sha256`。内部采用另有 `kind=internal_adoption`、`version`、`decision`、`actor`、指向同一真实 intake 授权依据的 `authorization`。

三份审阅各有不同 reviewer 与实际 evidence、`phase=author|main|buddy`、`status=PASS`、`open_issues=[]`、含时区 `created_at`；findings 必须逐项覆盖映射，包含 `mapping_id`、原 `source_units`、目标 `target_units` 和具体 `observation`。讨论 phase=discussion，写 main/buddy 实际身份、agreement=true、具体 observation、不同 evidence，并引用两份原始 main_initial/buddy_initial；含时区 created_at 晚于三份审阅。证据和时间仅核结构及绑定，不能证明真实阅读或独立判断。采用和审阅按当前产物与受影响来源保存；改变后重新对照，不能只刷新 SHA。intake_sha256 取独立不可变 intake_snapshot 文件；当前与历史原始来源、范围和本地化（不含音频 accent）一致时，后续卡点、accent、goals、authorization 或非正文 derived 变更可只读复验，旧审阅不重签。

仅供程序回归的合成夹具：`tests/synthetic_extraction_fixture.py` 的 `extraction_fixture(base, action='prompt'|'asset_plan', source_format='txt'|'docx', readonly=False)`；所有内容明确 SYNTHETIC，不能用于真实项目验收。
