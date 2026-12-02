# Projection integrity component

本目录是组件作者实现和隔离 SQLite 自测。没有修改 website、生产库、源站或浏览器；没有 D1 云端验收。整体验收应由其他搭档完成。

当前为独立目录 R4。R3 的完整合成 collector 在写大 discovery 归档时暴露漏分类问题（`../durable-capacity-r3.json`）；R4 仅在正式种类加入 `discovery-pass`，进度种类加入 `catalog-pass-row`。前者的 ownerMap/根/块受正式 epoch 保护，后者兼容旧大值进度行，不影响投影。R3 文件与旧hash保留不变，精确源码差异见 `r3-to-r4.diff`。

R2 在实际本地 Miniflare D1 安装失败：其 compound SELECT 上限实测为5，BEFORE INSERT 的6项和 AFTER UPDATE 的8项越界；回执为 `../strict-binding/integrity-review/d1-ddl-r2-minimal-reproduction.json`。R2 文件与旧hash保留不变。

R4 原样继承 R3 的 `SELECT * FROM (...)` 分组：seed 内的 signals4、mapConflict2，以及 UPDATE 的 OLD4/NEW4。保留原 signals 四分支、GROUP BY/HAVING、epoch 和公共 API。语法分组最大4项；这只是静态结构证据，仍须实际 Miniflare 检查安装及行为，不能将 Node/strict 通过当作 D1 通过。R3 的旧源diff保留在 `../component-integrity-r3/r2-to-r3.diff`。

R1 的动态 namespace GLOB 问题继续由 R2 的 `substr` 精确比较修复，所有 GLOB 仍只用短字面量。R1 文件和清单在 `../component-integrity/r1-before-r2`，严格绑定器的 R1 预期失败复现见 `strict-test-results-r4.json`。

## 接口

`projection-integrity.mjs` 无运行时依赖，保持原接口并增加 revision/build key 函数：

```js
import {
  PROJECTION_TRIGGERS,             // [{name, sql}, ...]，6项，均冻结
  ensureProjectionIntegrity,       // mutation/初始化路径：安装或修复
  projectionIntegrityAvailable,    // 每次 GET：只读定义检查，错误/缺失返回false
  chunkOwnerKey,                   // namespace -> own:chunk-owner9:<hash>
  logicalPlatform,                // 只解析受控逻辑key，不能从正文推测平台
  protectedLogicalKey,            // 仅正式记录，不包括view/projection
  projectionRevisionKey,          // platform -> own:projection-revision:<platform>
  projectionBuildKey,             // platform -> own:projection-build:<platform>
} from './projection-integrity.mjs';
```

binding 使用与现有代码相同的 `prepare(sql).bind(...args).all()` 及事务式 `batch(statements)` 接口。`ensure` 成功时返回 batch 结果数组；已完全匹配时返回空数组，不改任何记录。WeakMap 仅合并同一 binding 正在进行的 ensure，完成后释放；GET 的可用性永远不缓存。

每次 `projectionIntegrityAvailable` 都在 SQLite 内比较全部 6 个 `(name,sql)` 并检查是否有未知 `owned_projection_*` 定义，只返回 `total/matched` 两个小字段。参数是 12 个独立值；最大的 SQL 字符串为 72,822B，所有定义参数合计约238KiB。SQLite `sqlite_master.sql` 与本组件生成定义去除 `IF NOT EXISTS` 后的文本严格比较；不放松正文、空白或大小写。未知 owned 触发器、缺定义、改定义、查询异常都返回 false；无 CREATE/DROP/INSERT/UPDATE/DELETE。

显式 `ensure` 发现不匹配时，在一个 batch 内：

1. 删除本组件已知的 6 个旧定义；
2. 仅清除 `own:projection:*` header 与 `own:projection-build:*` latch；
3. 安装 6 个完整定义，并再只读核对。

正式记录和 `own:projection-revision:*` 不删除，修复失败要求整个 batch 回滚。未知 `owned_projection_*` 不自动覆盖，会明确拒绝。完全匹配时不清 header/latch。

## 归属和 epoch

正式 key 种类：

```text
content content-index evidence evidence-set count-index clock-index
snapshot observation observations observation-range discovery-pass invalid meta
```

key 采用 `own:<kind>:<platform>[:...]`；`observations` 的旧格式可以是数组，不依赖正文是否存在 platform。平台为 1..64 个小写英文字母。`view/projection` 是缓存；`catalog/catalog-pass/catalog-pass-batch/catalog-pass-row` 是进度。epoch 为独立 KV JSON 整数，缺失按 0 解读，SQL 内原子加1，限制在 `0..Number.MAX_SAFE_INTEGER`。非法/耗尽的 epoch 使源变更整条 SQL 原子拒绝。

正式根实际 UPDATE（值或 key 变化）/DELETE 总是持久递增 epoch 并删除该平台 header，无须已有 header 或 latch。同平台 OLD/NEW 在一个 UPDATE 事件只加1；跨平台分别加1。平台取自 key，正文 `platform` 不能让变更绕开原平台，也不会污染另一个平台。

实际 INSERT 的规则：

|记录|动作|
|---|---|
|新 observation、invalid、meta|总是递增 epoch 并清 header|
|其他新正式根（含 observations）|该平台存在 header 或 build latch 时递增，否则不递增|
|view 根|只清 header|
|projection header 根|允许调用方按 CAS 发布，不因写入删除自己|
|进度根|不改变投影状态|

