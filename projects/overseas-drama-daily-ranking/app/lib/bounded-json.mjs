import {
  STORAGE_VERSION, ROOT_ENCODING, CHUNK_ENCODING, LIMITS, encoder,
  byteLength, jsonBytes, logicalKeyBytes, fail, isBounded, looksBounded, requireKnownEncoding, requireKey, integer,
  namespaceForHash, normalizeJSON, selectorsOf, inspectRoot, inspectChunk,
  base64Encode, newReadPlan, takeLayer, acceptChunk, leafSequence,
  appendOutput, finishValue, safeHeader,
} from './bounded-json-core.mjs';

export { LIMITS, SELECTOR_KEYS, MEASUREMENT_KEYS } from './bounded-json-core.mjs';

async function sha256(bytes) {
  const digest = new Uint8Array(await globalThis.crypto.subtle.digest('SHA-256', bytes));
  return [...digest].map(byte => byte.toString(16).padStart(2, '0')).join('');
}
export async function chunkNamespace(key) { return namespaceForHash(await sha256(logicalKeyBytes(key))); }
export const chunkPrefixFor = chunkNamespace;

async function collectStream(stream, maximum) {
  const reader = stream.getReader(), parts = [];
  let size = 0;
  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      size += value.length;
      if (size > maximum) fail('decompressed byte limit');
      parts.push(value);
    }
  } catch (error) { try { await reader.cancel(); } catch {} throw error; }
  finally { reader.releaseLock(); }
  const out = new Uint8Array(size);
  let at = 0;
  for (const part of parts) { out.set(part, at); at += part.length; }
  return out;
}
function sourceStream(bytes) { return new ReadableStream({ start(controller) { controller.enqueue(bytes); controller.close(); } }); }
async function optionalGzip(bytes) {
  if (typeof globalThis.CompressionStream !== 'function') return null;
  try { return await collectStream(sourceStream(bytes).pipeThrough(new CompressionStream('gzip')), bytes.length + 1024); }
  catch { return null; } // Compression is optional. Identity leaves have the same strict byte bound.
}
async function inflate(record, data) {
  if (record.encoding === 'identity') return data;
  if (typeof globalThis.DecompressionStream !== 'function') fail('gzip decompression unavailable');
  let out;
  try { out = await collectStream(sourceStream(data).pipeThrough(new DecompressionStream('gzip')), record.logical_bytes); }
  catch (error) { return fail('gzip decode failed: ' + error.message); }
  if (out.length !== record.logical_bytes) fail('decompressed length mismatch');
  return out;
}

