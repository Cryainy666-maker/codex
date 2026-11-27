# 定向修复｜症状、前提与保护范围

来源：用户提供《镜头参数语言库》负面提示与二次修复部分，按当前字段和采用源转换。仅在当前文字矛盾或实际生成暴露相应症状时选读，不是每镜通用负面尾行；未看过媒体不能把推测写成已发现或已修成片问题。

## 先定位再改

先确定真实目标镜、症状和证据，核源、取景、动作阶段、前后状态、当前字段和绑定是否一致。优先修正相反的正向指令，再只限定受影响主体、部位和时间范围；保留非目标的源句、声主、动作、人物/道具、背景、必要光照变化与摄影意图。小改走[原返修入口](batch-delivery.md#返修分流与新设计)，改后撤回实际依赖旧判断，重开逐镜正文；不新增修复接口或自动签审。

## 异常分类用于定位

|类别|可定位的未采用异常／检索词|先保护什么|
|---|---|---|
|面部|五官闪烁 flickering features、脸型漂移 face morphing、口型错位 lip-sync mismatch、牙齿异常 deformed teeth、眼神失焦 unfocused eyes、僵硬 expressionless、过磨皮 over-smoothed skin、非采用异色瞳 heterochromia|当前身份、自然肤质、既有表演；已采用异色瞳或合法张口不能当异常删除|
|肢体|穿模 interpenetration、异常手指数 wrong finger count、反关节 reversed joints、衣物穿透 cloth clipping、重力异常 gravity error、无依据悬浮 floating|真实接触和承重；有源悬浮/残肢等采用事实保留|
|时空|瞬移 teleport、背景突变 background pop、无源光变 lighting jump、物件凭空消失/出现、服态倒退|真实前末态、当前手别、已完成动作；有源省时/换场/换装不是错误|
|光影与材质|过曝 blown highlights、死黑 crushed blacks、色温跳变 color temp shift、无源边缘光 edge glow、非采用油画/塑料感 painterly / plastic skin|必要暗部、既有轮廓光和本剧采用风格；不靠修复洗成统一光线|

这些是排查词，不能原样附成一串禁止词来替代设计。先核当前症状是否违背采用源，尤其是群众、原字、异色瞳、自然口部动作与有源超现实，不自动清除。

## 条件式短语

尖括号只示意本镜实际对象，作者须填真实代号/方向与范围；这些短语是表达素材，不能保证模型遵守。

|症状|先检查的原因|仅在适用时的写法|副作用与不可误伤项|
|---|---|---|---|
|焦点丢失|清晰对象、运动距离和既有移焦是否一致|在应持续清楚的这一阶段：`keep focus on <subject> through this movement`|已有rack_focus不能全镜锁同一对象；焦点变化仍按[运镜主项](camera-library.md#光学)设计|
|目线不对|看者知情、目标位置、门/遮挡和轴线|`<subject> looks toward <actual target/direction>`，在picture写必要转目过程|目标在不透明门后不能写直接看见脸；不要强制看镜头或每镜回头|
|道具消失|当前手别、接触、脱手/接稳时点|`<prop> stays in <subject>'s <hand> until the established handoff`，只限定交接前范围|不能整镜不离手禁止正常递交；后镜接真实结果，不重递|
|光线不一致|现有光源、开关/开门及换场变化|在稳定场次范围保留`key light from <direction>`及采用色调|有源车灯、灯灭或时间跳跃仍发生；色温不单独保证最终冷暖|
|面部漂移|当前人物/状态/图像身份是否错配|`preserve <subject>'s adopted facial identity across these frames`|不冻结必要表情，不把错误参考用“身份不变”加固；实图另核|
|动作抽搐或重置|起态、过程、末态是否冲突，是否重复完成|`continue the same <action> from its current phase to <actual result>`|不能只写smooth掩盖缺步骤；保留有源停顿、犹豫与真实新动作|
|手部异常|可见手、手物接触和承重是否合理|明确哪只可见手怎样握、松或接触；正常五指仅在当前身份成立时说明|不默认双手静置；局部手镜不补另一只手，不覆盖既有残肢或遮挡|
|口型错位|声型、真实声主、可见嘴与原词窗|仅可见现场发言者：`mouth movement follows this speaker's actual line`|VO/OS不套对口型；画外/肩手镜不强露脸；有源进食/张口保留|
|空间错乱|实际轴线、站位、摄影路径、前末态|在本次连续场面保持已有关系，写清同侧观察和真实可达路径|有源越轴/换场/移动不强锁；不使用“无跳位”掩盖无过程搬人|
|多余元素|是否确属无源新增，还是必要群众/陈设/文字|只排除具体未采用对象，如`omit the unrequested <object>`|不无条件clean background/no additional characters；保留必要人物、环境与剧情原字|
|油腻/磨皮|实际采用外观和光线是否被过度平滑|`visible natural skin texture, no extra beauty smoothing`|不把正常化妆、原有肤质或本剧风格视为错误|
|CG静态感|问题是表演/光线/材质还是摄影不当|先明确自然材质或源动作；确有摄影意图时才采用受控微晃并同步body/motion|不自动把固定机位改成微漂；固定观察、静态听者可以成立|

## 修复后的核对

保留范围的说明留在本次补丁与工作交接；可复制正文只放真正需要的制作信息，不追加“除以上修改外”等编辑说明。正文里已有相反锁手/锁焦/清背景要求必须一并修正，不能把新旧要求同时保留。

继续用原六域与quality的story、shot_purpose、action、space_state、sound_rhythm、wording，核受影响前镜→本镜→后镜、相应摄影链、原声与声音持续链。字段/关键词检查通过不关闭人工语义问题；真实媒体失败需实际复看修订结果后才可登记媒体已修。
