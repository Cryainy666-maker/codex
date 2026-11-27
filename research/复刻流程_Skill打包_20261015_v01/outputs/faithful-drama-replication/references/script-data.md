# 可选单源格式

只在采用附带Python导出器时使用；现有正文不必强转JSON。导出器不会创作或核语义。

顶层必填`title_es`、`title_zh`、`characters`、`episodes`。角色为列表，每个含唯一`id`和准确全名`es`/`zh`；`role_es`/`role_zh`可选。`intro_es`/`intro_zh`是可选观众可见简介，不填内部判断或验证限制。

每集含唯一整数`number`（按输入顺序，支持只交第7/8集等指定范围）、`title_es`、`title_zh`、`scene_es`、`scene_zh`、非空`blocks`。顶层可填`expected_episodes`精确核预期顺序；它由当前源与用户范围填写，不由脚本猜。

每块含唯一`id`、`kind`、`es`、`zh`。`kind`允许`VO`、`OS`、`DIALOGUE`、`SYSTEM`、`ACTION`。前四类须有已登记`speaker`；`ACTION`不输出发声者，可不填speaker。源引文、时码、事实账等额外字段可自存，但导出器不将其印入制作正文，也不宣称核过。

两版逐段取同一`es`。审阅版紧跟`zh`，署名由角色ID取全名，不扫描替换台词内简称。制作版所有实际可见文字须无汉字。`assets/example-script.json`为虚构演示，不能当用户剧情或固定集数。

```text
python scripts/export_dual_docx.py <当前稿.json> --outdir <输出目录> --prefix project_v02 --report <work/导出回读.json>
```

成功态`STRUCTURE_PASS`只证明：输入完整、ID和说者对应、两版集号/段落/署名顺序回读、纯西语无汉字、无强制编辑保护。报告绑定输入与输出SHA256，并明确语义和页面尚须人工核验。失败返回非零，不能当内容通过。`--overwrite`只在已有覆盖授权时用；普通返修选新版本。
