// Component author implementation. SQL is intentionally self-contained for D1
// style prepare/batch bindings; only offline node:sqlite has been exercised here.
const FORMAL_KINDS = Object.freeze([
  'content', 'content-index', 'evidence', 'evidence-set', 'count-index',
  'clock-index', 'snapshot', 'observation', 'observations', 'observation-range', 'discovery-pass', 'invalid', 'meta',
]);
const CACHE_KINDS = Object.freeze(['view', 'projection']);
const PROGRESS_KINDS = Object.freeze(['catalog', 'catalog-pass', 'catalog-pass-batch', 'catalog-pass-row']);
const ALL_KINDS = [...FORMAL_KINDS, ...CACHE_KINDS, ...PROGRESS_KINDS];
const PLATFORM_PATTERN = /^[a-z]{1,64}$/;
const SAFE_MAX = '9007199254740991';
const OWNER_PREFIX = 'own:chunk-owner9:';
const CHUNK_PREFIX = 'own:chunk9:';
const formalPattern = new RegExp('^own:(?:' + FORMAL_KINDS.join('|') + '):');
const platformPattern = new RegExp('^own:(?:' + ALL_KINDS.join('|') + '):([a-z]{1,64})(?::|$)');

function requirePlatform(platform) {
  if (typeof platform !== 'string' || !PLATFORM_PATTERN.test(platform)) throw new Error('投影平台标识无效');
  return platform;
}
export function projectionRevisionKey(platform) { return 'own:projection-revision:' + requirePlatform(platform); }
export function projectionBuildKey(platform) { return 'own:projection-build:' + requirePlatform(platform); }
export function logicalPlatform(key) { return typeof key === 'string' ? key.match(platformPattern)?.[1] || null : null; }
export function protectedLogicalKey(key) { return typeof key === 'string' && formalPattern.test(key); }
export function chunkOwnerKey(namespace) {
  const match = typeof namespace === 'string' && namespace.match(/^own:chunk9:([a-f0-9]{64}):$/);
  if (!match) throw new Error('分块归属命名空间无效');
  return OWNER_PREFIX + match[1];
}

