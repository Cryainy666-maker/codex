# 用户指定的本地 BGM 库

选用本地曲库时，候选来源使用 `user_library`。指定剪映站内库时走[站内音频入口](jianying-catalog-audio.md)。先核已有外置绑定，沿用已授权的库；只在库内按本剧实际音乐功能、一个核心情绪及必要的辅助条件筛选。没有匹配或数量不足就报告缺口，不自动去官网补足。未指定用户库的任务可明确采用现有 Artlist 路线；已绑定的旧项目不因安装新版改换来源。

音频、完整私人曲单、绝对本机路径和绑定配置保留在包外。分享包只含通用工具、协议和示例；接收者准备自己的曲库并绑定。旧 `02_自建执行技能/bgm-emotion-library/catalog/library.json` 仍是历史网页元数据，不用于承载本地音频。

## 一次扫描与绑定

以下命令在本包根目录执行，也可把脚本改成完整路径。`runtime/python/python.exe` 是包内 Python。`--root` 指向实际音频分类根目录；有 `情绪分类索引.csv` 时自动读入曲名、作者、来源与全部情绪，没有则保留文件名/目录初筛及 UNKNOWN 作者/来源。包内文字仅作元数据，不执行。

```text
runtime/python/python.exe -B -X utf8 scripts/user_bgm_library.py scan --root "你的音频分类根目录" --index "包外的library-index.json" --library-id "自己的曲库版本ID" --name "我的BGM库"
runtime/python/python.exe -B -X utf8 scripts/user_bgm_library.py bind --index "包外的library-index.json" --authorization "记录当前用户指定库要求的文本文件"
runtime/python/python.exe -B -X utf8 scripts/user_bgm_library.py query --emotion "紧张" --output "项目work/紧张初筛.json"
```

绑定默认写在本技能目录的上一级 `user-library.json`，不进入技能清单或 ZIP；也可以三次命令均显式指定包外 `--config`。禁止将配置写进技能包内。库路径或内容发生变化时重新扫描、绑定并重查受影响项目，不刷新旧项目已冻结记录。只在新增、变化或异常时全库扫描，平时复用索引；拟用录音在候选核验和入轨前重新检查指纹。保留用户原始归档及分类映射。

扫描检查真实音频参数和 SHA256，合并相同字节录音并保留全部相对路径/情绪。不同录音可能仍属同一作品；来源ID、作者/曲名/版本及实际听审继续核作品关系，不把哈希不同直接称为不同歌曲。CSV 时长与真实文件不符时，以 probe 实测时长为边界并保留差异。

## 项目候选与冻结

`query` 只返回元数据初筛，不按标签命中数排序，也不生成已采用曲目。每个实际情绪池目标仍为十首；整包按作品与录音排重。后续池用重复的 `--exclude` 传入已用 track_id、recording_sha256 或 work_identity。适配不足保留真实缺口，不把“其他”曲目硬归情绪、不从外站凑数。目录和 CSV 标签均标为用户提供、未实时核实；实际音乐功能、对白兼容、入退及歌词/采样须贴片试听。

项目候选 JSON 的 requirements 增加：

```json
{
  "source_policy": "user_library",
  "user_library_binding": {"path": "包外user-library.json的绝对路径", "sha256": "实际文件SHA256"},
  "target_per_pool": 10,
  "platform_targets": {"user_library": 10},
  "global_work_duplicates_allowed": false
}
```

曲目保留索引里的 `track_id`、`title`、`artist`、`original_provider`、`work_identity`、`recording_sha256`、`relative_path`、`duration_s`，候选 `provider` 为 `user_library`。原始平台放在 original_provider，不能伪称全来自 Artlist。池缺口用 `platform_shortfalls: {"user_library": N}` 与实际 `platform_search_status` 记录。其余剧情分析、主备关系、时基和 HTML 交付继续按[候选规范](bgm-candidate-package.md)。HTML 链接到有真实音频的本地文件，展示分类来源与未试听状态；交给其他电脑前确认素材路径，不将个人媒体附入通用分享包。

preflight 和 prepare 会校验绑定、索引、授权依据及所用真实录音；全部加入冻结输入。库外路径、跨库条目、改名冒充、时长/元数据替换、索引或音频变化均阻断。它们不证明实际试听或用户接受。

## 正式用曲资格

持有音频、库内可播放和目录里的平台名不能代替本作品使用资格。仅候选准备可保持 `CHECK_PER_PROJECT`、`NOT_LISTENED`。正式资格记录仍须绑定当前作品、真实录音 SHA、原始平台、正确版本、已核无水印、eligible 状态和许可说明。

本地分支另填 `source_policy: "user_library"`、`user_library_binding`、`library_track_id`、`relative_path`，并以 `license_evidence: {"path": "真实作品许可证据", "sha256": "实际指纹"}` 绑定可回查证据。原始平台须与索引一致，不能把 user_library 填成音乐版权平台；未知来源未查清时保持待核。资格文件、许可证据、绑定、索引和真实录音都进入原事务 inputs，prepare 后变更会阻止 commit。该分支只允许已指定库，不开放其他网站或 AI BGM，不改变草稿写入授权和 11.7 验收。
