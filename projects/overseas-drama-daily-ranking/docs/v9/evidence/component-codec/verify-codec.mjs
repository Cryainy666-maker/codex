// Author's offline synthetic tests, not an independent integration or cloud review.
import assert from 'node:assert/strict';
import { createHash, randomBytes } from 'node:crypto';
import { gzipSync } from 'node:zlib';
import { writeFileSync } from 'node:fs';
import { performance } from 'node:perf_hooks';
import {
  encodeBounded, decodeBounded, inspectBoundedHeader, chunkPrefixFor,
} from './bounded-json.mjs';
import {
  decodeBoundedSync, inspectBoundedHeaderSync, chunkPrefixForSync,
} from './bounded-json-node.mjs';
import {
  STORAGE_VERSION, ROOT_ENCODING, CHUNK_ENCODING, LIMITS, encoder, jsonBytes,
  base64Encode, bodyOf, selectorsOf, logicalKeyBytes,
} from './bounded-json-core.mjs';

const checks = [], measurements = [], overallStart = performance.now();
const hash = bytes => createHash('sha256').update(bytes).digest('hex');
const seal = body => ({ ...body, hash: hash(jsonBytes(body)), bytes: jsonBytes(body).length });
const clone = value => JSON.parse(JSON.stringify(value));
function physicalMap(encoded) { return new Map(encoded.records.map(record => [record.key, record.value])); }
function loader(map, calls = []) {
  return keys => { calls.push([...keys]); return new Map(keys.filter(key => map.has(key)).map(key => [key, map.get(key)])); };
}
async function check(name, callback) {
  const start = performance.now();
  try { const detail = await callback(); checks.push({ name, passed: true, ms: +Math.max(0, performance.now() - start).toFixed(2), ...(detail ? { detail } : {}) }); }
  catch (error) { checks.push({ name, passed: false, ms: +(performance.now() - start).toFixed(2), error: error.stack }); }
}
function physicalBounds(encoded) {
  let maximum = jsonBytes(encoded.value).length, total = maximum;
  assert.ok(maximum < LIMITS.physicalBytes);
  assert.equal(new Set(encoded.keys).size, encoded.keys.length);
  assert.deepEqual(encoded.keys, encoded.records.map(record => record.key));
  for (const record of encoded.records) {
    assert.equal(record.ignore, true);
    const length = jsonBytes(record.value).length;
    assert.ok(length < LIMITS.physicalBytes);
    maximum = Math.max(maximum, length); total += length;
  }
  return { records: encoded.records.length, max_physical_bytes: maximum, total_physical_bytes: total };
}
async function roundtrip(key, value, options) {
  const encoded = await encodeBounded(key, value, options), map = physicalMap(encoded), calls = [];
  const actual = await decodeBounded(key, encoded.value, loader(map, calls));
  const sync = decodeBoundedSync(key, encoded.value, loader(map));
  assert.equal(JSON.stringify(actual), JSON.stringify(value));
  assert.equal(JSON.stringify(sync), JSON.stringify(value));
  assert.deepEqual(new Set(calls.flat()), new Set(encoded.keys));
  return { encoded, map, calls, bounds: physicalBounds(encoded) };
}
async function rejectedBoth(key, root, map, pattern) {
  await assert.rejects(decodeBounded(key, root, loader(map)), pattern);
  assert.throws(() => decodeBoundedSync(key, root, loader(map)), pattern);
}
function oneLeaf(key, bytes, { encoding = 'identity', declared = bytes.length, depth = 0, rootSHA = hash(bytes), logicalSHA = hash(bytes) } = {}) {
  const namespace = chunkPrefixForSync(key), data = encoding === 'gzip' ? gzipSync(bytes) : bytes;
  const leaf = seal({ storage_version: STORAGE_VERSION, storage_encoding: CHUNK_ENCODING, kind: 'leaf', encoding, logical_bytes: declared, logical_sha256: logicalSHA, data: base64Encode(data) });
  const ref = { key: namespace + 'leaf:' + leaf.hash, hash: leaf.hash, bytes: leaf.bytes, logical_bytes: declared };
  const root = seal({ storage_version: STORAGE_VERSION, storage_encoding: ROOT_ENCODING, logical_key_hash: hash(logicalKeyBytes(key)), namespace, logical_bytes: declared, logical_sha256: rootSHA, logical_depth: depth, root_ref: ref, selectors_sha256: hash(jsonBytes({})) });
  return { root, map: new Map([[ref.key, leaf]]) };
}