const rootMatch = (key, kinds = FORMAL_KINDS) => '(' + kinds.map(kind => key + " GLOB 'own:" + kind + ":*'").join(' OR ') + ')';
const ownerMatch = key => key + " GLOB '" + OWNER_PREFIX + "*'";
const chunkMatch = key => key + " GLOB '" + CHUNK_PREFIX + "*'";
const viewMatch = key => key + " GLOB 'own:view:*'";
const safeJSON = value => "(CASE WHEN json_valid(" + value + ") THEN " + value + " ELSE '{}' END)";
const extract = (value, path) => 'json_extract(' + safeJSON(value) + ",'" + path + "')";
const mapLogicalKey = value => extract(value, '$.logical_key');
const mapPlatform = value => extract(value, '$.platform');
// First token after `own:<kind>:`. Body.platform is never an authority.
function platformSQL(key) {
  const tail = 'substr(' + key + ',instr(substr(' + key + ",5),':')+5)";
  return '(CASE WHEN instr(' + tail + ",':')=0 THEN " + tail + ' ELSE substr(' + tail + ',1,instr(' + tail + ",':')-1) END)";
}
const platformValid = platform => "(typeof(" + platform + ")='text' AND length(" + platform + ') BETWEEN 1 AND 64 AND ' + platform + " NOT GLOB '*[^a-z]*')";
const ownerHash = key => 'substr(' + key + ',' + (OWNER_PREFIX.length + 1) + ',64)';
const ownerForChunk = key => "'" + OWNER_PREFIX + "'||substr(" + key + ',' + (CHUNK_PREFIX.length + 1) + ',64)';
const namespaceForOwner = key => "'" + CHUNK_PREFIX + "'||" + ownerHash(key) + "||':'";
function ownerKeyValid(key) { return '(' + ownerMatch(key) + ' AND length(' + key + ')=' + (OWNER_PREFIX.length + 64) + ' AND ' + ownerHash(key) + " NOT GLOB '*[^a-f0-9]*')"; }
function chunkShapeValid(key, namespace) {
  const namespaceLength = CHUNK_PREFIX.length + 64 + 1, kindAt = namespaceLength + 1;
  return '(substr(' + key + ',1,' + namespaceLength + ')=' + namespace +
    ' AND ((substr(' + key + ',' + kindAt + ",5)='leaf:' AND length(" + key + ')=' + (namespaceLength + 5 + 64) +
    ') OR (substr(' + key + ',' + kindAt + ",7)='concat:' AND length(" + key + ')=' + (namespaceLength + 7 + 64) +
    ')) AND substr(' + key + ",-64) NOT GLOB '*[^a-f0-9]*')";
}
function chunkKeyValid(key) {
  const ns = "'" + CHUNK_PREFIX + "'||substr(" + key + ',' + (CHUNK_PREFIX.length + 1) + ",64)||':'";
  return '(substr(' + key + ',' + (CHUNK_PREFIX.length + 1) + ",64) NOT GLOB '*[^a-f0-9]*' AND " + chunkShapeValid(key, ns) + ')';
}
// CASE, not AND short-circuit assumptions, guards every JSON function.
function mapValid(key, value) {
  const logical = mapLogicalKey(value), platform = mapPlatform(value), ns = namespaceForOwner(key);
  const memberValid = "j.type='text' AND " + chunkShapeValid('j.value', ns);
  return '(CASE WHEN json_valid(' + value + ') THEN (' + ownerKeyValid(key) +
    " AND json_type(" + value + ",'$')='object' AND json_extract(" + value + ",'$.version')=9" +
    " AND json_type(" + value + ",'$.logical_key')='text' AND " + rootMatch(logical, ALL_KINDS) +
    ' AND ' + platformValid(platform) + ' AND ' + platform + '=' + platformSQL(logical) +
    " AND json_type(" + value + ",'$.protected') IN ('true','false') AND json_type(" + value + ",'$.cache') IN ('true','false')" +
    " AND json_extract(" + value + ",'$.protected')=CASE WHEN " + rootMatch(logical) + ' THEN 1 ELSE 0 END' +
    " AND json_extract(" + value + ",'$.cache')=CASE WHEN " + rootMatch(logical, CACHE_KINDS) + ' THEN 1 ELSE 0 END' +
    " AND json_type(" + value + ",'$.live_keys')='array' AND NOT EXISTS (SELECT 1 FROM json_each(" + value + ",'$.live_keys') j WHERE NOT (" + memberValid + '))) ELSE 0 END)';
}
const mutationMatch = key => '(' + rootMatch(key) + ' OR ' + viewMatch(key) + ' OR ' + ownerMatch(key) + ' OR ' + chunkMatch(key) + ')';
function validateSide(side) {
  const key = side + '.key', value = side + '.value';
  return "SELECT CASE WHEN (" + rootMatch(key) + ' OR ' + viewMatch(key) + ') AND NOT ' + platformValid(platformSQL(key)) + " THEN RAISE(ABORT,'projection invalid logical platform') END;" +
    ' SELECT CASE WHEN ' + ownerMatch(key) + ' AND NOT COALESCE(' + mapValid(key, value) + ",0) THEN RAISE(ABORT,'projection invalid chunk owner') END;" +
    ' SELECT CASE WHEN ' + chunkMatch(key) + ' AND NOT ' + chunkKeyValid(key) + " THEN RAISE(ABORT,'projection invalid chunk key') END;" +
    ' SELECT CASE WHEN ' + chunkMatch(key) + ' AND EXISTS (SELECT 1 FROM ranking_state m WHERE m.key=' + ownerForChunk(key) + ' AND NOT COALESCE(' + mapValid('m.key', 'm.value') + ",0)) THEN RAISE(ABORT,'projection invalid current chunk owner') END;";
}
function ownerSignal(key, value, from = '', where = '1') {
  return 'SELECT ' + mapPlatform(value) + ' AS platform,' + extract(value, '$.protected') + ' AS bump ' + from + ' WHERE ' + where + ' AND ' + ownerMatch(key) + ' AND ' + mapValid(key, value) + ' AND (' + extract(value, '$.protected') + '=1 OR ' + extract(value, '$.cache') + '=1)';
}
function signals(side, insert = false) {
  const key = side + '.key', value = side + '.value', platform = platformSQL(key);
  const insertCondition = !insert ? '1' : '(' + rootMatch(key, ['observation', 'invalid', 'meta']) + " OR EXISTS (SELECT 1 FROM ranking_state h WHERE h.key='own:projection:'||" + platform + " OR h.key='own:projection-build:'||" + platform + '))';
  const chunks = 'SELECT ' + mapPlatform('m.value') + ' AS platform,' + extract('m.value', '$.protected') + ' AS bump FROM ranking_state m WHERE ' + chunkMatch(key) + ' AND m.key=' + ownerForChunk(key) + ' AND ' + mapValid('m.key', 'm.value') + ' AND (' + extract('m.value', '$.protected') + '=1 OR ' + extract('m.value', '$.cache') + '=1) AND EXISTS (SELECT 1 FROM json_each(' + safeJSON('m.value') + ",'$.live_keys') j WHERE j.value=" + key + ')';
  const roots = 'SELECT ' + platform + ' AS platform,1 AS bump WHERE ' + rootMatch(key) + ' AND ' + insertCondition;
  const cache = 'SELECT ' + platform + ' AS platform,0 AS bump WHERE ' + viewMatch(key);
  const owner = insert ? ownerSignal(key, value, '', extract(value, '$.cache') + '=1') : ownerSignal(key, value);
  return [roots, cache, chunks, owner].join(' UNION ALL ');
}
function applySignals(query) {
  const increment = "CASE WHEN json_valid(ranking_state.value) THEN CASE WHEN json_type(ranking_state.value,'$')='integer' AND json_extract(ranking_state.value,'$') BETWEEN 0 AND " + SAFE_MAX + "-1 THEN CAST(json_extract(ranking_state.value,'$')+1 AS TEXT) ELSE RAISE(ABORT,'projection epoch invalid or exhausted') END ELSE RAISE(ABORT,'projection epoch invalid or exhausted') END";
  return "INSERT INTO ranking_state(key,value) SELECT 'own:projection-revision:'||platform,'1' FROM (" + query + ') effects WHERE platform IS NOT NULL GROUP BY platform HAVING max(bump)=1 ON CONFLICT(key) DO UPDATE SET value=' + increment + '; ' +
    "DELETE FROM ranking_state WHERE key IN (SELECT 'own:projection:'||platform FROM (" + query + ') effects WHERE platform IS NOT NULL);';
}