/** Values use JSON.stringify semantics; every returned physical JSON value is <128 KiB. */
export async function encodeBounded(key, value, { compress = true, inlineBytes = LIMITS.inlineBytes } = {}) {
  requireKey(key);
  integer(inlineBytes, 'inlineBytes', 0, LIMITS.inlineBytes);
  if (typeof compress !== 'boolean') fail('compress must be boolean');
  const normalized = normalizeJSON(value);
  // A logical value that resembles our own protocol marker must itself be wrapped.
  if (normalized.bytes.length < inlineBytes && !looksBounded(normalized.value)) return { value: normalized.value, records: [], keys: [] };
  const selectors = selectorsOf(normalized.value);
  const keyHash = await sha256(logicalKeyBytes(key)), namespace = namespaceForHash(keyHash);
  const records = new Map(), sizes = new WeakMap();
  let physicalTotal = 0;
  function sizeOf(item) {
    if (item === null || typeof item !== 'object') return byteLength(JSON.stringify(item));
    if (sizes.has(item)) return sizes.get(item);
    let total = 2;
    if (Array.isArray(item)) for (let i = 0; i < item.length; i++) total += (i ? 1 : 0) + sizeOf(item[i]);
    else {
      let i = 0;
      for (const name of Object.keys(item)) total += (i++ ? 1 : 0) + byteLength(JSON.stringify(name)) + 1 + sizeOf(item[name]);
    }
    sizes.set(item, total); return total;
  }
  async function store(body) {
    const bytes = jsonBytes(body), hash = await sha256(bytes);
    const physical = { ...body, hash, bytes: bytes.length };
    if (jsonBytes(physical).length >= LIMITS.physicalBytes) fail('encoder physical byte limit');
    const recordKey = namespace + body.kind + ':' + hash;
    if (!records.has(recordKey)) {
      if (records.size >= LIMITS.records) fail('encoder record count limit');
      physicalTotal += jsonBytes(physical).length;
      if (physicalTotal > LIMITS.physicalTotalBytes) fail('encoder total physical byte limit');
      records.set(recordKey, { key: recordKey, value: physical, ignore: true });
    }
    return { key: recordKey, hash, bytes: bytes.length, logical_bytes: body.logical_bytes };
  }
  async function leaf(bytes) {
    if (bytes.length < 1 || bytes.length > LIMITS.leafBytes) fail('encoder leaf limit');
    let data = bytes, encoding = 'identity';
    if (compress) {
      const zipped = await optionalGzip(bytes);
      // Extremely compressible input uses identity so both decoders enforce the same ratio cap.
      if (zipped && zipped.length < bytes.length && bytes.length <= zipped.length * LIMITS.expansionRatio) { data = zipped; encoding = 'gzip'; }
    }
    return store({ storage_version: STORAGE_VERSION, storage_encoding: CHUNK_ENCODING, kind: 'leaf', encoding, logical_bytes: bytes.length, logical_sha256: await sha256(bytes), data: base64Encode(data) });
  }
  async function concat(refs) {
    if (refs.length === 1) return refs[0];
    if (refs.length < 1) fail('empty encoder concat');
    const groups = [];
    let group = [], length = 2;
    for (const ref of refs) {
      const size = jsonBytes(ref).length + (group.length ? 1 : 0);
      if (group.length && length + size > LIMITS.nodeBytes - 1024) { groups.push(group); group = []; length = 2; }
      group.push(ref); length += size;
    }
    groups.push(group);
    const node = parts => store({ storage_version: STORAGE_VERSION, storage_encoding: CHUNK_ENCODING, kind: 'concat', logical_bytes: parts.reduce((sum, part) => sum + part.logical_bytes, 0), parts });
    if (groups.length === 1) return node(refs);
    const parents = [];
    for (const parts of groups) parents.push(parts.length === 1 ? parts[0] : await node(parts));
    return concat(parents);
  }
  async function emit(item) {
    const size = sizeOf(item);
    if (size <= LIMITS.leafBytes) return leaf(jsonBytes(item));
    if (item === null || typeof item !== 'object') {
      const bytes = jsonBytes(item), refs = [];
      for (let at = 0; at < bytes.length; at += LIMITS.leafBytes) refs.push(await leaf(bytes.subarray(at, at + LIMITS.leafBytes)));
      return concat(refs);
    }
    const refs = [];
    let buffered = [], bufferedLength = 0;
    async function flush() {
      if (!bufferedLength) return;
      const bytes = new Uint8Array(bufferedLength);
      let at = 0;
      for (const part of buffered) { bytes.set(part, at); at += part.length; }
      refs.push(await leaf(bytes)); buffered = []; bufferedLength = 0;
    }
    async function append(bytes) {
      if (bytes.length > LIMITS.leafBytes) {
        await flush();
        for (let at = 0; at < bytes.length; at += LIMITS.leafBytes) refs.push(await leaf(bytes.subarray(at, at + LIMITS.leafBytes)));
      } else {
        if (bufferedLength + bytes.length > LIMITS.leafBytes) await flush();
        buffered.push(bytes); bufferedLength += bytes.length;
      }
    }
    async function child(value) {
      if (sizeOf(value) > LIMITS.leafBytes) { await flush(); refs.push(await emit(value)); }
      else await append(jsonBytes(value));
    }
    if (Array.isArray(item)) {
      await append(encoder.encode('['));
      for (let i = 0; i < item.length; i++) { if (i) await append(encoder.encode(',')); await child(item[i]); }
      await append(encoder.encode(']'));
    } else {
      await append(encoder.encode('{'));
      let i = 0;
      for (const name of Object.keys(item)) {
        await append(encoder.encode((i++ ? ',' : '') + JSON.stringify(name) + ':'));
        await child(item[name]);
      }
      await append(encoder.encode('}'));
    }
    await flush(); return concat(refs);
  }
  const rootRef = await emit(normalized.value);
  const body = { storage_version: STORAGE_VERSION, storage_encoding: ROOT_ENCODING, logical_key_hash: keyHash, namespace, logical_bytes: normalized.bytes.length, logical_sha256: await sha256(normalized.bytes), logical_depth: normalized.depth, root_ref: rootRef, selectors_sha256: await sha256(jsonBytes(selectors)), ...selectors };
  const bodyBytes = jsonBytes(body), root = { ...body, hash: await sha256(bodyBytes), bytes: bodyBytes.length };
  if (jsonBytes(root).length >= LIMITS.physicalBytes) fail('encoder root byte limit');
  if (physicalTotal + jsonBytes(root).length > LIMITS.physicalTotalBytes) fail('encoder total physical byte limit');
  return { value: root, records: [...records.values()], keys: [...records.keys()] };
}