await check('legacy JSON values and serialization semantics stay compatible', async () => {
  const values = [null, true, false, 0, -0, 1.25, 1e30, '中😀', [], {}, { a: undefined, b: [undefined, NaN, Infinity], c: new Date('2026-10-15T00:00:00Z') }, { storage_version: 7, rows: [{ id: 'old' }] }];
  for (const value of values) {
    const encoded = await encodeBounded('legacy', value);
    assert.deepEqual(encoded.records, []); assert.deepEqual(encoded.keys, []);
    await roundtrip('legacy', value);
  }
  assert.equal((await inspectBoundedHeader('legacy', { id: 'old' })).bounded, false);
  const oldLarge = { storage_version: 7, rows: [{ id: 'legacy-large', text: 'x'.repeat(200000) }] };
  assert.deepEqual(await decodeBounded('legacy-large', oldLarge), oldLarge);
  assert.deepEqual(decodeBoundedSync('legacy-large', oldLarge), oldLarge);
});

await check('inline thresholds are strict and configurable at 8 KiB', async () => {
  const below = 'x'.repeat(8192 - 3), equal = 'x'.repeat(8192 - 2);
  assert.equal((await encodeBounded('threshold', below, { inlineBytes: 8192 })).records.length, 0);
  assert.ok((await roundtrip('threshold', equal, { inlineBytes: 8192 })).encoded.records.length > 0);
  assert.equal((await encodeBounded('default', 'x'.repeat(LIMITS.inlineBytes - 3))).records.length, 0);
  assert.ok((await encodeBounded('default', 'x'.repeat(LIMITS.inlineBytes - 2))).records.length > 0);
  await assert.rejects(encodeBounded('bad', {}, { inlineBytes: 131072 }), /inlineBytes/);
});

let main;
await check('large actual-byte object/array grouping, field order, numeric types and UTF-8 roundtrip', async () => {
  const value = {
    id: 'observation-001', platform: 'drama', at_ms: 1792022400000,
    observed_at: '2026-10-15T00:00:00.000Z', snapshot_id: 'snapshot-A',
    candidate_count: 3000, unchanged: false, range_ref: 'own:observation-range:drama:observation-001',
    row_time_min_ms: 1792022300000, row_time_max_ms: 1792022400000,
    generation: 'g1', count_index_ref: 'count:1', clock_index_ref: 'clock:1', projection_ref: 'projection:1',
    fingerprint: 'ab'.repeat(32), first_captured_at: '2026-10-15T00:00:00.000Z', content_index_ref: 'content:1', row_count: 3000,
    mode: 'manual', status: 'partial', token: 'lease-token', until: 1792022500000, enabled: true, job_id: 'job-1', cancel_reason: null,
    measurement: { id: 'measurement-1', cursor: 100, started_at: '2026-10-15T00:00:00.000Z', completed_at: null, scope_hash: 'cd'.repeat(32), archive_observation_id: null, archive_snapshot_id: null, ids: Array.from({ length: 3000 }, (_, i) => 'drama:' + i) },
    rows: Array.from({ length: 3000 }, (_, i) => ({ id: 'drama:' + i, name: '名字😀-' + i, counter: { field: 'read_count', value: 100000 + i, precision: 'public_integer' }, flags: [true, false, null], synopsis: 'Official synopsis ' + i + ' '.repeat(i % 13) })),
    raw_values: [Number.MAX_SAFE_INTEGER, Number.MIN_SAFE_INTEGER, 1e-7, 1e21, null, false],
    special: JSON.parse('{"__proto__":{"safe":true},"constructor":"ordinary key","10":"ten","2":"two","a":"\\ud800"}'),
  };
  main = await roundtrip('own:observation:drama:observation-001', value);
  const namespace = await chunkPrefixFor('own:observation:drama:observation-001');
  assert.equal(namespace, chunkPrefixForSync('own:observation:drama:observation-001'));
  assert.ok(main.encoded.keys.every(key => key.startsWith(namespace)));
  const header = await inspectBoundedHeader('own:observation:drama:observation-001', main.encoded.value);
  assert.deepEqual(header.header, selectorsOf(value)); assert.equal(header.body_verified, false);
  assert.equal('ids' in header.header.measurement, false);
  assert.deepEqual(inspectBoundedHeaderSync('own:observation:drama:observation-001', main.encoded.value), header);
  assert.ok(main.encoded.records.some(record => record.value.encoding === 'gzip'));
  return main.bounds;
});