// BEFORE INSERT is deliberately owner-map-only for conflict invalidation. It
// captures the replaced OLD owner even when recursive_triggers is OFF.
const mapConflict = "EXISTS (SELECT 1 FROM ranking_state p WHERE p.key=NEW.key AND p.value IS NOT NEW.value)";
// D1 limits each compound SELECT to five terms. Preserve each tested group.
const groupedSignals = query => 'SELECT * FROM (' + query + ')';
const mapConflictSignals = groupedSignals(ownerSignal('p.key', 'p.value', 'FROM ranking_state p', 'p.key=NEW.key AND p.value IS NOT NEW.value') + ' UNION ALL ' + ownerSignal('NEW.key', 'NEW.value', '', mapConflict));
// A recursive REPLACE can allocate its rowid before firing DELETE triggers.
// Creating a missing epoch in AFTER DELETE could take that reserved rowid.
// Seed only affected/newly-required epochs before allocation; increment remains
// solely in the mutation signals. Cold, new ordinary roots do not seed epochs.
const seedSignals = groupedSignals(signals('NEW', true)) + ' UNION ALL SELECT ' + platformSQL('NEW.key') + ' AS platform,1 AS bump WHERE ' + rootMatch('NEW.key') + ' AND EXISTS (SELECT 1 FROM ranking_state p WHERE p.key=NEW.key)' + ' UNION ALL ' + ownerSignal('p.key', 'p.value', 'FROM ranking_state p', 'p.key=NEW.key');
const seedEpochs = "INSERT INTO ranking_state(key,value) SELECT 'own:projection-revision:'||platform,'0' FROM (" + seedSignals + ") effects WHERE platform IS NOT NULL GROUP BY platform HAVING max(bump)=1 AND NOT EXISTS (SELECT 1 FROM ranking_state r WHERE r.key='own:projection-revision:'||effects.platform); ";
const beforeInsert = validateSide('NEW') +
  ' SELECT CASE WHEN ' + ownerMatch('NEW.key') + ' AND EXISTS (SELECT 1 FROM ranking_state p WHERE p.key=NEW.key AND NOT COALESCE(' + mapValid('p.key', 'p.value') + ",0)) THEN RAISE(ABORT,'projection invalid replaced chunk owner') END; " +
  seedEpochs +
  applySignals(mapConflictSignals);

