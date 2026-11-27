---
name: dreama
version: 1.0.4
description: 通过 Dreama 命令调用剧梦 HTTP API。用户要查询剧梦项目、剧集、分镜、素材库，新增或修改角色/场景/道具，设置主形象，写入视频提示词（先按项目 promptMode 分流：剧本/自由用 drama，解说漫用 comic，并引入角色音色），预估积分，发起图片/视频生成或查询任务状态时使用。
---

<!-- portable-workflow-rules -->
用于小说直出视频总控项目时，先读[共享核心规则](../novel-video-workflow-setup/references/core.md)，按[检查与证据](../novel-video-workflow-setup/references/checks.md)及[更新衔接](../novel-video-workflow-setup/references/update.md)接续；独立使用仍遵守本技能自身范围。专业脚本经工作流配置入口调用，固定路径、作者个人规则库和废案不作运行依赖。
<!-- /portable-workflow-rules -->

# Dreama

小说视频项目使用配置的 `tools.dreama`，未配置时从 PATH 查找 `Dreama`。执行前确认该真实程序可用并查版本；仅有技能文档不代表 CLI 已安装。下文 `Dreama` 代表实际解析到的程序，本技能不会自动读取项目配置。

用 `Dreama` 调用剧梦已有 HTTP API。先 `Dreama version` 或 `Dreama config show` 确认当前连的是哪套环境。不要编造项目、剧集、分镜 ID。

## 登录与探活

```text
Dreama login --token <cli-token>
Dreama auth status
Dreama ping
```

认证头是 `Authorization: <cli-token>`，不加 Bearer。不要把 token 写进回复或日志。Token 在剧梦网页生成，不使用网页 JWT。

## 输出

默认是裁剪后的 agent JSON，不是完整剧梦信封：

```json
{"ok": true, "retryable": false, "code": "0", "traceId": "...", "result": {}}
```

失败时：

```json
{"ok": false, "action": "retry|login|fix_params|abort|confirm", "retryable": true, "code": "500", "message": "...", "traceId": "..."}
```

| action | 含义 |
| --- | --- |
| `retry` | 网络或 5xx，可重试 |
| `login` | 未登录或 token 失效 |
| `fix_params` | 改参数后再试 |
| `abort` | 不要重试猜测 |
| `confirm` | 写操作待用户确认，确认后加 `--yes` |

`--raw` 才输出完整剧梦信封。不要把 `extraJson`、剧本 `content` 等大字段读进上下文，除非用户明确要求 `--raw`。

退出码：`0` 成功；`2` 参数；`3` 待确认；`10` 登录；`11` 无权限；`20` 可重试；`30` 业务失败。

## 命令

