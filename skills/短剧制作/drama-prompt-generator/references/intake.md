# 开工与只读交接

三份任务JSON：project记录来源/范围/采用/配置；resources记录实际素材和独立voice_routes；batch记录采用内容索引、创作镜头、读取和检查。安装目录不写任务。

## 开工方式与原片

当前采用剧本与可识别资产足以开始图片代号、人物盘点、音色设计和提示词创作；普通任务无需原片、ASR或切点表。交付是提示词及配套HTML，实际资产、音频、视频生成和平台操作按对应授权执行。音色提示词先设计，缺录音不阻断文字设计；细写前对完整采用源列出实际需要的人物、场景、道具与确需状态，逐图核对身份及状态；既有pending_images记录真缺、identity_conflicts记录不明，不猜配。compose-context的image_inventory显示已登记活动图片及已给目录中的未归属候选，未给根路径为not_checked，存在只证明文件存在；不访问Audio，也不证明源需求齐全。写词仍按图片齐备正常用码，缺图最终汇总；普通单段人物不另索图，总控绑定的主配角需图状态例外。细分后只复核新增状态与重分段需求；缺失或未采用素材的实际生成条件继续按事实限制，不在提示词里加工作提醒。

先查本任务当前要求、采用记录和可读输入。已有明确方向就沿用；只补问真正缺失、冲突或本次改变的条件，不把已定的模型、段长、语言、画幅等规范重新交给用户确认。“怎么全是女主”“走路太久”先作为问题反馈，核重复用途和节奏，不解读成“只准拍她”或新增剧情授权；“从下车开始”是已明确的起点方向，沿用当前采用源设计。截图只约束实际被要求参考的方面，不自动替换已采用声句或整场来源。仅有原片附件不代表要复刻；“复刻”未说明是剧情、风格还是逐镜时，也只澄清这个差别。

确实不能从当前要求判断时，一次简短询问：**“本次提示词按哪种方式制作：按采用剧本重新设计镜头，参考原片的指定部分，还是按原片逐镜复刻？”** 提供下列选项；用户自由回答同样有效。

|方向|原片与后续处理|
|---|---|
|按采用剧本重新设计镜头|不需要原片，继续本技能。空间来自剧本可证事实及本项目采用设计；无依据的左右、遮挡、距离不冒充已看实景。|
|参考原片的指定部分|按参考目标核已提供的原片、相关片段或截图是否足够且可读，以及参考范围与方面；已明确的不再问。仅参考静态站位且截图足够时不索取整片；截图不能证明动作过程、节拍、切点或真实音画。只在实际看过的范围使用观察，不从报告、文件名或旧剧反推画面。缺必需参考或不可读时指出具体依赖，继续不依赖该参考的输入核对；取得用户明确改按剧本设计的决定前，不擅自降级或声称参考已落实。|
|按原片逐镜复刻|需要对应原片及明确范围；先核总控采用的当前来源映射，按[原片直接转译与重设计](remake-routing.md)在本技能内执行source_transfer/redesign。缺有效映射或必需原片时保留依赖，不伪造兼容模式、镜数或切点保真。该分支不自动授权整条制作链、生图/音视频调用或平台操作。|

询问由执行者完成，不让用户填内部字段。把真实答复及适用范围记入现有当前要求文件或`project.adoption.basis`，不另造重复表格、必填配置或“用户已确认”占位值；必要答复未到时保持未决，独立的素材核对可以继续。续做沿用该任务当前有效决定，换剧重新核输入与配置。

有原片、无需原片、文件存在和规则回读都不替代现有审稿与采用门禁。原片截图只能作来源参考，不能冒充本项目生成并采用的尾帧；没有生成视频和实际尾帧仍只输出延续计划与待核。

## 小说直接出提示词

用户只交小说并委托直接做提示词时，先按本技能[小说入口](novel-to-prompt.md)完成表达转写和审阅，再接下列标准结构；不索取一份用户另做的剧本，不把整段小说重标VO或从散文猜发声者。接收当前制作语言、范围/版本依据、人物/声源及连续性、配套小说来源取舍记录。小说原件、来源记录和当前稿须列为本任务通用workflow_gate真实依赖；beat/source_pointer只支持回到当前稿，不能冒小说语义覆盖已被本程序原生验证。固定声句/声型/声主后镜头端不再改词，故事和容量问题回唯一上游同步，旧句从活动源退出再重新导入。已采用剧本路径及无图文字路径保持。