async function checkedRoot(key, physicalRoot) {
  requireKey(key);
  const checked = inspectRoot(physicalRoot, await sha256(logicalKeyBytes(key)));
  if (await sha256(checked.bytes) !== physicalRoot.hash) fail('root hash mismatch');
  if (await sha256(jsonBytes(checked.selectors)) !== physicalRoot.selectors_sha256) fail('selector hash mismatch');
  return checked;
}
/** Verifies only the physical root and its selector copies, never the referenced body. */
export async function inspectBoundedHeader(key, physicalRoot) {
  requireKey(key);
  requireKnownEncoding(physicalRoot);
  if (!isBounded(physicalRoot)) {
    const normalized = normalizeJSON(physicalRoot);
    return { bounded: false, header: selectorsOf(normalized.value), logical_bytes: normalized.bytes.length, body_verified: false, legacy_inline: true };
  }
  const checked = await checkedRoot(key, physicalRoot);
  return safeHeader(physicalRoot, checked.selectors);
}

/** loadMany receives up to 64 physical chunk keys at a time and must return a Map. */
export async function decodeBounded(key, physicalRoot, loadMany) {
  requireKey(key);
  requireKnownEncoding(physicalRoot);
  if (!isBounded(physicalRoot)) return normalizeJSON(physicalRoot).value;
  await checkedRoot(key, physicalRoot);
  if (typeof loadMany !== 'function') fail('loadMany must be a function');
  const plan = newReadPlan(physicalRoot);
  while (plan.pending.size) {
    const layer = takeLayer(plan);
    for (let at = 0; at < layer.length; at += LIMITS.readBatch) {
      const refs = layer.slice(at, at + LIMITS.readBatch), loaded = await loadMany(refs.map(ref => ref.key));
      if (!(loaded instanceof Map)) fail('loadMany must return a Map');
      const checks = await Promise.all(refs.map(async ref => {
        if (!loaded.has(ref.key)) fail('missing chunk ' + ref.key);
        const record = loaded.get(ref.key), checked = inspectChunk(record, ref, physicalRoot.namespace);
        if (await sha256(checked.bytes) !== ref.hash) fail('chunk hash mismatch');
        return { ref, record, checked };
      }));
      for (const { ref, record, checked } of checks) acceptChunk(plan, ref, record, checked);
    }
  }
  const output = new Uint8Array(physicalRoot.logical_bytes);
  let at = 0;
  for (const { record, data } of leafSequence(plan)) {
    const bytes = await inflate(record, data);
    if (await sha256(bytes) !== record.logical_sha256) fail('leaf logical hash mismatch');
    at = appendOutput(output, at, bytes);
  }
  return finishValue(physicalRoot, output, await sha256(output), at);
}
