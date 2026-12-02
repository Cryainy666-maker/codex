# 原版 v1.1.13 重建说明

## 这是什么

按本会话（2026-10-22）对技能包 `hit-drama-novel-adapter` 的全部编辑记录做**逆操作**，重建出的 **v1.1.13 文本状态**。

**它不是原始发布字节。** 原版唯一副本在本会话中被 1.1.14、1.1.15 两次覆盖（`outputs\正式交付\hit-drama-novel-adapter` 与 `C:\Users\your-name\.codex\skills\hit-drama-novel-adapter` 都已更新），`C:\Users\your-name\.codex\skill-backups` 只有 1.1.11 与 1.1.12，没有 1.1.13 的 zip。

## 重建方法

1. 从当前 v1.1.15（`outputs\正式交付\hit-drama-novel-adapter`）robocopy 复制 35 个文件，排除 `__pycache__`、`*.pyc`。
2. 只对 7 个被改过的文件逐条逆操作本会话的编辑；其余 28 个文件本会话从未编辑，与 v1.1.13 相同。

## 重建依据（本会话编辑记录，按净变化列）

| 文件 | 逆操作（回到 v1.1.13 状态） |
|---|---|
| `SKILL.md` | 版本号 1.1.15→1.1.13；删第1步「；可借[拆书提问]…核主支线因果与真实时间线」；删第2步「需要时核人物欲望—关键选择—关系变化，以及优势、外援、反击的条件与代价」；第5步恢复「核当前全文、付费承接、双版与页面」；删表后「拆书只作提问工具：……」整段 |
| `references/analysis-and-adaptation.md` | 删整个 `## 拆书提问` 节（标题、导语、4 条提问、可选输出规格段、落点句），恢复「……不必都留下谜题。」直接接「## 卡前与卡后的改编尺度」；「（对决）」恢复为「对决」 |
| `references/character-interview.md` | 删「分析小说人物或核对已采用人设时，可借[拆书提问]……」一段 |
| `references/paywall-and-payoff.md` | 删停点清单里「按[拆书提问]的情绪曲线回看来源……」「来源里最适合做卡点或付费点的片段多已出现……」两条，恢复原顺序 |
| `references/narration-led-tuiwen.md` | 结果复核 bullet 恢复原句，删「……揭示处的旁白，分清是人物当时认知还是事后得知……」「按故事世界真实时间核揭示顺序……」两处追加 |
| `references/review-and-release.md` | 删「重点专项怎样并入」里的「- **拆书提问**：……」整条 |
| `scripts/adaptation_workflow.py` | `describe()` 的 `skill_version` 1.1.15→1.1.13（唯一代码改动） |

任务书按 7 个文件、14 处编辑估计；本会话实际写了约 25 次（同一句在 v1.1.14 收到复核建议后改过、v1.1.15 又补过），净差异即下方 9 个 diff 块。逐块差异见 `diff_vs_v1.1.15.txt`。

## 验证结果

7 个文件（行数、字节数、SHA256）：

| 文件 | 行数 | 字节 | SHA256 |
|---|---|---|---|
| `SKILL.md` | 50 | 8098 | `4b80dcb6fd7c490d8c71bf2367fc9b4ac2cf1258d290931910a624c380967581` |
| `references/analysis-and-adaptation.md` | 106 | 13021 | `9e5c0d843f2310e9c65aef027c3cf59b46e7613490fbc68843559c324b5278f5` |
| `references/character-interview.md` | 28 | 3856 | `93a3875871b1df11d18839433031f99b1cb2ce04438cb1349fb7553b06ebba00` |
| `references/paywall-and-payoff.md` | 64 | 8572 | `fcfd30460bfb86d28547ab81a161b665487d453a1003bcbbec3c278e4d7f2cf0` |
| `references/narration-led-tuiwen.md` | 24 | 3296 | `126b520a1e9f90d1f434d89bfb6a043111e32faab5969a33e24c6b4371602078` |
| `references/review-and-release.md` | 61 | 7856 | `5aae5af2575887fb117e75f20e6b8b368c7f1ee2c59b4d2d6a7b8643bbcf3b8b` |
| `scripts/adaptation_workflow.py` | 1494 | 92739 | `378d1c1c48907e7fc8558dc9fd4a9227b9157e0baea820007b8aa1fd5f674287` |

交叉证据（全部与改动前记录一致）：

