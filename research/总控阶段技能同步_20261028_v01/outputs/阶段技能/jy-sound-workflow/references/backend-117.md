# 11.7 后台副本配置与验证

本版允许声音、受限1倍速粗剪及普通字幕的独立事务写入到已确认的剪映原生隔离副本。字幕识别、SRT写入及字幕修正入口见[字幕方法](subtitle-117.md)。原稿不在可写范围。调用统一声音入口，沿用候选前置、画面交接、授权、备份、全树比较与条件恢复。低层编译器也执行副本范围检查，不能通过手填“已验证”状态解锁原稿。

## 独立读写组件

在解压包目录中用PowerShell运行。下面路径仅示例，换成本机新建的工作位置；新目录不能是草稿或应用目录。

```powershell
& .\runtime\python\python.exe -X utf8 -B .\tools\recover_codec.py --cache D:\剪辑工具缓存 --output D:\剪辑工具\codec116
```

固定官方来源、安装包/解压器/39DLL大小及SHA见 `tools/codec_116_manifest.json` 和 `tools/recover_codec.py`。它只解压白名单，不运行安装包，不安装或降级，不修改剪映目录。已有安装包与解压器时加 `--installer 完整路径 --extractor 完整路径`；禁止覆盖旧输出。

配置命令示例：下列占位路径须分别替换为本机真实11.7安装目录、独立组件与输出目录，不代表本机已经存在：

```powershell
& .\runtime\python\python.exe -X utf8 -B .\setup_portable.py --install-dir '<本机11.7安装目录>' --codec-dir '<已核独立组件目录>' --ffmpeg '.\runtime\ffmpeg\bin\ffmpeg.exe' --ffprobe '.\runtime\ffmpeg\bin\ffprobe.exe' --output-dir '<本机配置输出目录>'
```

生成的runtime分别记录真实editor身份与codec身份。setup不读取草稿，不证明副本兼容或重开成功；不要将其NOT_RUN改成PASS。

## 副本范围

1. 原稿已保存且回到首页。用 `tools/verify_gui_copy.py snapshot --source 原稿目录 --report 草稿外的新文件` 记录复制前原稿，返回 `SOURCE_BEFORE_COPY_RECORDED`，保留report_sha256。
2. 由使用者在剪映首页对指定测试原稿使用“复制”；获得独立副本名称和目录。此时暂不打开副本，保持首页状态。界面代操作另遵守用户授权；本轮已授权不重复询问。
3. 使用 `check --baseline 上一步文件 --baseline-sha256 上一步SHA --copy 副本目录 --report 新文件`，通过时返回 `FILES_ISOLATED_IDS_MATCH_LINEAGE_UNVERIFIED`。检查不允许目录联接、硬链接、源/副本文件身份共享或项目ID冲突。ID相同不单独证明原生复制，仍需记录第2步真实操作。需要独立只读复核时，可用 `verify --report 检查报告 --report-sha256 检查报告SHA`。
4. 在草稿外保存谱系证据JSON：`kind=native_copy_confirmation`、`method=jianying_home_copy`、真实 `source_root` / `target_root`，以及非空 `source`（操作或用户反馈来源）和 `user_quote`（当前授权原话）。不能虚构已复制或已重开。四份引用文件必须独立。
5. 在本机runtime增加下列对象，路径和SHA均取实际文件；plan.project.draft_root只能是其中副本的规范完整路径，project.id必须匹配。

```json
{
  "copy_scope": {
    "kind": "native_registered_copy_v1",
    "lineage_confirmed": true,
    "copy_report": {"path": "实际副本检查报告绝对路径", "sha256": "实际64位小写SHA256"},
    "lineage_evidence": {"path": "实际复制证据绝对路径", "sha256": "实际64位小写SHA256"}
  }
}
```

run和证据均须在原稿、副本之外，run也不能是它们的父目录或目录别名。新测试/新对象用新run；不要覆盖旧事务以重新绑定。

## 后台更新和原生回读

按 `execution.md` 走统一 `scripts/sound_workflow.py` 的doctor/prepare/commit/verify。prepare只在外部run编译；commit对已确认副本做备份、完整目录比较及条件替换。原稿增、删、改或证据变化会阻断；中断后按原备份条件恢复，不覆盖用户后改文件。

11.7当前布局仅更新该时间线的 `draft_content.json` 与 `template-2.tmp`，以及属于同一活动时间线的根目录这两份；`.bak`是历史备份，保持原状。两份当前镜像必须齐全，未知 `draft_info.json` 布局拒绝。新增音频同步素材栏与资源文件。不能只覆盖根文件或把历史备份混当当前镜像。

提交后从真实副本回读全部当前镜像、素材栏、原声、时间范围和音量关键帧。完成副本范围和后台写入验证后才打开副本，确认新增轨道/可编辑音量关键帧与媒体路径，保存、回首页并再次重开；最后再次解码保存结果。若该机原生重开不通过，报告本机版本与失败步骤，保留原稿。已验证副本可作为工作成果供用户继续编辑；不会自动覆写原稿。

剪映正常保存会整理字段，例如省略默认1的volume、默认0的start/time_offset及默认Line曲线；不能把这些字节变化直接判成声音丢失。独立原生回读须核有效源/目标区间、关键帧值和默认值含义。保存后继续制作要重新读取实际基线；旧prepared保持冻结、不能自动重绑，已有助手对象按原有审计采用流程确认后再替换。

本机实测版本11.7.0.14639；对方11.7.0.14627尚待本机副本验证。粗剪命令与边界见[粗剪后台方法](roughcut-117.md)。文本/结构通过不等于听审或全部剪辑功能通过。测试记录见 `backend-117-validation.json`。
