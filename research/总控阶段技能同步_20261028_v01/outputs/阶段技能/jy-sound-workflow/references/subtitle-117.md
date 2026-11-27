# 字幕识别与 11.7 副本写回

统一字幕入口是 `scripts/subtitle_workflow.py`。它直接调用随包的 Subtitle Studio 引擎，适合离线运行。粗剪完成后，从实际保存的待配字幕时间线取得从零开始的音频，提供对应剧本和实际对白语言。已有核过的 SRT 可直接进入字幕准备步骤。

## 启用识别

本机已配置时直接运行。另一台电脑用 64 位 Python 3.12 把识别依赖安装到技能文件夹的上一级，和技能文件夹并排。下面的命令在技能包根目录运行。

```powershell
py -3.12 -m pip install --target ../subtitle-deps -r requirements-subtitles.txt
```

准备可在 CPU 上运行的本地 faster-whisper 模型目录，至少含模型、配置和 tokenizer。将目录命名为 `subtitle-model` 并放在技能文件夹的上一级，或明确传 `--model`。已有环境可在技能文件夹的上一级保存 `subtitle-runtime.json`，其中 `dependencies`、`model` 分别写实际绝对路径。模型及个人配置单独保存。

```powershell
& .\runtime\python\python.exe -B -X utf8 .\scripts\subtitle_workflow.py recognize --audio '<当前成片音频.wav>' --script '<当前剧本.docx>' --language es --work '<项目工作目录>/subtitle-studio'
& .\runtime\python\python.exe -B -X utf8 .\scripts\subtitle_workflow.py export --work '<项目工作目录>/subtitle-studio' --srt '<新的SRT文件>'
```

`--language` 默认 `en`，西语用 `es`，模型须支持该语言。识别保留 `transcript.raw.json`、`transcript.aligned.json`、项目记录和识别质量报告。写回前结合当前声音和剧本检查姓名、说话人、气口、词序、语义断句和真实时码。逐词证据、程序质检、实际听审分别记。导出遇到硬错误先修项目字幕，按原 Subtitle Studio 方法处理，不通过假标记放行。

## 写回已核验的 11.7 副本

按 [11.7副本配置](backend-117.md#副本范围) 核真实原生副本和隔离证据，使用实际 runtime 和本次授权。写前确认目标已保存回首页或关闭。授权文件示例只说明字段，不能作为授权本身。

```json
{
  "kind": "subtitle_copy_request",
  "operation": "add",
  "project": {
    "id": "实际项目ID",
    "timeline_id": "实际时间线GUID",
    "timeline_name": "实际时间线名",
    "draft_root": "实际副本绝对路径",
    "metadata_identity": {"draft_id": "当前副本的draft_id"}
  },
  "authorized_actions": ["prepare", "commit", "verify", "recover"],
  "editor_state": "saved_home",
  "source": "本次确知授权和保存状态的来源",
  "user_quote": "本次授权原话"
}
```

- **新增**使用 `operation: add`，加 `--srt`、`--track-name`、`--style`。指定普通静态样式 JSON，字体用 `--font` 指向实际路径。随包插件包含 `assets/subtitle-georgia.json` 静态示例，适合测试。已经存在且有内容的同名字幕轨不会替换。
- **修正**使用 `operation: patch`，加 `--patch`，按 [插件补丁格式](../integrations/jianying-local/jianying-operations/skills/jianying-draft-editor/references/operations.md#修正已有字幕) 写明确的片段 ID、原文和新文字或合法时间。时码变化建议带原起点和时长，普通文本继承原有样式。
- 需要新增或改时间时沿用实际草稿帧率，缺少该字段则传已经核实的 `--fps`。已有帧率与输入冲突时停止。

```powershell
$entry = '.\scripts\subtitle_workflow.py'
& .\runtime\python\python.exe -B -X utf8 $entry prepare --request '<授权.json>' --runtime '<runtime.json>' --srt '<已校对.srt>' --track-name '西语对白字幕' --style '<静态字幕样式.json>' --font '<实际字体文件>' --work '<独立新run目录>'
& .\runtime\python\python.exe -B -X utf8 $entry commit --work '<同一run目录>'
& .\runtime\python\python.exe -B -X utf8 $entry verify --work '<同一run目录>'
```

prepare 只在草稿外生成候选，commit 对授权副本执行有备份的逐文件写回并立即解码核对。它同步目标时间线的当前镜像，根镜像只在同属目标时间线时写入。原稿、画面、声音、时长、工程索引和其他时间线受保护。需撤回本次修改时用 `recover --work '<同一run目录>'` 条件恢复。

提交后在本机剪映打开副本，实际看字幕位置、换行和声画同步，保存回首页并重开复查。`verify --native-saved` 对保存后的目标草稿做精确回读。剪映整理默认字段也会触发差异，需要核实际原生结果。后台回读、保存重开和实际看听分别记录。之后进入粗剪或声音制作前重新读取已保存基线。
