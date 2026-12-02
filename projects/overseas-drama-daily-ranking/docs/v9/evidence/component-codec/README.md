# v9 bounded JSON codec

本目录是组件作者实现与离线合成自测。没有访问源站、生产数据库、浏览器或云端；作者自测不构成搭档独立复核或部署验收。无依赖，不修改 SQL、队列、权限、引用闭包或缓存清理策略。

## 接口

Web 标准入口 `bounded-json.mjs`：

```js
import {
  encodeBounded, decodeBounded, inspectBoundedHeader, chunkPrefixFor,
} from './bounded-json.mjs';

const encoded = await encodeBounded(logicalKey, logicalValue, {
  compress: true,    // 默认 true；不具备 CompressionStream 时改用 identity
  inlineBytes: 98304 // 默认 96 KiB；可设 8192 或 0，允许范围 0..98304
});
// encoded = {
//   value: physicalRootOrInlineValue,
//   records: [{key: chunkKey, value: physicalChunk, ignore: true}, ...],
//   keys: [allUniqueReachableChunkKeys, ...]
// }

const decoded = await decodeBounded(logicalKey, physicalRoot, async keys => {
  // 必须直接读物理值，返回 Map<key, parsedPhysicalJSON>。
  // 缺失的 key 不放入 Map。不能在这里调用会 hydrate 的 get()。
  return physicalMulti(keys);
});
const summary = await inspectBoundedHeader(logicalKey, physicalRoot);
// { bounded:true, header:{...smallSelectors}, namespace, logical_key_hash,
//   logical_bytes, logical_sha256, logical_depth, root_hash,
//   body_verified:false }
const prefix = await chunkPrefixFor(logicalKey);
```

`chunkNamespace` 是 `chunkPrefixFor` 的等价名称。`inspectBoundedHeader` 不读取任何块；仅验证物理根的格式、长度、根 hash、逻辑 key 绑定和 selector hash。它没有验证正文，不保证 selector 与未读正文一致。只有 `decodeBounded` 完整读取正文、校验逻辑 hash、重算投影后才验证这种一致性。

Node 同步入口 `bounded-json-node.mjs`：

```js
import {
  decodeBoundedSync, inspectBoundedHeaderSync, chunkPrefixForSync,
} from './bounded-json-node.mjs';
const decoded = decodeBoundedSync(key, physicalRoot, keys => physicalMultiSync(keys));
```

同步适配仅把 Web SHA-256/解压换成 `node:crypto` 与有 `maxOutputLength` 的 `node:zlib`。协议结构校验、批量读取计划、Merkle 组装、JSON 与投影复核共用 `bounded-json-core.mjs`。两种读取函数均按层取得后继节点，每次 `loadMany` 最多 64 个 key；不会对每一个引用逐个 `await` 读存储。`Map` 里的值须是解析后的 JSON 对象，不接受序列化字符串。

遍历物理库时，`own:chunk9:` 记录是块，不是逻辑根；不能把每个块单独送进根解码接口。由逻辑根的 `loadMany` 读取其引用闭包。孤儿块的审计/清理仍属于调用层职责。

## JSON 与界限

- 输入采用现有 `JSON.stringify` 存储语义。返回的是该 JSON 的解析值。对象键顺序、数字/布尔/null/字符串类型和序列化字节保持一致；JSON 本身会把 `-0` 序列化为 `0`，忽略对象中的 `undefined`，把数组中的 `undefined`/非有限数字变成 `null`。不支持 BigInt、循环引用或顶层 `undefined`。
- 逻辑 JSON 序列化 UTF-8 **最多 32 MiB（包含等号）**，容器嵌套深度 **最多 64**，根对象/数组算第 1 层。字符串中的括号不增加深度。
- 每个物理根/块的完整 `JSON.stringify` UTF-8 **严格小于 128 KiB**。新写入的小值只有在字节数严格小于 `inlineBytes` 时才原样内联；已有旧版本的未包装完整 JSON 仍可读，包括大于 128 KiB 的旧值，但同样受逻辑 32 MiB/64 层限制。
- 对象/数组按原顺序、实际 UTF-8 字节约 48 KiB 稳定追加分组；过大的子属性递归拆分。长字符串及超长属性名按其完整 JSON 字节切片，允许 UTF-8 字符跨块，最终统一解码，绝不截断字符。部分叶块是 JSON 片段，不要求自身是独立 JSON。
- 同一逻辑 key、相同编码选择下，追加只改变末组及其祖先；完整前组可复用。可选 gzip 的字节结果也取决于运行时压缩器。
- 叶块解压输出最多 48 KiB，声明长度必须精确，解压倍率不得超过压缩字节的 128 倍。高倍率内容由编码器主动使用 identity。异步版在每次流式输出后检查上限；同步版使用 `maxOutputLength`，再校验长度和 hash。解压不具备时拒绝 gzip 读取，不能把损坏数据当 identity。
- 防御性资源上限还包括：32,768 个不同块、总物理块约 96 MiB、256 层 Merkle 路径、262,144 次展开引用。正常的 32 MiB 内容可在这些范围内编码。