await check('very long string, long object property name, escapes and split Unicode are lossless', async () => {
  const value = { [('\"\\中😀').repeat(20000)]: ('\u0000😀a\\"\ud800').repeat(50000), tail: ['normal', 42] };
  const result = await roundtrip('own:unicode', value, { compress: false });
  return { logical_bytes: jsonBytes(value).length, ...result.bounds };
});

await check('depth 64 accepted, 65 rejected, values above 32 MiB rejected', async () => {
  let value = 0;
  for (let i = 0; i < 64; i++) value = [value];
  await roundtrip('depth', value, { inlineBytes: 0 });
  await assert.rejects(encodeBounded('deep', [value]), /depth/);
  await assert.rejects(encodeBounded('large', 'x'.repeat(LIMITS.logicalBytes)), /byte limit/);
  await assert.rejects(encodeBounded('bigint', 1n), /not JSON/);
  const cycle = {}; cycle.self = cycle;
  await assert.rejects(encodeBounded('cycle', cycle), /not JSON/);
});

await check('protocol-shaped logical values are escaped rather than misread', async () => {
  for (const value of [{ storage_version: 9, storage_encoding: ROOT_ENCODING, id: 'logical' }, { storage_version: 8, storage_encoding: 'bounded-json-v2', body: 'literal' }]) {
    const result = await roundtrip('own:protocol-shaped', value);
    assert.ok(result.encoded.records.length > 0);
  }
});

await check('large sibling references are fetched in layer batches, never per-reference awaits', async () => {
  const rows = Array.from({ length: 14000 }, (_, i) => ({ key: String(i), text: hash(Buffer.from(String(i))).repeat(3), count: i }));
  const result = await roundtrip('own:batch', rows, { compress: false });
  assert.ok(result.calls.some(keys => keys.length > 1));
  assert.ok(result.calls.every(keys => keys.length <= LIMITS.readBatch));
  assert.ok(result.calls.length < result.encoded.records.length / 2);
  const flat = result.calls.flat();
  assert.equal(new Set(flat).size, flat.length);
  return { logical_bytes: jsonBytes(rows).length, ...result.bounds, read_calls: result.calls.length, max_batch: Math.max(...result.calls.map(keys => keys.length)) };
});

await check('append grouping reuses completed prefix chunks within one logical namespace', async () => {
  const rows = Array.from({ length: 1600 }, (_, i) => ({ i, text: hash(Buffer.from(String(i))).repeat(4) }));
  const before = await encodeBounded('own:cursor', rows, { compress: false });
  const after = await encodeBounded('own:cursor', [...rows, { i: 1600, text: 'last' }], { compress: false });
  const retained = before.keys.filter(key => after.keys.includes(key));
  assert.ok(retained.length >= before.keys.length - 3);
  assert.ok((await encodeBounded('own:other-cursor', rows, { compress: false })).keys.every(key => !before.keys.includes(key)));
  return { old_keys: before.keys.length, new_keys: after.keys.length, retained_prefix_keys: retained.length };
});

