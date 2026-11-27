# 候选预检、schema版本与端到端集成恢复（2026-10-22）

## 本轮触发

上一轮候选完整性门禁完成后，评审结论是：核心漏洞已堵住，但①真实端到端 prepare 没有通过证据、②schema 未钉版本且缺少只读预检报告、③独立审计只做过一次性变异、未固化。用户确认按此顺序继续精进。

## ① 端到端集成恢复

`tests/test_workflow.py`原为依赖外部编译器的集成测试，本轮前在本机26项中21项失败，且其context早于固定入口新增的候选/画面前置。恢复工作分两部分：

- **测试夹具**（只改`tests/test_workflow.py`）：加runtime净化器，仅在本机native codec无法证明时，把去掉`native_codec`的副本冻结到测试工作区（编译器夹具的草稿是纯UTF-8 JSON，`jybatch.codec.read`先按JSON读取，只有加密字节才需要native codec）；真实可用且哈希匹配的runtime原样使用，`--runtime`仍必填，ffmpeg/ffprobe仍核哈希。按夹具真实草稿生成完整候选包/选曲/bgm交接与已保存画面交接（三个时间线镜像、inventory、roughcut plan、STRUCTURE_PASS mapping、时长5,000,000µs、fps 60/1），scene行补齐picture_handoff、locked_edit时基、plan对象哈希、plan_timing_paths与sound_points；两个修改plan的旧用例重建context以保持冻结plan哈希一致，仍断言原编译器错误。
- **脚本缺陷**：COMMITTED后重试prepare会重新哈希被本工具自己提交改写的原生镜像，误报`PICTURE_SAVED_VERSION_CHANGED`。`prepare()`现与`frozen()`一致：事务已是COMMITTED时跳过写前原生基线检查（仅跳过该基线，不跳过任何冻结输入；native file本就不在audit inputs中，STAGED/prepare路径仍检查）。新增内存用例锁定“COMMITTED跳过、STAGED仍拒绝”。

验证：真实编译器+合成草稿，`tests/test_workflow.py` **26/26通过**，团队集成者连续两次、Lead再独立一次（63s，exit 0）复现；`results.json`记录`production_drafts_written:false`、`synthetic_only:true`，未写真实草稿或媒体。这是“装配后能开”的端到端证据，但仍不等于真实剪映native加密回读或听审。

## ② schema版本与只读预检

- 候选包必须声明`schema_version`，当前只支持1；缺失或其它版本报`BGM_CANDIDATE_SCHEMA_VERSION_UNSUPPORTED`，不猜测兼容。升级需显式发布。
- 新增只读命令：

```text
python sound_workflow.py preflight --handoff D:/任务/work/bgm-handoff.json [--plan D:/任务/work/plan.json]
```

  只读handoff、候选包与选曲依据，不加载environment/编译器、不读草稿、不写任何文件。复用prepare同一候选检查，但按阶段收集错误（候选包/来源/集数绑定/选曲），输出`CANDIDATE_PREFLIGHT_PASS/BLOCKED`、按集与时基的已知/未知时长计数、池目标与缺口、来源数；BLOCKED退出码1。带`--plan`时核项目/集数/plan对象哈希，未带时`plan_bound:false`，PASS不得当成已绑计划。它不替代doctor、画面交接、写入授权或听审。

- 真实当前包只读预检：`两个房间_BGM候选与时间轴_20261022_v01/outputs/两个房间_BGM候选与时间轴.json`（SHA256 `0c911f3f…53807`）返回PASS：29曲/4池（各target10、缺口0）/126逐段/67区间（25组，known 67、unknown 0、invalid 0）/130来源/7条未验项。预检过程中130个本地来源逐字节核SHA。

## ③ 审计变异永久化

`test_unified_entry.py`新增独立审计B1—B11变异表（非当前时基倒序、parts部分空值、低报target、空limitations、来源缺失、字符串时长过短、后段先列、不可哈希池ID、缺时间键、schema版本），并补多时基同段表示（允许）与预检通过/阻断/指标/不加载环境用例。以后改门禁若回退，这些用例直接失败，而不是依赖一次性人工审计。

## 文件改动

| 文件 | 改动 |
|---|---|
| `scripts/sound_workflow.py` | schema版本校验；`preflight`命令与指标报告；来源/选曲检查抽为复用助手；`prepare()`COMMITTED重试基线修复 |
| `tests/test_workflow.py` | runtime净化、候选/画面前置夹具、plan变更后重建context；不删断言、不弱化检查 |
| `tests/test_unified_entry.py` | 新增预检、schema、多时基、审计变异表等8项，共63项 |
| `tests/test_picture_handoff.py` | 新增COMMITTED重试prepare用例，共42项 |
| `SKILL.md`、`references/unified-entry.md`、`references/execution.md`、`references/bgm-candidate-package.md` | 预检命令、schema版本、时长/缺口报告与集成恢复说明 |
| `references/candidate-preflight-update-20261022.md` | 本记录 |
| `backups/before-candidate-preflight-20261022.json` | 本轮修改前1.5.0文件快照 |
| `manifest.json` | 版本1.6.0，重新封存全部文件SHA |

## 验证汇总

| 套件 | 类型 | 通过 |
|---|---|---:|
| `test_scoped_regressions.py` | 内存替身 | 81 |
| `test_bgm_flow_contract.py` | 文档约束 | 11 |
| `test_picture_handoff.py` | 内存替身 | 42 |
| `test_unified_entry.py` | 内存替身 | 63 |
| 本包固定回归合计 |  | **197** |
| 相邻两包既有回归（粗剪12+曲库39） | 内存替身 | 51 |
| 三包固定回归合计 |  | **248** |
| `test_workflow.py` + 真实编译器 | 端到端（单独报告，不计入248） | **26** |

`doctor`（不带runtime）通过：技能1.5.0、编译器1.2.0、4条兼容规则；`package_integrity()`封存校验通过。`doctor --runtime runtime.local.json`仍因本机配置的native codec指向已删除迁移包而失败，属外部配置漂移；集成测试用净化runtime绕开的是这台机器的配置问题，不是放宽生产检查。

## 未验与边界

- 真实剪映执行、native加密回读、GUI调音、实际听审、授权真实性仍未验证；端到端测试使用合成草稿与合成音频，只证明固定入口与真实编译器在合成输入上的装配行为。
- 预检与门禁只核结构/身份/关系，不替代项目候选包的精确秒点审计、听审和授权。
- 预检不写文件，因此不产生run；正式prepare仍会重做同一套检查并冻结输入。
