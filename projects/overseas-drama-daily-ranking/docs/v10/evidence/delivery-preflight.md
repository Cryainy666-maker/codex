# v10交付与私有仓库准备：逐项预检

范围仅为指定冻结 `source-review-r1`（manifest SHA256 cc899b275d5d0b20a6d97bdc5e88a62183cc41da0e62595829f6df46ec6658e4）以及旧v9打包/上传准备脚本。没有改主源、真实DB、远程Git或canonical采样器，也没有执行交付打包、上传或发布。主代理后来更新的AGENTS.md/GOAL.md不在候选中，不能被这份旧冻结拷贝覆盖；主侧合入文档后须重新冻结。

每项独立记录结论；没有总分或“十项过九项”放行规则。主侧与搭档应逐项核对实质结论是否至少90%相同，关键差异保留为该项问题/待验，不由其他项抵消。

| 项目 | 本次结论 | 证据及下一步 |
| --- | --- | --- |
| 指定冻结身份 | 通过 | 220/220文件SHA匹配提供的manifest；这是输入身份核验，不是完成率。后续AGENTS/GOAL/README变更需新freeze。 |
| 新模块进入runtime | 通过（静态范围） | 旧v9脚本枚举所有app/lib/*.mjs，实际30模块、共43固定源码/脚本文件，新增Good3模块和AI2模块齐全，相对import缺失0、非Node builtin外部依赖0。未因此重跑旧有效功能测试。 |
| Windows启动器字节 | 通过（静态继承范围） | 两CMD与已验字节相同、无BOM、全CRLF；未把静态检查当新运行包启动验收。 |
| guide与空registry | 通过（当前静态/纯计算） | public/guide已v10并明确空registry、0/20及普通快照非AI榜；当前local-dist/guide字节与之相同。487发现身份中388 rankable，分类后实际AI合格0，没有普通seed冒充AI。 |
| README及契约文本 | 问题，已有候选 | 冻结README仍v9且无AI门禁段；RANKINGS-UPDATE仍v7、contract6、Good旧约值/HTML与5min描述。candidate/README.md与RANKINGS-UPDATE.md纠正，并保留旧快照日期/范围和旧渠道兼容。未覆盖AGENTS/GOAL。 |
| compiled client输入身份 | 待验 | local-build-final.log与静态输出存在，但旧脚本直接compiled_client_source_matched:true没有绑定输入。应前后核源码不变→真实构建exit0→输出hash清单，再记录匹配。不能仅凭guide相同盖章整JS。 |
| v10交付脚本版本/证据 | 问题，具体调整见JSON | prepare-delivery硬编码v9输出/210源文件/旧证据和127.0.0.1:5194读回、聚合九票。prepare-delivery-adjustments.json列最小调整；不复制旧source_http0或旧真实采样结论为v10事实。 |
| 私有仓库基准与CAS | 待主侧实时确认 | 旧prepare-github硬编码旧head/tree，不能复用。主侧新github-base.json包装可由candidate脚本参数化读取；本预检没有访问远程、核当前push权限或替主侧更新ref。 |
| 保留其他项目 | 准备逻辑通过，实际tree待验 | candidate/prepare-github仅生成本地传输计划，以完整base_tree为底，仅项目prefix内新增/变更、无删除，保留unrelated_base_blobs。主侧须用fresh head作commit唯一parent、force=false更新，竞争时重取基准并重做；最终逐条回读预期与未改blob。 |
| 凭据/运行库路径 | 通过有限筛查，非穷尽证明 | 冻结源未命中DB/env/依赖/配置路径或常见token/私钥模式。候选上传只接受exact源码manifest和显式docs清单/hash，不递归收全部浏览器/REA/实采导出。源码ZIP同样核exact commit及禁带路径。 |
| 新运行包与独立运行 | 待验 | 本轮未实际生成ZIP或启动新包；另一台电脑、关闭Codex后独立常驻、关机后能力、云CPU/免费配额及真实AI来源继续未验。不能写“已完成独立交付”。 |

## 候选与使用方式

candidate/README.md、candidate/RANKINGS-UPDATE.md由主代理审阅后单独合入。保留源快照原始日期；旧v8/9段落作为历史和兼容说明，与v10 Good API/空AI门禁分开。

candidate/prepare-github.mjs是可选的本地准备实现，**不发网络、不读凭据、不写Git、不更新ref**。必需参数：

`--source <canonical checkout> --manifest <final SOURCE-MANIFEST.json> --manifest-sha <final sha256> --out <curated outputs> --docs-manifest <explicit docs manifest> --folder <new work transfer folder> --base-tree <fresh github-base.json> --repo-proof <normalized fresh proof> --repository <owner/name> --expected-head <fresh head> --expected-tree <fresh tree sha> --git <git.exe>`

支持普通recursive tree或本轮 `{head,commit,tree}` 包装，所有期望值来自调用参数，不硬编码旧SHA。repo-proof格式为 `{repository,private:true,push:true,branch:'main',head,tree_sha,checked_at}`，应由主侧实际连接器读取整理；本文件不是权限证明。docs-manifest为 `{files:[{path:'相对输出路径',sha256:'…'}]}`，每个文件明确审阅后列入，不递归猜。准备脚本核commit/checkout/freeze全部路径及字节相同，输出二进制原字节与blob SHA，不因UTF8 BOM或CRLF有损变换。

`tests/plan-contract-receipt.json`为13项合成准备边界自测，含动态head/tree、包装、truncated/private/push拒绝、路径、UTF8 BOM/CRLF与真实只读git hash-object一致。它不是完整candidate在真实仓库上的执行回执，更不是实际上传验收。准备脚本会独占创建新传输目录，不能复用旧输出。

prepare-delivery的主侧改动用 `prepare-delivery-adjustments.json` 对照落实。保留现有Node24依赖约定，不嵌Codex/npm或实库；runtime复制app/lib全部.mjs、六入口脚本、CMD、license/third-party和fresh local-dist，/guide与离线指南都保留。新增最终双方逐项结论回执，禁止用老9/10总分替代。
