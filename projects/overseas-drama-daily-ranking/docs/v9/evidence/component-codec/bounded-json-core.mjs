// Shared protocol checks. No Node imports: this file is also used by the Web codec.
export const STORAGE_VERSION = 9;
export const ROOT_ENCODING = 'bounded-json-v1';
export const CHUNK_ENCODING = 'bounded-json-chunk-v1';
export const LIMITS = Object.freeze({
  physicalBytes: 128 * 1024, logicalBytes: 32 * 1024 * 1024,
  jsonDepth: 64, inlineBytes: 96 * 1024, leafBytes: 48 * 1024,
  nodeBytes: 48 * 1024, selectorBytes: 16 * 1024,
  selectorValueBytes: 4 * 1024, expansionRatio: 128,
  records: 32768, physicalTotalBytes: 96 * 1024 * 1024,
  graphDepth: 256, expandedRefs: 262144, readBatch: 64,
});
export const SELECTOR_KEYS = Object.freeze([
  'id', 'platform', 'at_ms', 'observed_at', 'snapshot_id', 'candidate_count',
  'unchanged', 'range_ref', 'row_time_min_ms', 'row_time_max_ms', 'generation',
  'count_index_ref', 'clock_index_ref', 'projection_ref', 'fingerprint',
  'first_captured_at', 'content_index_ref', 'row_count',
  'mode', 'status', 'token', 'until', 'enabled', 'job_id', 'cancel_reason',
  'min_ms', 'max_ms', 'observation_id', 'row_times_hash', 'version',
]);
export const MEASUREMENT_KEYS = Object.freeze([
  'id', 'cursor', 'started_at', 'completed_at', 'scope_hash',
  'archive_observation_id', 'archive_snapshot_id',
]);
export const encoder = new TextEncoder();
const decoder = new TextDecoder('utf-8', { fatal: true });
const OWN = (object, key) => Object.prototype.hasOwnProperty.call(object, key);
const SHA = /^[a-f0-9]{64}$/;
export function fail(message) { throw new Error('bounded-json: ' + message); }
export function isObject(value) { return value !== null && typeof value === 'object' && !Array.isArray(value); }
export function byteLength(value) { return encoder.encode(value).length; }
export function jsonBytes(value) { return encoder.encode(JSON.stringify(value)); }
export function utf8(bytes) { try { return decoder.decode(bytes); } catch { return fail('invalid UTF-8'); } }
export function isBounded(value) { return isObject(value) && value.storage_version === STORAGE_VERSION && value.storage_encoding === ROOT_ENCODING; }
export function looksBounded(value) { return isObject(value) && (typeof value.storage_encoding === 'string' && value.storage_encoding.startsWith('bounded-json-') || typeof value.namespace === 'string' && value.namespace.startsWith('own:chunk9:') && OWN(value, 'root_ref')); }
export function requireKnownEncoding(value) { if (looksBounded(value) && !isBounded(value)) fail('unknown or damaged bounded root encoding'); }
export function requireKey(key) { if (typeof key !== 'string' || !key.length) fail('logical key must be a non-empty string'); }
// JSON string spelling keeps distinct lone UTF-16 surrogates distinct as keys.
export function logicalKeyBytes(key) { requireKey(key); return jsonBytes(key); }
export function namespaceForHash(keyHash) { requireHash(keyHash); return 'own:chunk9:' + keyHash + ':'; }
export function requireHash(value) { if (typeof value !== 'string' || !SHA.test(value)) fail('invalid SHA-256'); }
export function integer(value, name, min = 0, max = Number.MAX_SAFE_INTEGER) {
  if (!Number.isSafeInteger(value) || value < min || value > max) fail('invalid ' + name);
  return value;
}
function exactKeys(value, required, optional = []) {
  if (!isObject(value)) fail('expected object');
  const allowed = new Set([...required, ...optional]);
  for (const key of required) if (!OWN(value, key)) fail('missing ' + key);
  for (const key of Object.keys(value)) if (!allowed.has(key)) fail('unexpected ' + key);
}
function scalar(value) { return value === null || typeof value === 'string' || typeof value === 'boolean' || typeof value === 'number' && Number.isFinite(value); }
function smallScalar(value, name) {
  if (!scalar(value) || jsonBytes(value).length > LIMITS.selectorValueBytes) fail('invalid or oversized selector ' + name);
  return value;
}
export function selectorsOf(value) {
  const out = {};
  if (!isObject(value)) return out;
  for (const key of SELECTOR_KEYS) if (OWN(value, key)) out[key] = smallScalar(value[key], key);
  if (OWN(value, 'measurement') && value.measurement !== null) {
    if (!isObject(value.measurement)) fail('invalid measurement');
    const measurement = {};
    for (const key of MEASUREMENT_KEYS) if (OWN(value.measurement, key)) measurement[key] = smallScalar(value.measurement[key], 'measurement.' + key);
    if (Object.keys(measurement).length) out.measurement = measurement;
  } else if (OWN(value, 'measurement')) out.measurement = null;
  if (jsonBytes(out).length > LIMITS.selectorBytes) fail('selectors exceed byte limit');
  return out;
}
export function selectorsFromRoot(root) {
  const selectors = selectorsOf(root);
  if (OWN(root, 'measurement') && root.measurement !== null) { exactKeys(root.measurement, [], MEASUREMENT_KEYS); if (!Object.keys(root.measurement).length) fail('empty measurement selector'); }
  return selectors;
}
export function inspectJSONBytes(bytes) {
  if (!(bytes instanceof Uint8Array) || bytes.length < 1 || bytes.length > LIMITS.logicalBytes) fail('logical byte limit');
  let depth = 0, maxDepth = 0, quoted = false, escaped = false;
  for (const c of bytes) {
    if (quoted) { if (escaped) escaped = false; else if (c === 92) escaped = true; else if (c === 34) quoted = false; }
    else if (c === 34) quoted = true;
    else if (c === 123 || c === 91) { if (++depth > LIMITS.jsonDepth) fail('JSON depth limit'); maxDepth = Math.max(maxDepth, depth); }
    else if (c === 125 || c === 93) { if (--depth < 0) fail('invalid JSON nesting'); }
  }
  if (depth || quoted || escaped) fail('invalid JSON nesting');
  return maxDepth;
}
export function normalizeJSON(value) {
  let text;
  try { text = JSON.stringify(value); } catch { return fail('value is not JSON serializable'); }
  if (text === undefined) fail('value is not JSON serializable');
  // String.length is a cheap lower bound for UTF-8 output size.
  if (text.length > LIMITS.logicalBytes) fail('logical byte limit');
  const bytes = encoder.encode(text), depth = inspectJSONBytes(bytes);
  return { value: JSON.parse(text), text, bytes, depth };
}
export function parseCanonical(bytes) {
  const depth = inspectJSONBytes(bytes), text = utf8(bytes);
  let value;
  try { value = JSON.parse(text); } catch { return fail('invalid JSON body'); }
  if (JSON.stringify(value) !== text) fail('body is not canonical JSON.stringify output');
  return { value, depth };
}
export function bodyOf(record) {
  const body = {};
  for (const key of Object.keys(record)) if (key !== 'hash' && key !== 'bytes') body[key] = record[key];
  return body;
}
export function inspectSeal(record) {
  if (!isObject(record)) fail('invalid physical record');
  requireHash(record.hash);
  integer(record.bytes, 'record byte length', 1, LIMITS.physicalBytes - 1);
  const body = bodyOf(record), bytes = jsonBytes(body);
  if (bytes.length !== record.bytes) fail('record byte length mismatch');
  if (jsonBytes(record).length >= LIMITS.physicalBytes) fail('physical byte limit');
  return { body, bytes };
}
export function inspectRef(ref, namespace) {
  exactKeys(ref, ['key', 'hash', 'bytes', 'logical_bytes']);
  requireHash(ref.hash);
  integer(ref.bytes, 'reference byte length', 1, LIMITS.physicalBytes - 1);
  integer(ref.logical_bytes, 'reference logical length', 1, LIMITS.logicalBytes);
  if (typeof ref.key !== 'string' || !ref.key.startsWith(namespace)) fail('cross-namespace reference');
  const kind = ref.key.slice(namespace.length, -65);
  if (!['leaf', 'concat'].includes(kind) || ref.key !== namespace + kind + ':' + ref.hash) fail('invalid reference key');
  return ref;
}
const ROOT_REQUIRED = ['storage_version', 'storage_encoding', 'logical_key_hash', 'namespace', 'logical_bytes', 'logical_sha256', 'logical_depth', 'root_ref', 'selectors_sha256', 'hash', 'bytes'];
export function inspectRoot(root, expectedKeyHash) {
  exactKeys(root, ROOT_REQUIRED, [...SELECTOR_KEYS, 'measurement']);
  if (!isBounded(root)) fail('unknown root encoding');
  requireHash(root.logical_key_hash);
  requireHash(root.logical_sha256);
  requireHash(root.selectors_sha256);
  if (root.logical_key_hash !== expectedKeyHash || root.namespace !== namespaceForHash(expectedKeyHash)) fail('root logical key mismatch');
  integer(root.logical_bytes, 'root logical length', 1, LIMITS.logicalBytes);
  integer(root.logical_depth, 'root JSON depth', 0, LIMITS.jsonDepth);
  inspectRef(root.root_ref, root.namespace);
  if (root.root_ref.logical_bytes !== root.logical_bytes) fail('root reference length mismatch');
  const selectors = selectorsFromRoot(root), seal = inspectSeal(root);
  return { ...seal, selectors };
}
export function inspectChunk(record, ref, namespace) {
  inspectRef(ref, namespace);
  const common = ['storage_version', 'storage_encoding', 'kind', 'logical_bytes', 'hash', 'bytes'];
  if (record?.kind === 'leaf') exactKeys(record, [...common, 'encoding', 'logical_sha256', 'data']);
  else if (record?.kind === 'concat') exactKeys(record, [...common, 'parts']);
  else fail('invalid chunk kind');
  if (record.storage_version !== STORAGE_VERSION || record.storage_encoding !== CHUNK_ENCODING) fail('invalid chunk version');
  integer(record.logical_bytes, 'chunk logical length', 1, LIMITS.logicalBytes);
  if (record.logical_bytes !== ref.logical_bytes || record.hash !== ref.hash || record.bytes !== ref.bytes || ref.key !== namespace + record.kind + ':' + ref.hash) fail('chunk reference mismatch');
  const seal = inspectSeal(record);
  if (record.kind === 'leaf') {
    if (!['identity', 'gzip'].includes(record.encoding)) fail('invalid leaf encoding');
    requireHash(record.logical_sha256);
    integer(record.logical_bytes, 'leaf logical length', 1, LIMITS.leafBytes);
    if (typeof record.data !== 'string' || record.data.length > Math.ceil(LIMITS.leafBytes / 3) * 4) fail('leaf data limit');
    const data = base64Decode(record.data);
    if (record.encoding === 'identity' && data.length !== record.logical_bytes) fail('identity leaf length mismatch');
    if (record.encoding === 'gzip' && (!data.length || record.logical_bytes > data.length * LIMITS.expansionRatio)) fail('gzip expansion ratio limit');
    return { ...seal, children: [], data };
  }
  if (!Array.isArray(record.parts) || record.parts.length < 2 || record.parts.length > 1024) fail('invalid concat parts');
  let sum = 0;
  for (const part of record.parts) { inspectRef(part, namespace); sum += part.logical_bytes; }
  if (sum !== record.logical_bytes) fail('concat logical length mismatch');
  return { ...seal, children: record.parts };
}
const ALPHABET = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/';
export function base64Encode(bytes) {
  let out = '';
  for (let i = 0; i < bytes.length; i += 3) {
    const a = bytes[i], b = bytes[i + 1], c = bytes[i + 2];
    out += ALPHABET[a >>> 2] + ALPHABET[(a & 3) << 4 | (b ?? 0) >>> 4] + (b === undefined ? '=' : ALPHABET[(b & 15) << 2 | (c ?? 0) >>> 6]) + (c === undefined ? '=' : ALPHABET[c & 63]);
  }
  return out;
}
export function base64Decode(text) {
  if (typeof text !== 'string' || text.length % 4 || !/^(?:[A-Za-z0-9+/]{4})*(?:[A-Za-z0-9+/]{2}==|[A-Za-z0-9+/]{3}=)?$/.test(text)) fail('invalid base64');
  const size = text.length / 4 * 3 - (text.endsWith('==') ? 2 : text.endsWith('=') ? 1 : 0), out = new Uint8Array(size);
  let at = 0;
  for (let i = 0; i < text.length; i += 4) {
    const a = ALPHABET.indexOf(text[i]), b = ALPHABET.indexOf(text[i + 1]);
    const c = text[i + 2] === '=' ? 0 : ALPHABET.indexOf(text[i + 2]), d = text[i + 3] === '=' ? 0 : ALPHABET.indexOf(text[i + 3]);
    out[at++] = a << 2 | b >>> 4;
    if (at < size) out[at++] = b << 4 | c >>> 2;
    if (at < size) out[at++] = c << 6 | d;
  }
  if (base64Encode(out) !== text) fail('noncanonical base64');
  return out;
}
export function newReadPlan(root) {
  const plan = { root, expected: new Map(), pending: new Map(), records: new Map(), physicalTotal: jsonBytes(root).length };
  addExpected(plan, root.root_ref);
  return plan;
}
function addExpected(plan, ref) {
  const old = plan.expected.get(ref.key);
  if (old && JSON.stringify(old) !== JSON.stringify(ref)) fail('conflicting reference metadata');
  if (!old) {
    if (plan.expected.size >= LIMITS.records) fail('record count limit');
    plan.expected.set(ref.key, ref); plan.pending.set(ref.key, ref);
  }
}
export function takeLayer(plan) { const refs = [...plan.pending.values()]; plan.pending.clear(); return refs; }
export function acceptChunk(plan, ref, record, checked) {
  plan.physicalTotal += jsonBytes(record).length;
  if (plan.physicalTotal > LIMITS.physicalTotalBytes) fail('total physical byte limit');
  plan.records.set(ref.key, { record, data: checked.data });
  for (const child of checked.children) addExpected(plan, child);
}
export function* leafSequence(plan) {
  const path = new Set(), stack = [{ ref: plan.root.root_ref, leave: false, depth: 0 }];
  let expanded = 0;
  while (stack.length) {
    const frame = stack.pop();
    if (frame.leave) { path.delete(frame.ref.key); continue; }
    if (frame.depth > LIMITS.graphDepth || ++expanded > LIMITS.expandedRefs) fail('Merkle graph resource limit');
    if (path.has(frame.ref.key)) fail('cyclic Merkle graph');
    const loaded = plan.records.get(frame.ref.key);
    if (!loaded) fail('missing chunk ' + frame.ref.key);
    if (loaded.record.kind === 'leaf') { yield loaded; continue; }
    path.add(frame.ref.key);
    stack.push({ ...frame, leave: true });
    for (let i = loaded.record.parts.length - 1; i >= 0; i--) stack.push({ ref: loaded.record.parts[i], leave: false, depth: frame.depth + 1 });
  }
}
export function appendOutput(output, at, bytes) {
  if (at + bytes.length > output.length) fail('assembled byte length overflow');
  output.set(bytes, at); return at + bytes.length;
}
export function finishValue(root, bytes, actualHash, at) {
  if (at !== root.logical_bytes || actualHash !== root.logical_sha256) fail('logical body hash or length mismatch');
  const decoded = parseCanonical(bytes);
  if (decoded.depth !== root.logical_depth) fail('logical JSON depth mismatch');
  if (JSON.stringify(selectorsOf(decoded.value)) !== JSON.stringify(selectorsFromRoot(root))) fail('selector/body mismatch');
  return decoded.value;
}
export function safeHeader(root, selectors) {
  return { bounded: true, header: selectors, namespace: root.namespace, logical_key_hash: root.logical_key_hash, logical_bytes: root.logical_bytes, logical_sha256: root.logical_sha256, logical_depth: root.logical_depth, root_hash: root.hash, body_verified: false };
}
