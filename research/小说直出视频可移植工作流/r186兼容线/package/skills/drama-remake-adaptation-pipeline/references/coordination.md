# 版本、局部返修与后续制作接口

本文件给执行者使用，所有JSON从已有专业结果整理，不让用户填写。只扩展当前pipeline状态和历史，不增加审批系统或第二份专业账本。所有命令使用本包scripts/pipeline.py；Python3.9+标准库。

## 原片证据与生成对照增量

新 `init` 显式启用原片证据和生成对照合同。分析表的 `source_evidence` 消费[显式提取与只读覆盖](source-evidence.md)；保留完整源镜、原声、摄影和动作保护，不以实际区间覆盖代替语义看听。统一总控的新创作预检使用 `--require-source-evidence`，缺少证据的旧表只能作明确的历史未验读取，不能冒称当前生产已就绪。

binding 的已采用引用计划每个单元增加有序 `source_targets`，各单元连起来恰好覆盖当前提示词来源映射的目标序列；回执保留同一数组。普通 `references` 仍只接受已核图片/音频。必要的动态参考单独按 `temporal_reference` 记录分析用途、能力证据、真实文件、实际模型 ID 及原生请求回读；generation 的实际模型必须仍对应该绑定，不猜或新增平台接口。

generation 单元使用[生成片段对照](generated-comparison.md)的 `source_comparison`，按实际输出时段核全部目标镜头，允许合法间隙但不允许目标乱序或重叠。此对象和所有证据沿当前 files 指纹收集，后续变化需重验；程序记录声明与文件，不自动认证像素、实际看听或用户采用。旧结果与制作版本保留，局部问题仍沿 impact/repair，不因工具更新重生成。

## 当前与项目采用版本

- doctor：读取当前专业入口，分别报告安装提示词、复刻兼容提示词、资产和后续制作入口。可读不等于登录/工具运行/媒体效果通过。
- status --root：只读核当前作品和实际工具指纹。changed_files是内容变化；tool_updates是执行/检查变化，next_action=revalidate_tools。adopted_versions保留原制作方法；阶段/内部交接的last_tool_recheck记后来兼容复验，不改写原制作事实。
- updates：只读扫描本release/projects的一级项目状态，给出受影响项目、步骤、工具及是否需接入新总控；不读全视频、不自动升级或修改状态。损坏状态如实BLOCKED，不能静默跳过。未登记的外部项目不在扫描范围。
- 新项目init默认--through bgm；已明确全链授权时用--through sound，也可选binding/generation/roughcut。内部收据through必须与当前授权一致。

## 工具变化的定向复验

纯说明、检查、格式、平台变化先由对应专业技能核实际影响。发现真实内容错误另走repair；不是把所有内容重新生成一遍。执行者用revalidate-tools --root <项目> --manifest <更新登记.json>登记：

```json
{
  "project_id": "当前项目ID",
  "kind": "check",
  "subjects": {"当前实际内容绝对路径": "采用SHA256"},
  "deliveries": {"已提交阶段": "当前delivery_id"},
  "changes": [{"path": "实际工具绝对路径", "before": "旧SHA256", "after": "新SHA256"}],
  "review": {"path": "专业复验.json", "sha256": "当前SHA256"}
}
```

subjects用content_snapshot(state)的完整当前内容集合；deliveries包含所有accepted/awaiting_user_review版本。changes必须完整等于实际工具差异；当前项目需要明确接入新的执行工具时，还登记该工具的新增指纹（before为null），不能把旧状态改名或冒用新ID。

review复用真实专业复验结论：status=PASS、reviewer、observation、open_issues=[]、完全相同的subjects/deliveries/changes，以及evidence={path,sha256}。证据是实际检查输出或记录，不能只填“PASS”。CLI先备份状态到work/controller-backups，再只接入通过的工具变化；任何作品/用户原答已变、工具变更漏列、证据旧版都拒绝。用户内容验收和原制作版本保留；该命令不理解或认证人工报告的语义。

## 用现有专业映射缩小返修

impact --root <项目> --manifest <返修登记.json>只读预览；repair用相同输入撤回实际受影响版本。请求字段：project_id、kind、targets、maps、coverage_complete、reason。kind可为story/asset/audio/subtitle/sound/format/check/model。

maps引用已采用专业源表、素材引用表或剪辑映射的当前不可变版本，逐项为{path,sha256}。在该原表entries补充或沿用以下交接字段，不复制出第二份素材表：

```json
{"id":"EP03_A_02","stage":"prompts","locator":"第03集/A段/第02镜","depends_on":["dress_01"],"boundaries":["EP03_A_03"]}
```

stage为五阶段或binding/generation/roughcut/sound。跨表id在当前使用集合内唯一；depends_on指真实上游消费者关系，boundaries指必要前后衔接。targets是本次真实变化ID。coverage_complete=true须依据实际全范围盘点；工具只能核结构、版本和已登记依赖，不能证明声明没有漏项。改过映射删消费者、引用非采用版本、悬空ID、未列目标或范围不全不能报“无影响”。

