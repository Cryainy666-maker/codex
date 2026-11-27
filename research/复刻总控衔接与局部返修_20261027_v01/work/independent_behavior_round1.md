# 独立行为复核：首轮候选

检查对象：outputs/复刻总控_v1.3.0/drama-remake-adaptation-pipeline/scripts/pipeline.py。测试唯一写入 tests/test_forward_independent.py，复用既有阶段夹具与离线 gate mock，未修改主代码/既有测试、未操作已有项目/平台/草稿。

运行：bundled Python 以 -X utf8 -B 执行 unittest discover -s tests -p test_forward_independent.py -v；临时夹具限制在本任务 work。首轮 11 项 8 通过/3 失败，补充采用映射篡改和合法声音写入正例后，13 项 9 通过/4 失败，耗时26.910秒。失败没有通过修改期望消除。

## 四个确认缺陷

1. **同码允许换成别人声音。** `test_binding_rejects_different_file_for_same_adopted_code`：已采用 plan 中 A1 是女主本人声音文件，回执改另一 WAV 和 entity_id，只保持 A1 与 native_node_verified=true，仍放行。当前代码核 code 集合但没有核计划绑定的真实文件/主体。应从采用专业引用计划取文件身份与主体（若有），与实际回读引用逐项核对；图片同理。
2. **映射可改后缩小影响。** `test_changed_adopted_map_cannot_silently_drop_second_episode`：共用礼服的采用 map 原有两集消费者，改 map 删除第二集全链、刷新 request.sha，仍 READY。当前只要求 map 路径曾被采用，缺采用快照哈希绑定。应核当前字节等于当前采用文件哈希；若要修改映射，先走该专业映射的真实版本/审查更新，不能自称 coverage_complete 后用旧采用身份。
3. **替换绑定不撤回旧生成与剪辑。** `test_replacing_binding_invalidates_existing_generated_consumers`：全链到 sound verified 后，以另存回执将 binding 的 storyboard_id 改成新目标，generation 仍 verified，后续也仍可视为完成。应按真实上游身份变化失效消费者；同内容幂等重试应保留。需避免一律重生：先置 needs_recheck，再按专业证明决定复用或重做。
4. **声音交接允许换项目/草稿。** `test_sound_cannot_redirect_to_another_draft`：维持 timeline 字典，改 target 为另一项目，并提交另一个 draft_files，仍通过。应绑定 roughcut 的真实目标、native 草稿集合、画面交接身份；合法声音修改只允许该集合字节的已审 before/after，不可借同一 GUID 字符串认领任意草稿。

## 已通过的关键正反例

- 工具更新保留五阶段原答、delivery_id；定向 revalidate 后工具变化清零。
- 改稿与工具更新混合时拒绝，不洗白作品变化。
- 同礼服影响两集镜头/视频与必要边界，analysis/script/无关 BGM 保持采用。
- 依赖覆盖未知时 NEEDS_SCOPE_REVIEW，并拒绝 scoped_repair。
- 本人声音补充仅影响内部 binding/generation/roughcut/sound，不重写图像及文字阶段。
- 字幕保护 picture/dialogue 投影，声音仅基线更新；投影变化时拒绝冒充字幕局部修正。
- task success 未采用视频时拒绝。
- 离线四步串接成功仍只有原五次用户接受，控制器明确不认证媒体效果。
- 同一已登记原生草稿合法声音写入，可带 before/after 与专业证据推进保存基线，未误拒真实允许的声音修改。

## 证据边界

这些测试证明状态/版本/路径和回执合同边界，不证明图像或本人音色质量、实际平台绑定、视频生成质量、剪映加载、字幕渲染或最终耳听。伪媒体仅用于容器层测试；没有任何平台、付费或实际草稿写入。主代理修改中可能继续变化，本报告结论仅针对此次运行读取的候选；收到修正冻结通知后应复跑该13项，不另扩测试范围。
