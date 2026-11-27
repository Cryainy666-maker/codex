# 融合逐项讨论记录（未收主审初判前草稿）

本件承接已冻结initial.md/json，不倒改初判。初判六项是固定分母，不删分歧或pending。当前尚未收到主代理本轮初判，不能把以下单方建议称为双方认同。

## 冻结后收到的实现事实

主代理提供其对1.3.2代码的核对：continuity_targets现有current/previous/next逐镜字段、segment.continuation.state/edit_plan/speech_boundary；rendered_text是整个render_segment文本，已绑定global_scene/constraints；尚无专门segment.global_scene/constraints审稿锚点；render_segment已输出段首global_scene/constraints和八栏，state_usage追加画面。本人未独立读源代码，引用为主代理实现核对，不作本轮新功能已实现。

据此建议最小接入：复用constraints写实际素材职责、例外与不继承内容；global_scene写本段必要世界关系/初态；不新建职责表或全员状态表。需要时仅加两个当前段首审稿锚点及实际相关邻段端，方便six-domain checked_text精确引用。整段指纹本已覆盖，不能说是新增指纹绑定。程序核字段当前性与覆盖，人核图文职责/世界关系/投影是否相容；不因新增锚点就宣称语义自动检测。

## 重点冲突与处理候选

|固定项|冻结后补充或待讨论冲突|本搭档当前立场|双方状态|
|---|---|---|---|
|F1|state_usage现语义只针对多参考，扩大为全职责会双轨；“文字优先”可能掩盖真实采用资产冲突|现constraints职责＋既有源事实；先解决冲突，明确图的哪些特征被继承。文本排除姿态不保证模型真能排除|pending|
|F2|整段渲染已绑定段首，但缺精确段首checked_text锚点；给每镜复制全局事实会增噪|加最少审稿锚点；只读适用关系，不强制每镜/全员重复|pending|
|F3|最终分段可把临时人物变反复人物，甚至产生真实图/声音缺口|返回同一appearances、码表/需求与voice_routes；新缺图留pending，不为完成方案擅生成；既有采用资产不删不重码|pending|
|F4|固定机位拍坐→站的中景可能截头|合成例镜1修为中全景，起初即容纳站稳头顶、椅子与脚部动作范围；保留初判错误记录|pending|
|F5|三态混入现pass/NA会让unknown假通过；unknown也有不同交付门槛|人工reason/findings写满足/违反/不可判定，不适用另外说明；违反阻塞，事实未知沿pending机制。identity_conflicts仍阻断delivery，source pending/缺音的文字交付按现有条件，pre_generate不放松|pending|
|F6|文档先行可能被误说门禁已实现；直接新schema会扩维护面|只方案；后续副本实施前读代码确定最小diff，合成/程序/文字与真实媒体分别放行|pending|

## 合成样例修正版的必要变化

initial.md镜1的镜头栏改为“Image1002为主要对象，中全景；固定画幅从一开始就容纳其站稳后的头顶、窗端椅子和双脚所在范围。Image1001肩背局部在左前景，右手信封在画外。”镜2保留中近景反打。镜1运镜仍固定，坐→前倾离座→站稳的动作和镜2不重演不变。

这使文字几何论证更稳，但仍无真实场景尺寸、椅背/桌沿遮挡、镜头参数和媒体，所以不能记真实几何/时长通过。最终正式方案应给八栏完整修正版，不让用户自行拼修正条目。

## 实际验收声明

本轮实际做了文件阅读、独立方案冻结及文字自查；未做技能代码改动、回归测试、实图查看、原声试听、平台绑定或Seedance媒体生成。六项一致比例尚未计算。最终讨论只可得方法推荐，不可承诺完美或成功率。
