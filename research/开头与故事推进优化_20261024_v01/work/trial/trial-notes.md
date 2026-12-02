# v1.1.26 隔离文字试跑

状态：文字候选已冻结，待主审。未改正式稿/技能/安装版，未导Word，未录音、生成图像或视频。

## 范围与阅读依据

采用维护源 hit-drama-novel-adapter v1.1.26，已读SKILL及最高约束、分析方法、独立小剧场、主线宣传钩子、旁白页。安装版未使用。开工trial gate由主审提供已通过。
已顺读只读对照49拍：EP01两场21拍、EP06末4拍、EP07全12拍、EP17全12拍。中西逐拍判断；只修3拍，不硬凑删改。
必要核源为本项目script-v2的EP01/17/25及cast-v2；源SHA如下。英文基准DOCX本轮未重读，未作逐句回溯断言。复用主审提供的此前实际原片覆盖；本轮没有重看原视频，也没有新增观看或试听证据。完整稿自身status已标注原片连续视听待核，本轮不升级。
只读对照目录：C:/example/workspace/短剧/02_技能/06_技能研发记录/正片创作与独立小剧场融合_20261024_v01/work/beast-trial/work
25集核源目录：C:/example/workspace/短剧/10_短剧项目/兽王/00_相关制作记录/兽王_新技能改编_20261024_v01/work
- main-script.json（work）：a2382da5198fa71cb0a93719010bf5f6846f1d3ee671953c56b54694654d49f8
- main-cast.json（work）：48223f6429a32c50aea3555437e2e3f8881a345500b56327c1fa1ca2444f8b93
- skit-script.json（work）：192bed8967073f5f684893c467fee2a4ecd716874f64398dce4e9e750eeb662f
- skit-cast.json（work）：9313574114559f3035174214eedc781b79fd2dec554f967267b6a340030ba435
- script-v2.json（work）：0ed7e99d41069ff5ea6ed70f061c4be8552710e68eed8284039679447f757cfa
- cast-v2.json（work）：4e944431a2d1f090be2bf0cfd6b803719ebc54673070815cf9bbda4ffabfe473

## 正剧改前 → 改后

### EP06-S01 第3拍
- 改前 ES：Me preparé para el dolor en la mano. Lo que llegó fue una punzada insoportable detrás de los ojos. Me los cubrí, casi sin poder respirar.
- 改后 ES：Sentí una punzada insoportable detrás de los ojos. Me los cubrí, casi sin poder respirar.
- 改前 中：我以为疼的会是手，双眼后面却突然传来难以忍受的剧痛。我捂住眼睛，几乎喘不过气。
- 改后 中：双眼后面突然传来难以忍受的剧痛。我捂住眼睛，几乎喘不过气。
- 理由：删去“我以为会手痛”的重复预解释；紧接OS仍完整提出手被刺穿、为何眼痛的免费末问。挡钉、流血、眼痛及捂眼关键动作保留。

### EP07-S01 第7拍
- 改前 ES：El gatito apoyó una pata sobre mi brazo. La marca de fuego en la palma se calentó, y el dolor de los ojos retrocedió lo suficiente para dejarme pensar. La herida dejó de sangrar. No había dejado de dolerme por completo, pero ya podía abrir la mano.
- 改后 ES：El gatito apoyó una pata sobre mi brazo. La marca de fuego en la palma se calentó, y el dolor de los ojos retrocedió lo suficiente para dejarme pensar. Ya podía abrir la mano.
- 改前 中：小猫把爪子搭在我手臂上。掌心的火印热了起来，眼痛终于退下去一些，让我能想事情。伤口也不再流血。我并没有完全不疼，但总算能把手伸开。
- 改后 中：小猫把爪子搭在我手臂上。掌心的火印热了起来，眼痛终于退下去一些，让我能想事情。我总算能把手伸开。
- 理由：保留爪子接触→火印发热→眼痛部分缓解及能张手；止血交给下一拍阿尔芭当场报告，删重复“不流血”与“没完全不疼”。仍是局部缓解，不是治愈。

### EP17-S01 第9拍
- 改前 ES：El peine seguía en mi bolsa. Lo dejé a la vista, sin acercarlo a sus bocas. Tras un rato, una cabeza apoyó el hocico junto a mi rodilla.
- 改后 ES：Saqué el peine de mi bolsa y lo dejé a la vista, sin acercarlo a sus bocas. Tras un rato, una cabeza apoyó el hocico junto a mi rodilla.
- 改前 中：梳子还在袋子里。我取出来，让它们能看见，却没有往嘴边伸。过了一会儿，一颗脑袋把下巴靠在我的膝边。
- 改后 中：我从袋子里取出梳子，让它们能看见，却没有往嘴边伸。过了一会儿，一颗脑袋把下巴靠在我的膝边。
- 理由：西语原文“梳子还在袋里→放在眼前”省略取出，原中文已明确取出。本次两语对齐写明物件状态衔接，不增加剧情。

