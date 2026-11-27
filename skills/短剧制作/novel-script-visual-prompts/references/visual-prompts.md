# 剧本提取、双语提示词与终查

本文件用于第二步。先读取当前剧本和项目世界档，完成清单，再逐项写提示词；下面模板中的变量必须换成具体设计，不直接交付模板或空字段。

## 清单与来源覆盖

记录来源文件/版本、集/场/段落范围、已读和未读部分。原文无编号时，在本次输入中使用稳定段落序号并注明；不编造页码、章节或已读事实。长文本按批提取，最后回到原文逐段查漏，不能只依据角色表、对话署名或剧情梗概。

人物表最小信息：`角色ID｜姓名/别名/称谓｜出现位置及类型｜身份年龄与明确外貌｜主形象/必要版本｜提示词或群体映射｜依据/设计补充/待定`。

- 可辨识的可见出场包括行动、无台词、闪回、镜头内可辨认的影像；无名但有独立职责的角色也提取，如独立参与事件的门房或书记员。
- 同一人不同称呼合并，但没有同一人证据时不要误并；不同角色共用“夫人”“医生”等称谓应分开。
- 纯提及、纯电话/画外声音列入核对表并注明“不需可视形象”；若后来实际露面，转为可见角色。仅凭名字出现不虚构其外貌。
- 匿名、同职、没有独立身份功能的群体可一套设计，清楚映射到哪些出场；有剧情区分的甲/乙不能被群体吞掉。叙事中作为角色出场的非人角色按其真实形态设计，不因此扩展成全道具或全动物制作。
- 每人默认一个主形象。闪回年龄、形态转变、身份伪装或承担剧情功能的关键衣装另列必要版本，写明来源与关系。同角色保持识别锚点；换年龄时按相应年龄设计，不让同一四视图出现不同年龄。

场景表最小信息：`场景ID/母景｜名称及别称｜全部出现位置｜固定空间锚点｜必要状态｜是否核心与理由｜提示词映射/待定`。

- 先列全部实际场景；按剧情关键性、重复使用、关键空间动作选核心，任一成立即可。只出现一次的审判、揭露或决斗地点也可能是核心。
- 非核心场景仍保留清单和本次未写提示词的理由。不要把“核心场景提示词完成”写成“所有场景已设计”。
- 同地不同称呼合并母景；室内/庭院等独立空间若不能由一幅母景清楚覆盖，保持各自可用视图关系。必要日夜、季节、毁损或关键布置另列状态，保留门窗、楼梯、通道和固定陈设的关系。
- `CHR001`、`LOC001` 等是文本实体ID；状态如 `CHR001-童年`、`LOC001-夜`沿用母实体，不代表已有图片。提示词标题用同一ID和版本，方便反查。

## 人物提示词：一套设计，两段完整文本

每个角色/必要版本先用一句话说明设计依据和设计补充，再给“中文提示词”“English prompt”。把布局和全部设计重复写入两段，确保任一段单独复制即可使用。不要求逐字翻译，但不能在英文擅加服饰、改年龄或删约束。

下列结构用于人类和人形角色。非人角色的两语提示词按真实结构改写：左侧为头部或主要识别部位高清特写，右侧为正面、真实90度侧面、背面的完整形态，后三幅同尺度；同一个体、年龄或生命阶段、形态及必要外观状态一致，背景和光照标准保留。采用该物种自然姿态及实际方向，完整展示实际存在的肢、尾、翼等边界；没有对应的胸部、骨盆、足尖、鞋履或衣装就不强填，不为套模板拟人化。有原文衣装则保留，无衣装不新增；把面部/衣料字段改为实际可见的识别特征、毛羽鳞等材质细节。

### 中文结构

```text
单张横向四视图角色设定表，纯色[具体颜色]背景，写实电影质感。左侧为[角色]胸部以上高清正面面部特写；右侧依次排列正面、真实90度侧面、背面的完整全身远景，头顶至鞋底完整入画，后三幅等尺度。四幅是同一人物、同一[年龄]、发型、体态和同一套服装，不是四个人或四套衣服。
[性别/年龄/身份及地区时代依据；身高感与体态；脸型、骨相、眉眼、鼻唇、肤色肤质、发色发型与识别细节；以具体外形描述性格气质。]
[从内到外的服装层次、剪裁与廓形、各部颜色、面料名称与织理、厚薄和垂坠；领口、袖口、肩腰与下摆结构；缝线、扣件、刺绣、鞋履、必要配饰及有依据的磨损。]
自然中性站姿；侧视头、肩、躯干、骨盆和足尖同向，背视头身背向镜头；清晰均匀的中性照明，保留面部、织物和服装结构细节。全身取景不截头脚，左侧特写保持清晰面部细节。
```

### English structure

