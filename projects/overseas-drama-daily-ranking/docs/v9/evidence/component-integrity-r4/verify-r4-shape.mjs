// Minimal-source-diff and syntactic grouping evidence, not a D1 runtime test.
import assert from 'node:assert/strict';
import { readFileSync, writeFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { PROJECTION_TRIGGERS } from './projection-integrity.mjs';
const oldPath = new URL('../component-integrity-r3/projection-integrity.mjs', import.meta.url), newPath = new URL('./projection-integrity.mjs', import.meta.url);
const old = readFileSync(oldPath), next = readFileSync(newPath), hash = bytes => createHash('sha256').update(bytes).digest('hex');
assert.equal(hash(old), '58bcf83484e9e61cee75dde81829e1f225ecf8df6b9ac323ab81a894eae5c418');
assert.equal(next.toString().replace(", 'discovery-pass'", '').replace(", 'catalog-pass-row'", ''), old.toString());
function terms(sql) {
  const clean = sql.replace(/'(?:''|[^'])*'|"(?:""|[^"])*"|--[^\n]*|\/\*[\s\S]*?\*\//g, ' '), stack = [0]; let max = 1;
  for (const token of clean.matchAll(/\(|\)|;|\bUNION\b/gi)) {
    if (token[0] === '(') stack.push(0);
    else if (token[0] === ')') { max = Math.max(max, stack.pop() + 1); assert.ok(stack.length); }
    else if (token[0] === ';') { max = Math.max(max, stack.at(-1) + 1); stack[stack.length - 1] = 0; }
    else { stack[stack.length - 1]++; max = Math.max(max, stack.at(-1) + 1); }
  }
  assert.equal(stack.length, 1); return Math.max(max, stack[0] + 1);
}
const rows = PROJECTION_TRIGGERS.map(trigger => ({ name: trigger.name, max_compound_terms: terms(trigger.sql), sql_bytes: Buffer.byteLength(trigger.sql) }));
assert.ok(rows.every(row => row.max_compound_terms <= 5));
let diff; try { diff = execFileSync('git', ['diff', '--no-index', '--', fileURLToPath(oldPath), fileURLToPath(newPath)], { encoding: 'utf8' }); } catch (error) { if (error.status !== 1) throw error; diff = error.stdout; }
writeFileSync(new URL('./r3-to-r4.diff', import.meta.url), diff);
const result = { kind: 'component-author-R4-minimal-kind-additions', generated_at: new Date().toISOString(), r3_sha256: hash(old), r4_sha256: hash(next), r3_unchanged: true, only_two_kind_list_additions: true, compound_wrappers_and_epoch_policies_unchanged: true, max_compound_terms: Math.max(...rows.map(row => row.max_compound_terms)), rows, independent_review: false, d1_verified: false };
writeFileSync(new URL('./r3-r4-structure-check.json', import.meta.url), JSON.stringify(result, null, 2) + '\n'); console.log(JSON.stringify(result, null, 2));