另补主角色表一条：ANGEL直接复制完整cast-v2原条目。EP01-S01第8拍泛称“兽王们各叼碗出门”对应EP25-S01倒数第2拍四兽出门，其中有无声神谕鹿；不能只按speaker筛角色漏掉它。其余原角色条目完全保留；没有增加狼头身份映射。
保留：EP01的预告→数小时前结构、换牌/滤镜误导、主动照护、录像知情依据；EP06挡钉→手伤→眼痛；EP07先缓解再解释精神核心/印记，不揭责任人；EP17尊重拒触→让出食物→自主靠近→可随时停的完整行为因果，末尾狮子争宠。EP07末当时认知变化保留，不为减量删除所有情绪落点。

## 独立小剧场

既有索爪开饭4拍保留：阿尔芭端碗索爪，巨狮收吼轻搭爪尖，获得饭碗并坐好；同照护/误认/力量反差，眼前小目标自行闭合。script/cast均按字节复制；未改人物条目或元数据。
估时仍约8—12秒：La pata / Buen chico两句约4词，声音约2秒，巨爪停顿、轻搭、落碗坐好约6—10秒，声画可重叠；非实录。素材需求仍是阿尔芭、巨狮、幼兽舍、桌/粮碗和爪掌接触表演。本轮未核现成图像/声音文件是否可直接用，未新增资产事实。

## 主线宣传钩子

采用依据：EP01-S01第8—9拍已有兽王叼碗跟随及院长警告；script-v2 EP25-S01倒数第2拍写小兽形态各带折叠碗出门，最后一拍为场外观众反应。照护驱动跟随有主稿实据。
改写范围：把院长的先前警告与出门结果并置为一个门口短事件；正文原台词重新表达，新增“众人后退→出门露碗→阿尔芭催晚饭→院长让路”的宣传表演组织，未登记为正剧情节发生事实。选镜聚焦狮/蛇/三头狼，神谕鹿不在这个镜头范围；并不更改四王设定，也未展示人形、契约或眼睛封印答案。
人物选择与结果：院长保护公众，阿尔芭继续带被她照护的兽去吃饭；兽自己携碗跟随，危险警告落到晚饭反差。无治愈、驯服全体或攻击胜利承诺；不把忠诚者改成背叛者。
promo角色为本轮main-cast原条目精确子集；包含可见无声的ELIO、SILAS与三头狼M/R两条、发声ALBA/DIRECTOR。未仅按speaker过滤。
预计12—16秒：共16个西语发声词，警告约2.5秒，阿尔芭回应约4秒；门口遮挡与揭碗约3—4秒、继续走/让路约3—4秒，部分声音与动作重叠。未实录，最终时长以自然表演为准，不要求加速。
素材缺口：出口庭院/传送门及兽舍方向；阿尔芭、院长、场外群演；三兽小兽形态、各可叼碗（蛇叼碗需专门验证姿态），空碗与遮挡揭示。不能从文字角色表推定图像或音色可用；未调用生成或平台。

## 非兽王成人关系短例

betrayal-example明确全新虚构：贝拉折卡隐去伴侣姓名，以“马特奥约我”试探；诺拉展开现有卡片，以同一物件的完整文字当场反制。隐藏→试探→查证→落点，不靠未拍正剧解释。马特奥忠诚设定保持，既不出镜也无声，不混入兽王cast。
两句共16个西语词，自然发声约6—7秒，展示/展开/反应与声音部分重叠，预计10—14秒。未实录。素材缺口为两位成年女性、餐厅门厅及可清楚读字的订位卡；马特奥无影像/配音需求。

## 验证与限制

本执行者完成文字顺读、最小改动定位、JSON重读、49拍与声源检查、cast子集逐条相等及小剧场字节一致检查。主审另做独立语义复核、Word导出/渲染与程序门禁；当前不声称技能正式验证完毕、真实配音/连续观看或商业吸睛有效。SHA只证明冻结字节，不证明内容采用。
以下列出7份JSON的冻结SHA；本notes自身SHA另由冻结报告回传，避免自指哈希。
- main-script.json：3b7d7f11b9e4ef7b476c43a1ff58791e4f246196143ac2f46875b721b32a31e2
- main-cast.json：2e13b9b31f9a55d95e77d4814f9bfc5cb8c4d906d740eef22592095d2d582278
- skit-script.json：192bed8967073f5f684893c467fee2a4ecd716874f64398dce4e9e750eeb662f
- skit-cast.json：9313574114559f3035174214eedc781b79fd2dec554f967267b6a340030ba435
- promo-script.json：ce1c0dc12c243fa068d7647df04a51bb63cb486f22bbc4886196aba350130d23
- promo-cast.json：102a7e3b79d46ec756cf6ac30581830d85b5769ec32aff6da12164fb37af95f8
- betrayal-example.json：70c2f7a8427b2f648c259a378f5466530734c10498485db3452bb6cd3d68e0e7

## 主审局部修订 v2
宣传第1拍仅将“碗被门槛遮着”改为“嘴边物件暂隐在门内暗处”，避免门槛不合理遮挡兽口；跨出后食碗可见的事件与顺序不变。上方SHA为作者v1冻结，原稿和notes已保留在trial-source-history。当前promo-script SHA为fc4facc438c3e5b4a5df630088c37f24905de59995dae47bfa78fc2c63b1758b。
