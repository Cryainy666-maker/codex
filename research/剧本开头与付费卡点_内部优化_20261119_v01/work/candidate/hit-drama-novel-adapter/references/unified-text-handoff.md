# 统一文字目标：只读专业交接 1.1

统一总控调用 `scripts/unified_text.py` 的 `validate_text(project_path, handoff_path, goal, purpose="delivery", action="execute")`；goal 为 `localization` 或 `script`。命令行：

```text
python -B skills/hit-drama-novel-adapter/scripts/unified_text.py check --project PROJECT_JSON --handoff HANDOFF_JSON --goal localization
python -B skills/hit-drama-novel-adapter/scripts/unified_text.py check --project PROJECT_JSON --handoff HANDOFF_JSON --goal script
```

返回 PASS 只说明接收记录、实际可读文件、覆盖、三方审阅记录及版本绑定的程序条件通过；返回明确 `content_review_performed_by_tool=false` 和 `user_accepted=false`。程序不理解作品、不确认人确已阅读、不认证语义、审美或用户接受。三方必须分别实际对照来源及当前输出，先各自判断再讨论；抽取依据、审阅记录和内部采用都必须真实，不能为通过填模板冒充。

文件引用均为 `{ "path": "路径", "sha256": "64位SHA256" }`，相对路径以所在 JSON 文件的目录解析。项目引用当前 workflow-intake/1，程序按 goal 调用 `require_action` 检查当次目标、授权、生产语言和本地化决定；纯文字不强索收费边界。任何来源、配置、输出、映射或范围变更，按实际影响重新阅读、审阅、内部采用，不能只更新哈希。

## Handoff

```json
{
  "protocol":"unified-text-handoff/1", "project_id":"项目ID", "goal":"localization",
  "scope":{"description":"实际范围", "episodes":["1"]},
  "production_language":"fr", "purpose":"delivery", "mode":"faithful_translation", "paywall_sensitive":false, "adopted_version":"v1",
  "intake_snapshot":{"path":"frozen-intake.json","sha256":"..."},
  "adoption_evidence":{"path":"internal-adoption.json","sha256":"..."},
  "output":{"path":"manuscript.txt","sha256":"..."},
  "mapping":{"path":"mapping.json","sha256":"..."},
  "reviews":{
    "author":{"path":"review-author.json","sha256":"..."},
    "main":{"path":"review-main.json","sha256":"..."},
    "buddy":{"path":"review-buddy.json","sha256":"..."},
    "discussion":{"path":"review-discussion.json","sha256":"..."}
  }
}
```

`scope` 与当前 intake.scope 逐项一致；production_language 等于当前 intake 的生产语言。`mode` 必须与 intake 的本地化决定相符：preserve/not_applicable 对应 `faithful_translation`，relocate 对应 `cultural_adaptation`，adapt 对应 `adaptation`；涉及剧情改编还须当前 `script` 行动授权。保真翻译在映射中逐单元一对一且顺序与声型不变；完整改编在授权范围内允许有理由的新增/删减/合并。保真度、语言自然和改编尺度由实际专业审阅判断。无需额外 Word 或小剧场。

## 真实来源与映射

`mapping.json` 是 `unified-text-map/1`，含相同 `project_id`、`goal`、`scope`、`sources`、`target_units`、`entries`。每个 sources 项为 `{source, projection, units}`：source 必须匹配 intake 中真实来源的路径和 SHA；每份 primary 及明确 `text_source=true` 的参考来源都必须覆盖。其他 reference/derived 作为背景或依据保留 intake 真实引用，不强制改写或翻译到正文；若实际被选择为正文来源，标记 text_source 并完整覆盖。projection 指向实际文本原文件或对应的真实提取稿。projection 与 source 不是同一文件时，加 `extraction_evidence` 文件引用，专业审阅实际检查提取范围及准确度。视频等不可直接提取为文本的来源必须提供真实转写/提取稿和依据；文本提取不等于视听验收。