影响结果列具体集段镜/资产及必要边界，rebuild_required=false表示先专业复查，发现真实问题才重生。媒体质量问题先核可用镜头及承接，在既有 impact/repair 记录中按实际问题、授权和映射选择保留可用镜头、剪辑调整、更正输入、补短镜或重生整段；提交结果未知先查，保留未决预留、次数和费用，不能重复提交。asset只影响资产/提示词/媒体下游；audio只影响媒体/绑定及依赖，不重写故事和图片；model只更新后续生成选择，不自动重做已采用视频。未知影响必须先补现有专业映射并走相应采用，不可以临时新表绕过已采用版本。

subtitle须额外提供preserved_projections.picture/dialogue，各有before/after的真实投影文件引用，字节一致才保留画面/对白和配乐选择；sound标baseline_refresh_required，只更新保存身份及交接，不强制重新选曲或混音。投影实际提取与原生核验仍属剪辑专业工具，不能凭任意相同JSON冒充内容未变。来源/政策变化或无法缩小的内容走revise保守处理。repair保留历史和未变实物，受影响阶段重新提交仍覆盖全scope并经原有整批验收。

## 专业内部交接

handoff --root <项目> --manifest <专业交接收据.json>导入已经执行、保存和复查的结果，本命令本身不上传、收费生成或写剪映。五阶段验收保持五次；内部readback和专业gate复用该步骤已有记录。

所有收据基本字段：protocol=specialist-handoff/1、project_id、coverage（完整当前scope）、step、producer（须等于ROUTES）、target、readback=true、open_issues=[]、authorization/evidence（当前项目内真实文件的path/sha256）、inputs、gate={contract,state}；需要延长交付终点时加through。authorization存当前真实人类授权，不用本方案推定收费或草稿写入授权。

inputs冻结当前prompts.files，加上前一内部步骤.files；sound再加已验收bgm.files。evidence复用专业结论，要求PASS/reviewer/observation、project_id/step/target/inputs一致。gate任务ID为project_id:step，须覆盖全部输入和该收据输出，并通过现行workflow_gate。字段和指纹通过不能认证报告真假或实际看听。

### binding：每个代号真实引用

plan引用已验收prompts.files中的专业引用计划。计划units每项有id及references对象；每个代号给kind=image|audio、entity_id（需要核本人时必填）和实际file={path,sha256}。跨段反复人物沿专业技能固定本人Audio码；没有真实样本也可先列稳定Audio码和entity_id，file待补，不能因此停止已授权文字设计。

收据target.platform_project_id是真实平台项目ID。units逐段具备id/series_id/storyboard_id；references逐项给code/kind/entity_id、native_id、native_node_verified=true及实际file。完整段和全部代号必须一一对应，文件需匹配计划采用的实际内容；同码换别人文件、仅有文字码、漏一个码或错目标均拒绝。

先前待补音频的计划不回写：收据另引用media_adoption={path,sha256}，该项目JSON的references[Audio码].file给实际本人样本，专业evidence须绑定media_adoption_sha256。原计划entity_id仍必须匹配。图片、音频实物可只读外链；辨识本人/同脸同声与逐句原生绑定仍须实际专业检查，容器检查不证明听感。

### generation：采用视频

units必须覆盖binding全部段并沿用相同storyboard_id与target。settings保存实际授权模型/分辨率/时长等；每段有native_video_id、adopted=true、downloaded=true、实际视频file及last_frame图；settings.require_hd时还要hd=true。任务ID或API成功不能替代采用/下载。视频解码、全段看听、动作/口型/接续由专业能力完成，总控只作版本和轻量容器检查。

### roughcut / sound：真实保存的同一草稿

粗剪从jy-sound-workflow进入jy-reference-roughcut-subtitles，沿用原生picture handoff及时间映射，不另实现剪辑。收据有timeline={guid,picture_version,fps,duration_us,timebase:locked_edit}、saved/native_readback=true、draft_files、picture_handoff、time_mapping。draft_files可引用真实外部剪映草稿路径；专业报告/收据保存在项目内。不得把规划秒点或未保存候选当成已保存画面。

sound还必须有music_selection_basis，target、timeline、真实草稿路径集合须与roughcut一致；引用原来不可变的picture_handoff和time_mapping，不能换到另一草稿或另一画面。声音专业工具自行完成事务、保存、播放和效果复核；总控不复制其算法。

声音写入允许同一原生草稿字节改变：native_changes逐实际路径给before（roughcut登记基线）和after（实际新SHA256），evidence绑定同一native_changes并有picture_projection_preserved=true。只允许该roughcut.native_files集合，其他作品变化不能一并洗白；通过后记录前后版本，并更新roughcut的当前原生文件身份，原交接证据留档。picture_handoff仍是锁定画面的原始不可变专业依据，不拿它冒称新的原生文件基线。

替换上游绑定/视频/草稿结果后，已有消费者标needs_recheck；这是复查要求，不触发自动重生。收据/审稿/合同使用新版本路径，不能原地覆盖旧采用证据。所有失败由CLI原子保存保护，不落半份通过；原生写入、回滚和备份继续由专业执行器负责。

## 验证边界

本包离线测试核状态、路径、哈希、消费者范围、正反例与专业结果交接。小型测试容器不是可播媒体，不能把这些测试报成真实平台生成或剪映全链播放验收。专业规则漏判仍修专业技能；总控只登记受影响项目/单元，避免扩大返工。
