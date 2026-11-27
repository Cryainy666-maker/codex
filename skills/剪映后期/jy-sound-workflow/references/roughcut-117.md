# 11.7粗剪后台副本方法

与声音模块复用同一原样独立编解码组件、副本核验、全树比较、物理身份锁、备份及条件恢复。先按[后台配置](backend-117.md)生成本机runtime，记录源稿复制前基线，在剪映首页原生复制，再冻结copy_scope和真实复制证据。只处理被核验的副本，不更新原稿。

本版从已有单主视频轨的实际片段模板建立1倍速删留/重排，不烘焙视频，不新建时间线，不导入新视频；每条保留行须明确native_segment_id，source_id必须绑定同一个真实媒体路径和SHA。保留源入出点、原声和静态画面控制；独立音轨按旧画面时间求交并调整源入点。普通文字段可完整保留、移动或移除；切半字幕需词锚后另做方案，本入口直接拒绝。字幕改文/新增候选沿既有方法，未接入本写入事务。

不支持变速、倒放、片段关键帧、复合片段、多画面轨、活跃动画/音频淡化/节拍效果及未知辅助材料。遇到这些结构给具体阻断原因，不删除效果来强行通过。原生重复登记的同类别同ID同对象可以解析；同ID值冲突或跨类别重复仍拒绝。

所有JSON放包外，输出使用新目录。plan沿用EDL schema_version=1，另需要fps、picture_version及project（id、draft_root、timeline_id、timeline_name、metadata_identity.draft_id），target_timeline_name等于实际显示名。每条segments包含id/source_id/native_segment_id/source_in_us/source_out_us/speed=1/reason。源微秒切点必须落在项目帧网格（允许整数微秒舍入1us），目标区间连续。保留、删除讲话词锚按既有EDL校验；确实无讲话时提供实际reviewed_no_speech证据，不能用ASR漏识替代。

request形状如下，使用真实当前授权及观察，不能复制示例伪造权限：

```json
{"kind":"roughcut_copy_request","project_id":"实际项目ID","timeline_id":"实际GUID","draft_root":"实际副本完整规范路径","authorized_actions":["prepare","commit","verify","recover"],"editor_state":"saved_home","source":"实际授权及保存状态来源","user_quote":"当前客户原话"}
```

关闭目标编辑页或保存回到首页，确认文件稳定后执行。下面是命令示例，路径为参数占位，调用时改成真实文件：

```powershell
& .\runtime\python\python.exe -X utf8 -B .\01_运行技能\jy-reference-roughcut-subtitles\scripts\transaction.py prepare --plan '<本剧任务目录>/plan.json' --inventory '<本剧任务目录>/inventory.json' --runtime '<本剧任务目录>/runtime.json' --request '<本剧任务目录>/request.json' --work '<本剧任务目录>/run-v1'
& .\runtime\python\python.exe -X utf8 -B .\01_运行技能\jy-reference-roughcut-subtitles\scripts\transaction.py commit --work '<本剧任务目录>/run-v1'
```

prepare只生成外部候选、映射及备份，复核后才commit。commit重新构建候选核对，严格限定当前镜像及活动时间线必要时长元数据，所有原输入、编解码组件、原稿和候选摘要均冻结；旧stage任意文件映射不能提交。后台成功返回BACKGROUND_ROUGHCUT_COPY_READBACK_PASS，仅证明实际文件回读。

随后在剪映打开这个副本，核实际时长、可编辑画面片段、独立声音与文字，保存回首页、再次重开，再保存回首页。随后命令示例中的路径同样须替换为实际副本任务文件：

```powershell
& .\runtime\python\python.exe -X utf8 -B .\01_运行技能\jy-reference-roughcut-subtitles\scripts\transaction.py verify --native-saved --work '<本剧任务目录>/run-v1'
& .\runtime\python\python.exe -X utf8 -B .\01_运行技能\jy-reference-roughcut-subtitles\scripts\transaction.py handoff --work '<本剧任务目录>/run-v1' --episode 1 --output '<本剧任务目录>/handoff-v1'
```

NATIVE_SAVED_PROJECTION_PASS核所有当前镜像的源/目标、引用、静态控制、正文、元数据和其他时间线保护，仍不声称GUI或耳听通过；这些来自另行真实观察。handoff使用真实保存回读生成独立适配的plan/inventory/mapping/saved_picture/native_readback及handoff.json，经过既有声音交接契约校验，更新画面版本和秒点。BGM候选及选曲依据完成后才进入声音精剪，声音精剪仍只加BGM、音效和衔接。

剪映首页复制后首次保存可能重新分配元数据draft_id。只有保存后核验允许规范非nil UUID变化，并要求draft_fold_path与已核副本完整路径一致、draft_name与目录名一致；稳定的项目/时间线、物理目录和原稿保护仍须通过。提交前元数据ID依然严格匹配原基线，时长必须为精确整数微秒；不能手改身份文件来绕过范围检查。

中断时用recover --work 原运行目录，按备份和产出摘要条件回退，保留用户后改文件并报告冲突；不会强制退出剪映。创作plan后来改过也使用冻结输入恢复。软件或包发生变化应保留旧运行目录，用新候选和新run，不能改prepared或刷新哈希来继续旧事务。
