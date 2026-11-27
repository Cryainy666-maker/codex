# 2.4 运行合同与回归入口

版本 2.4.0，drama-flow/1 接口保留，core 1.4.0，随包本地化模块 1.3.0。整个包自包含，安装区只读；输入、回执、实物、测试和报告均写到包外任务目录。本版在当前 2.3.0 副本修复本轮盲审的七组问题，保留 F01–F15、N01–N07，不读取外部旧技能，不自动生成媒体、安装依赖、付费或操作平台。

## 正常执行

1. 用 init_asset_task.py 接真实决定和来源，填写当前采用基准、完整需求、已有素材与实际能力。初始化只建待填记录及 downloads/work/outputs，不代造授权或通过。
2. 资产独立流程保留 settings.workflow_focus=assets，无需下游分段。联合流程按共同协议冻结真实段落和 prompt 覆盖。两者的资产任务都必须有真实 requirement_ids，执行相同的接收、回执、媒体、本地化及范围门。
3. 需求先记录在 requirements。新生成或编辑完整填写 plan、研究、真实输入、身份锁、目标规格、首次审阅及必要独审。通过 plan 返回的摘要只是当前记录身份，实际审阅后才可填 first_review/discussion。
4. neutral-spanish/latam/spain 分支挂接实际 localization_profile。生成前用 production 检查当前完整 prompt、分步 prompt、真实来源摘要和本地化配置。semantic_review 要有当前 subject、非空 reviewer/scope 与当前非空证据。general 不强套西语门。
5. 调用前为实际需求保存新的成功回执。新合同 precall_contract=2；方案摘要绑定 design_profile 和本地化配置正文。semantic_review 条目更新本身不会使其他未变需求的方案失效，配置内容、分支、来源或提示词变更则必须重新审阅和取得回执。

```text
python scripts/asset_plan.py check --project /任务/project.json --action plan
python scripts/asset_plan.py check --project /任务/project.json --action pre_generate --requirement CHR01 --report /任务/work/CHR01_pre_v01.json
```

6. 仅在真实授权和能力具备时实际调用，并保存新版本。provenance.precall_receipt 用 path/sha256 指向成功报告；calls 记录 requirement_id、plan_sha256、step_id、实际 tool、完整 prompt、actual_inputs 和原生调用标识/真实不可得原因。默认 main 调用或显式 call_steps 必须全部匹配冻结计划，所有必要输入确实进入相应步骤。程序核记录与文件，不证明服务端真正消费图片或真人执行。

当前 generate/variant 需求的映射产物必须保持与 plan.operation 一致的 generate/edit，不能改成 import、plan 或 review 绕过回执。本次真实采用已有素材应明确记为 reuse + import/source_index，原生成过程与失败事实由来源记录保留；不能同时声明本次新生成又声明仅导入。
7. 逐图实际审阅、技术检查及采用事实完成后执行交付。当前权限撤回不倒推历史调用未获准；旧权限和能力记录仅适用于同版已核方案，不能拿它们掩盖当前配置降级。

```text
python scripts/asset_plan.py check --project /任务/project.json --action deliver
python scripts/asset_flow.py export-handoff --project /任务/project.json --mode production --out /任务/outputs/资产交接_v01.json
```

## 任务、输入、母版与交接范围

每个 asset task 的实际图像资源必须是其需求的已映射输出，或 plan.inputs 明确声明的已有输入；不能把无需求归属的生成图塞入 task.resource_ids。输入母图仍须实际解码和具备当前有效检查。作为任务输入的新生成媒体，在调用前即须有真实需求、有效回执和来源任务依赖闭包；交付和导出时再次核当前依赖，取得回执后删除依赖也不得进入全量交接。同一任务内已完成素材可按当前真实记录复用，不制造自依赖。不能只借“输入”标签或等到交付再补关系。已有 import 不要求伪造历史生成任务。音频事实继续由 core 核身份和听审，本技能不认证声音生成来源。

身份锁必须代表相同 entity/kind，变体实际传入已核母版；edit 至少一张真实计划底图，同时进入 edit_sources 和 actual_inputs。research reference、资源输入与编辑底图分别保留。衣装 2–3 图按文件 SHA 去重，一图可以多用途，不可重复同文件凑数；不同文件是否视觉上同图仍需实际看图。

check --task-id 只核选中任务及真实依赖闭包，无关 pending 不误拦。export-handoff 输出完整交接，因此即使带 --task-id，也必须再通过全批专业门；其他需求 pending 时不得写出全量 production 交接。通用 core handoff 若含 asset task 也调用同一全量资产门；纯提示词结构用途保持通用协议。

record 需要完整当前工具和规则身份集合（含语言、地域、市场和来源等本地化主项与当前设计规则），并重跑当前专业适配器；报告 checked_inputs 必须完整包含该次专业重跑实际受检集合，不能删去间接语义证据行来绕过时效检查。status 检查当前方案、报告 checked_inputs 中全部直接和间接受检文件、输出和依赖是否过期；间接语义证据被改写或丢失即 stale。共用 resources JSON 更新可使输出记录 stale，不表示未变图片要重生成。工具 hash 和可编辑 JSON 不是密码学执行证明。