export const PROJECTION_TRIGGERS = Object.freeze([
  { name: 'owned_projection_before_insert_v9', sql: 'CREATE TRIGGER IF NOT EXISTS owned_projection_before_insert_v9 BEFORE INSERT ON ranking_state WHEN ' + mutationMatch('NEW.key') + ' BEGIN ' + beforeInsert + ' END' },
  { name: 'owned_projection_before_update_v9', sql: 'CREATE TRIGGER IF NOT EXISTS owned_projection_before_update_v9 BEFORE UPDATE ON ranking_state WHEN (OLD.value IS NOT NEW.value OR OLD.key IS NOT NEW.key) AND (' + mutationMatch('OLD.key') + ' OR ' + mutationMatch('NEW.key') + ') BEGIN ' + validateSide('OLD') + ' ' + validateSide('NEW') + ' END' },
  { name: 'owned_projection_before_delete_v9', sql: 'CREATE TRIGGER IF NOT EXISTS owned_projection_before_delete_v9 BEFORE DELETE ON ranking_state WHEN ' + mutationMatch('OLD.key') + ' BEGIN ' + validateSide('OLD') + ' END' },
  { name: 'owned_projection_update_v9', sql: 'CREATE TRIGGER IF NOT EXISTS owned_projection_update_v9 AFTER UPDATE ON ranking_state WHEN (OLD.value IS NOT NEW.value OR OLD.key IS NOT NEW.key) AND (' + mutationMatch('OLD.key') + ' OR ' + mutationMatch('NEW.key') + ') BEGIN ' + applySignals(groupedSignals(signals('OLD')) + ' UNION ALL ' + groupedSignals(signals('NEW'))) + ' END' },
  { name: 'owned_projection_delete_v9', sql: 'CREATE TRIGGER IF NOT EXISTS owned_projection_delete_v9 AFTER DELETE ON ranking_state WHEN ' + mutationMatch('OLD.key') + ' BEGIN ' + applySignals(signals('OLD')) + ' END' },
  { name: 'owned_projection_insert_v9', sql: 'CREATE TRIGGER IF NOT EXISTS owned_projection_insert_v9 AFTER INSERT ON ranking_state WHEN ' + mutationMatch('NEW.key') + ' BEGIN ' + applySignals(signals('NEW', true)) + ' END' },
].map(trigger => Object.freeze(trigger)));

const normalized = sql => typeof sql === 'string' ? sql.replace(/^CREATE TRIGGER IF NOT EXISTS /, 'CREATE TRIGGER ').trim().replace(/;$/, '') : '';
const availabilitySQL = "SELECT count(*) AS total,sum(CASE WHEN " + PROJECTION_TRIGGERS.map(() => '(name=? AND sql=?)').join(' OR ') + " THEN 1 ELSE 0 END) AS matched FROM sqlite_master WHERE type='trigger' AND tbl_name='ranking_state' AND name GLOB 'owned_projection_*'";
const availabilityArgs = PROJECTION_TRIGGERS.flatMap(trigger => [trigger.name, normalized(trigger.sql)]);
/** Atomic predicates for a publication barrier; no schema mutation or repair. */
export function projectionIntegrityCondition(){return {sql:'EXISTS (SELECT 1 FROM ('+availabilitySQL+') WHERE total=? AND matched=?)',args:[...availabilityArgs,PROJECTION_TRIGGERS.length,PROJECTION_TRIGGERS.length]};}
const initialization = new WeakMap();
async function definitions(binding) {
  return (await binding.prepare("SELECT name,sql FROM sqlite_master WHERE type='trigger' AND tbl_name='ranking_state'").bind().all()).results || [];
}
function matching(rows) {
  const ours = rows.filter(row => typeof row.name === 'string' && row.name.startsWith('owned_projection_'));
  return ours.length === PROJECTION_TRIGGERS.length && PROJECTION_TRIGGERS.every(trigger => ours.some(row => row.name === trigger.name && row.sql === normalized(trigger.sql)));
}
/** Every call is a fresh read. This function never creates or repairs triggers. */
export async function projectionIntegrityAvailable(binding) {
  try {
    const row = (await binding.prepare(availabilitySQL).bind(...availabilityArgs).all()).results?.[0];
    return row?.total === PROJECTION_TRIGGERS.length && row?.matched === PROJECTION_TRIGGERS.length;
  } catch { return false; }
}
/** Explicit initialization/write path only; old known definitions migrate atomically. */
export async function ensureProjectionIntegrity(binding) {
  if (initialization.has(binding)) return initialization.get(binding);
  const task = (async () => {
    const rows = await definitions(binding);
    if (matching(rows)) return [];
    if (rows.some(row => row.name.startsWith('owned_projection_') && !PROJECTION_TRIGGERS.some(trigger => trigger.name === row.name))) throw new Error('存在未知投影触发器，拒绝覆盖');
    const statements = [
      ...PROJECTION_TRIGGERS.map(trigger => binding.prepare('DROP TRIGGER IF EXISTS ' + trigger.name).bind()),
      binding.prepare("DELETE FROM ranking_state WHERE key GLOB 'own:projection:*' OR key GLOB 'own:projection-build:*'").bind(),
      ...PROJECTION_TRIGGERS.map(trigger => binding.prepare(trigger.sql).bind()),
    ];
    const results = await binding.batch(statements);
    if (!await projectionIntegrityAvailable(binding)) throw new Error('投影触发器安装后定义核验失败');
    return results;
  })();
  initialization.set(binding, task);
  try { return await task; } finally { if (initialization.get(binding) === task) initialization.delete(binding); }
}