await check('missing blocks and wrong loader result types reject in both adapters', async () => {
  const key = 'own:observation:drama:observation-001', map = new Map(main.map);
  map.delete(main.encoded.value.root_ref.key);
  await rejectedBoth(key, main.encoded.value, map, /missing chunk/);
  const deepMissing = new Map(main.map);
  deepMissing.delete(main.encoded.records.find(record => record.value.kind === 'leaf').key);
  await rejectedBoth(key, main.encoded.value, deepMissing, /missing chunk/);
  await assert.rejects(decodeBounded(key, main.encoded.value, () => ({})), /return a Map/);
  assert.throws(() => decodeBoundedSync(key, main.encoded.value, () => ({})), /return a Map/);
});

await check('root key binding and cross-namespace references reject before body reads', async () => {
  const key = 'own:observation:drama:observation-001';
  await rejectedBoth('own:other-key', main.encoded.value, main.map, /logical key mismatch/);
  const body = bodyOf(main.encoded.value);
  body.root_ref = { ...body.root_ref, key: body.root_ref.key.replace(body.namespace, chunkPrefixForSync('other')) };
  const root = seal(body);
  await rejectedBoth(key, root, main.map, /cross-namespace/);
  const map = new Map(main.map), concatKey = main.encoded.value.root_ref.key, concat = clone(map.get(concatKey));
  concat.parts[0].key = concat.parts[0].key.replace(body.namespace, chunkPrefixForSync('other'));
  map.set(concatKey, concat);
  await rejectedBoth(key, main.encoded.value, map, /cross-namespace/);
  assert.notEqual(await chunkPrefixFor('own:\ud800'), await chunkPrefixFor('own:\ud801'));
  await roundtrip('own:\ud800😀', { text: 'valid value' }, { inlineBytes: 0 });
});

await check('root and selector checksum tampering rejects without loading chunks', async () => {
  const key = 'own:observation:drama:observation-001', changed = clone(main.encoded.value);
  changed.platform = 'other';
  await assert.rejects(inspectBoundedHeader(key, changed), /root hash/);
  assert.throws(() => inspectBoundedHeaderSync(key, changed), /root hash/);
  const resealed = seal(bodyOf(changed));
  await assert.rejects(inspectBoundedHeader(key, resealed), /selector hash/);
});

await check('header checksum is not full-body verification; inconsistent selector/body rejects on decode', async () => {
  const key = 'own:observation:drama:observation-001', body = bodyOf(main.encoded.value);
  body.platform = 'other'; body.selectors_sha256 = hash(jsonBytes(selectorsOf(body)));
  const root = seal(body), header = await inspectBoundedHeader(key, root);
  assert.equal(header.body_verified, false); assert.equal(header.header.platform, 'other');
  await rejectedBoth(key, root, main.map, /selector\/body mismatch/);
});

await check('chunk content or declared length tampering rejects in both adapters', async () => {
  const key = 'own:observation:drama:observation-001', map = new Map(main.map);
  const [leafKey, value] = [...map].find(([, value]) => value.kind === 'leaf');
  const changed = clone(value); changed.data = (changed.data[0] === 'A' ? 'B' : 'A') + changed.data.slice(1); map.set(leafKey, changed);
  await rejectedBoth(key, main.encoded.value, map, /hash mismatch/);
  const root = clone(main.encoded.value); root.root_ref.logical_bytes++;
  await rejectedBoth(key, root, main.map, /reference length/);
});

await check('invalid base64, gzip byte overflow and gzip expansion ratio reject', async () => {
  const key = 'own:gzip-malformed';
  const overflow = oneLeaf(key, encoder.encode('"' + 'x'.repeat(4000) + '"'), { encoding: 'gzip', declared: 16 });
  await rejectedBoth(key, overflow.root, overflow.map, /gzip decode failed/);
  const ratio = oneLeaf(key, encoder.encode('"' + 'x'.repeat(48000) + '"'), { encoding: 'gzip' });
  await rejectedBoth(key, ratio.root, ratio.map, /expansion ratio/);
  const invalid = oneLeaf(key, encoder.encode('null'));
  const oldLeaf = [...invalid.map.values()][0], badLeaf = seal({ ...bodyOf(oldLeaf), data: '!!!!' });
  const ref = { ...invalid.root.root_ref, key: invalid.root.namespace + 'leaf:' + badLeaf.hash, hash: badLeaf.hash, bytes: badLeaf.bytes };
  const root = seal({ ...bodyOf(invalid.root), root_ref: ref });
  await rejectedBoth(key, root, new Map([[ref.key, badLeaf]]), /invalid base64/);
});