统一工作流中，剧本来源与规范 JSON 不同且当前规范稿属于 intake 的非 primary 来源时，必须沿实际来源绑定专业交接：原文保真提取使用 `--extraction-handoff`，本地化使用 `--localization-handoff`，改编使用 `--adaptation-handoff`。既有项目可在 `intake-bind` 同时传对应参数，调用方负责准备真实记录，用户不手填内部字段。保留模式允许提取或本地化交接二选一；迁入只用本地化交接，改编只用剧本改编交接，不把一个环节冒成另一个。直接创作时复用专业校验器核当前来源、采用与审阅，并将返回规范稿路径及 SHA 与项目实际 `sources.script` 精确比较；缺少交接、当前依赖或校验失败阻断。专业交接按统一工作流的实际技能根定位校验器，共享配置无效、技能根冲突或依赖缺失时明确阻断，不回退到其他安装。独立技能不绑定此类交接时不依赖其他技能，既有内容可读、核和交付。

## 接受什么

仅提供完整采用剧本、未提供任何资产图时，由接收者在任务内建立prompt-assets/1空items交接，明确这是本次文字先行输入，不冒充上游已交齐。完整读稿并核已有锁码后，提取必要人物/场景/道具/状态，粗段盘点区分单段与反复，再用原pending_images登记正式图片需求；新码按源首次需要顺序沿用现有分类起号。普通单段人物不进补图需求，总控绑定的主配角需图状态例外。必要未定项集中问一次，未回答前不写依赖该缺口的内容，其余可继续；不为无关外貌、缺音频或没有原片阻文字。空间依据用source_script或真实审阅的adopted_design，不伪称source_frame。未提供图片记录在当前要求，不把image_input_scope的not_checked改成已盘点；不可读或部分目录保持未检，不把未知候选全判缺图。

采用剧本支持当前上游同源结构稿：最外层episodes数组（可直接数组），每集`episode/scenes`，每场`id/heading_es/beats`，beat有`type/speaker/es`（通用原句可用text）。type为action、dialogue、offscreen、vo、os；无声动作不当台词。每集至少保留一条真实动作或声音beat；空集在创建任务前明确拒绝，不静默跳过或补写。个别空场与本集其他有效内容可以共存。程序从该结构保留全部原句、发声者和声型，不从散文猜谁在说话。

## 开工选择旁白路线

这部剧的旁白怎么做？

1. **旁白单独后配（视频只出对白）**。选 `dialogue-only/1`。完整台本保留旁白、内心独白、声主与计划声窗；视频每镜写“旁白：无”，保留现场或画外对白及原自然声、音效。台本拆完后，旁白配音可按授权与分镜并行。
2. **旁白随视频生成**。选 `generated/1`。按台本把旁白、内心独白和对白写入相应提示词栏。旁白首次起声镜挂一次音色，切换画面时同一句原声继续。

新建剧本任务 `init` 和小说任务 `novel-init` 共用这两个值。用户说“本剧旁白我自己配”即可直接选第一项；说“让视频一起念旁白”即可直接选第二项。当前项目已有明确决定时沿用。其他新项目先在对话中展示问题和两项选择，等用户回答后传 `--speech-output` 建项。命令返回 `SPEECH_OUTPUT_CHOICE_REQUIRED` 时，执行者把选项交给用户，收到选择后重试。新任务把选择写入 `config.speech_output`。同一项目换集、换段或恢复时直接读已存值；历史正式工程缺此字段沿用原来的随视频生成行为。

## 对白版台本与声音

### 全剧台本

总控接入后，先核已采用的整剧范围。小说经 `novel-init` 的当前声音与事件稿、已有剧本经 `init` 的采用结构稿、已采用原片经现有来源映射落实的剧本，都走同一个台本出口。原片先按[来源对应表](remake-routing.md)取得实际采用的声音和剧情，不从原片地址或简略提纲猜台词。按当前授权在提示词项目目录运行 `prompt_workflow.py script-master --project 项目目录 --episodes 1,2,3 --out 全剧台本.json`。也支持指定 project.json 及省略 --out 读取标准输出。目标文件须为新文件，已锁定的原稿不需改写。

自然段落取自已采用稿的 `segment`（集、场、beat 均可指定，较细者优先）。只有粗分时，由提示词执行者实读当前稿，按剧情切点将现有 `batch.story_units` 逐项归入同一任务目录的 `script-master-layout.json`。例如一个只含两单元的集可登记为下列结构。实际使用时用本项目真实 ID 及 `project.sources.script.sha256`，同一单元仅出现一次，明确已有的段号须相符。纯对白、纯动作和单段集均照实际记录。改稿后先核分段再更新绑定。原有只列人物的粗段、预计镜长或文件名不足以推定原句属于哪段。

