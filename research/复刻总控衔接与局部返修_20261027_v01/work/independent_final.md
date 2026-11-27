# 独立终核：复刻总控 1.3.0

结论：冻结候选在本次覆盖范围内可以放行。原独立13条全部通过，新增4条补充验证全部通过；首轮四个已证实漏拒均已修正，没有发现本轮尚未解决的阻断。这里的放行限于总控状态/版本/定向影响与专业交接合同，不等于真实媒体或平台制作验收。

## 对象与真实运行

对象：outputs/复刻总控_v1.3.0/drama-remake-adaptation-pipeline。未修改生产代码、主代理测试或旧项目，未登录、付费、生成、上传、写剪映。

- 独立原测试：tests/test_forward_independent.py，13项全部通过，29.554秒；使用bundled Python -X utf8 -B，unittest discover，仅离线gate mock。
- 新增实际行为：work/independent_supplemental.py，4项全部通过，8.544秒。
- 临时夹具全部位于本任务work；外部剪映草稿测试用work内隔离目录模拟项目外原生路径，不是实际生产草稿。
- 静态复核最新SKILL.md、references/coordination.md及pipeline.py对应版本、局部返修、内部交接、扫描与CLI保存行为。

本次结束时SHA256：

| 文件 | SHA256 |
|---|---|
| scripts/pipeline.py | B88DBEE1764D17950F95634D2450ACA34F191492A961438BD7CE11AEB5A3B0B3 |
| SKILL.md | 8E3DB48DD5F5C8830DD44BBC397FB4CDD78A19874DC023D69F13DE389CBEB017 |
| references/coordination.md | 06CBAED527768FB1FAAC80BC49A87A3DE0CA9A2B4FB2A5F4BC3E1F6D1B51256C |
| tests/test_forward_independent.py | 96224C5AD9C00CAF5769D84162E2AE7457B88F0AE963279C1FCA786483D38EF0 |

## 各功能双方判断的实质点

下表的主代理方案来自明确派工说明与最新冻结实现；独立判断来自先前独立初判和本次实际反例/正例，不以主代理自报“修好”作为证据。

| 功能 | 主代理实施判断 | 独立判断及理由 | 本次证据 |
|---|---|---|---|
| 薄编排与五次验收 | 保留STAGES，新增binding/generation/roughcut/sound内部交接；不复制执行器 | 同意。完成条件延长但不增加第六次用户审批，专业动作由原技能负责，符合最小范围 | 全链离线结果仍仅5个accepted事件，media_effect_verified_by_controller=false |
| 工具变化与作品变化分离 | 独立tool_files/controller_tools，工具差异用revalidate-tools；原制作版本不改写 | 同意。工具升级不应强制回analysis，但必须阻止未经复验的后续采用；原作品/原答和delivery_id需保持 | 工具更新后stale为空、next_action指向复验；复验后工具差异消失，原答和交付ID相同；同时改稿会拒绝 |
| 当前安装与项目采用 | doctor展示当前入口，producer保留原制作版本，last_tool_recheck记录后续兼容 | 同意。安装更新不是项目迁移；保留produced-with事实并另记兼容复验，避免覆盖旧制作身份 | 静态核stage_producer、tool_files、last_tool_recheck和正文一致；未迁任何真实项目 |
| 受影响项目扫描 | updates只读扫描明确登记根的一级状态，报告工具/步骤影响 | 同意。复用状态中的pins，不需要重读全片或另建数据库 | 补充测试确认state字节未变、project_id正确、未对video_paths调用sha；content_review_performed=false |
| 共用衣图局部返修 | 读已采用稳定单位与depends_on/boundaries，未知范围阻断，复查后决定是否重生 | 同意。两集共用图必须覆盖两集消费者；边界列复核，不机械重生 | 礼服同时命中ep1/ep2镜头及生成链，邻镜列boundary_review；analysis/script/BGM保留；coverage不全拒绝 |
| 映射版本保护 | 当前map必须匹配采用快照，不允许改表后自称完整 | 同意。依赖表本身是决定影响范围的证据，不能只验证路径 | 原“删掉ep2并刷新request.sha”反例现拒绝，测试未改期望 |
| 补本人声音 | 不回写已验收提示词；待补媒体经media_adoption与当前专业证据接入 | 同意。文字规划和实际本人样本分别采用，保持单份提示词原件 | 原音频影响测试不改图文；补充测试确认media_adoption成功且原plan SHA不变，缺专业review绑定时拒绝 |
| 图片码/Audio码与原生引用 | 核plan实际kind/entity/file，真实节点回读由专业证据负责 | 同意。只比码集合会把他人声音接进来，必须追实物和本人 | 原同码换其他WAV+entity反例现拒绝；正常引用仍可接续 |
| 生成/高清/下载/采用 | 接binding相同target/storyboard，要求downloaded/adopted和真实文件/尾帧 | 同意。taskId成功不是可用视频，生成候选也不自动采用 | 未采用视频拒绝；离线正常视频容器和尾帧可交接；实际媒体质量未认证 |
| 替换上游交接 | 上游实际签名改变时消费者needs_recheck，保留原文件 | 同意。消费者必须复查，但不应自动全量重生 | 新storyboard替换binding后generation不再verified；原反例通过 |
| 粗剪与声音同一草稿 | 外部原生路径可读引用；sound核target/timeline/native集合及画面/时基证据 | 同意。允许真实剪映保存位置，同时拒绝借GUID换草稿 | 换另一项目/草稿反例拒绝；补充测试外部原生草稿的roughcut→sound正常接续 |
| 合法声音写入 | 同一native_files限定集合，以before/after和专业画面保护证据推进基线 | 同意。声音写入必然改变字节，不能一概当漂移，也不能任意刷新作品 | 合法同草稿声音修改正例通过，roughcut当前基线更新且stale为空 |
| 字幕仅断行 | picture/dialogue投影一致时声音仅baseline_refresh_required，不重做配乐 | 同意。字幕保存身份变化与声画内容变化需要分开 | 投影一致得到mix基线更新范围；画面投影变化拒绝冒充字幕修正；未做原生渲染认证 |
| 专业入口版本绑定 | operations的tool_files pin Dreama/声音/粗剪入口 | 同意。后续执行同样应纳入更新治理，不只pin五阶段 | 补充测试roughcut工具集合等于operation_tools实际入口；pinned_tools读取operations |

## 首轮四项缺陷收口

1. 同码换另一人文件：由plan实际媒体身份与实体核验关闭。
2. 改采用映射删消费者：由采用哈希集合严格匹配关闭。
3. 替换binding仍沿用旧生成：由交接签名变化后标记下游needs_recheck关闭。
4. sound换项目/草稿：由target、native_files集合、timeline及原画面/时基交接匹配关闭；同时保留合法同草稿声音字节变化正例。

四条均由原独立测试在修正后实际转绿，未通过改期望迎合实现。

## 剩余边界与未检查项

没有本次已确认未关闭的软件阻断。真实依赖完整性、报告语义、本人音色/同脸识别、人类授权身份、付费预算与实际平台ID仍由当前专业执行者据真实材料核实；总控不自动理解这些内容。coverage_complete=true和相同投影JSON不构成语义认证，最新正文已明确这个边界。

未验证真实Dreama登录/绑定/付费生成、视频全段播放、剪映实际加载、字幕GUI折行和声音耳听；离线小容器不冒充可播媒体。本次也未对既有项目执行接入或批量迁移。旧项目兼容采用的全部生产样本不在本次17条独立测试覆盖内，最终主代理仍应合并其既有回归与CLI/发布检查，不能将此报告代替整包终查。