| 用户意图      | 命令 |
|-----------| --- |
| 账号摘要      | `Dreama auth whoami` |
| 查可用模型 eid | `Dreama capability list --kind image\|video` / `--eid` 精确过滤 / `--name` 按名称过滤。结果用 `items[].eid` |
| 查项目       | `Dreama project list --page 1 --size 20` / `Dreama project get --id <id>`。看 `promptMode`：`drama`=剧本/自由，`comic`=解说漫 |
| 查项目成员     | `Dreama project members --id <id>` |
| 查剧集       | `Dreama series list --project-id <id> --page 1 --size 20` / `Dreama series get --id <id>` / `--name` 过滤名称 |
| 新建剧集      | `Dreama series create --project-id <id> --name "第N集" --yes` |
| 查分镜       | `Dreama storyboard list --series-id <id>` / `--name` 过滤名称 / `--id` 指定分镜 |
| 新建分镜      | `Dreama storyboard create --series-id <id> [--name ...] [--prompt ...] --yes`。剧集里没有分镜也能建，不必传 `--after-id` / `--before-id`。只在要插到某条分镜前后时才加 `--after-id` 或 `--before-id`（二者不能同时用） |
| 更新分镜      | `Dreama storyboard update --id <id> --series-id <id> [--name ...] [--image-prompt ...] [--video-prompt ...] [--duration ...] [--origin-text ...] [--dubbing ...] [--produce-type ...] --yes` |
| 写视频提示词    | `Dreama storyboard set-video-prompt --id <id> --series-id <id> --prompt "..." --yes` |
| 查素材库      | `Dreama library list --project-id <id> --type 1 [--search 初瑶]` |
| 新增要素      | `Dreama library create --project-id <id> --type character\|scene\|prop --name "初瑶" [--description ...] [--alias 小瑶] [--prompt "..."] --yes`。返回 `elementId` 和 `imageIds`。创建成功时总会带一个主形象，别名和生图提示词写在这个主形象上 |
| 新增形象      | `Dreama library add-image --project-id <id> --id <elementId> --type character\|scene\|prop --name "常服" [--prompt ...] [--alias ...] --yes`。给已有角色、场景或道具再加一个形象。新形象不是主形象，需要时再用 `set-main` |
| 更新要素字段    | `Dreama library update --project-id <id> --id <elementId> --field name\|description\|age\|gender --value "..." --yes`。形象字段再加 `--image-id`，`--field` 用 `name`、`description`、`prompt` 或 `alias` |
| 设主形象      | `Dreama library set-main --project-id <id> --id <elementId> --image-id <imageId> --yes` |
| 单个形象生图    | `Dreama library generate --project-id <id> --image-id <imageId> --type character\|scene\|prop --llm <eid> --yes`。会重新生图，即使该形象已经有图片。未加 `--yes` 时只预估积分 |
| 批量生形象     | `Dreama library batch --project-id <id> --kind main\|sub --llm <eid> [--type ...] [--id <elementId>] [--image-id <imageId>] [--search ...] --yes`。已有图片的形象不会重复提交 |
| 组装引用提示词   | `Dreama prompt assemble --project-id <id> --prompt "..." --kind video --ref 初瑶`。先 `project get` 看 `promptMode` 再写对白格式。`--kind image` 不添加「禁止字幕」前缀。video 会把提示词里出现的有音色角色自动并入 `--ref` |
| 单次生图      | `Dreama image produce --project-id <id> --series-id <id> --storyboard-id <id> --llm <eid> --yes`。`--yes` 会先把该分镜 `produceType` 写成生图常量，再调 produceImage |
| 预估积分      | `Dreama point calc --kind image\|video --project-id <id> --llm <eid> [--duration <秒>] [--number 1]`。走 `/storyboard/endpoint/calcToken`。视频必须指定 `--duration` |
| 单次生视频       | `Dreama video produce --project-id <id> --series-id <id> --storyboard-id <id> --llm <eid> [--duration ...] --yes`。`--yes` 会先把该分镜 `produceType` 写成生视频常量并更新 `duration`，再调 produceVideo |
| 批量生视频       | `Dreama video batch --project-id <id> --series-id <id> --llm <eid> [--duration ...] [--resolution ...] --yes`。走 `/storyboard/api/produce`，按剧集批量发起。未加 `--yes` 时 `isCalcToken` 预估 |
| 查任务       | `Dreama task status --task-id <id>` / `Dreama task get --task-id <id>` / `Dreama task queue --project-id <id>` |

`--type`：`1=角色`，`2=场景`，`3=道具`。`produce-type` 只支持 `3=生图`、`5=生视频`。智能时长用 `--duration=-1`。

`image produce` / `video produce` 加 `--yes` 时必须带 `--storyboard-id`：先 `POST /storyboard/api/save` 更新分镜，再调用生图/生视频接口。`video batch` 不传分镜 ID，按剧集批量调用 `/produce`。
`--type`：`1=角色`，`2=场景`，`3=道具`。

## 参数

全局：`--raw` 完整信封；`--yes` 确认写操作；`--dry-run` 不提交（即使有 `--yes`）；`--timeout` 如 `30s` / `5m`；`--server` 覆盖 API（prod 禁止）；`--config` 只影响 timeout 等，不切换环境。