```text
A single horizontal four-view character design sheet on a solid [specific color] background, with photorealistic cinematic texture. On the left, a high-resolution frontal chest-up facial close-up of [character]. On the right, three complete head-to-sole full-body views arranged in order: front, true 90-degree side profile, and back, all at the same scale. All four views show the same person at the same [age], with the same hairstyle, physique and exact outfit, rather than four people or different outfits.
[Gender, age, role, regional and period basis; build, facial structure and features, skin complexion and texture, hair, and identifying details.]
[Clothing layers, cut, silhouette, colors, named fabrics and weave, weight and drape, neckline, cuffs, shoulders, waist and hem, seams, fastenings, embroidery, footwear, relevant accessories and supported wear.]
A natural neutral standing pose. In the side view, the head, shoulders, torso, pelvis and feet face the same direction; the back view faces away from the camera. Clear, even neutral lighting preserves facial, textile and garment construction details. Complete full-body framing without cropping the head or feet; the left close-up retains sharp facial detail.
```

实际英文必须把所有变量写成具体内容，不跨语言转引。上面方括号是编写时的语义提示，不是最终提示词的一部分。

“写实电影质感”指可信皮肤、面料、材质与摄影层次，不用戏剧性暗光遮住设定信息。“全身远景”指后三幅完整全身取景，不要求特写也拉远，更不把人物缩成无法辨识的小点。三全身统一尺度；特写可独立放大。不要加剧情布景、动作戏或未要求的多套造型。

## 场景提示词：具体空间与可追溯状态

每个核心母景/必要状态先列ID、出现位置、核心理由、世界档版本和设计依据，再各给一段完整中英文提示词。场景采用单幅概念图，不套人物四视图。

### 中文结构

```text
[场景名称/状态]的单幅场景概念图，写实电影质感，[具体地域与时代/架空依据]。[建筑功能、承重或结构、墙体屋顶门窗、空间尺度和固定锚点]；前景[具体元素]，中景[主要活动空间与通行关系]，后景[纵深及出口/相邻空间]。[墙、地面、金属、木材、玻璃、织物等实际需要的材质、纹理、接缝和磨损]。
[时间、天气；真实光源及所在位置和方向；光线软硬、色彩关系、遮挡形成的阴影方向、合理反射与明暗层次]。[摄影机所在位置、高度、景别、观看方向及透视/焦段效果]，使[剧情需要辨认的空间关系]清楚可见。[必要状态、固定陈设及环境氛围的具体表现]。
```

### English structure

```text
A single scene concept image of [location and state], with photorealistic cinematic texture, based on [region, period or fictional setting]. [Building function and construction, walls, roof, doors and windows, spatial scale and fixed anchors.] Foreground: [specific elements]; midground: [main usable space and passage relationships]; background: [depth and exits or adjoining spaces]. [Relevant materials, grain, joints and wear.]
[Time and weather, physical light sources and their positions and directions, softness, color relationships, occlusion and shadow direction, plausible reflections and tonal structure.] [Camera position and height, shot scale, viewing direction and perspective or focal-length effect], clearly showing [the required spatial relationships]. [Necessary state, fixed furnishings and concrete atmosphere details.]
```

实际交付写完整具体英文，不跨语言转引。只描述该视角可见的结构；不要强求单镜头看全互相遮挡的空间。光影必须有物理来源，不用“史诗光”“高级氛围”替代。机位服务地点用途，不能只加一个镜头品牌；焦段仅在确有用途时写，不机械塞固定参数。母景状态或机位变化不应镜像房间、挪动门窗或无故改变建筑。

## 冲突与终查

关键矛盾记录：`来源A及定位｜来源B及定位｜受影响角色/场景/状态｜需要决定的差异｜可继续项`。只暂停相关设计，不把未解决的分歧藏进英文，也不拿世界档的建议覆盖剧本事实。无需确认的细节按依据原创设计，标明“设计补充”。

从原文→清单→提示词反查，再检查两语：

1. 已读范围可追溯；每个可见角色和实际场景均登记；别名、群体、无台词、闪回、提及与纯声分类正确。
2. 每位应设计角色/状态有中英两段完整提示词；每个核心场景/必要状态同样有两段。排除项和待定项有理由，未读内容保持未完成状态。
3. 人类/人形单图“一个胸上特写+三个完整全身”明确，左右布局、真实90度侧面、三全身同尺度、同人同装同龄、纯色背景与中性光齐全；面部及面料具体。非人按上述真实形态适配，识别特写、三向完整形态及一致性齐全，两语均无不适用的人体或衣装要求。
4. 人物外形、服装、建筑、设施和生活细节符合当前时代与阶层依据，跨时代例外有原文或用户决定；场景有材质、物理光影和明确视角，空间锚点不漂移。
5. 中英身份、年龄、状态、服装、颜色、构图、光源和空间关系等义；没有残留变量、“同上”、跨语言转引或英文独有设计。
6. 交付只说明本次真实文本工作、保存结果和未决项；未调用生图、未看真实成图就不声称图像布局、脸部一致性或视觉效果通过。