```json
{"schema":"script-master-layout/1","project_id":"项目ID","script_sha256":"当前采用稿SHA256","segments":[{"episode":1,"segment":"A","unit_ids":["EP01_S01_B001","EP01_S01_B002"]}]}
```

`readable_text` 按原序显示场景、动作及【旁白｜声主】【内心｜声主】【对白｜声主】【画外对白｜声主】。同一段动作可接多句，单独的静默动作完整保留。进入另一场或另一段时重新取该处的场景或动作。纯对白场可以采用源稿实际场名或一条与本场有明确对应的画面说明。只有场序、技术 ID 或待补文字时会定位缺口。提示词执行者回看当前采用原件或观察记录，在同一份 layout 的 `visuals` 中绑定说明即可接续。例如 `{"unit_id":"EP01_S02_B001","description":"门口，安娜停在楼梯旁。","source":{"path":"采用的画面观察.txt","sha256":"该文件SHA256"},"locator":"第1集第2场，楼梯口"}`。该项写在 `visuals` 数组内，按该单元开始生效，新的动作、场或段重新取源。保留真实依据和定位，检查文件变化，不能凭对白推断画面已经发生。

机器行中的 `text` 始终保留制作语言原字，包括标点和字间空白；`description` 只供阅读，可能采用原稿已有的中文动作。稳定声主 ID、来源单元、原稿索引位置及半开字符区间用于回查。每份项目按其明确的制作语言处理，多语言版分别从各自采用稿输出。

每次指定完整目标集并回查台本，分镜前可做。缺集、缺源、分段缺失或前后冲突先由提示词执行者修对应范围，再重新导出。后配的 `narration_input_sha256` 与同一项目 `narration-context` 的 `input_sha256` 一致；两者的旁白和内心行使用相同的原句范围和对白断点。旧交接无段号时以此台本已核归属为准。随视频生成的路线同样可以整理台本，此时该后配指纹为空。台本输出只证明本次源与结构已读到，实际看听、配音生成和素材采用另行登记。

整理制作语言的工作结构稿时，每条发声保留完整原句。现有旁白分句器对部分紧连的中文标点会保守保留整条；新出口遇一条仍含明确多句的中文声句，以 `SCRIPT_MASTER_SENTENCE_UNIT_REVIEW_REQUIRED` 定位源单元。执行者据原件在工作结构稿逐句放回原字、按既有提取或小说入口重绑来源并复核，保留锁定原件。省略号、缩写与人名等不清晰句界也应在接收时根据原意核准。

总控在锁定前与搭档回看 `speech_coverage_hints` 所列的集和源单元。连续两个及以上纯动作单元记为 `consecutive_actions`，按同集原序跨场、跨段核查。整集没有四类发声时另记为 `episode_without_speech`；纯对白集已有发声。此时尚未排镜，保留所有动作和原词，由审稿者判断能否用已有声句跨镜承接、在同一镜交代动作，或按当前授权回改采用工作稿。实际排镜后再查连续缺词。此项派生提示不参与台本内容指纹。

已采用完整台本并选择旁白后配时，用 `narration-context --project 项目/project.json` 取得 `post_narration`。每句带集数、源单元、原句字位、声主、制作语言及预估读秒。交接绑定本剧的后配输入，配音可按授权与分镜并行。视频发声设置留到写视频提示词时核对。完整写镜上下文仍用 `compose-context`；它另有分镜输入指纹。最终镜号与实录时码在各自完成后核对。画面先排计划声窗，原词、顺序、声主和场内/画外身份保持。旁白及内心独白和对白可在同一镜按各自原顺序占用不重叠的计划声窗。音频回交时按同一集、源单元和字位对齐受影响片段。字位变化须重新绑定对应句，不能将旧录音当新句实测。

视频侧按同一声型过滤渲染、段首音频、整集执行内容及生成引用。每镜 `旁白：无`，仅把现场和真实画外对白作为语言声音，环境声、源内非语言表演及音效照常。后台计划保留VO/OS原句和声窗，HTML参考台本保留并标后配，复制及剧梦生成清单只含视频所需的对白音色。外配实录缺失不影响文字完成或生成依赖判断。

新建 `init` / `novel-init` 必须显式传 `--production-language` 语言标签（如 `es`、`en`、`fr`），不从文本推断；旧项目缺字段才沿用原 es 合约。非 es 源每集声明同一 `production_language`；正文采用对应语言字段（如 `fr`）或通用 `text`，并可提供 `zh` 对照；集名 `title_fr/title_zh`、场名 `heading_fr/heading_zh`、语气 `tone_fr` 或 `delivery_fr` 及中文对照，其他语种同理。声明冲突、非目标 es/en 字段、空正文或目标语言字段与 text 不一致时拒绝；不得把其他语种放入 es。`normalize_script` 旧调用默认 es 仅为历史兼容。