| 命令 | 表格里没写全的参数 |
| --- | --- |
| `project list` | `--search` 按名称；`--include-canvas` 包含画布项目。结果含 `promptMode` / `modeTypeLabel` / `flagLabel` |
| `storyboard list` | `--id` 指定分镜（可重复）；`--project-id`；`--page` / `--size` |
| `storyboard create` | `--after-id` / `--before-id` 都是可选定位，不是必填。都不传：剧集为空则初始化第一条，已有分镜则追加到末尾。`--before-id` 插到该分镜之前，不能与 `--after-id` 同时用 |
| `library list` | `--series-id`；`--page` / `--page-size`。角色含 `hasVoice` / `voiceId` / `uploadVoiceUrl`。形象含 `aliases` |
| `library create` | `--type` 可用 `character`/`scene`/`prop` 或 `1`/`2`/`3`。`--alias` 可重复。返回 `elementId` 和 `imageIds`。无论是否填写别名或提示词，都会创建主形象 |
| `library add-image` | `--id` 是已有要素 ID，`--type` 与该要素一致。`--name` 是新形象名称。返回 `imageId`。新形象 `isMain=0` |
| `library update` | 要素字段：`name`、`description`、`age`、`gender`。形象字段必须带 `--image-id`：`name`、`description`、`prompt`、`alias`。`alias` 用逗号分隔，覆盖原别名 |
| `library generate` / `library batch` | `--llm` 必须。`--proportion`、`--image-resolution` 可选。`batch --kind` 为 `main` 或 `sub`。`--id` 是要素 ID，`--image-id` 是形象 ID，可重复。不传 `--type` 时按项目内三种要素分别提交。已有图片的形象会被跳过并出现在 `skippedImageIds` |
| `prompt assemble` | `--kind` 默认 `video`；`image` 不添加禁止字幕前缀。`--ref` 传入选用的形象名称，可重复。video 会把提示词里出现的有音色角色自动并入。返回 `mode`=`drama`/`comic` |
| `image produce` / `video produce` | `--storyboard-id` 必须；`--proportion` `--image-resolution` `--resolution` `--produce-video-format`。未加 `--yes` 时走 calcToken 预估，视频必须带 `--duration` |
| `video batch` | `--project-id` `--series-id` `--llm` 必须；`--resolution`。未加 `--yes` 时走 `/produce` 的 `isCalcToken` 预估，必须带 `--duration` |
| `point calc` | 必须 `--duration`（视频）；`--number` 默认 1；`--image-resolution` |
| `image generate` | `--image` 参考图 URL；`--proportion` `--image-resolution` `--art-style` `--art-style-id` |
| `task status` | `--task-id` 可重复；`--project-id` 可选 |
| `task queue` | `--series-id`；`--category`（`5=视频`）；`--page` / `--size` |

比例、分辨率、`--llm` 只用 `capability list` 返回的枚举和 `eid`，不要编。

## 写视频提示词

先看项目类型再写。剧本/自由与解说漫的对白格式不同，不要混用。

1. 用 `storyboard list --series-id <id>`（可加 `--name`）确认分镜。名称不能当 ID。
2. 分镜不存在时，先问用户要不要创建，等明确同意后再 `storyboard create --series-id <id> --yes`。剧集里一条分镜都没有时同样可以建，不要因为没有 `--after-id` / `--before-id` 就拒绝。不要自己新建，也不要把提示词写到别的分镜上。
3. 创建后用返回的真实分镜 ID。
4. `project get --id <id>`，看 `promptMode`（不要猜，不要用项目名判断）：
   - `drama`：剧本或自由模式，走「剧本/自由提示词」
   - `comic`：解说漫（`modeType=3` 且 `flag=9` 或 `10`），走「解说漫提示词」
5. `library list --project-id <id> --type 1` 查看角色（涉及场景/道具时再 `--type 2`、`--type 3`）。同时列形象和音色：
   - 形象：`name`、`assetId`，以及 `images[]` 的 `imageId` / `name` / `isMain`（`1=主形象`，`0=副形象`）
   - 音色：`hasVoice=true` 表示该角色有音色（`voiceId` 或 `uploadVoiceUrl`）。写对白时把这些角色用对应格式写进提示词，assemble 会打上音频 mention
   - 没有任何可用形象：不要组装、不要写入提示词，提示用户先添加形象
   - 只有一个可用形象：默认选用它，并告知用户「使用形象：{name}」
   - 多个可用形象：作为可选项列给用户；用户指定则用指定的，未指定则用主形象并告知用户
