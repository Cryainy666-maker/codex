// The only runtime-specific pieces are synchronous hashing and bounded gunzip.
import { createHash } from 'node:crypto';
import { gunzipSync } from 'node:zlib';
import {
  LIMITS, jsonBytes, logicalKeyBytes, fail, isBounded, requireKnownEncoding, requireKey, namespaceForHash,
  normalizeJSON, selectorsOf, inspectRoot, inspectChunk, newReadPlan, takeLayer,
  acceptChunk, leafSequence, appendOutput, finishValue, safeHeader,
} from './bounded-json-core.mjs';
const sha256 = bytes => createHash('sha256').update(bytes).digest('hex');
export function chunkNamespaceSync(key) { return namespaceForHash(sha256(logicalKeyBytes(key))); }
export const chunkPrefixForSync = chunkNamespaceSync;
function checkedRoot(key, root) {
  requireKey(key);
  const checked = inspectRoot(root, sha256(logicalKeyBytes(key)));
  if (sha256(checked.bytes) !== root.hash) fail('root hash mismatch');
  if (sha256(jsonBytes(checked.selectors)) !== root.selectors_sha256) fail('selector hash mismatch');
  return checked;
}
export function inspectBoundedHeaderSync(key, root) {
  requireKey(key);
  requireKnownEncoding(root);
  if (!isBounded(root)) { const normalized = normalizeJSON(root); return { bounded: false, header: selectorsOf(normalized.value), logical_bytes: normalized.bytes.length, body_verified: false, legacy_inline: true }; }
  return safeHeader(root, checkedRoot(key, root).selectors);
}
export function decodeBoundedSync(key, root, loadManySync) {
  requireKey(key);
  requireKnownEncoding(root);
  if (!isBounded(root)) return normalizeJSON(root).value;
  checkedRoot(key, root);
  if (typeof loadManySync !== 'function') fail('loadManySync must be a function');
  const plan = newReadPlan(root);
  while (plan.pending.size) {
    const layer = takeLayer(plan);
    for (let at = 0; at < layer.length; at += LIMITS.readBatch) {
      const refs = layer.slice(at, at + LIMITS.readBatch), loaded = loadManySync(refs.map(ref => ref.key));
      if (!(loaded instanceof Map)) fail('loadManySync must return a Map');
      for (const ref of refs) {
        if (!loaded.has(ref.key)) fail('missing chunk ' + ref.key);
        const record = loaded.get(ref.key), checked = inspectChunk(record, ref, root.namespace);
        if (sha256(checked.bytes) !== ref.hash) fail('chunk hash mismatch');
        acceptChunk(plan, ref, record, checked);
      }
    }
  }
  const output = new Uint8Array(root.logical_bytes);
  let at = 0;
  for (const { record, data } of leafSequence(plan)) {
    let bytes = data;
    if (record.encoding === 'gzip') {
      try { bytes = gunzipSync(data, { maxOutputLength: record.logical_bytes }); }
      catch { fail('gzip decode failed or output byte limit'); }
    }
    if (bytes.length !== record.logical_bytes || sha256(bytes) !== record.logical_sha256) fail('leaf logical hash or length mismatch');
    at = appendOutput(output, at, bytes);
  }
  return finishValue(root, output, sha256(output), at);
}