英文场名别名`heading_en/heading/title_en`、语气别名`tone_en/delivery_en`及中文配对`heading_zh/title_zh`、`tone_zh/delivery_zh`，提供时必须是字符串；多个非空值须完全相同，否则以`SOURCE_ALIAS_CONFLICT`拒绝。空白别名不遮蔽另一个非空值；全部缺省仍按现有待核处理，不自动翻译。

names继续用 `身份ID -> {name:当前正式称谓,...}`，可另给 `name_语言标签` 与 `name_zh`；非 es 展示优先对应语言字段，原台词字面不改。上游cast的`id/en/zh/role_en/role_zh`需按当前采用稿明确交接为该映射，不把cast根对象冒作names。role_en是人物说明，不替换names.role中的series_narrator等流程分类。音色声色与示例按当前项目确认的语种及必要口音设计，不默认美国口音或沿用上一部剧；原句保留，不自动翻译或申请样本。

上游Word/TXT/其他结构先由执行者实际阅读，按同一结构建立规范化JSON；保留原文件、具体段落/场次定位和提取记录，并在首/二检逐条核原件覆盖。原文输出采用[执行模板的有界阅读](../assets/write-plan.md#原件接收与有界阅读)：先按真实原段/字符位置完整分屏，截断从同起点缩页重读，不按集号猜接；不因文件已提取、next到尾或已写full而认为已读。该JSON是已核采用稿的索引，不是自动新主稿；未经核实不可用自己的索引自证完整。脚本哈希只证明文件相同。原稿与已采用设计未同步时，明确本次基线；不能拿旧正文假称新设定已落实。

names.json为显式ID到条目：`{"ines":{"name":"Inés","voice":"中音略哑，清楚克制","forbidden_aliases":["伊内斯"]},"guard":{"name":"守卫","direct_description":"imageA 深灰制服短发青年","voice":"中低音，短促"}}`。ID与采用剧本speaker、素材entity_id严格对应，不按相似名猜。姓名/别名、图码、音码、平台原生ID分开。只有临时无图人物可direct_description；同段imageA不两义，跨段可复用。

双语小剧本使用采用源确认的`name_zh`及`name_es`全名或正式称谓；兼容旧`zh/name`，但非空不证明姓名完整。先读全稿的角色表、署名与首次/后续明确身份，再定规范名，不能拿第一条台词的短cue覆盖全名；原cue、原台词与屏幕签名字面保持不改。制作字段需要的中文短称、职业称呼或外文简称，只将源可证且本项目唯一的形式显式写入`aliases`，不自动猜姓或将forbidden_aliases当许可。显式中文字段也走同一视觉换码；同名多实体拒绝，未登记短称仍需人工核输入，不能在导出时编补。

资产输入二选一：

- 资产skill2.1导出的`drama-flow/1` handoff：保留project_id、mode、asset_intake/requirements、items及状态，内部路径按交接文件位置重定位；不要求资产端预造prompt段，不安装/运行资产skill。source_report不等于媒体或当前采用证明。
- 用户既有素材清单：`{"protocol":"prompt-assets/1","items":[...]}`，每项必须显式提供id/entity_id/state_id/kind/version/selection非空字符串；已有code保留，未编码图片的code可缺省/null，先走图片代号设计、usage数组、reviews对象和file字段（文件引用或保持原态的null），真实文件引用需path+sha256。状态与版本不可省略或由程序猜测。无素材可空数组，不冒已全部齐全。

既有清单若明确写了非空字符串`project_id`，必须与当前任务项目ID原字一致；明确冲突在接收、写稿和复查共用的入口拒绝。未写、null或空白表示身份未知，沿用旧清单接口，仍须核实际剧本与图片；非字符串项目ID不当作未知。项目ID一致只证明声明一致，不证明图片人物、状态或采用正确，也不替代逐图核对。

当前用户直接提供图片文件夹时，由执行者把每个明确提供的根目录接到同一交接：`prompt-assets/1`顶层或`drama-flow/1`的`resources`内可写`"image_inputs":[{"kind":"directory","path":"本次实际提供的目录"}]`；相对路径以交接文件位置为准。不得从附件正文里的任意路径扩大扫描范围，也不按文件夹名自动认人物。当前context的`image_input_scope`区分完整盘点、部分、无根与不可读，未识别扩展名或暂不支持的文件会列为未检并保持部分范围；`image_inventory`在已有登记图之外列未归属候选；同时对图片内容变化绑定首稿输入。范围完整只表示所支持的图片文件被枚举，不证明已看图、身份匹配、源需求覆盖或素材采用；无法访问或未支持的范围不能冒称无图。候选仅作实际逐图比对，真实匹配后才按现有代号和资源记录接入。写词不扫描或校验音频。

可选`unassigned_images`用于上游已提供但暂未归属的实际图片列表，记录`file.path`和`file.sha256`，不写实体、代号或采用；不代替用户实际图片目录的盘点。提供ZIP等压缩包时先在任务`downloads`保留原包并安全提取图片到独立目录、核对条目后再登记实际图片目录；压缩包本身变化或提取不完整须重新接收核实。当前目录入口不直接自动核验压缩包，未覆盖范围明确待核，不得把目录盘点完整冒称整个压缩包已核。

items只放真实媒体（导入旧清单的未齐项保持原态，不洗成adopted）；预留声音在voice_routes，缺图需求在pending_images，不造空PNG/MP3。活动全表先扫一物一码和身份，后索引。既有文件名保留。HOLD/rejected/retained不作为可用活动素材；draft警告，pre_generate依赖实物/采用/当前技术+实图/听审。

### 一次性实体与后续再现

按生成段判断人物。单段多镜仍只出现一段，同集跨两段是反复人物；普通单段人物不新建独立图片并采用imageA等本段文字代号；总控绑定的主配角需图状态沿正式码，单段声音仍仅描述，不申请个人样本。既有采用资产可复用，不删除/重编号。batch.appearances按全采用范围记录身份及出现段，未覆盖保留unresolved，不凭本次局部制作范围猜一次性。场景/道具按现有采用关系与具体复用需要核，不把人物单段规则机械扩大到所有资源。后来再次出现先更新盘点、代号和声色分流，重查受影响段；全协议见[代号与音色](codes-and-voices.md)。

原片参考按[生成方法的参考职责](generation.md#原片技巧与参考职责)提取镜头用途和技巧后重设计，不照搬原片切点/运动轨迹，不把深度、姿态或关键帧变成普通任务必需输入。已观看范围、实际可用通道与生成效果分别核，不用参考文件存在冒充平台绑定。

## 命令

下例假设本剧已选旁白后配；若选随视频生成，将命令中的 `dialogue-only/1` 换成 `generated/1`。下列任务目录/源文件换实际路径。命令不会调用模型、生图/视频/声音或平台。

```text
scripts/run.cmd prompt_workflow.py init --out 新任务 --project-id 与资产项目一致的ID --script adopted.json --names names.json --assets 资产交接.json --decision 当前要求.txt --speech-output dialogue-only/1 --production-language fr --workflow-intake 接收记录.json
scripts/run.cmd prompt_workflow.py read --project 新任务/project.json --rule intake --excerpt "本文件实际读到的至少八字连续原文" --application "本次怎样落实"
scripts/run.cmd prompt_workflow.py sync --project 新任务/project.json
scripts/run.cmd prompt_workflow.py check --project 新任务/project.json --stage plan
scripts/run.cmd prompt_workflow.py check --project 新任务/project.json --stage draft
scripts/run.cmd prompt_workflow.py build --project 新任务/project.json --out 新任务/outputs/预览_v01
scripts/run.cmd prompt_workflow.py fingerprint --project 新任务/project.json
scripts/run.cmd prompt_workflow.py check --project 新任务/project.json --stage delivery --report 新任务/work/正式检查_v01.json
scripts/run.cmd prompt_workflow.py verify --project 新任务/project.json --out 新任务/outputs/预览_v01 --report 新任务/work/导出核验_v01.json
```

init 只登记真实源引用、原句索引、待填配置及从已有源机械生成的待审代号/计划名候选；候选保持 pending，不冒冻结或已审，不启动 worker，也不写人设、服装、场景设计、生图提示词、音色示例或逐镜正文。没有接收记录时仍可登记，实际模板、准备与构造须先过门槛；可用 `--workflow-intake 接收记录.json` 绑定，已有项目用 `intake-bind --project 任务/project.json --workflow-intake 接收记录.json`。`novel-init` 必须传接收记录并先核原小说、卡点、本地化、目标与 prompt 授权；`compose-context`、`compose`、`segment-plan`、`production-template`、`code-template`、`appearance-template`、`voice-template`、栏目方案/返修和单段创作返修同样过门槛。记录需绑定当前真实来源及决定文件的哈希；记录不替代实际阅读或用户授权。未授权生成图片/声音/视频，缺图不阻断文字创作。旧成果仍可读、检查、验证及交付，续写前绑定记录；纯本地化或后期不套提示词创作门槛。填写project.adoption.version/basis（真实采用依据）及config语言/地域等；西语target_readers=[spain,latin-america]。新建正片两条声音路线都采用十栏和展示版本3及统一开场，适用条件与旧稿迁移见[逐镜正文](format.md)，不再每剧追问同一开头；缺省/1沿项目原开场和既有决定，不自行套旧剧开头。主默认时长改变须timing_override真实source/范围/理由，程序不认证该来源是人类授权。

制作目标按 `scope.production_episodes` 与项目 `target_episodes` 核对，集号按本技能既有规则规范化，目标必须是已授权制作集的子集；原片集或重分集前的 `source_episodes` 不能代替制作集。`novel-init` 在写入前核实际目标范围，worker、单段准备、创作和返修也核实际目标。栏目方案只列本次目标；整包分段重排若包含范围外旧段则拒绝，跨范围机械修复或改写同时被范围外段引用的共享素材也拒绝。旧成果仍可只读、验证和交付，扩大创作范围须先更新真实授权记录。

人工写JSON后sync只更新resources/batch容器真实摘要，不更新来源、不刷审阅。source变化先核新来源/采用，再显式重新导入，旧索引不自动洗新。read只接受该route当前文件的连续原文和应用，错规则/旧字节/空应用拒绝。

## batch.segments与shots

每段字段：id（EP01_A）、episode（01）、label（A）、constraints（无特殊约束可省略或用空字符串，正文统一显示“无”；非字符串拒绝）、global_scene、sound（稳定语言/声线/必要环境）、boundary_reason、merge_alternative、continuation、shots。

新构造显式采用construction_contract=source-sound-packing/1时，batch保留该标识，seg.sound仅存按真实镜号范围编译的必要声场（可空字符串）；实际声音行由当前config.language、本人路由与实际声片生成，纯无声图文不套语种发声。输入场次用soundscape，不另写scene.sound语言副本。历史无此标识批次仍保留上行sound原义和正文，不默迁移。构造步骤与实际依赖见first-draft.md。

真实独立开篇continuation=`{use:false,reason:"开篇",state:"采用起态：右手握信封，面向门内"}`；其余有实际叙事前镜的段（含新/2同场跨集A段）state固定为“人物起态由首镜衔接派生；本镜起始空间见站位，动作见画面。”；use=true另有from唯一前段ID、status=planned。真实adopted另需video/frame/adoption_evidence三个当前file-ref。planned的段首只写计划素材源/状态和切镜安排，人物承接输出至首镜衔接，不写“已采纳”；1.6.7-a只在延续画面判断显示唯一来源及“计划待落实”，不把计划尾帧放进文件码表；旧布局对应表保留原计划行。pre_generate在use=true时必须为adopted且三个file-ref当前，否则阻断。实际采用与平台原生绑定分开。

每镜：duration、purpose、size、motion、camera、angle_key、transition、framing、space、picture、sfx、visible_ids、resource_ids、action_ids、speech。size按当前wide_shot_contract：ordinary-wide/1的新任务可选大远景、远景、全景及原中全景/中景/中近景/近景/特写/大特写；旧任务未启用时保留原范围及已有窄特批，不自动迁移，唯一说明见[摄影参数](camera-parameters.md#景别与观察关系)。motion在程序MOTIONS列的物理族，旧格式camera写完整自然描述；1.6.6-a及1.6.7-a新栏目从结构化镜头/摄影数据编译术语与参数，具体接口以当前程序为准，angle_key仍描述真实机位构图而非任意轮换号码。无画内人物填empty_purpose（establishing/emotion/prop/transition）。

action_ids引用采用action单元；speech每项`{unit_id,start,end,window_start,window_end,voice_id,performance}`。start/end为Python Unicode字符区间[起,止)，源text只发这段；不另抄text/speaker/type避免漂移。performance是本片怎样说的简短具体自然语言，写法见[情绪与表达](emotion-expression.md)，不加新必填字段。window为本镜计划发声秒，不是样本位置，不能有重叠/越界。同句多镜区间连续拼回全文，同一生成段内的跨镜片段可以非完整句；生成段界必须在完整句后，不能漏/复读/改序。源句内有依据的停顿可在同段用batch.speech_pauses登记并人工核，停顿说明不能豁免跨生成段截句，解释文本不是自动真实性证明。

voices在init保留同实体唯一已知Audio码，但不选定或采用样本；无已知码或多个码未定时暂留unclassified/code=null。全范围盘点后，voice-template为反复人物沿用已锁文字码，唯一已知码可复用；多个候选码未选时一次分配未占用的Audio文字引用，不挑候选实物。pending保持resource_id=null，单段人物described/code=null/resource_id=null。available仍须对应同实体同码的明确audio登记；多种声型保持同一本人声色与正确路由，不借别人声音。提示词写作与文字复查直接按Audio引用可用来设计，不检查音频目录、是否存在、实际时长或听审，不因没交音频追问、退回或暂停。保留声主、声型、代号归属和音色视频文字设计；实际采用、上传、打包明确登记的文件时再核实物，不编造文件、采用或听审通过。新增实际音频保留新item和真实来源，原上游行只读。

所有实际进入复制正文的制作字段统一核工作路径/内部文字、肯定配乐安排、已登记错名和无依据的绑定宣称，包括固定开场、段首、延续reason/state、逐镜六栏、speech.performance、实际使用的姓名/素材名/临时人物描述/自然声色。已采用speech原句不按制作指令扫描，不删改其文字；明确“不生成BGM/无背景音乐”等禁止指令合法。代号按字段的图/音角色分别核。

标签中明确“背景音乐渐强”等配乐安排同样拦截；正常采用名称仅含BGM术语且没有安排动作时，不把名称本身误当播放指令。“尚未原生绑定”“不声称音频已绑定”等否定说明与明确已绑定宣称分开；不会据文字宣称认证绑定。字符规则只检查确定性形式，复杂语义仍由人工核稿。

所有字段严格区分内部计划和复制正文：purpose/action_ids/字符区间/边界比较/来源/待补不进正文；只有影响生成的图声描述输出。

## 镜头连续性与审稿字段

每镜新增必填`continuity={"from":null,"mode":"opening","end_state":"Inés仍在门内，右手持纸，目光停在纸上。"}`；后镜from用真实`EP01_A/shot01`格式，指向实际叙事前镜；新/2同场跨集也保留真实from与切镜关系，mode按实际连续、省时或换场选择。旧/1新集及有源真实独立开篇才opening/from=null，具体分流以[连续性主项](continuity.md#一条连续事件链)为准。end_state是简短生成指令，纳入正文扫描与指纹，不抄内部ID。

完整规范、六域审稿JSON协议和合法反打/换场边界只见[空间与连续性](continuity.md)。待审模板命令：`scripts/run.cmd prompt_workflow.py continuity-template --project 新任务/project.json --out 新任务/work/连续性待审_v01.json`。这是pending检查表，不能以命令成功替代实际审稿；审核完成后在batch.reviews.continuity登记当前证据。

单镜同时选同实体多份视觉素材时，填`state_usage={"本镜resource_id":"具体状态/参考用途"}`完整覆盖该组素材；只填本镜资源，空值/未选引用拒绝。用途实际输出在画面栏，纳入六域审稿；详情与临时代号隔离见连续性主项。单参考镜头无须重复填本字段。

## 1.2.0新任务必填

先复核resources.code_design，再建立batch.appearances及voice_routes.design，协议见[代号与音色](codes-and-voices.md)。每镜visibility={partial_ids:[],offscreen_ids:[]}，局部人物仍列visible_ids；mouth_visible_ids可明确露脸口型集合。context_resource_ids用于必须进入正文的画外/关系参考，段级与镜级同名；它与resource_ids共用依赖提取和导出，但不增加出镜者。手工历史解释留purpose等内部字段；A版由前末派生所必需的历史码由程序单列承接参考，不表示本镜在场，不可借它逃过实际出现段数重盘点。

可选state_facts只登记本镜必要的明确事实，不强迫每镜写坐标或全员表；结构和语义核法见空间主项。identity_conflicts用于真实身份/采用结果未接回，不能以其他同事或空文件顶替。

## 1.3.0新增输入与pending模板

保持先图片码表、段级盘点与音色的顺序。镜头阶段按[源事实与摄影链](source-boundaries-camera.md)接独立observations、当前camera_policy、photography和段界handoff；修既有计划另接protection_baseline和当前摄影授权。原1.2.0在新副本补齐并重读production路由；不迁移旧人答或沿用上校数值。

`scripts/run.cmd prompt_workflow.py production-template --project 任务/project.json --out 任务/work/源事实与摄影待核_v01.json`只输出pending政策和空可见集合观察模板，不从已有提示词抄成已看图，不改任务，拒绝覆盖。实际核源后再把独立事实文件以path/sha256接入sources.observations；摄影与handoff填入当前计划，原continuity-template仍用于当前六域审稿。

1.3.1迁移在新的任务副本中补每个非首段continuation.edit_plan。production-template输出editing空表，不反推首态或自动批准。已有1.3.0通过不自动成为新版本通过；重核必要前后镜、原声/时码、当前摄影授权和实际导出，不擅改生产稿。

当前粗分段可先batch.coarse_segments，再appearance-template/声音设计，细镜后差异核对；批量命令和唯一账本见[批量执行](batch-delivery.md)。

## 1.6.6-a栏目与采用接口

新任务默认使用`workflow_contract_version=1.6.7-a`；显式迁移到1.6.6-a或1.6.7-a均使用新栏目契约；已有1.5.*及1.6.0—1.6.5保持原格式。迁移先复制任务，保留旧事实及审阅，不只换版本号。每镜来源须指向本段已定义场景或明确照片/屏幕图片，冲突待核；段首定义来源全称及已核固定特征一次。新参数和构图只是候选时保留待审，不伪造reviewed。

站位身体起态留space；手物起态无损移picture开头；遮挡/前景/局部归framing或结构化镜头，镜末只保留下镜必需结果。镜头可用本段必要图片码说明主体与局部归属，视觉不写人名、声音保原身份。补丁接口与默认预览、备份/恢复见[批量执行](batch-delivery.md)；字段以当前实现为准，不能为通过猜造环境或具体摄影数值。


## 明确齐声的来源与声片

单人继续speaker与voice_id。明确多人齐声可在同一源beat用speakers=["实体甲","实体乙"]，不少于两人、不得重复或未知；保留一个源单元和原声型，不按每人复制原句。为兼容既有来源，源speaker可缺省/空或等于speakers首人，冲突值拒绝；规范化内部保留首speaker兼容索引，完整声主以speakers为准。

对应齐声speech只用voice_ids=["甲的本人路由","乙的本人路由"]，与speakers逐人、同序、本人及声型匹配；voice_id与voice_ids不得同时出现，连voice_id=null也不混写。单片共用同一真实声窗；同段合法跨镜分片仍须按源字符区间完整拼回一次，不逐人复读。声音齐声不推定所有人露脸，visible/partial/offscreen及嘴部按实际取景分别设计。未知声主和未定音色保留缺口，不猜齐声或自动生成音频。

## 已审资产换图接回

compact/1 的资产专业交接采用真实 `drama-flow/1`：逐条用 requirement 的 `prompt_resource_id`、`formal_prompt_code` 明确映射，保留源 item 的 `asset_resource_id` 和 `asset_code`；不把内部实物码当提示词码，也不改资产原交接文件。每张当前图须有唯一、可追溯的已采用实物对应；关系不清时先阻断。

已接入的资产要更新版本时，准备新一版同项目、同采用源的资产专业导出及显式 `prompt-asset-rebind-map/1`，其中 `project_id` 和 `mappings` 数组每行含 `prompt_resource_id`、`old_asset_resource_id`、`new_asset_resource_id`。执行 `asset-rebind --project 任务/project.json --assets 新hand-off.json --mapping 映射.json --out 工作/换图预览.json`；复核再用新报告路径加 `--yes`。入口核对对应关系、实体状态和正式码不变、版本递增、实际图片摘要/解码和审阅证据、未授权对象未变，并使用任务事务替换来源引用及受影响素材行，不改两份上游文件或镜头正文。导出重编、码表重审与受影响镜头/必要邻镜的复核仍须进行；无关分段的局部指纹不因整个素材交接文件变更而自动失效。结构与证据校验不代替看图。旧项目继续原契约，不自动转换。

资产交接只有明确 requirement、正式码和计划文件名而尚无采用实物时，直接接成 `pending_images`，可继续文字创作，不创建伪图片。后续拿到同项目已审资产导出后，可使用上述 `asset-rebind` 首次接回：映射的 `old_asset_resource_id` 明确为 `null`，`new_asset_resource_id` 写真实源 ID，保持同一个 `prompt_resource_id` 与正式码；首次接回可保持 v01。候选或未审图片不自动冒充采用。已有图升级则必须按真实新版本递增。

也支持先由本技能使用 `prompt-assets/1` 空库存和本地 `pending_images` 写词，再接资产专业 handoff：首次映射依然明确旧实物 ID 为 null；保留原库存 `sources.assets`，另以 `sources.asset_binding` 指向真实专业 handoff，仅选定 pending 转入正式 items。后续新版本继续沿该专业绑定来源更新，未授权的原库存与其他素材行不动；每次 check/compose 都重验专业来源及已绑定事实。不能把专业导出冒称用户自有库存，也不能以仅拷贝文件代替可追溯绑定。

已有成果的提示词与资产衔接可使用 source_kind=existing：仅接提示词及资产目标，须分别获得 prompt 和 asset_plan 授权，核同项目、制作集范围、实际源稿、资产计划与资源身份及字节一致；不因此授权生成或平台操作。