6. 按下面对应小节写原文。`--ref` 传入选定或默认形象名；提示词里出现的有音色角色会自动并入。再用返回的 `prompt` 执行 `set-video-prompt --yes`。核对 `mode` 是否与 `promptMode` 一致。`failed` 的项不要假装已打上标签。

### 剧本/自由提示词（promptMode=drama）

后端走 `dealDramaPrompt`。对白必须写成角色名后直接接类型（不要用全角括号）：

- `[初瑶:台词:你来了]`
- `[初瑶:内心OS:他终于来了]`
- `[初瑶:旁白:许多年后]`
- 或文中写 `参考初瑶音色`

有音色时会改成「参考{音频标签}音色」，角色名打形象 mention。不要写成 `[初瑶（台词）:...]`，那是解说漫格式。

### 解说漫提示词（promptMode=comic）

后端走 `dealComicRecapPrompt`。素材库旁白角色名叫 **旁白**，提示词里写成 **解说员**：

- 旁白：`[解说员（旁白VO）: 今夜山雨欲来]`
- 台词：`[初瑶（台词）:你来了]`
- 内心：`[初瑶（内心OS）:他终于来了]`

不要写成 `[初瑶:台词:...]`。有「旁白」且用了旁白VO 时，`--ref` 加上 `旁白`。

## 写操作护栏

`image produce` / `video produce` / `video batch` / `image generate` / `library create` / `library update` / `library set-main` / `library generate` / `library batch` / `storyboard update` / `storyboard set-video-prompt` / `series create` / `storyboard create` 必须带 `--yes` 才会真正提交。

- 没有 `--yes`：`produce` 会先预估积分并返回 `action=confirm`；其它写操作只预览，不提交。
- `--dry-run`：只预览或预估，即使带了 `--yes` 也不提交。
- 先把预计消耗或预览给用户看，用户明确同意后再加 `--yes`。

## 约定

1. 只执行上表命令。没有的能力不要猜接口。
2. 名称不能当 ID。先 list，用返回的真实 ID 再往下走。
3. 生成是异步的。拿到 `taskId` 后轮询 `task status`；资源 URL 在 `task status` 的 `result.items[].urls`。`task get` 主要返回错误信息。
4. 单次积分预估用 `point calc`（calcToken）。批量生视频未加 `--yes` 时走 `/produce` 的 `isCalcToken`。视频预估必须带 `--duration`。
5. 看 `ok` / `action`，不要只看 HTTP 文案。
6. 先 `auth whoami` 和 `capability list`，后续参数只用返回的 eid / 比例枚举。
7. 素材 list 返回 `assetId` 和 `images[].imageId`，`images[].isMain`：`1=主形象`，`0=副形象`。`hasVoice=true` 表示该角色有音色。没有候选项再考虑生图。
8. 写视频提示词见上方专节：先 `project get` 看 `promptMode` 分流；再看素材库形象和音色。没有形象则不要写入；只有一个则默认选用并告知用户；多个则作为可选项。
9. 当前不能创建项目、不能 OAuth 登录、不能查询剧集占用状态。可以新增角色、场景、道具。可用积分看 `auth whoami` 的 `quota`。
10. 查询项目详情后，再用 `project members --id <id>` 拿创建人、组长和协作者。`admins` 是创建人/组长，`collaborators` 是协作成员。`cooperateType`：`1=创建人`，`2=组长`，`3=协作成员`。`project get` 的 `cooperateType` 只表示当前用户在该项目的角色，不是成员名单。
11. `project list` / `project get` 的 `progress` 用 `progressLabel`，`modeType` 用 `modeTypeLabel`，`flag` 用 `flagLabel`，写提示词用 `promptMode`。不要自己猜这些数字码。
12. 更新分镜只传要改的字段，未传的不会被清空。写带素材引用的视频提示词：确认 `promptMode` → 按对应格式写对白（含音色）→ 选定或默认形象 → `prompt assemble --ref ...` → `set-video-prompt`。
13. `promptMode`：`drama`=剧本/自由（`modeType` 2 或 3 且非解说漫），`comic`=解说漫（`modeType=3` 且 `flag` 为 9 或 10）。`assemble` 返回的 `mode` 应与之一致。