状态写入使用专用账本 state_kind=drama-flow-state、schema_version=1。正常新建和更新账本允许；当前输入、来源、证据、回执、报告及输出路径（包括同文件别名）禁止作为状态覆盖目标，已有非账本文件不覆盖。历史无标识账本可只读看旧状态，重新登记时选择新的外部账本路径，保留原文件。

## 实物与规格

实际图片必须解码，核实际像素、比例与格式。plan.target_spec 和 target_specification 是同一目标的结构与文字表达；明确数值互相冲突、多组文字目标冲突、单独宽/高与完整尺寸冲突或像素与比例冲突均阻断，不能静默优先数值字段。等价比例 32:18 与 16:9 可共存，JPG/JPEG 等同义格式按同一格式核。资源目标也不得覆盖或降低需求目标。人物、动物、道具默认实际 16:9；明确变更落到当前计划并重审。

文字规格支持 320x180、320px × 180px、320 by 180 pixels、320px width / 180px height、320 por 180 píxeles、宽320像素/高180像素及 aspect ratio 16 to 9 等明确形式；含明确像素单位但无法解析时阻断并要求澄清，不能忽略。target_specification 专用于当前目标，不混写历史数值。

标准 PNG 使用标准库核真实数据流/CRC/滤镜/像素；Windows 可用隐藏 GDI+ 解码 JPEG 等格式，其他环境可用已存在的 Pillow。缺解码器或超过 64M 像素/256MiB 预算明确阻断，不安装依赖、不以 hash 当解码。TXT/MD 需非空 UTF-8，DOCX 核 ZIP/CRC、主文档内部关系、正确内容类型、WordprocessingML document/body 与段落实际非空文本；接受标准和 strict Word 命名空间及合法主文档路径，任意非 Word XML 文本不能充当正文。PNG 解压失败返回结构化阻断，不向调用方泄漏未捕获 zlib 异常。PDF 等其他来源仍需实际阅读能力，不声称通用 hash 已完成所有容器解析。

## 语言判断

中文、英文、西语明确 Spain-only 或 Latin-only 目标均与双区域国际化西语冲突，短指令不需另加 language/voice 关键词。否定旧目标可跨引号、Markdown 标记和“不要只采用”等限定词；有明确来源归属的历史引述按材料处理。引号本身不能让当前指令免检，历史引述后出现的当前排他指令仍阻断。source/reference/history 的材料角色和实际 prompt 分开。

这是有界的显式表达检查，不是任意自然语言语义证明。地域、来源、剧情对白、引用标签与语言生产目标须分别判断，当前 semantic_review 仍必需；歧义和未覆盖表达交实际语义审阅，不伪称已自动证明质量。

明确历史 line/quote 的引用可保留原句；要求采用引句为当前语言目标时重新按当前指令检查。前置或后置“不要采用”属于否定该采用行为，不能反向误判为要求采用；“不要拒绝”及独立的当前尾指令分别判断，不借一个否定词免检整句。

## 迁移与验证

局部检查把 plan.inputs 和身份锁母版关联到实际消费任务；即使输入未重复写入 task.resource_ids，也必须核当前 subject、scope、reviewer 和审阅状态。仅从任务输出列表过滤资源不能免除这些输入检查。本地化配置内实际受检的 audio_references.file 与语义证据一样进入 checked_inputs，音频字节变化或丢失后旧记录必须 stale。

PNG 容器还核四字母块名、保留位、PLTE 唯一性及其位于 IDAT 前、IDAT 连续性；合法未知附属块及连续分块数据允许。asset_plan.check 的畸形输入容器在 API 与 CLI 均返回结构化 BLOCKED，不能依靠未捕获异常表示门禁结果。

原 2.2.0 包、全部失败证据与原状态保留。当前工具/规则变化会使旧回执及状态需要复核；不补造历史通过。真实已有素材可以 import + 当前 source_index 接入，不伪造过去调用；新生成/编辑不得伪改为 import。

```text
python scripts/run_tests.py --work-dir /任务/work/test-temp --report /任务/outputs/新回归报告.json
```

包根 unittest discover 收齐资产、本地化、F01–F15、N01–N07、规格/状态/文档健壮性及语言作用域六套，共至少 474 项；标准 runner 拒绝零测试、不足数量或漏套件。所有回归资料是 SYNTHETIC，不执行生图/收费/平台操作，不证明真实审图、真人独审、用户采用或平台效果。

明确语言扫描还覆盖 castellano de España / español peninsular 等排他目标；来源归属、否定/废弃要求与当前指令分别判定。引述或否定前缀不能遮住同句或后续的当前生效排他命令。规则扫描仍只提供有界的显式表达检查，实际语义审阅、声音和媒体质量须另有真实证据。
