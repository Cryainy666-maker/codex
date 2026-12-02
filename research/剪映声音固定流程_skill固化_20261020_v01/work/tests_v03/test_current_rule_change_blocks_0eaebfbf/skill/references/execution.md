# 固定执行接口

本机技能实体：`C:/example/workspace/短剧/02_技能/02_自建执行技能/jy-sound-workflow`。
Python：`C:/Users/your-name/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe`。
唯一执行脚本：技能目录中的 `scripts/sound_workflow.py`。下文用 `python` 和 `sound_workflow.py` 简写，实际使用绝对路径。

本地编译器及其真实SHA、已兼容规则集合登记在 `compatibility.json`。不要在每个任务里重新拼装编译器。换电脑时应重新核依赖与规则位置、在隔离环境复验并发布兼容版本，不能直接复制旧runtime中的本机路径假称可用。当前编译器的完整字段示例和runtime示例在兼容配置所指的程序目录 `examples/`、`runtime.example.json`；属于必要且已安装的依赖。

## 输入由执行者整理

用户提供任务与素材，执行者负责查文件、情绪分析和填记录，不把以下JSON交给用户手填。`path/sha256`是实际文件全部字节SHA，不用文件名代替身份。

`context.json` 示例结构（示例值必须替换为当前任务事实）：

```json
{
  "kind": "sound_workflow_context",
  "project_id": "实际draft_id",
  "scope_episodes": [10],
  "authorized_actions": ["prepare", "commit", "recover"],
  "user_request": {"path": "D:/当前任务/work/用户直接要求.txt", "sha256": "实际SHA256"},
  "scene_review": {"path": "D:/当前任务/work/声画分析.json", "sha256": "实际SHA256"}
}
```

`scene_review`本体：

```json
{
  "kind": "scene_sound_review",
  "project_id": "实际draft_id",
  "episodes": [{
    "episode": 10,
    "timeline_id": "实际GUID",
    "method": "实际采用的画面/对白/原片审查方法、时段和未验范围",
    "sources": [{"path": "D:/本集实际视频或审查资料", "sha256": "实际SHA256"}]
  }]
}
```

`sources`可以是原视频、真实抽帧记录、对白、当前时间线冻结或具体分析资料；记录清楚用途。程序验证这些文件及绑定是否存在和未变，不认证它们足够理解剧情。`authorized_actions`照用户实际授权填写，不能为了命令能运行就添加。当前没有写入授权只填prepare；提交时继续沿用或补充真实授权，变更context则用新run重新准备，不篡改旧冻结。

编译器的 `plan.json` 沿用已有schema：项目身份、实际GUID与全部镜像、完整源录音SHA、当前requirements、逐处声音决定、真实picture_cuts、emotion_segments、sound_tasks及交接。requirements.rule_sources必须包含配置中的全部兼容规则，额外项目规则仍按其真实身份和SHA添加。BGM选择分支与资格采用原编译器examples，禁止用例子伪造用户选定/申请。

## 命令顺序

```text
python sound_workflow.py doctor --runtime D:/本机已核/runtime.json
python sound_workflow.py prepare --plan D:/任务/work/plan.json --runtime D:/本机已核/runtime.json --context D:/任务/work/context.json --run D:/任务/work/batch01
```

prepare在原草稿外生成候选和 `workflow_state.json`。第一遍检查核当前规则、真实方案与候选，重开实际结果；按R21完成本轮其他检查记录。`TRIAL_MEDIA_PENDING`可能退出码0，表示可交授权试剪的技术候选，不能说正式听审完成。

提交前执行者生成 `candidate_review.json`：

```json
{
  "kind": "sound_candidate_review",
  "binding": "prepared.json中的实际binding",
  "project_id": "实际draft_id",
  "structural_result": "accepted",
  "editor_state": "saved_home",
  "editor_state_reference": {"path": "D:/任务/work/用户已保存回首页的直接回复.txt", "sha256": "实际SHA256"},
  "candidate_review_reference": {"path": "D:/任务/work/本次实际候选复核.json", "sha256": "实际SHA256"}
}
```

editor_state也可为`closed`（真实关闭依据）或`isolated_test`（仅实际隔离试验）。程序不替用户确认状态，不依据进程仍在就断定编辑页未退出，也不自行写“用户已确认”。复核资料中照实写已核及未核项，单独标听感；结构accepted不等于媒体accepted。

```text
python sound_workflow.py commit --run D:/任务/work/batch01 --review D:/任务/work/candidate_review.json
python sound_workflow.py verify --run D:/任务/work/batch01
python sound_workflow.py status --run D:/任务/work/batch01
```

commit自动做真实回读，第二条可用于中断后单独补核。只有`SAVED_NATIVE_PASS_MEDIA_REVIEW_PENDING`支持“已保存并原生回读一致”；它仍不证明听审或GUI调音。`COMMITTED_VERIFICATION_BLOCKED`表示写入可能已经完成、回读受阻，应查真实事务，不能声称“没有写”或盲目再叠一批。

STAGED提交前，固定入口将本次review、原始状态/复核引用、context与技能身份一并冻结到事务inputs，提交期间变更会触发条件回退；提交完成后再查原引用，不重新取新hash冒充原依据。已COMMITTED重试不回填新review。报告的`write_attempted`与`self_writes_rolled_back`分别说明曾尝试写入及自身内容是否已撤回，不把历史written列表当作当前仍有自写结果。

无外部变动时相同run重试是noop；任意计划/素材/依赖/规则/技能变化需要新准备。外部保存冲突先保留当前版本，不能自动把旧候选盖回去。不要直接调用旧CLI绕过固定入口。

## 失败与恢复

```text
python sound_workflow.py recover --run D:/任务/work/batch01
```

仅用于已获授权恢复的本工具事务。它检查冻结身份与原备份，不重新跑今天的创作政策；只撤回仍等于本批写入内容的路径。`ROLLBACK_CONFLICT`退出码2，保留外部修改；`ROLLED_BACK`仍要看`full_baseline_restored`，不把保留外部新文件当清理失败。

正式任务的读取计划、独立讨论与每流程两遍/通用终查仍接当前R21。此脚本不是通用工作流门禁的替代品，更不证明真实用户授权；执行者须能回查来源。
