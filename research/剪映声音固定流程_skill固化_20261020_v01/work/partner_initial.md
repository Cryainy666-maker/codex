# 独立初判：剪映声音固定流程

形成方式：只读本轮要求A—D、P0/现行规则入口与清单、分工判断、R09/R44当前相关条款、jy-batch-sound v1.2.0代码/manifest、EP10 native_postreadback及actual_adapter_receipt。未读root_initial.md及主代理判断。此文件仅为独立讨论依据，不是最终实现放行，不证明听审。

## 总体架构判断

应保留现有确定性编译器，而在外层固化唯一skill入口和可执行启动/核验入口。skill固定的是“读当前规则与真实输入→判范围与选曲分支→形成源/画面证据→prepare→独立检查候选→明确授权下commit→从实际保存对象复核→分层交付”及失败恢复路线，不能把EP10曲目、20条cue或6个BGM点数固化成后续配额。规则正文仍是唯一政策来源，安装包中政策副本只能作为已兼容版本快照；源规则变化须阻断并升级，不允许仅刷新哈希继续套旧算法。

## A 技能发现与一致性

- A1 单一可发现入口：同意。应有安装目录SKILL.md、可发现的名称/触发语、唯一D盘维护源及版本manifest；安装副本与维护源检查一致。不能只有README或聊天路径。读取入口可为其他声音技能保留方法分工，但本流程必须可确定抵达同一CLI。
- A2 规则唯一数值来源：同意但需程序约束。当前engine.checked_inputs只核requirements.rule_sources所列路径/哈希，未强制完整当前R09/R44身份集合；rhythm.py及vendored检查器自身含固定算法/默认数值。因此需要包manifest绑定经核兼容的规则指纹，并在启动时同时核当前路径、active登记、当前指纹和实现兼容指纹。规则变了应重读/修程序/复验，不能仅改requirements指纹即放行。
- A3 真实画面/情绪/切镜输入：同意。应强制当前草稿/源视频证据绑定及picture_cuts、emotion_segments、sound_tasks，分别记实际审查方法与未核项。非空字符串只能证明有人填写，不能证明已看实片；保留人工判断及实际证据缺口。不能把素材边界自动当切镜。
- A4 BGM分支和授权：同意。沿用bgm_selection_inputs：新选/换选且未有本批明确方式才询问user_listen或assistant_select；已选曲纯音量、淡化/同功能续接核原决定后复用。申请、下载、写草稿、发布分别按本轮范围，不从“可以”推定未来批量或其他剧自主选曲。试剪/正式资格区别需明示。
- A5 不临场绕过：需要直接写入skill强制步骤及可运行入口。prepare失败必须修输入或代码并复验，不得临时修改候选后跳过checks/transaction；特别应禁止给适配receipt伪造旧程序commit证书。若确需新适配，先冻结接口、版本和测试再用。

## B 执行与复核

- B1 复用编译器：同意。现有CLI有index/prepare/commit/recover/status/preview；prepare构造与提交分离，已有源资格、计划/源/运行时绑定、镜像和全树CAS、确定ID和保护核验。尽量小幅增强，不重做一套音频生成器。
- B2 BGM实际首尾KF、SFX/SHORT零点：同意。normalize_cue已拒绝直接传common_keyframes等控制，非BGM不允许淡化KF，factory生成BGM首尾；复核必须读实际保存对象，正向查需要淡化的BGM有实际KF，并查无双淡化/中段点。EP10真实回读：BGM6点、CUT/CLOSE/SHORT0点，这只是该版技术证据，不是永久点数要求。
- B3 CUT/CLOSE/SHORT与密度：同意。rhythm.py已有完整三切镜组至少一次CUT、CUT不落相邻切镜、完整两CUT组对应SHORT、四类情绪快节奏SHORT、同切点分层只计一次、CLOSE排除、余项不向上凑；sound检查负责实际落点/锚。应同时执行两个检查器，不能单独check_sound_workflow通过就宣称密度满足。音色和情绪仍需真实媒体核验。
- B4 帧/采样/完整音源/保存：同意。现有normalize按实际fps的CUT/CLOSE目标帧并实测峰、源区间/完整源哈希与采样率；不得静默转fps。当前R09后续默认60fps但既有项目改帧率仍需授权。完整源必须留在资源与项目导入记录；保存后重新解码镜像并逐项检查。后台源/目标/量点检查不等于剪映GUI调音可用。
- B5 版本绑定与阻断：现有binding_for绑定plan/runtime/requirements/program.py哈希，tx.inputs绑定源/规则/旁证，已是可用基础；缺skill/manifest与当前已兼容规则的强绑定。新入口还须核安装包完整性及关键依赖路径/哈希，不允许只记录manifest版本字符串。

