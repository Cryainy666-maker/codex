# v1.2.0 候选独立复核

评审对象：work/同步最新版_v1.2.0/candidate-v1.json 冻结的两包；逐文件 SHA256 一致后审阅。只写本 independent 目录。

## 具体认同

1. **认同r10完整底座移植方案。** 相对baseline_prompt_r10仅新增remake路由文档、remake_contract模块、22项路由测试，修改入口/必要生成分流/三处程序绑定及两项fixture参数；无文件删除。fixed_export.py、reference_text.py、text_contract.py与r10原件逐字节一致。保留双语小剧本、字面值/占位、具体资源名及声画校验的新实现。render=6/check=7相对基线5/6推进，未套旧r6签名。
2. **认同豁免边界。** 实际差异只触及原片摄影参数设计及相邻摄影错落；当前完整来源映射先验证，原动作/声型、完整句、资源与语义校验仍在。source_transfer合法固定反打、未知参数、西语延长依据通过；伪源切点、加运镜、伪模式、缺映射、错误声型/漏句均被原22项正反例拦住。redesign缺摄影参数/同运镜仍拒绝。
3. **认同父映射与阶段继承。** 22项包含父事件/模式继承、阶段缺失/未知、analysis→script→prompts传递、script已采用单元不许重映、合法deleted/merged/replaced及非法处置控制，实际通过。
4. **认同r10出口保留。** 独立运行8组共106项：test_bilingual_script_view、test_bilingual_dependencies、test_script_view、test_partial_dialogue167、test_resource_display_names、test_literal_handoff_boundaries、test_r10_stage_controls、test_remake_routing；0失败0错误。r10全部测试本身未改，fixture仅增加可选project_id，未删断言。
5. **认同非摄影校验在直接复刻内继续生效。** 另做source_transfer交叉控制：@brooch占位被阻断；仅手部画面却宣称嘴可见被提示；修成合法局部画面/嘴不可见后对应误报消失。证据transfer-controls.json。
6. **认同总控接当前资产2.5.2。** 实际执行总控doctor，READY并返回prompt 1.6.7-a revision10、asset2.5.2及真实入口哈希。总控资产阶段继承当前专业pre_generate/deliver/production，未把文本本地化或提示词分段挂回资产门。另直接运行当前安装2.5.2的asset_flow export-handoff，使用本目录明确SYNTHETIC的两张色块fixture：无localization_profile、无提示词段，production结构交接STRUCTURE_PASS且产生两项实物引用；质量/绑定仍为false。只证明交接程序与契约可执行。

## 证据

- initial.md：交换前独立判断，未改写。
- candidate-diff.json及各.diff：候选对r10的完整差异。
- focused-tests.log / focused-result.json：106项实际运行结果。
- transfer-controls.json：直接复刻内占位/声画正反例。
- master-doctor.json：UTF-8原生捕获，当前依赖路径、版本与哈希。
- asset-cli-result.json / asset-handoff-SYNTHETIC.json：当前资产包真实CLI合成交接。

## 未决与范围

本轮同步及直接相关行为无确认缺陷，可交主控综合放行。作者全回归和正式workflow_gate由主控负责，本独审不代签其结果。真实三源内容分析、连续看听、生成图片视觉、原生平台与用户验收不属于本次合成控制，不声明通过。未改旧release、共享安装、原项目或生产媒体。
