// Component author's synthetic SQLite tests. No production DB, network or D1.
import assert from 'node:assert/strict';
import { DatabaseSync } from 'node:sqlite';
import { mkdtempSync, writeFileSync, unlinkSync, rmdirSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { join, dirname } from 'node:path';
import { performance } from 'node:perf_hooks';
import {
  PROJECTION_TRIGGERS, ensureProjectionIntegrity, projectionIntegrityAvailable,
  chunkOwnerKey, logicalPlatform, protectedLogicalKey,
  projectionRevisionKey, projectionBuildKey,
} from './projection-integrity.mjs';
import { encodeBounded, chunkPrefixFor } from '../component-codec/bounded-json.mjs';
import { createStrictD1Binding } from '../strict-binding/strict-d1-binding.mjs';

const checks = [], details = {}, opened = [], start = performance.now();
function bindingFor(db) {
  const stats = { all: 0, first: 0, run: 0, batch: 0 }, prepared = [];
  const binding = {
    stats, prepared, failNextCreate: false,
    prepare(sql) {
      prepared.push(sql);
      return { bind(...args) {
        const runSync = () => {
          stats.run++;
          if (binding.failNextCreate && sql.startsWith('CREATE TRIGGER')) { binding.failNextCreate = false; throw new Error('synthetic installer failure'); }
          const result = db.prepare(sql).run(...args);
          return { meta: { changes: Number(result.changes) } };
        };
        return {
          runSync, async run() { return runSync(); },
          async all() { stats.all++; return { results: db.prepare(sql).all(...args) }; },
          async first() { stats.first++; return db.prepare(sql).get(...args) || null; },
        };
      } };
    },
    async batch(statements) {
      stats.batch++; db.exec('BEGIN IMMEDIATE');
      try { const results = statements.map(statement => statement.runSync()); db.exec('COMMIT'); return results; }
      catch (error) { db.exec('ROLLBACK'); throw error; }
    },
  };
  return binding;
}
async function fixture({ recursive = false, install = true, path = ':memory:' } = {}) {
  const db = new DatabaseSync(path); opened.push(db);
  db.exec('PRAGMA recursive_triggers=' + (recursive ? 1 : 0));
  db.exec('CREATE TABLE IF NOT EXISTS ranking_state(key TEXT PRIMARY KEY,value TEXT NOT NULL)');
  const binding = bindingFor(db);
  if (install) await ensureProjectionIntegrity(binding);
  const value = key => db.prepare('SELECT value FROM ranking_state WHERE key=?').get(key)?.value;
  const putRaw = (key, raw, verb = 'INSERT') => db.prepare(verb + ' INTO ranking_state(key,value) VALUES(?,?)').run(key, raw);
  const put = (key, object, verb) => putRaw(key, JSON.stringify(object), verb);
  const epoch = platform => Number(value(projectionRevisionKey(platform)) ?? 0);
  const header = platform => put('own:projection:' + platform, { version: 9, test: 'header' }, 'INSERT OR REPLACE');
  return {
    db, binding, value, putRaw, put, epoch, header,
    latch(platform, object = { id: 'build-1', until: -1 }) { put(projectionBuildKey(platform), object, 'INSERT OR REPLACE'); },
    updateRaw(key, raw) { return db.prepare('UPDATE ranking_state SET value=? WHERE key=?').run(raw, key); },
    update(key, object) { return db.prepare('UPDATE ranking_state SET value=? WHERE key=?').run(JSON.stringify(object), key); },
    remove(key) { return db.prepare('DELETE FROM ranking_state WHERE key=?').run(key); },
    rename(key, next, object) { return object === undefined ? db.prepare('UPDATE ranking_state SET key=? WHERE key=?').run(next, key) : db.prepare('UPDATE ranking_state SET key=?,value=? WHERE key=?').run(next, JSON.stringify(object), key); },
    state() { return JSON.stringify(db.prepare('SELECT key,value FROM ranking_state ORDER BY key').all()); },
  };
}
async function check(name, callback) {
  const offset = opened.length, at = performance.now();
  try { const data = await callback(); checks.push({ name, passed: true, ms: +(performance.now() - at).toFixed(2), ...(data ? { detail: data } : {}) }); }
  catch (error) { checks.push({ name, passed: false, ms: +(performance.now() - at).toFixed(2), error: error.stack }); }
  finally { for (const db of opened.splice(offset)) { try { db.close(); } catch {} } }
}
function owner(key, hash, { live = null, platform = logicalPlatform(key) } = {}) {
  const namespace = 'own:chunk9:' + hash + ':', live_keys = live ?? [namespace + 'leaf:' + '1'.repeat(64)];
  return {
    key: chunkOwnerKey(namespace), namespace,
    value: { version: 9, logical_key: key, platform, protected: protectedLogicalKey(key), cache: /^own:(?:view|projection):/.test(key), live_keys },
  };
}
const A = 'reelshort', B = 'dramabox';
const formalKinds = ['content', 'content-index', 'evidence', 'evidence-set', 'count-index', 'clock-index', 'snapshot', 'observation', 'observations', 'observation-range', 'discovery-pass', 'invalid', 'meta'];
const roots = kind => 'own:' + kind + ':' + A + (kind === 'meta' || kind === 'observations' ? '' : ':fixture');
function literalPatterns(sql) {
  const tokens = [];
  for (let i = 0; i < sql.length;) {
    if (/\s/.test(sql[i])) { i++; continue; }
    if (sql.startsWith('--', i)) { const end = sql.indexOf('\n', i + 2); i = end < 0 ? sql.length : end + 1; continue; }
    if (sql.startsWith('/*', i)) { const end = sql.indexOf('*/', i + 2); assert.ok(end >= 0); i = end + 2; continue; }
    if (sql[i] === "'" || sql[i] === '"' || sql[i] === '`' || sql[i] === '[') {
      const open = sql[i++], close = open === '[' ? ']' : open; let value = '', closed = false;
      while (i < sql.length) { if (sql[i] === close) { if (sql[i + 1] === close && open !== '[') { value += close; i += 2; continue; } i++; closed = true; break; } value += sql[i++]; }
      assert.equal(closed, true); tokens.push({ type: open === "'" ? 'literal' : 'identifier', value }); continue;
    }
    const word = /^[a-zA-Z_][a-zA-Z_0-9]*/.exec(sql.slice(i));
    if (word) { tokens.push({ type: 'word', value: word[0].toUpperCase() }); i += word[0].length; continue; }
    const value = sql.startsWith('||', i) ? '||' : sql[i]; tokens.push({ type: 'symbol', value }); i += value.length;
  }
  const found = [];
  for (let i = 0; i < tokens.length; i++) if (tokens[i].type === 'word' && ['LIKE', 'GLOB'].includes(tokens[i].value)) {
    assert.equal(tokens[i + 1]?.type, 'literal', 'all LIKE/GLOB patterns must be a literal');
    assert.notEqual(tokens[i + 2]?.value, '||', 'pattern concatenation is forbidden');
    const value = tokens[i + 1].value; assert.ok(Buffer.byteLength(value) < 50); found.push(value);
  }
  return found;
}

await check('helper identity, formal/cache/progress classes and namespace validation', async () => {
  for (const kind of formalKinds) { assert.equal(protectedLogicalKey(roots(kind)), true); assert.equal(logicalPlatform(roots(kind)), A); }
  for (const kind of ['view', 'projection', 'catalog', 'catalog-pass', 'catalog-pass-batch', 'catalog-pass-row']) { assert.equal(protectedLogicalKey('own:' + kind + ':' + A + ':x'), false); assert.equal(logicalPlatform('own:' + kind + ':' + A + ':x'), A); }
  for (const key of ['own:content:Reelshort:x', 'own:content:reelshort-evil:x', 'own:content:', 'own:random:reelshort']) assert.equal(logicalPlatform(key), null);
  assert.equal(projectionRevisionKey(A), 'own:projection-revision:' + A);
  assert.equal(projectionBuildKey(A), 'own:projection-build:' + A);
  assert.throws(() => projectionRevisionKey('reelshort:other'));
  assert.throws(() => chunkOwnerKey('own:chunk9:not-a-hash:'));
  assert.equal(chunkOwnerKey('own:chunk9:' + 'a'.repeat(64) + ':'), 'own:chunk-owner9:' + 'a'.repeat(64));
  assert.equal(PROJECTION_TRIGGERS.length, 6);
  assert.ok(PROJECTION_TRIGGERS.every(trigger => Buffer.byteLength(trigger.sql) < 96 * 1024));
});

await check('fresh install, every availability read is readonly, matching ensure preserves headers and latches', async () => {
  const f = await fixture(); f.header(A); f.latch(A);
  const before = f.state(), counts = { ...f.binding.stats };
  for (let i = 0; i < 3; i++) assert.equal(await projectionIntegrityAvailable(f.binding), true);
  assert.equal(f.binding.stats.run, counts.run); assert.equal(f.binding.stats.batch, counts.batch);
  assert.equal(f.binding.stats.all, counts.all + 3); assert.equal(f.state(), before);
  assert.deepEqual(await ensureProjectionIntegrity(f.binding), []);
  assert.equal(f.state(), before); assert.equal(f.binding.stats.batch, counts.batch);
});

await check('all generated trigger, availability and repair LIKE/GLOB patterns are literal and shorter than 50 bytes', async () => {
  const f = await fixture(); await projectionIntegrityAvailable(f.binding);
  const statements = new Set([...PROJECTION_TRIGGERS.map(trigger => trigger.sql), ...f.binding.prepared]);
  const patterns = [...statements].flatMap(literalPatterns); assert.ok(patterns.length > 0);
  const unique = [...new Set(patterns)].sort();
  return { statements: statements.size, pattern_occurrences: patterns.length, max_pattern_bytes: Math.max(...unique.map(value => Buffer.byteLength(value))), unique_patterns: unique };
});

await check('dropped or changed trigger returns false without GET repair; explicit repair clears only headers and build latches', async () => {
  const f = await fixture(); const key = roots('content'); f.put(key, { n: 1 });
  f.put(projectionRevisionKey(A), 41); f.header(A); f.header(B); f.latch(A); f.latch(B);
  f.db.exec('DROP TRIGGER owned_projection_update_v9');
  f.update(key, { n: 2 }); // Simulate a missed invalidation while the trigger is absent.
  const before = f.state(), stats = { ...f.binding.stats };
  assert.equal(await projectionIntegrityAvailable(f.binding), false);
  assert.equal(f.state(), before); assert.equal(f.binding.stats.run, stats.run);
  await ensureProjectionIntegrity(f.binding);
  assert.equal(await projectionIntegrityAvailable(f.binding), true);
  assert.equal(f.epoch(A), 41); assert.equal(f.value(key), '{"n":2}');
  for (const platform of [A, B]) { assert.equal(f.value('own:projection:' + platform), undefined); assert.equal(f.value(projectionBuildKey(platform)), undefined); }
  f.header(A); f.latch(A);
  f.db.exec('DROP TRIGGER owned_projection_delete_v9');
  f.db.exec('CREATE TRIGGER owned_projection_delete_v9 AFTER DELETE ON ranking_state BEGIN SELECT 1; END');
  assert.equal(await projectionIntegrityAvailable(f.binding), false);
  await ensureProjectionIntegrity(f.binding);
  assert.equal(await projectionIntegrityAvailable(f.binding), true);
  assert.equal(f.value('own:projection:' + A), undefined); assert.equal(f.epoch(A), 41);
});

await check('unknown owned trigger fails closed; unrelated audit trigger does not hide matching definitions', async () => {
  const f = await fixture();
  f.db.exec('CREATE TRIGGER audit_test AFTER INSERT ON ranking_state BEGIN SELECT 1; END');
  assert.equal(await projectionIntegrityAvailable(f.binding), true);
  f.db.exec('CREATE TRIGGER owned_projection_unknown_v9 AFTER INSERT ON ranking_state BEGIN SELECT 1; END');
  f.header(A); const before = f.state();
  assert.equal(await projectionIntegrityAvailable(f.binding), false);
  await assert.rejects(ensureProjectionIntegrity(f.binding), /未知/); assert.equal(f.state(), before);
});

await check('all existing formal roots UPDATE and DELETE advance one key-derived epoch without header or latch', async () => {
  const f = await fixture();
  for (const kind of formalKinds) {
    const key = roots(kind); f.put(key, kind === 'observations' ? [] : { platform: B, n: 1 });
    let before = f.epoch(A);
    f.update(key, kind === 'observations' ? [{ id: 'recent' }] : { platform: B, n: 2 });
    assert.equal(f.epoch(A), before + 1, kind + ' update'); assert.equal(f.epoch(B), 0);
    before = f.epoch(A); f.remove(key); assert.equal(f.epoch(A), before + 1, kind + ' delete');
  }
});

await check('root no-op, same-platform rename, cross-platform rename and formal/progress transitions deduplicate correctly', async () => {
  const f = await fixture(); let key = roots('content'); f.put(key, { n: 1 });
  f.header(A); f.header(B); const before = f.epoch(A);
  f.update(key, { n: 1 }); assert.equal(f.epoch(A), before); assert.ok(f.value('own:projection:' + A));
  f.rename(key, 'own:evidence:' + A + ':same', { platform: B, n: 2 });
  assert.equal(f.epoch(A), before + 1); assert.equal(f.epoch(B), 0); assert.ok(f.value('own:projection:' + B));
  key = 'own:evidence:' + A + ':same'; f.header(A);
  f.rename(key, 'own:snapshot:' + B + ':cross', { platform: A, n: 3 });
  assert.equal(f.epoch(A), before + 2); assert.equal(f.epoch(B), 1);
  assert.equal(f.value('own:projection:' + A), undefined); assert.equal(f.value('own:projection:' + B), undefined);
  f.rename('own:snapshot:' + B + ':cross', 'own:catalog-pass:' + A, { n: 4 }); assert.equal(f.epoch(B), 2); assert.equal(f.epoch(A), before + 2);
  f.rename('own:catalog-pass:' + A, 'own:content:' + A + ':back'); assert.equal(f.epoch(A), before + 3);
});

await check('new observation/invalid/meta always signal; other new roots only signal when header or build latch exists', async () => {
  const f = await fixture();
  for (const kind of formalKinds.filter(kind => !['observation', 'invalid', 'meta'].includes(kind))) {
    let before = f.epoch(A); f.put('own:' + kind + ':' + A + ':cold', { n: 1 }); assert.equal(f.epoch(A), before, kind);
    f.header(A); before = f.epoch(A); f.put('own:' + kind + ':' + A + ':header', { n: 1 }); assert.equal(f.epoch(A), before + 1); assert.equal(f.value('own:projection:' + A), undefined);
    f.latch(A, { id: 'expired-build', until: -9999 }); before = f.epoch(A); f.put('own:' + kind + ':' + A + ':latch', { n: 1 }); assert.equal(f.epoch(A), before + 1); f.remove(projectionBuildKey(A));
  }
  for (const kind of ['observation', 'invalid', 'meta']) { const before = f.epoch(A); f.put('own:' + kind + ':' + A + ':always', {}); assert.equal(f.epoch(A), before + 1); }
  f.putRaw(projectionBuildKey(A), 'not-json'); const before = f.epoch(A); f.put('own:content:' + A + ':opaque-latch', {}); assert.equal(f.epoch(A), before + 1);
});

await check('INSERT OR IGNORE formal roots is not mistaken for an actual INSERT', async () => {
  const f = await fixture();
  for (const kind of formalKinds) {
    const key = roots(kind); f.put(key, { n: 1 }); f.header(A); f.latch(A); const before = f.epoch(A);
    f.put(key, { n: 999 }, 'INSERT OR IGNORE');
    assert.equal(f.epoch(A), before); assert.ok(f.value('own:projection:' + A)); assert.equal(f.value(key), '{"n":1}');
  }
});

await check('INSERT OR REPLACE root invalidates with recursive triggers OFF and ON while a build is active', async () => {
  for (const recursive of [false, true]) {
    const f = await fixture({ recursive }); const key = roots('content'); f.put(key, { n: 1 }); f.latch(A); f.header(A); const before = f.epoch(A);
    f.put(key, { platform: B, n: 2 }, 'INSERT OR REPLACE');
    assert.ok(f.epoch(A) >= before + 1); if (!recursive) assert.equal(f.epoch(A), before + 1);
    assert.equal(f.epoch(B), 0); assert.equal(f.value('own:projection:' + A), undefined);
  }
});

await check('first-ever live chunk REPLACE with recursive triggers ON cannot collide with an epoch rowid', async () => {
  const f = await fixture({ recursive: true, install: false }), map = owner('own:content:' + A + ':old', 'a'.repeat(64));
  f.put(map.key, map.value); f.put(map.value.live_keys[0], {}); await ensureProjectionIntegrity(f.binding); f.header(A);
  assert.equal(f.value(projectionRevisionKey(A)), undefined);
  f.put(map.value.live_keys[0], { changed: true }, 'INSERT OR REPLACE');
  assert.ok(f.epoch(A) >= 1); assert.equal(f.value('own:projection:' + A), undefined);
});

await check('real codec formal live chunks INSERT/UPDATE/DELETE persist epochs without headers; stale chunk keys do not signal', async () => {
  const f = await fixture(), logical = roots('content');
  const encoded = await encodeBounded(logical, { row: { platform: A, text: 'official-中😀'.repeat(16000) } }, { compress: false });
  const map = owner(logical, (await chunkPrefixFor(logical)).slice('own:chunk9:'.length, -1), { live: encoded.keys });
  f.put(map.key, map.value); assert.equal(f.epoch(A), 0);
  for (const record of encoded.records) { const before = f.epoch(A); f.put(record.key, record.value); assert.equal(f.epoch(A), before + 1); }
  const record = encoded.records[0]; let before = f.epoch(A);
  f.updateRaw(record.key, 'malformed-chunk-json'); assert.equal(f.epoch(A), before + 1);
  before = f.epoch(A); f.remove(record.key); assert.equal(f.epoch(A), before + 1);
  before = f.epoch(A); f.put(record.key, record.value); assert.equal(f.epoch(A), before + 1);
  before = f.epoch(A); f.put(record.key, record.value, 'INSERT OR IGNORE'); assert.equal(f.epoch(A), before);
  f.update(record.key, record.value); assert.equal(f.epoch(A), before);
  const stale = map.namespace + 'leaf:' + 'f'.repeat(64); f.header(A); before = f.epoch(A);
  f.put(stale, {}); f.update(stale, { stale: 2 }); f.remove(stale); assert.equal(f.epoch(A), before); assert.ok(f.value('own:projection:' + A));
  return { encoded_live_keys: encoded.keys.length };
});

await check('chunk key rename signals OLD and NEW live owners, once per platform', async () => {
  const f = await fixture(); const first = owner('own:content:' + A + ':a', 'a'.repeat(64)), second = owner('own:content:' + B + ':b', 'b'.repeat(64));
  f.put(first.key, first.value); f.put(second.key, second.value); f.put(first.value.live_keys[0], {});
  f.header(A); f.header(B); const a = f.epoch(A), b = f.epoch(B);
  f.rename(first.value.live_keys[0], second.value.live_keys[0]); assert.equal(f.epoch(A), a + 1); assert.equal(f.epoch(B), b + 1);
  assert.equal(f.value('own:projection:' + A), undefined); assert.equal(f.value('own:projection:' + B), undefined);
  const third = owner('own:evidence:' + B + ':c', 'c'.repeat(64)); f.put(third.key, third.value);
  const before = f.epoch(B); f.rename(second.value.live_keys[0], third.value.live_keys[0]); assert.equal(f.epoch(B), before + 1);
});

await check('cache maps, views and live chunks invalidate headers while never incrementing formal epochs', async () => {
  const f = await fixture(), map = owner('own:view:' + A + ':now', 'd'.repeat(64));
  f.put(projectionRevisionKey(A), 10); f.header(A); f.put(map.key, map.value); assert.equal(f.epoch(A), 10); assert.equal(f.value('own:projection:' + A), undefined);
  const chunk = map.value.live_keys[0];
  for (const action of [() => f.put(chunk, {}), () => f.update(chunk, { n: 2 }), () => f.remove(chunk), () => f.update(map.key, { ...map.value, live_keys: [] }), () => f.remove(map.key)]) {
    f.header(A); action(); assert.equal(f.epoch(A), 10); assert.equal(f.value('own:projection:' + A), undefined);
  }
  for (const action of [() => f.put('own:view:' + A + ':now', {}), () => f.update('own:view:' + A + ':now', { n: 2 }), () => f.remove('own:view:' + A + ':now')]) {
    f.header(A); action(); assert.equal(f.epoch(A), 10); assert.equal(f.value('own:projection:' + A), undefined);
  }
  f.header(A); f.update('own:projection:' + A, { version: 9, newly_published: true }); assert.ok(f.value('own:projection:' + A)); assert.equal(f.epoch(A), 10);
});

await check('progress owner maps and chunks do not dirty projection state', async () => {
  const f = await fixture(), map = owner('own:catalog-pass:' + A, 'e'.repeat(64));
  f.header(A); f.put(map.key, map.value); f.put(map.value.live_keys[0], {}); f.update(map.value.live_keys[0], { n: 2 }); f.remove(map.value.live_keys[0]);
  f.update(map.key, { ...map.value, live_keys: [] }); f.remove(map.key);
  assert.equal(f.epoch(A), 0); assert.ok(f.value('own:projection:' + A));
});

await check('large discovery-pass archive is formal while legacy large catalog-pass-row remains progress under the strict binding', async () => {
  const f = await fixture({ install: false }), binding = createStrictD1Binding(f.db), platform = B;
  const put = (key, value) => binding.prepare('INSERT INTO ranking_state(key,value) VALUES(?,?)').bind(key, JSON.stringify(value)).run();
  const update = (key, value) => binding.prepare('UPDATE ranking_state SET value=? WHERE key=?').bind(JSON.stringify(value), key).run();
  const remove = key => binding.prepare('DELETE FROM ranking_state WHERE key=?').bind(key).run();
  const raw = async key => (await binding.prepare('SELECT value FROM ranking_state WHERE key=?').bind(key).first())?.value;
  const epoch = async () => Number(await raw(projectionRevisionKey(platform)) ?? 0);
  const header = () => put('own:projection:' + platform, { synthetic: true });
  const ids = Array.from({ length: 3000 }, (_, i) => platform + ':' + i.toString(16).padStart(32, '0'));
  const payload = { version: 9, platform, id: 'synthetic-discovery-pass', ids, page_cursor: 250, source_scope: 'synthetic-adjacent-250-pages' };
  try {
    await ensureProjectionIntegrity(binding);
    await put(projectionBuildKey(platform), { id: 'synthetic-build', until: -1 });
    const archiveKey = 'own:discovery-pass:' + platform + ':synthetic-pass';
    assert.equal(protectedLogicalKey(archiveKey), true); assert.equal(logicalPlatform(archiveKey), platform);
    const archive = await encodeBounded(archiveKey, payload, { compress: false }); assert.ok(archive.records.length > 0);
    const archiveMap = { version: 9, logical_key: archiveKey, platform, protected: true, cache: false, live_keys: archive.keys };
    await put(chunkOwnerKey(await chunkPrefixFor(archiveKey)), archiveMap); assert.equal(await epoch(), 0);
    await header();
    for (const record of archive.records) { const before = await epoch(); await put(record.key, record.value); assert.equal(await epoch(), before + 1); }
    assert.equal(await raw('own:projection:' + platform), undefined);
    let before = await epoch(); await put(archiveKey, archive.value); assert.equal(await epoch(), before + 1);
    await remove(projectionBuildKey(platform)); before = await epoch(); await update(archiveKey, { ...archive.value, externally_changed: true }); assert.equal(await epoch(), before + 1);
    await header(); before = await epoch(); await update(archive.records[0].key, { externally_changed: true }); assert.equal(await epoch(), before + 1); assert.equal(await raw('own:projection:' + platform), undefined);
    const legacyKey = 'own:catalog-pass-row:' + platform + ':old-measurement:old-work';
    assert.equal(protectedLogicalKey(legacyKey), false); assert.equal(logicalPlatform(legacyKey), platform);
    const legacy = await encodeBounded(legacyKey, { platform, rows: ids.map(id => ({ id, original_title: 'Synthetic legacy row ' + id })) }, { compress: false }); assert.ok(legacy.records.length > 0);
    await header(); before = await epoch();
    await put(chunkOwnerKey(await chunkPrefixFor(legacyKey)), { version: 9, logical_key: legacyKey, platform, protected: false, cache: false, live_keys: legacy.keys });
    for (const record of legacy.records) await put(record.key, record.value);
    await put(legacyKey, legacy.value); await update(legacy.records[0].key, { progress_changed: true }); await remove(legacy.records[0].key); await remove(legacyKey);
    assert.equal(await epoch(), before); assert.ok(await raw('own:projection:' + platform));
    const metrics = binding.snapshotMetrics(); assert.deepEqual(metrics.rejected_limits, {});
    return { synthetic_candidates: ids.length, archive_logical_bytes: Buffer.byteLength(JSON.stringify(payload)), archive_chunks: archive.keys.length, legacy_progress_chunks: legacy.keys.length, strict_rejected_limits: metrics.rejected_limits, cloud_verified: false };
  } finally { binding.dispose(); }
});

await check('formal owner UPDATE/DELETE and key rename signal OLD plus NEW platforms with no header', async () => {
  const f = await fixture(), map = owner('own:content:' + A + ':x', 'a'.repeat(64)); f.put(map.key, map.value);
  f.update(map.key, { ...map.value, logical_key: 'own:snapshot:' + B + ':next', platform: B });
  assert.equal(f.epoch(A), 1); assert.equal(f.epoch(B), 1);
  const next = owner('own:content:' + A + ':next', 'b'.repeat(64));
  f.rename(map.key, next.key, next.value); assert.equal(f.epoch(A), 2); assert.equal(f.epoch(B), 2);
  f.remove(next.key); assert.equal(f.epoch(A), 3);
});

await check('owner-map REPLACE cannot lose the old formal owner when recursive triggers are OFF', async () => {
  for (const replacement of ['formal', 'progress', 'cache']) {
    const f = await fixture({ recursive: false }), map = owner('own:content:' + A + ':x', 'a'.repeat(64)); f.put(map.key, map.value); f.header(A); f.header(B);
    const key = replacement === 'formal' ? 'own:content:' + B + ':other' : replacement === 'progress' ? 'own:catalog-pass:' + B : 'own:view:' + B + ':now';
    const next = { ...map.value, logical_key: key, platform: B, protected: replacement === 'formal', cache: replacement === 'cache' };
    f.put(map.key, next, 'INSERT OR REPLACE');
    assert.equal(f.epoch(A), 1); assert.equal(f.epoch(B), replacement === 'formal' ? 1 : 0); assert.equal(f.value('own:projection:' + A), undefined);
    assert.equal(Boolean(f.value('own:projection:' + B)), replacement === 'progress');
  }
});

await check('identical owner-map REPLACE with recursive triggers ON also preallocates the first epoch safely', async () => {
  const f = await fixture({ recursive: true }), map = owner('own:content:' + A + ':x', 'a'.repeat(64));
  f.put(map.key, map.value); assert.equal(f.value(projectionRevisionKey(A)), undefined); f.header(A);
  f.put(map.key, map.value, 'INSERT OR REPLACE'); assert.ok(f.epoch(A) >= 1); assert.equal(f.value('own:projection:' + A), undefined);
});

await check('owner conflict IGNORE is conservatively invalidated; UPSERT can advance twice but does not leave stale headers', async () => {
  const f = await fixture(), map = owner('own:content:' + A + ':x', 'a'.repeat(64)); f.put(map.key, map.value); f.header(A);
  const next = { ...map.value, live_keys: [] }; f.put(map.key, next, 'INSERT OR IGNORE');
  assert.equal(f.epoch(A), 1); assert.equal(f.value(map.key), JSON.stringify(map.value)); assert.equal(f.value('own:projection:' + A), undefined);
  f.header(A); const before = f.epoch(A);
  f.db.prepare('INSERT INTO ranking_state(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value').run(map.key, JSON.stringify(next));
  assert.ok(f.epoch(A) >= before + 1); assert.equal(f.value('own:projection:' + A), undefined);
  const stable = f.epoch(A); f.header(A);
  f.db.prepare('INSERT INTO ranking_state(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value').run(map.key, JSON.stringify(next));
  assert.equal(f.epoch(A), stable); assert.ok(f.value('own:projection:' + A));
  return { changed_upsert_epoch_steps: f.epoch(A) - before };
});

await check('bad owner-map JSON, classification, cross-namespace live keys and fake platforms reject atomically', async () => {
  const f = await fixture(), map = owner('own:content:' + A + ':x', 'a'.repeat(64));
  const invalidValues = ['not-json', JSON.stringify({ ...map.value, protected: false }), JSON.stringify({ ...map.value, cache: true }), JSON.stringify({ ...map.value, platform: B }), JSON.stringify({ ...map.value, live_keys: ['own:chunk9:' + 'b'.repeat(64) + ':leaf:' + '1'.repeat(64)] }), JSON.stringify({ ...map.value, live_keys: [null] }), JSON.stringify({ ...map.value, protected: 1 })];
  f.header(A); f.header(B); const before = f.state();
  for (const value of invalidValues) assert.throws(() => f.putRaw(map.key, value), /invalid chunk owner/);
  assert.equal(f.state(), before);
});

await check('preexisting corrupt owner cannot throw a JSON exception or poison another platform; referenced edits fail closed', async () => {
  const f = await fixture({ install: false }), map = owner('own:content:' + A + ':x', 'a'.repeat(64));
  f.putRaw(map.key, 'not-json'); f.put(map.value.live_keys[0], {}); await ensureProjectionIntegrity(f.binding); f.header(A); f.header(B);
  const before = f.state();
  for (const action of [() => f.update(map.value.live_keys[0], { n: 2 }), () => f.remove(map.value.live_keys[0]), () => f.put(map.value.live_keys[0], { n: 2 }, 'INSERT OR REPLACE'), () => f.remove(map.key), () => f.update(map.key, map.value), () => f.put(map.key, map.value, 'INSERT OR REPLACE')]) assert.throws(action, /invalid .*chunk owner/);
  assert.equal(f.state(), before);
  f.putRaw('own:observation:' + B + ':other', 'malformed-formal-json'); assert.equal(f.epoch(B), 1); assert.equal(f.epoch(A), 0); assert.ok(f.value('own:projection:' + A));
});

await check('malformed formal JSON still invalidates its key platform; malformed platform keys reject', async () => {
  const f = await fixture(), key = roots('content'); f.putRaw(key, 'bad-json'); f.header(A); f.header(B);
  f.updateRaw(key, 'still-bad'); assert.equal(f.epoch(A), 1); assert.equal(f.epoch(B), 0); assert.equal(f.value('own:projection:' + A), undefined); assert.ok(f.value('own:projection:' + B));
  f.remove(key); assert.equal(f.epoch(A), 2);
  for (const key of ['own:content::bad', 'own:meta:reelshort-evil', 'own:content:UPPER:x']) assert.throws(() => f.put(key, {}), /invalid logical platform/);
});

await check('revision values are JSON safe integers; malformed/exhausted epochs abort the whole source statement', async () => {
  for (const raw of ['null', '"7"', '1.0', '-1', '9007199254740991', 'not-json']) {
    const f = await fixture(), key = roots('content'); f.put(key, { n: 1 }); f.putRaw(projectionRevisionKey(A), raw); f.header(A); const before = f.state();
    assert.throws(() => f.update(key, { n: 2 }), /epoch invalid or exhausted/); assert.equal(f.state(), before);
  }
  const f = await fixture(), key = roots('content'); f.put(key, { n: 1 }); f.putRaw(projectionRevisionKey(A), '9007199254740990'); f.update(key, { n: 2 }); assert.equal(f.value(projectionRevisionKey(A)), '9007199254740991');
});

await check('multirow write rolls back all source/epoch/header changes if one platform epoch is invalid', async () => {
  const f = await fixture(); f.put('own:content:' + A + ':one', { n: 1 }); f.put('own:content:' + B + ':two', { n: 1 });
  f.putRaw(projectionRevisionKey(B), 'not-json'); f.header(A); f.header(B); const before = f.state();
  assert.throws(() => f.db.prepare("UPDATE ranking_state SET value=? WHERE key GLOB 'own:content:*'").run('{"n":2}'), /epoch/);
  assert.equal(f.state(), before);
});

await check('explicit trigger repair is atomic and retryable after a staged DDL failure', async () => {
  const f = await fixture(); f.header(A); f.latch(A); f.put(projectionRevisionKey(A), 12); f.put(roots('content'), {});
  f.db.exec('DROP TRIGGER owned_projection_update_v9'); const before = f.state(); f.binding.failNextCreate = true;
  await assert.rejects(ensureProjectionIntegrity(f.binding), /synthetic installer/); assert.equal(f.state(), before); assert.equal(await projectionIntegrityAvailable(f.binding), false);
  await ensureProjectionIntegrity(f.binding); assert.equal(await projectionIntegrityAvailable(f.binding), true);
  assert.equal(f.epoch(A), 13); assert.equal(f.value('own:projection:' + A), undefined); assert.equal(f.value(projectionBuildKey(A)), undefined); assert.ok(f.value(roots('content')));
});

await check('3000 cold content INSERTs do not blanket-increment epochs; a running build activates the next INSERT', async () => {
  const f = await fixture(), insert = f.db.prepare('INSERT INTO ranking_state(key,value) VALUES(?,?)'), at = performance.now();
  f.db.exec('BEGIN IMMEDIATE');
  try { for (let i = 0; i < 3000; i++) insert.run('own:content:' + A + ':' + i, '{"row":{"platform":"' + A + '"}}'); f.db.exec('COMMIT'); }
  catch (error) { f.db.exec('ROLLBACK'); throw error; }
  assert.equal(f.epoch(A), 0); f.latch(A); insert.run('own:content:' + A + ':3000', '{}'); assert.equal(f.epoch(A), 1);
  return { rows: 3001, node_sqlite_ms: +(performance.now() - at).toFixed(2) };
});

await check('epoch plus build latch prevents publishing a projection after an unseen formal edit', async () => {
  const f = await fixture(); const key = roots('content'); f.put(key, { n: 1 }); f.latch(A, { id: 'my-build', until: -1 }); const epoch = f.epoch(A);
  f.put(key, { n: 2 }, 'INSERT OR REPLACE');
  const result = f.db.prepare("INSERT INTO ranking_state(key,value) SELECT ?,? WHERE COALESCE((SELECT CAST(value AS INTEGER) FROM ranking_state WHERE key=?),0)=? AND EXISTS(SELECT 1 FROM ranking_state WHERE key=? AND json_extract(value,'$.id')=?)").run('own:projection:' + A, '{"projection":true}', projectionRevisionKey(A), epoch, projectionBuildKey(A), 'my-build');
  assert.equal(Number(result.changes), 0); assert.equal(f.value('own:projection:' + A), undefined);
});

await check('real file-backed SQLite retains epochs and definitions across close/reopen', async () => {
  const directory = mkdtempSync(join(dirname(fileURLToPath(import.meta.url)), 'sqlite-test-')), path = join(directory, 'state.sqlite');
  try {
    const first = await fixture({ path }); first.put('own:observation:' + A + ':persisted', {}); assert.equal(first.epoch(A), 1); first.db.close();
    const second = await fixture({ path, install: false }); const before = second.state(); assert.equal(await projectionIntegrityAvailable(second.binding), true); assert.equal(second.state(), before); assert.equal(second.epoch(A), 1);
    second.update('own:observation:' + A + ':persisted', { n: 2 }); assert.equal(second.epoch(A), 2); second.db.close();
  } finally { for (const suffix of ['', '-wal', '-shm']) { try { unlinkSync(path + suffix); } catch (error) { if (error.code !== 'ENOENT') throw error; } } rmdirSync(directory); }
});

details.trigger_sql_bytes = PROJECTION_TRIGGERS.map(trigger => ({ name: trigger.name, bytes: Buffer.byteLength(trigger.sql) }));
const report = {
  kind: 'component-author-isolated-node-sqlite-self-test', independent_review: false,
  network_used: false, production_db_used: false, d1_cloud_verified: false,
  node: process.version, generated_at: new Date().toISOString(),
  total: checks.length, passed: checks.filter(check => check.passed).length, failed: checks.filter(check => !check.passed).length,
  elapsed_ms: +(performance.now() - start).toFixed(2), checks, details,
};
writeFileSync(new URL('./self-test-results.json', import.meta.url), JSON.stringify(report, null, 2) + '\n');
console.log(JSON.stringify(report, null, 2));
if (report.failed) process.exitCode = 1;