`units` 和 `target_units` 为 `{id,start,end}` 数组，按确定的提取文本字符偏移，左闭右开，从 0 起无空洞、无重叠、无越界地覆盖全文，ID 全局唯一。支持 `.txt`/`.md` 的 UTF-8 文本、`.json` 的键排序缩进 Unicode JSON 文本，以及 `.docx` 的 Word 正文、页眉页脚、脚注尾注段落文本；DOCX 依正文优先、其他部件名排序，用换行连接段落，字符偏移以 `text_content(path)` 的真实返回值为准。文本框中的嵌套段落分开抽取，阅读顺序与版式仍需核验；图片内文字或无法提取的内容不能当作已覆盖。

每个 `entries` 项 `{id,source_units,target_units,reason}` 按实际对应列非空 ID 数组（改编时可一方为空但不能同时为空），覆盖全部来源与输出单元。`reason` 写实际取舍。保真翻译每项恰好一个 source 和一个 target，另写相同的 `source_voice` / `target_voice`（如 VO、OS、dialogue、action），映射项序与两端全文顺序一致。单元位置和引用使审阅可以回到原文，不证明语义相等。

## 内部采用与审阅

下列所有记录都包含当前 `project_id`、`goal`、`purpose`、`mode`、`paywall_sensitive`、`scope`、`output_sha256`、`mapping_sha256`、`intake_sha256`，分别等于实际当前文件 SHA 和 handoff 值；intake_sha256 取 `intake_snapshot` 不可变历史文件的 SHA。当前与历史的原始 primary/reference 来源、scope、localization（非声音任务不含 accent）必须一致；goals、authorization 及非正文 derived 可变化。实际设计收费停点或付费承接时设置并审阅绑定 `paywall_sensitive=true`，须核历史与当前 paywall；未设计该结构的手稿可设 false，后续确认卡点不撤销旧审阅；不改写旧审阅，执行动作仍核当前权限。`internal-adoption.json` 另含 `kind=internal_adoption`、`version` 等于 handoff.adopted_version、具体 `decision`、`actor`，及 `authorization` 文件引用（相对内部采用文件，必须与 intake 的真实用户授权证据为同一文件）。这不是用户验收。

作者、主模型、讨论搭档各有一份不同的审阅 JSON，分别写 `phase=author|main|buddy`、互不相同的 `reviewer`、`status=PASS`、`open_issues=[]`、含时区的实际 `created_at`、各自不同的真实 `evidence` 引用。`findings` 逐项覆盖 mapping 的每个 entry，每项写 `{mapping_id,source_units,target_units,observation}`；位置 ID 必须与当前 mapping 对应，observation 写本次具体对照和发现，不能只填通过。程序不能判断观察是否真实或充分。

讨论 JSON 写 `phase=discussion`、`status=PASS`、`open_issues=[]`、`main`/`buddy` 对应前述真实身份、`agreement=true`、实际讨论的 `observation`、不同的讨论 `evidence`，以及 `main_initial`/`buddy_initial` 文件引用，指向各自原始独立审阅。讨论的含时区 `created_at` 须晚于三份审阅；时间字段及引用只核记录顺序，不能证明真实独立讨论。存在必改项则修复当前稿和受影响范围后再重审。

`purpose=prerequisite` 用于已授权的内部前置：preserve 的保真翻译或 relocate 的文化适配用 goal=localization 并核 localize 授权；adapt 的完整剧情改编用 goal=script 并核 script 授权；原片来源在 analysis-only 放行后，可用 goal=script 制作必需父稿，模式仍受 preserve/relocate/adapt 决定和 script 授权约束。该目标无需在用户所选交付终点中，不能当用户验收或剧本交付。调用时加 `--purpose prerequisite`，handoff、内部采用和各审阅记录均绑定此 purpose。

`--action analyze` 只读复验已存在前置或交付的真实版本、来源与审阅，不重索创作授权，也不授权修改；首次创作及内部采用走默认 execute，按实际动作核授权。

`paywall_sensitive` 必须根据当前作品真实设计如实填写，并由内部采用和全部审阅共同绑定；程序不判断文章是否实际设计收费结构。资产/提示词实际创作始终核当前卡点，声音另核当前 accent 与音色设计。
