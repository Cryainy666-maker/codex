# 统一总控原片交接：只读接口 1.1

统一路线由小说直出视频总控单独管理项目与所选终点；本模块不初始化复刻总控、不建 adaptation-pipeline.json/锁、不写用户答复，也不调用旧 accept。`parents` 只验当前双父和内部证据的字节与结构，`check` 还要求当前 workflow-intake 的 prompt 授权、卡点与本地化，并调用随包提示词原生复刻检查。脚本不阅读/观看/听取材料，不能证明授权原话身份、审阅真实性、语义、完整声句听感或质量：执行者实际核对并保存证据，缺失即阻断。

```text
python -B skills/drama-remake-adaptation-pipeline/scripts/unified_remake.py parents --project-id PROJECT_ID --prompt-map PATH --adoption PATH
python -B skills/drama-remake-adaptation-pipeline/scripts/unified_remake.py check --project PROJECT_JSON --batch BATCH_JSON --adoption PATH
```

Python 接口 `validate_parents(project_id, prompt_map_path, adoption_path)`、`validate_handoff(project_path, batch_path, adoption_path)`；成功返回 `status=PASS`、核验范围及 `content_review_performed=false`，错误为 ValueError。CLI 阻断时输出 BLOCKED 并返回 1；不产生项目状态或结果文件。

`adoption` 为项目内真实内部采用记录，字段：

```json
{
  "protocol": "remake-internal-adoption/1",
  "project_id": "当前项目ID",
  "scope": "授权范围内实际采用范围",
  "authorization": {"path":"真实授权原话文件", "sha256":"实际SHA256"},
  "decision": {"path":"真实内部采用记录", "sha256":"实际SHA256"},
  "stages": {
    "analysis": {"source_map":{"path":"分析当前表", "sha256":"实际SHA256"}, "review":{"path":"分析专业审查", "sha256":"实际SHA256"}},
    "script": {"source_map":{"path":"剧本当前表", "sha256":"实际SHA256"}, "review":{"path":"剧本专业审查", "sha256":"实际SHA256"}}
  }
}
```

所有相对路径基于 adoption 文件目录。两份 review 为真实审查记录：`project_id`、对应 `stage`、对应父表 `subject_sha256`、`status=PASS`、`reviewer`、实质 `observation`、`open_issues=[]`、`evidence={path,sha256}`（相对 review 文件目录）。文件和哈希不认证审阅真伪。受影响内容或依据变化，真实复核后生成新记录，不能只更新 SHA。

提示词 project 的 `remake.source_map` 指向 `remake-source-map/1` 当前提示词映射；`parent_maps` 同时使用 `role=source_map` 指向 analysis、script 两个在 adoption 记录中的相同路径和版本。两张父表同项目、协议与对应 stage；script 保留来源事件到当前稿 unit 血缘，提示词原生检查保留事件去向、源镜顺序和覆盖、单元和发声身份。analysis 的每个 `source_shots[].video` 必须匹配当前 intake 声明的真实来源文件及 SHA；source_kind=video 时，全部 primary 原视频必须有源镜去向。实际范围、完整句语义及是否真实观察，由专业审查核。

旧独立复刻总控包装仍须旧流程的真实用户整批 accepted，再复用相同父表纯检查；内部采用记录不等同用户验收。独立路径所需可选宿主专业技能缺失时如实阻断，不能回退旧私有路径。统一成果由对应专业入口实际验收，默认不附带 BGM、小剧场或额外 Word。
