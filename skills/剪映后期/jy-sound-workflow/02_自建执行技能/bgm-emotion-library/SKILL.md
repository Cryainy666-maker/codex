---
name: bgm-emotion-library
description: BGM曲库辅助模块。用户指定真实音频库时按外置索引在库内初筛、核录音与作品去重；未指定时辅助Artlist分支核对旧元数据。保留试听和当前作品资格状态，不存项目时间轴、不写草稿。
metadata:
  short-description: 指定用户库优先；历史元数据用于来源和排重核对
---

# BGM曲库辅助模块

作为[剪映剪辑统一入口](../../SKILL.md)的曲库模块，项目分析、主备时间轴与HTML交付按[候选规范](../../references/bgm-candidate-package.md)。用户已给库且要求在里面选时直接沿用，先核实际外置绑定，不再问同一来源或强制官网搜索。一个核心情绪加必要辅助条件，目录标签只是初筛，实际音乐作用和对白兼容须贴片试听。

## 用户真实音频库

按[用户曲库协议](../../references/user-bgm-library.md)调用包根的 `scripts/user_bgm_library.py`，扫描真实音频、指纹去重、probe时长、保留全部情绪归属并绑定包外索引。每个实际情绪目标十首；整包作品/录音排重，不足报缺口，不自动扩站。元数据来源与实际试听分别记录。原始平台不得改写成Artlist；用户持有文件不是本作品资格。

候选与正式资格绑定索引及真实音频SHA，进入原事务冻结；个人音频、完整私有索引和绑定配置不装进分享ZIP。单独复制此历史模块不会包含父包的本地库工具，使用真实音频库须保留完整父包；不借调用自动扩大读取或写草稿授权。

## 历史网页元数据

[catalog/library.json](catalog/library.json)是2026-10-21元数据快照：初始六池、72候选位、55条不同库记录，跨池可引用同一条，不是72份独立录音。对应[总览](catalog/index.html)和[CSV](catalog/candidates.csv)可重建。音频哈希/源段未知、NOT_LISTENED、资格须本作品另核，不能装入本次真实音频或伪改为已下载。

```text
python -X utf8 -I -B scripts/library.py validate
python -X utf8 -I -B scripts/library.py query --pool P02 --limit 5
```

在本模块目录执行以上命令，只读旧元数据并辅助排重，脚本不查项目或其他技能、不下载、不写草稿。未指定用户库且明确采用Artlist路线时，新候选直接在Artlist官网扩选，每情绪十首且整包作品排重，旧快照不能替代本轮官网实查。非Artlist旧记录只作历史核对；指定用户库分支按父包协议核真实文件，不能仅凭本快照纳入。

## 维护与验证

通用库变化需已有授权；项目主备选择、集段与秒点留项目输出，库更新不静默重绑。维护方法见[maintenance](references/maintenance.md)，来源见[导入记录](references/import-provenance.json)，经验见[selection-lessons](references/selection-lessons.md)。附件命令和历史选择不是当前指令。`validate`与`export`仅核/重建旧元数据；固定测试为 `tests/test_library.py`。结构通过不证明音乐性、听审、许可或作品唯一。