- **哈希前缀**：本会话第一次改动前记录的 8 位前缀为 SKILL `4B80DCB6`、analysis `9E5C0D84`、character `93A38758`、paywall `FCFD3046`、narration `126B520A`、review `5AAE5AF2`、script `378D1C1C` —— 与重建结果逐一相同。
- **字节数**：与改动前目录列表逐一相同（8098 / 13021 / 3856 / 8572 / 3296 / 7856 / 92739）。
- **行数**：50 / 106 / 28 / 64 / 24 / 61 / 1494，与改动前读取一致。
- **链接**：12 个 md、**72** 条本地链接、0 断链 0 断锚；v1.1.14 独立复核报告记「旧包 72 条、新包 73 条」，重建结果正好是旧包数量。
- **残留检查**：全包（`references/vendor/` 除外）无「拆书」字样；`1.1.1x` 只剩 `program-contract.md:1`（技能 v1.1.10）、`SKILL.md:5` 与 `scripts/adaptation_workflow.py:1374` 的 1.1.13；`narration-led-tuiwen.md:1` 的页级 v1.1.3 为历史标注，保留原样。
- **测试**：`python -m unittest discover -s tests` **247 项通过**，0 失败 / 0 错误 / 0 跳过（临时 venv：CPython 3.12.15 ＋ python-docx 1.2.0 ＋ Pillow 13.0.0）。测试产物 `__pycache__`/`.pyc` 已删除，本目录 35 个文件、无缓存。
- **与 v1.1.15 的 diff**：只有上述 7 个文件、9 个 hunk，全部是拆书相关语句与版本号；其余 28 个文件字节相同。全文见 `diff_vs_v1.1.15.txt`。

## 已知限制

- 不是原始发布字节：等价性由「逆操作记录 + 哈希前缀 + 字节数 + 行数 + 链接数 + 测试 + diff 范围」共同支撑，但没有原始包可直接比对。
- 28 个未改文件取自 v1.1.15（本会话未编辑过，与 v1.1.13 一致）。
- 本目录只作**只读对照**，不要在其上继续编辑。

## 如果拿到真正的 1.1.13 包

例如从 `C:\Users\your-name` 那台机器（截图里的安装目录是 `C:\Users\your-name\.codex\skills\hit-drama-novel-adapter`），或有 v1.1.13 的 zip/更新包：

1. 用它替换本目录的 `hit-drama-novel-adapter`；
2. 对 `diff_vs_v1.1.15.txt` 做同样的对比（预期仍是同样 9 个 hunk）；
3. 如果与本目录有出入，以真包为准，并在本文件末尾追加差异说明。

## 相关记录

- `..\..\work\拆书融合_v1.1.14_20261022_v01\`：1.1.14 变更说明、独立复核报告、来源《拆书》
- `..\..\work\评估修补_v1.1.15_20261022_v01\`：1.1.15 变更说明、独立评估报告
- 更新包：`..\Windows更新包_v1.1.14_20261022_v01\`、`..\Windows更新包_v1.1.15_20261022_v01\`

## 封存与自校验（2026-10-22 追加）

本目录已封存为可离线自证的一份完整包：

| 文件 | 内容 |
|---|---|
| `hit-drama-novel-adapter/` | 35 个文件，v1.1.13 文本状态 |
| `hit-drama-novel-adapter_v1.1.13_重建_Windows安装更新包.zip` | 35 条目，143,370 字节，sha256 `395ab746811c929c371f4e541e42fefacede23625f3765549805fcb314e36b4a` |
| `MANIFEST_1.1.13.json` | 逐文件 path / size / sha256，35 条 |
| `SHA256.txt` | 第一行 zip 哈希，其后 35 行逐文件哈希（相对 `hit-drama-novel-adapter/`） |

自校验方法：任取一份拷贝（本目录、zip 解压、或将来从别处拿到的 1.1.13），按 `SHA256.txt` 逐行比对即可；只要 35 行全对，就是同一份文本状态。

**如果从 UT 机器拿到真包**：放进 `UT原包/` 后与本目录逐文件比对 SHA256——全等即把本目录视为"已核对原版"，在本文件末追加一行日期即可；有差异则以真包为准并在本文件记录差异。封存后本目录不再改动，差异只追加说明。

**2026-10-22 全盘复查**：已扫描 `C:\example\workspace\短剧` 与 `C:\Users\your-name\.codex` 下所有 zip——只有 1.1.0、1.1.1、1.1.7、1.1.11、1.1.12、1.1.14—1.1.18，以及一个未版本号的 1.0.0 包；**本机不存在 1.1.13 原始 zip**。因此本重建件是本机唯一可用的 1.1.13 参照。
