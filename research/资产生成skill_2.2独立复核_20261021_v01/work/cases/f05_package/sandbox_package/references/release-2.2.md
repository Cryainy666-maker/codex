# 2.2运行合同与回归入口

版本2.2.0，drama-flow/1接口保留，core实现1.2.0；随包本地化模块1.1.0。仅基于2.1.0当前包修复F01–F15，不安装或读取其他技能。安装区只读，所有记录、测试临时目录、报告和成果放任务区。

## 正常路线

1. 用init_asset_task接真实决定和源文件，填写当前采用基准、需求、已有素材与能力。初始化只建待填记录和downloads/work/outputs，不造授权或通过。西语分支另建work/localization.json并挂到settings.localization_profile，初始仍未定。
2. 选定需求并写完整plan。plan检查返回current_plan_fingerprints，只是当前摘要，实际首检后再把对应摘要及真实证据落入first_review。two_reviewers须有规范化后不同且非空的两人标识与足够共识记录；未知政策名拒绝。
3. 西语分支填写真实本地化配置。生成前主门会以production核配置和本需求完整prompt、分阶段prompt及当前源文件摘要。未完成时返回localization_reports内的semantic_subject_sha256；真实审阅后在semantic_review或entries登记status=pass、reviewer、scope、subject_sha256、evidence=[{path,sha256}]。源/稿/配置变化后旧摘要不适用。多个需求可以各自保存匹配条目，不能伪填用户原答。
4. 实际调用前执行以下命令，保存新的成功回执。记录未齐时BLOCKED，不能调用生成；保存回执也不是授权或服务使用证明。

```text
python scripts/asset_plan.py check --project /任务/project.json --action pre_generate --requirement CHR01 --report /任务/work/CHR01_pre_v01.json
```

5. 仅在已授权时实际调用并保存新版本。每条新生成/编辑资源的provenance带precall_receipt={path,sha256}；每次calls带requirement_id、plan_sha256、step_id（默认main）、tool、完整prompt、actual_inputs及真实调用标识/不可得原因。plan_sha256取该成功报告prepared_requirements中对应需求值。
6. 实际逐图审阅、技术检查及采用事实完成后执行deliver和production交接。新生成/编辑会重核回执与同版方案、历史调用时的权限/能力记录、首检/独审、实际操作/tool/prompt/输入；当前权限撤回不被错套成历史调用从未获准。没有回执不能补造旧检查。

```text
python scripts/asset_plan.py check --project /任务/project.json --action deliver
python scripts/asset_flow.py export-handoff --project /任务/project.json --mode production --out /任务/outputs/资产交接_v01.json
```

## 计划输入与实际调用

plan.inputs继续用resource_id或reference_id二选一及purpose。锁定母版须与目标entity_id/kind一致、真实存在、技术和视觉均pass且对应当前文件；变体必须传锁定母版。edit至少有一张真实计划输入作为底图。输入图和所选研究图均需要可解码，观察与原创性仍由实际看图判断。

调用记录actual_inputs每项的id采用对应resource_id/reference_id，file={path,sha256}，purpose真实说明。已有资产输入可在provenance.resource_inputs登记；研究来源、编辑底图仍各用原字段。编辑底图必须同时进入edit_sources及实际输入。程序核这些关系，不证明服务端真正消费图片。

默认一条main调用，其tool/prompt/输入集合必须与plan完全一致。确需分阶段时在plan.call_steps写非空列表，每项为{id,tool,prompt,input_ids}；input_ids来自plan.inputs，合计覆盖实际计划输入。每次call.step_id对应已冻结步骤，所有必要步骤均须有记录。修改调用文字/参数或输入先修订方案、重新审阅并保存新回执，不能拿旧回执套新调用。

例（字段示意，不代表已生成或采用）：

```json
{
  "schema_version": 1,
  "operation": "generate",
  "precall_receipt": {"path": "work/CHR01_pre_v01.json", "sha256": "实际回执摘要"},
  "resource_inputs": [{"id": "BASE01", "file": {"path": "outputs/base.png", "sha256": "实际图片摘要"}, "purpose": "认可母版"}],
  "calls": [{"trace_id": "明确为本地的追踪号", "requirement_id": "CHR01", "plan_sha256": "成功报告中的计划摘要", "step_id": "main", "tool": "实际工具", "prompt": "与冻结方案一致的完整实发文字", "actual_inputs": [{"id": "BASE01", "file": {"path": "outputs/base.png", "sha256": "实际图片摘要"}, "purpose": "实际传入母版"}], "native_call_id": null, "native_call_id_reason": "真实不可得原因"}]
}
```

## 实物技术门与证据

plan.target_spec支持{width,height,aspect_ratio:[16,9],format:"PNG"}；target_specification仍保留可读说明，旧文字中明确的160x90/160×90及16:9也被解析。资源自己的target_spec不得覆盖或抵触需求目标。人物/动物/道具默认实际16:9；经用户明确变更的规格须落到当前方案，不暗降标准。

标准库PNG检查实际数据流、CRC、滤镜、尺寸和比例，支持非交错PNG常用灰度/RGB/索引/RGBA深度。Windows可使用系统GDI+在隐藏进程中读取JPEG等格式并完成像素解码，不打开桌面窗口；此路径已用包内真实JPEG测试。其他系统/格式可使用已可用的Pillow完成verify/load，未有解码器时明确阻断，不安装软件，不以文件名或hash推定可解码。损坏的标准PNG不降级交给宽松解码器冒通过。最多64M像素、文件与标准PNG解码预算256MiB；超限须换具备能力的实际验证流程，不能冒通过。

TXT/MD源必须为非空有效UTF-8；DOCX检查ZIP容器、CRC、必需成员及正文XML/非空文本。它们不证明选对采用稿或剧情盘点无遗漏。PDF等其他来源仍需实际阅读能力，不把通用文件hash检查解释为所有容器解析已完成。

pass审阅的reviewer/scope必须非空，证据不能为零字节或纯空白，摘要对应当前实物。衣装2–3图按实际文件内容身份去重；同一图可以兼具体态/脸/衣装用途，但不能同款重复计数。程序不认证真实审阅者身份、脑内独立、参考热度、图像语义或用户采用。

## 局部推进与状态

asset_flow check --task-id会核选定任务及真实依赖闭包，未相关的pending需求不会阻断它；全批deliver/production交接仍检查完整当前范围。报告outputs合同及已交付整表改变，会使旧记录stale，不意味着未变图片要重生成。

record与status均要求当前受信阶段的完整tool_inputs身份/摘要集合，普通文件不能顶替；缺工具、工具规则变动或旧版本结果须复核。此包仅登记自己实现的asset_inputs专业阶段，不假装能验证其他技能的报告来源。可编辑JSON不提供密码学执行证明，补齐清单也不等于真实工具/人工已经运行。

## 旧数据与回归

保留原2.1包、原失败样例和原状态；在新任务副本显式接收。真实已有素材可按import+当前source_index接入，不补造历史calls；新生成/编辑不能伪改为import逃避回执。已知失败、HOLD、候选和采用状态继续保留。2.1的生成回执/状态不能直接冒称符合2.2新门，迁移后重新核对应范围。

```text
python scripts/run_tests.py --work-dir /任务/work/test-temp --report /任务/outputs/regression_v01.json
```

该入口发现资产、本地化、F01–F15正反例三套，零测试/不足100或漏套件失败。包根unittest discover也可完整发现。测试媒体、问答、授权、研究、审阅及调用全部标为synthetic，临时文件放包外，不执行生成/付费/平台操作。运行报告仅证明这些确定性用例，不代替真实媒体和用户验收。
