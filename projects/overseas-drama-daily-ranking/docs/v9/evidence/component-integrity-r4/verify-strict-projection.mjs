// Author integration with the shared offline strict model, not D1 cloud proof.
import assert from 'node:assert/strict';
import { DatabaseSync } from 'node:sqlite';
import { readFileSync, writeFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { performance } from 'node:perf_hooks';
import { createStrictD1Binding } from '../strict-binding/strict-d1-binding.mjs';
import * as r1 from '../component-integrity/r1-before-r2/projection-integrity.mjs';
import { ensureProjectionIntegrity, projectionIntegrityAvailable, chunkOwnerKey, projectionRevisionKey, projectionBuildKey } from './projection-integrity.mjs';
import { encodeBounded, chunkPrefixFor } from '../component-codec/bounded-json.mjs';

const checks = [], metrics = [], start = performance.now();
const sha = path => createHash('sha256').update(readFileSync(new URL(path, import.meta.url))).digest('hex');
function fixture() {
  const db = new DatabaseSync(':memory:');
  db.exec('CREATE TABLE ranking_state(key TEXT PRIMARY KEY,value TEXT NOT NULL)');
  db.exec('PRAGMA recursive_triggers=OFF');
  const binding = createStrictD1Binding(db);
  return {
    db, binding,
    put(key, value, replace = false) { return binding.prepare((replace ? 'INSERT OR REPLACE' : 'INSERT') + ' INTO ranking_state(key,value) VALUES(?,?)').bind(key, JSON.stringify(value)).run(); },
    update(key, value) { return binding.prepare('UPDATE ranking_state SET value=? WHERE key=?').bind(JSON.stringify(value), key).run(); },
    remove(key) { return binding.prepare('DELETE FROM ranking_state WHERE key=?').bind(key).run(); },
    async get(key) { return (await binding.prepare('SELECT value FROM ranking_state WHERE key=?').bind(key).first())?.value; },
    async epoch(platform) { return Number((await binding.prepare('SELECT value FROM ranking_state WHERE key=?').bind(projectionRevisionKey(platform)).first())?.value ?? 0); },
    close() { binding.dispose(); db.close(); },
  };
}
function compact(binding) {
  const raw = binding.snapshotMetrics();
  const { sql_shapes, trace, ...small } = raw;
  return { ...small, sql_shape_count: sql_shapes.length, trace_count: trace.length };
}
async function check(name, callback) {
  const at = performance.now();
  try { const detail = await callback(); checks.push({ name, passed: true, ms: +(performance.now() - at).toFixed(2), detail }); }
  catch (error) { checks.push({ name, passed: false, ms: +(performance.now() - at).toFixed(2), error: error.stack, code: error.code }); }
}

await check('preserved R1 fails strict installation with PATTERN_UNSUPPORTED and rolls back its DDL', async () => {
  const f = fixture();
  try {
    await assert.rejects(r1.ensureProjectionIntegrity(f.binding), error => error.code === 'PATTERN_UNSUPPORTED');
    const count = (await f.binding.prepare("SELECT count(*) AS n FROM sqlite_master WHERE type='trigger' AND name GLOB 'owned_projection_*'").bind().first()).n;
    assert.equal(count, 0);
    const result = compact(f.binding); assert.ok(result.rejected_limits.PATTERN_UNSUPPORTED >= 1); metrics.push({ case: 'preserved-r1-expected-failure', ...result });
    return { expected_failure: 'PATTERN_UNSUPPORTED', no_partial_triggers: true };
  } finally { f.close(); }
});

await check('R4 installs all six triggers and verifies every definition through the unmodified strict binding', async () => {
  const f = fixture();
  try {
    await ensureProjectionIntegrity(f.binding); assert.equal(await projectionIntegrityAvailable(f.binding), true);
    const before = compact(f.binding);
    assert.equal(await projectionIntegrityAvailable(f.binding), true);
    const after = compact(f.binding);
    assert.equal(after.sqlite_committed_total_changes, before.sqlite_committed_total_changes);
    assert.deepEqual(after.rejected_limits, {});
    metrics.push({ case: 'r4-strict-install-and-readonly-header', ...after });
    return { triggers: 6, max_sql_bytes: after.max_sql_bytes, max_bound_parameters: after.max_bound_parameters, readonly_definition_check: true };
  } finally { f.close(); }
});

await check('R4 strict formal codec roots/live chunks, cache invalidation and old-owner REPLACE keep their epoch rules', async () => {
  const f = fixture(), platform = 'reelshort', key = 'own:content:' + platform + ':synthetic';
  try {
    await ensureProjectionIntegrity(f.binding);
    const encoded = await encodeBounded(key, { row: { platform, text: '匿名合成业务字段😀'.repeat(20000) } }, { compress: false });
    const mapKey = chunkOwnerKey(await chunkPrefixFor(key)), map = { version: 9, logical_key: key, platform, protected: true, cache: false, live_keys: encoded.keys };
    await f.put(mapKey, map); assert.equal(await f.epoch(platform), 0);
    await f.put(projectionBuildKey(platform), { id: 'strict-build', until: -1 });
    await f.put('own:projection:' + platform, { current: true });
    for (const record of encoded.records) await f.put(record.key, record.value);
    assert.equal(await f.epoch(platform), encoded.records.length);
    await f.put(key, encoded.value); assert.equal(await f.epoch(platform), encoded.records.length + 1);
    const chunk = encoded.records[0]; let before = await f.epoch(platform);
    await f.put('own:projection:' + platform, { current: true }); await f.update(chunk.key, { corrupted: true });
    assert.equal(await f.epoch(platform), before + 1); assert.equal(await f.get('own:projection:' + platform), undefined);
    before = await f.epoch(platform); await f.remove(chunk.key); assert.equal(await f.epoch(platform), before + 1);
    before = await f.epoch(platform); await f.put(chunk.key, chunk.value); assert.equal(await f.epoch(platform), before + 1);
    before = await f.epoch(platform); await f.put('own:projection:' + platform, { current: true });
    await f.put(mapKey, { ...map, logical_key: 'own:catalog-pass:dramabox', platform: 'dramabox', protected: false }, true);
    assert.equal(await f.epoch(platform), before + 1); assert.equal(await f.epoch('dramabox'), 0); assert.equal(await f.get('own:projection:' + platform), undefined);
    const ns = 'own:chunk9:' + 'a'.repeat(64) + ':', cacheChunk = ns + 'leaf:' + 'b'.repeat(64);
    const cacheMap = { version: 9, logical_key: 'own:view:' + platform + ':current', platform, protected: false, cache: true, live_keys: [cacheChunk] };
    before = await f.epoch(platform); await f.put('own:projection:' + platform, { current: true }); await f.put(chunkOwnerKey(ns), cacheMap);
    assert.equal(await f.epoch(platform), before); assert.equal(await f.get('own:projection:' + platform), undefined);
    await f.put('own:projection:' + platform, { current: true }); await f.put(cacheChunk, {}); assert.equal(await f.epoch(platform), before); assert.equal(await f.get('own:projection:' + platform), undefined);
    const result = compact(f.binding); assert.deepEqual(result.rejected_limits, {}); metrics.push({ case: 'r4-strict-business-writes', ...result });
    return { formal_live_chunks: encoded.keys.length, ordinary_and_cache_epoch_rules: true, no_rejected_limits: true };
  } finally { f.close(); }
});

await check('R4 strict missing-trigger repair clears stale headers/builds but keeps formal data and epoch', async () => {
  const f = fixture(), platform = 'reelshort', key = 'own:content:' + platform + ':repair';
  try {
    await ensureProjectionIntegrity(f.binding); await f.put(key, { n: 1 }); await f.put('own:projection:' + platform, { stale: true }); await f.put(projectionBuildKey(platform), { id: 'stale' });
    await f.binding.prepare('DROP TRIGGER owned_projection_update_v9').bind().run(); await f.update(key, { n: 2 });
    const before = await f.epoch(platform); assert.equal(await projectionIntegrityAvailable(f.binding), false);
    assert.ok(await f.get('own:projection:' + platform)); await ensureProjectionIntegrity(f.binding);
    assert.equal(await projectionIntegrityAvailable(f.binding), true); assert.equal(await f.epoch(platform), before);
    assert.equal(await f.get('own:projection:' + platform), undefined); assert.equal(await f.get(projectionBuildKey(platform)), undefined); assert.equal(await f.get(key), '{"n":2}');
    const result = compact(f.binding); assert.deepEqual(result.rejected_limits, {}); metrics.push({ case: 'r4-strict-repair', ...result });
    return { stale_header_and_build_cleared: true, formal_and_epoch_preserved: true };
  } finally { f.close(); }
});

const report = {
  kind: 'component-author-offline-strict-binding-integration', node: process.version,
  independent_review: false, d1_cloud_verified: false, production_db_used: false, network_used: false,
  generated_at: new Date().toISOString(), source_sha256: sha('./projection-integrity.mjs'),
  r1_source_sha256: sha('../component-integrity/r1-before-r2/projection-integrity.mjs'),
  strict_binding_sha256: sha('../strict-binding/strict-d1-binding.mjs'),
  total: checks.length, passed: checks.filter(check => check.passed).length, failed: checks.filter(check => !check.passed).length,
  elapsed_ms: +(performance.now() - start).toFixed(2), checks, metrics,
};
writeFileSync(new URL('./strict-test-results-r4.json', import.meta.url), JSON.stringify(report, null, 2) + '\n');
console.log(JSON.stringify(report, null, 2)); if (report.failed) process.exitCode = 1;