## 协议与完整性

根 `storage_version:9`、`storage_encoding:'bounded-json-v1'`；块 `storage_encoding:'bounded-json-chunk-v1'`。逻辑 key 的命名空间：

```text
keyHash = SHA256(UTF8(JSON.stringify(logicalKey)))
namespace = 'own:chunk9:' + keyHash + ':'
chunkKey = namespace + ('leaf' | 'concat') + ':' + chunkHash
```

key 需为非空字符串。对 key 使用 JSON 字符串字节可区分不同的未配对 UTF-16 surrogate。始终调用导出的前缀函数，避免自己用裸 UTF-8(key) 计算不同的前缀。所有层级引用必须属于同一个 namespace，禁止跨逻辑 key 引用。

根存储：`logical_key_hash / namespace / logical_bytes / logical_sha256 / logical_depth / root_ref / selectors_sha256`，以及下述 selector 副本。叶块存储 `kind:'leaf' / encoding:'identity'|'gzip' / logical_bytes / logical_sha256 / data:base64`；concat 块存储 `kind:'concat' / logical_bytes / parts:[ref,...]`。每个 ref 精确包含 `key / hash / bytes / logical_bytes`。

每个物理根/块末尾都有 `hash` 与 `bytes`，其含义是：去除这两个字段后，按现有字段顺序 `JSON.stringify` 所得正文的 SHA-256 与 UTF-8 字节数。完整物理值还会另行检查 `<128KiB`。这些是内容完整性 hash，不是授权签名。

子块 key/hash/长度、父节点序列与总长度、根逻辑 JSON hash/长度/深度、根 selector hash 以及解码后的 selector 副本都会校验。缺块、错误引用、跨 namespace、损坏 base64/gzip、selector 与正文矛盾或未知协议明确抛错。最终逻辑 JSON 必须等于 `JSON.stringify(JSON.parse(bytes))` 的规范输出，不接受重复属性等会改写原字节的歧义文本。

如果逻辑值自身恰好含有 `bounded-json-*` 协议标记，编码器强制再包一层，即使内容很小；因此不会把它误识别成物理根。损坏/未知的物理协议标记不能悄悄降级成 legacy 值。

## 根部 SQL selector

根部仅复制明确白名单中的标量字段；原类型/null 保留，每个值最多 4 KiB，整体最多 16 KiB。超限或出现非标量时拒绝编码，不静默丢失 SQL 依赖字段：

```text
id platform at_ms observed_at snapshot_id candidate_count unchanged range_ref
row_time_min_ms row_time_max_ms generation
count_index_ref clock_index_ref projection_ref fingerprint first_captured_at
content_index_ref row_count
mode status token until enabled job_id cancel_reason
min_ms max_ms observation_id row_times_hash version
```

`measurement` 为 null 时保留 null；为对象时仅复制下列小字段（永远不复制 ids）：

```text
id cursor started_at completed_at scope_hash
archive_observation_id archive_snapshot_id
```

无可复制的 measurement 字段时不创建该投影。新增 SQL 字段必须先显式扩展白名单并补正文绑定测试，不默认把所有正文属性放进根部。

**集成约束：** 根副本适合 SQL WHERE/SELECT 筛选。不能对包装根直接 `json_set` 修改 selector 或正文；必须 decode → 修改逻辑值 → encode → 在原 lease/generation/权限事务内写入。块与根的发布、失败回滚、源权限仍由调用方负责。为避免读到缺块，发布根前/同一事务先保证所有 records 可读。

`encoded.keys` 是本次根可达的全部不同块。只有调用方确认某根是可变独占中间态时，才可在代际/租约守卫下，清理该根 namespace 中不在新 keys 的旧块。正式 snapshot/observation/evidence 的历史 namespace 不应随新观测清理。本组件不执行任何删除。

## 运行作者自测

在本目录运行 Node 24：

```powershell
& 'C:/Users/your-name/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node.exe' ./verify-codec.mjs
```

脚本只生成 `self-test-results.json`，使用合成业务字段与损坏协议输入；测试包括旧值、8/96KiB 阈值、长字符串/Unicode/超长键、32MiB、深度64/65、多层批量读取、追加复用、缺块、跨 namespace、selector 矛盾、字节/hash 改动和有界解压。自测结果须与主侧集成、D1/Worker 实跑、真实历史恢复、独立搭档验收分开报告。
