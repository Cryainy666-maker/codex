# 资产适配与真实溯源

2.4的新生成/编辑还要求`precall_receipt`及calls的requirement_id/plan_sha256/step_id，实际锁图可在`resource_inputs`登记；详见[当前运行合同](release-2.5.md)。import只用于真实接收的已有素材，不得为了过门伪改新调用来源或洗掉失败事实。

本附录补充共同`drama-flow/1`协议，未另造人物、动物、道具、场景专业规则。标准仍在本包共同标准和对应设计参考维护。资产和提示词技能都可单独接收用户已有文件，互不要求安装另一技能。

## 同一事实与两种用途

`resources.json`是本次任务的事实记录；可读交接由程序导出。`id`表示一项具体状态，`entity_id`表示持续实体，`state_id`表示服装/事件/时间状态，`version`表示选定文件修订。文件改名而字节相同不自动产生新素材；同实体不同状态也不自动合并成一个码。

`code`是当前任务明确采用的文字引用码；例如现行项目使用Image1001/Scene2001/Prop3001/Audio4001。资产阶段无既有码时可复用实物id作内部文字码；提示词接收时另在本地视图建立内部id/code/file到正式码的映射，保留原始数据。具体正式码段继承实际项目/提示词规范，不从原资产ID或文件名猜原生码。`native_code`可null；文字里写了@或本地文件存在，都不证明平台原生绑定。

原有`candidate/hold/rejected/retained/adopted`事实保留。试跑已获明确授权时可设`selection:candidate,trial_allowed:true`并在项目permissions声明`trial_use`，不能回写原项目为用户已采用。production沿共用门检查真正采用、对应当前文件的真实技术/视觉或听审记录；本地字节校验不证明图面或用户接受。

## 导入已有图

每项已有图可记录：

```json
{"schema_version":1,"operation":"import","source_index":{"path":"source-index.json","sha256":"真实64位SHA256"}}
```

导入只核本轮所用来源索引和实际文件。历史调用不可得时不补造calls或原生ID；导入不等于重新生成、重新看图或用户采用。来源索引要能回查具体选版，不按目录最大版本猜。

## 新生成、编辑和研究关系

`provenance.schema_version`为整数1；`operation`为import/plan/generate/edit/review。`generated`可读作generate的兼容别名，不必为现有项目改字段。研究、必用要求、计划输入、编辑底图与实际调用独立登记：

- `research_references`：每条有`id,file,purpose,observed,observation`；这里为实物provenance，生成前plan的可选selected及未选用候选处理见[接收合同](script-intake.md)，不能用候选标记跳过实际输入；`observed:true`加具体可见观察才可声明已研究。可另保留source_page、use、exclude、design_change等当前设计事实。
- `edit_sources`：每条有`id,file,invariants`，说明实际编辑底图和保留内容；真正传入时也列入调用actual_inputs。
- `planned_inputs`：拟传图的`id,file,purpose`。只有计划不表示真实提交。
- `required_reference_bindings`：每条有`reference_id,requirement,reason,must_review,must_pass_to_model`；两类要求不互相推定。同图可有多种用途。多次调用时用`call_trace_ids`明确哪次必须传该来源，不能强迫全部研究图进每次调用。
- `calls`：每次有任务内自建`trace_id`、实际`tool,prompt,actual_inputs`、`native_call_id`。实际输入每条为`id,file,purpose`，只能引用已登记研究图、编辑底图或resource_inputs中的真实资产输入。原生ID不可得时写null及`native_call_id_reason`，不得用自建trace冒充。

`file`优先统一写`{path,sha256}`；为承接现有记录，来源条目也可将path/sha256放在条目本身。相对路径都以**包含provenance的resources JSON**所在目录解析。相同参考ID跨研究/计划/实际输入必须是同一内容身份；本地文件每处都要真实哈希。复制/改名但字节相同可保留同一身份。

远程事实使用显式`{"remote":{"uri":"真实地址或对象标识","native_id":null,"evidence":{"path":"真实接收记录.json","sha256":"真实SHA"}}}`；uri或native_id至少有一个真实可得，evidence绑定本地真实接收证据。不能编下载路径或本地媒体哈希。工具只能核声明与证据文件，不能确认服务端实际使用了每张输入。

若资源本身的实物file仍是尚未取回的remote，plan可记录真实对象与证据，trial/production仍阻断该实际依赖；远程标识或接收日志不等于已经取得可核的图片/声音。pass审阅必须绑定真实64位实物SHA，不能用null和null相等放行。

## 新版接收与交付边界

资产独立2.1使用[接收合同](script-intake.md)。asset_inputs确定核验仍只管输入/资源表，不能当生成、实图或用户采用完成。新图尚未产生时需求层保存方案，pre_generate不要求未来产物；生成后实际calls、实物/版本和逐图审阅进入items。asset_plan deliver组合本适配器production、需求覆盖和现有真实审阅条件。音频只承接已有文件/代号，不由图像技能自动制作音色或配乐。

## 命令与判定

```text
python scripts/asset_flow.py check --project /任务/project.json --mode plan
python scripts/asset_flow.py check --project /任务/project.json --mode trial
python scripts/asset_flow.py export-handoff --project /任务/project.json --mode trial --out /任务/work/handoff.json
python scripts/asset_flow.py status --project /任务/project.json --state /任务/work/state.json --mode plan
```

plan可以保留未完成的真实研究/调用依赖并报告warning；明确坏schema、缺文件、字节不符、幽灵引用仍报错。trial/production对实际依赖严格核必需研究和输入，不能拿plan报告当生成许可。report为新文件，不覆盖来源；输入检查、导出或状态通过不代表图面/媒体通过。

没有图像结果时file可以null，按共用协议只在plan或当前任务未引用的缺口保存；不能用空条目替换真实试跑需要的输入。专业adapter与共用core分别报告检查范围。

可登记的资产专业报告另带`tool_inputs`：实际asset_flow、同源core及本阶段的共同协议/资产溯源规则文件，全部也在checked_inputs中。项目/资源/批量清单和实际素材仍按任务指纹与事实输入核，不混进工具输入。record先核非空且当前的工具摘要；status恢复重核这份工具集合，检查器或规则已变就返回待复查，不能因源素材未变沿用旧专业结果。该机制不使机械asset_inputs报告变成实图或采用通过。