## C 续作与恢复

- C1 只替换有证明且未变助手对象：同意。native.remove_owned已核完整track/material精确内容及外部引用，再移除；用户动过对象须停在冲突，不能按音轨名、片段名或旧cueID删。旧资源文件不应因替换默认删除。
- C2 单次适配试剪所有权：关键缺口。EP10 actual_adapter_receipt.kind=single_episode_task_adapter_receipt，not_registered_as_old_program_commit=true；v1.2.0 replace_receipt要求registry成功程序commit证书，故不能直接接续此receipt。需新增显式“已证实外部事务所有权采用”路径：核receipt/root/project/timeline、真实COMMITTED事务和映射、实际保存对象完整一致、引用安全、EP10本轮证据绑定；产生新类型采用证明，不冒称原程序提交。若暂不实现则明确EP10续作受阻，不能宣布流程对该样段完整可续。
- C3 编辑器保存冲突：同意。storage.commit全树CAS及每文件替换前hash有实际防线，但锁仅对本程序生效，不能阻止剪映。必须确认当前目标无并发写入并重读稳定基线；发生用户保存后重新准备受影响范围，不能用旧baseline覆盖。CAS检测有竞争窗口，不能承诺绝不竞争。
- C4 重跑与回退：同意。相同成功事务retry_noop；新方案需要完整当前receipt；发生修改或删除应冲突，不叠轨。recover只恢复仍等于本工具已写候选的精确路径，保留用户后改对象；ROLLED_BACK与full_baseline_restored必须分别报告。多文件批次不是真正全批原子，跨卷原生提交未验证不得宣称已测。
- C5 本轮范围：本轮安装/代码/隔离验证，不写生产草稿、不操控GUI、不新曲申请/下载；安装成功应说入口已安装且隔离试验通过，不说未来批量已部署运行或EP10再次写入。

## D 证明与交付

- D1 可执行正反例：需要真实执行，至少覆盖正常prepare/隔离commit/幂等、受保护内容不变、BGM首尾KF/音效零点、密度、规则/输入/包漂移、receipt缺失或用户改动、外部保存CAS冲突、条件恢复。用隔离合成草稿、临时源音频即可验证结构，结果必须标synthetic，不能写成真实媒体通过。
- D2 独立前向：同意。冻结版本后给我SKILL.md入口、任务输入及隔离目录；我只按使用者能读到的说明操作，检查能否从零到输出。不得事先告知“正确命令”或读取作者测试实现来补文档；失败如实记录并修文档/工具后重试新版本。
- D3 验收分层：机器结构、后台原生保存、GUI打开/调音、实际听审、用户反馈分开。native_postreadback明确actual_listening_verified=false、user_acceptance_verified=false；本轮用户“可以”可登记为EP10该样段直接反馈，但不能倒填旧报告真人听审=true或推及未来批量。
- D4 安装依赖：交付可发现入口、版本、维护源/安装源一致性、Python/ffmpeg/ffprobe/codec路径及哈希、支持的原生版本、测试报告与恢复入口；不能只交说明文档。
- D5 承诺界限：可承诺默认调用相同固定入口、规则变更阻断及真实记录；不能承诺绝对不出错、自动理解情绪或下次必获接受。缺关键输入/权限/依赖时明确BLOCKED或PENDING，而非猜测补齐。

## 当前最重要的实质改动与证据缺口

1. 安装可发现skill，唯一CLI入口与版本/依赖核验。
2. 把“当前政策兼容绑定”补齐为运行门禁，避免任意新哈希可继续使用旧算法。
3. EP10适配事务采用为新类型所有权，不伪造历史程序登记；只在隔离复制证据上测。
4. 机器结果清楚限制为对应技术事实；当前EP10用户局部反馈另行登记。
5. 冻结后独立前向试用，再核实际生成物与反例，不以测试数量或字段齐全替代。

此处独立初判完成。等待主代理独立初判完成后交换讨论；当前未给出实现PASS。
