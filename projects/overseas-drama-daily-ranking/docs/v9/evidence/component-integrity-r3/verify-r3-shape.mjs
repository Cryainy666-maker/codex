// Syntactic grouping/diff evidence only. Does not model a D1 query optimizer.
import assert from 'node:assert/strict';
import { readFileSync, writeFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { PROJECTION_TRIGGERS as r2 } from '../component-integrity/projection-integrity.mjs';
import { PROJECTION_TRIGGERS as r3 } from './projection-integrity.mjs';

const digest = value => createHash('sha256').update(value).digest('hex');
const oldPath = new URL('../component-integrity/projection-integrity.mjs', import.meta.url), newPath = new URL('./projection-integrity.mjs', import.meta.url);
const oldBytes = readFileSync(oldPath), newBytes = readFileSync(newPath);
assert.equal(digest(oldBytes), '86a26287fb0eb5f44ecd8068656d5442fb82f3f76ccf53c74b80565fdc19ebbf');
function maxCompoundTerms(sql) {
  const stripped = sql.replace(/'(?:''|[^'])*'|"(?:""|[^"])*"|--[^\n]*|\/\*[\s\S]*?\*\//g, ' ');
  const stack = [0]; let max = 1;
  for (const match of stripped.matchAll(/\(|\)|;|\bUNION\b/gi)) {
    if (match[0] === '(') stack.push(0);
    else if (match[0] === ')') { max = Math.max(max, stack.pop() + 1); assert.ok(stack.length); }
    else if (match[0] === ';') { max = Math.max(max, stack.at(-1) + 1); stack[stack.length - 1] = 0; }
    else { stack[stack.length - 1]++; max = Math.max(max, stack.at(-1) + 1); }
  }
  assert.equal(stack.length, 1); return Math.max(max, stack[0] + 1);
}
const rows = r3.map((trigger, i) => {
  assert.equal(trigger.name, r2[i].name);
  return { name: trigger.name, changed: trigger.sql !== r2[i].sql, r2_max_compound_terms: maxCompoundTerms(r2[i].sql), r3_max_compound_terms: maxCompoundTerms(trigger.sql), r2_sql_bytes: Buffer.byteLength(r2[i].sql), r3_sql_bytes: Buffer.byteLength(trigger.sql) };
});
assert.deepEqual(rows.filter(row => row.changed).map(row => row.name), ['owned_projection_before_insert_v9', 'owned_projection_update_v9']);
assert.ok(rows.every(row => row.r3_max_compound_terms <= 5));
const oldText = oldBytes.toString(), newText = newBytes.toString();
const section = (text, start, end) => text.slice(text.indexOf(start), text.indexOf(end));
assert.equal(section(oldText, 'function signals(', '// BEFORE INSERT'), section(newText, 'function signals(', '// BEFORE INSERT'));
assert.equal(oldText.slice(oldText.indexOf('const normalized')), newText.slice(newText.indexOf('const normalized')));
let diff;
try { diff = execFileSync('git', ['diff', '--no-index', '--', fileURLToPath(oldPath), fileURLToPath(newPath)], { encoding: 'utf8' }); }
catch (error) { if (error.status !== 1) throw error; diff = error.stdout; }
writeFileSync(new URL('./r2-to-r3.diff', import.meta.url), diff);
const result = {
  kind: 'component-author-R3-syntactic-grouping-check', generated_at: new Date().toISOString(),
  r2_sha256: digest(oldBytes), r3_sha256: digest(newBytes), r2_unchanged: true,
  signals_and_applySignals_unchanged: true, public_API_and_ensure_unchanged: true,
  changed_trigger_count: rows.filter(row => row.changed).length, rows,
  max_compound_terms: Math.max(...rows.map(row => row.r3_max_compound_terms)),
  optimizer_or_d1_verified: false, production_or_cloud_used: false,
};
writeFileSync(new URL('./r2-r3-structure-check.json', import.meta.url), JSON.stringify(result, null, 2) + '\n');
console.log(JSON.stringify(result, null, 2));