`INSERT OR IGNORE` 的普通正式根不会触发 AFTER INSERT。latch 只判断 key 是否存在，不相信它的截止时间或正文，因此到期、甚至非 JSON latch 仍能保护计算期间的 epoch。

根 JSON 错误时，触发器不读取它来决定平台；合法受控 key 的错误正文 UPDATE/DELETE 仍使正确平台失效，完整业务读取应另行拒绝损坏正文。无法确定平台的正式 key 拒绝变更。

## Chunk owner map

map 是 SQL 直接读取的明文 JSON：

```js
{
  version: 9,
  logical_key: 'own:content:reelshort:...',
  platform: 'reelshort',
  protected: true,
  cache: false,
  live_keys: ['own:chunk9:<namespacehash>:leaf:<chunkhash>', ...]
}
```

key 为 `own:chunk-owner9:<namespacehash>`。它的 logical_key 平台、分类与两个布尔字段必须一致；live_keys 必须属于 map key 的命名空间，并具有完整 leaf/concat+64位小写hex hash 结构。JSON/类型/分类/平台/命名空间错误明确拒绝。已有坏 map 的改删以及依赖坏 map 的 chunk 变更也拒绝；所有 JSON 函数都有显式有效性保护。

|当前 live_keys 内块的实际 INSERT/UPDATE/DELETE|动作|
|---|---|
|protected:true|无论 header/latch 是否存在都递增 epoch，并清 header|
|cache:true|只清 header，不递增 epoch|
|两者 false，或不在 live_keys|无投影变更|

chunk key rename 分别检查 OLD/NEW 的当前 live owner，并按平台去重。正式 map UPDATE/DELETE 也按 OLD/NEW 正式平台递增，缓存 map 只清 header；进度 map 无动作。新正式 map 正常 INSERT 不递增 epoch，新缓存 map INSERT 只清 header。

为覆盖 `recursive_triggers=OFF` 下 REPLACE 不触发旧行 DELETE，ownerMap 的 BEFORE INSERT 会对已有不同旧值先按 OLD+NEW 信号失效。这个分支刻意保守：不同值的 `INSERT OR IGNORE` 尝试也可能失效；changed UPSERT 可能在 BEFORE INSERT 与 AFTER UPDATE 各加一次。epoch 是版本门禁，不是业务计数；此处不承诺每条冲突 SQL 恰好加1。正常完全相同的 UPSERT 不增加 epoch。

另为避免 SQLite 递归 REPLACE 的预分配 rowid 与首次 epoch 行冲突，BEFORE INSERT 会仅对即将需要信号的记录、已有正式目标或已有正式 map 预建缺失 epoch=0；真正递增仍由变更信号完成。冷启动3000个新 content、没有 header/latch 时，不预建、不递增 epoch。递归 ON 的 REPLACE 可能产生 DELETE+INSERT 两个事件，因此允许增加多于1。

## 调用层边界

- 本组件不实现缓存发布或后台采集。调用方应在正式 capture 完成后建立 build latch、读取 epoch、完整回读，再以 epoch + buildID + 当前 meta 的 observation/snapshot + lease/generation 进行最终 CAS。
- discovery-pass 触发器保护只负责失效。正式 observation 的完整读取仍须另外核验归档 hash、身份与精确 scope 引用闭包；不能用“已失效”代替对坏归档的拒绝。这项读取集成由主代理负责。
- SQL 本身没有 SHA256 函数。map 的 namespace hash 与 logical_key 的密码学绑定仍由 codec 前缀函数和调用方完整引用闭包检查负责；本组件校验声明的分类、平台与成员命名空间，不能把它当作授权签名。
- ownerMap.live_keys 供 SQL 直接读取，不能用 codec 包装后隐藏。调用方必须限制明文 map 的实际字节；超限应拒绝缓存路径并完整回读，不能截断 live_keys。
- 这些测试是 NodeSQLite 与兼容 binding 的隔离实跑，不证明 D1 的 DDL、触发器限制、并发或云发布已经通过。

## 作者自测

```powershell
& 'C:/Users/your-name/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node.exe' ./verify-projection-integrity.mjs
& 'C:/Users/your-name/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node.exe' ./verify-strict-projection.mjs
& 'C:/Users/your-name/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node.exe' ./verify-r4-shape.mjs
```

主脚本使用内存库和本目录临时文件库、真实 codec 合成块与兼容 prepare/batch binding，写入 `self-test-results.json`。继承28项加大值 kind 专项，共 **29/29**。专项通过未改 strict binding 写入3000个合成ID、132139B discovery归档（7块），核正式根/块变动增epoch；大值旧 catalog-pass-row 分13块，map/根/块变动保留header和epoch。基础场景继续覆盖无 header 正式修改、同/跨平台 rename、忽略/替换、递归 ON/OFF、坏JSON、溢出、回滚及只读检查。15份生成 SQL 的1599处 pattern 均为字面量，最大24B；不允许动态/拼接 pattern。

严格脚本导入未修改的 `../strict-binding/strict-d1-binding.mjs`，写入 `strict-test-results-r4.json`，共 **4/4**：R1 预期拒绝且 DDL 回滚、R4 完整安装/只读核对、真实 codec 合成块的正式/缓存变更与 owner REPLACE、缺触发器后的修复。R4 三组成功场景的 `rejected_limits` 均为空。它是离线 SQL 限制模型，不覆盖实际 D1 compound 上限，也不是云端、网络、CPU 或计费验收。测试不访问任何生产库或源站。