await check('valid checksums cannot hide invalid UTF-8, noncanonical JSON or excessive depth', async () => {
  const key = 'own:invalid-json';
  for (const [bytes, depth, pattern] of [[Uint8Array.of(255), 0, /UTF-8/], [encoder.encode('{"a":1,"a":2}'), 1, /canonical/], [encoder.encode('['.repeat(65) + '0' + ']'.repeat(65)), 64, /depth/]]) {
    const fixture = oneLeaf(key, bytes, { depth }); await rejectedBoth(key, fixture.root, fixture.map, pattern);
  }
});

await check('unknown or damaged encoding is not silently treated as a legacy value', async () => {
  const key = 'own:observation:drama:observation-001';
  for (const patch of [{ storage_encoding: 'bounded-json-v2' }, { storage_version: 8 }]) {
    const root = { ...main.encoded.value, ...patch };
    await rejectedBoth(key, root, main.map, /unknown or damaged/);
  }
});

await check('selectors stay small and SQL range-index fields are preserved', async () => {
  const value = { version: 8, platform: 'drama', observation_id: 'O1', min_ms: 10, max_ms: 20, row_times_hash: 'aa'.repeat(32), more: 'x'.repeat(10000) };
  const result = await roundtrip('own:range', value, { inlineBytes: 8192 });
  const header = await inspectBoundedHeader('own:range', result.encoded.value);
  assert.deepEqual(header.header, selectorsOf(value));
  assert.equal(header.header.min_ms, 10); assert.equal(header.header.max_ms, 20);
  await assert.rejects(encodeBounded('own:bad-selector', { id: 'x'.repeat(5000), body: 'x'.repeat(10000) }, { inlineBytes: 8192 }), /oversized selector/);
});

await check('32 MiB exact logical boundary roundtrips with all physical values below 128 KiB', async () => {
  const value = 'q'.repeat(LIMITS.logicalBytes - 2), start = performance.now();
  const result = await roundtrip('own:max-logical', value, { compress: false });
  const measurement = { logical_bytes: jsonBytes(value).length, ...result.bounds, ms: +(performance.now() - start).toFixed(2) };
  measurements.push(measurement); return measurement;
});

await check('nonrepeating 32 MiB synthetic string uses multiple Merkle layers and bounded batched reads', async () => {
  const value = randomBytes((LIMITS.logicalBytes - 2) / 2).toString('hex'), start = performance.now();
  const result = await roundtrip('own:max-entropy', value, { compress: false });
  assert.ok(result.encoded.records.length > 600);
  assert.ok(result.encoded.records.filter(record => record.value.kind === 'concat').length > 1);
  assert.equal(Math.max(...result.calls.map(keys => keys.length)), LIMITS.readBatch);
  const measurement = { logical_bytes: jsonBytes(value).length, ...result.bounds, read_calls: result.calls.length, ms: +(performance.now() - start).toFixed(2) };
  measurements.push(measurement); return measurement;
});

const report = {
  kind: 'component-author-offline-self-test', fixture_source: 'synthetic business fields and adversarial JSON only',
  node: process.version, generated_at: new Date().toISOString(), no_network: true,
  independent_review: false, integration_or_cloud_verified: false,
  total: checks.length, passed: checks.filter(check => check.passed).length,
  failed: checks.filter(check => !check.passed).length,
  elapsed_ms: +(performance.now() - overallStart).toFixed(2), checks, measurements,
};
writeFileSync(new URL('./self-test-results.json', import.meta.url), JSON.stringify(report, null, 2) + '\n');
console.log(JSON.stringify(report, null, 2));
if (report.failed) process.exitCode = 1;
