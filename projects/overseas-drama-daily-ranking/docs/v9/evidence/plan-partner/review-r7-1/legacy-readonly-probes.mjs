import assert from 'node:assert/strict';
import {DatabaseSync} from 'node:sqlite';
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {BOARDS,handleRankingRequest} from './source/app/lib/rankings.mjs';
import initial from './source/app/lib/initial-data.mjs';
import links from './source/app/lib/verified-links.mjs';
import {createStrictD1Binding} from './source/scripts/testing/strict-d1-binding.mjs';
const dir=path.dirname(fileURLToPath(import.meta.url)),results=[];
function memory(){const db=new DatabaseSync(':memory:');db.exec('CREATE TABLE ranking_state(key TEXT PRIMARY KEY NOT NULL,value TEXT NOT NULL)');return {db,binding:createStrictD1Binding(db)};}
async function check(name,fn){try{results.push({name,passed:true,evidence:await fn()});}catch(e){results.push({name,passed:false,error:e.stack});}}
await check('eight bundled historical top20 keep original IDs dates clocks with no DB writes',async()=>{
 const f=memory();try{const views=[];for(const board of BOARDS){const response=await handleRankingRequest(new Request('https://example.test/api/board?board_id='+board.id+'&view=top20'),f.binding);assert.equal(response.status,200);const value=await response.json(),original=initial.snapshots.find(s=>s.id===value.snapshot.id);assert.ok(original);assert.equal(value.snapshot.rows.length,20);assert.equal(value.snapshot.board_date,original.board_date);assert.equal(value.snapshot.captured_at,original.captured_at);assert.ok(value.snapshot.rows.every(r=>r.entry_verified_at===null));assert.equal(value.recent.reads,0);assert.equal(value.recent.hourly_play_count,null);views.push({board:board.id,id:value.snapshot.id,date:value.snapshot.board_date,captured_at:value.snapshot.captured_at,rows:20});}assert.equal(f.binding.snapshotMetrics().sqlite_committed_total_changes,0);assert.equal(f.db.prepare('SELECT count(*) AS n FROM ranking_state').get().n,0);return {views,total_changes:0};}finally{f.db.close();}
});
await check('Owned namespace does not disable wholly uninitialized legacy archive',async()=>{
 const f=memory();try{f.db.prepare('INSERT INTO ranking_state VALUES(?,?)').run('own:test:already-initialized','{"ready":true}');f.binding.resetMetrics();const response=await handleRankingRequest(new Request('https://example.test/api/board?board_id=tiktok-play&view=top20'),f.binding);assert.equal(response.status,200);assert.equal((await response.json()).snapshot.rows.length,20);assert.equal(f.binding.snapshotMetrics().sqlite_committed_total_changes,0);return {rows:20,application_changes:0,owned_record_preserved:true};}finally{f.db.close();}
});
await check('persistent archive never restores a removed bundled link or missing snapshot',async()=>{
 const match=links.map(link=>{const snapshot=initial.snapshots.find(s=>s.board_id===link.board_id&&s.source_kind==='api'&&s.rows.some(r=>r.id===link.work_id)),row=snapshot?.rows.find(r=>r.id===link.work_id);return {link,snapshot,row};}).find(x=>x.row&&!x.row.entry_url);assert.ok(match);
 const f=memory();try{const endpoint='https://example.test/api/board?board_id='+match.link.board_id;const cold=await(await handleRankingRequest(new Request(endpoint),f.binding)).json();assert.equal(cold.snapshot.rows.find(r=>r.id===match.row.id).entry_url,match.link.url);
  const s=match.snapshot,meta={snapshots:[{id:s.id,count:s.rows.length,date:s.board_date,kind:s.source_kind,captured_at:s.captured_at}],current_snapshot_id:s.id,last_read_at:s.captured_at,last_status:'success'};
  f.db.prepare('INSERT INTO ranking_state VALUES(?,?)').run('meta:'+s.board_id,JSON.stringify(meta));f.db.prepare('INSERT INTO ranking_state VALUES(?,?)').run('snapshot:'+s.id,JSON.stringify(s));f.binding.resetMetrics();
  const stored=await handleRankingRequest(new Request(endpoint),f.binding);assert.equal(stored.status,200);assert.equal((await stored.json()).snapshot.rows.find(r=>r.id===match.row.id).entry_url,null);assert.equal(f.binding.snapshotMetrics().sqlite_committed_total_changes,0);
  f.db.prepare('DELETE FROM ranking_state WHERE key=?').run('snapshot:'+s.id);f.binding.resetMetrics();const missing=await handleRankingRequest(new Request(endpoint),f.binding);assert.equal(missing.status,503);assert.equal(f.binding.snapshotMetrics().sqlite_committed_total_changes,0);return {board:s.board_id,missing_link_stays_empty:true,missing_snapshot_status:503,get_changes:0};
 }finally{f.db.close();}
});
const report={created_at:new Date().toISOString(),freeze_manifest_sha256:'3083d4985c652718caf9d6d9128b29c1f34bfb5299e8c8dc37106ebf9a49908e',checks:results.length,passed:results.filter(r=>r.passed).length,results,scope:'isolated Node SQLite read-only legacy probes; no production DB, browser, source network or cloud',network_requests:0};
fs.writeFileSync(path.join(dir,'legacy-readonly-results.json'),JSON.stringify(report,null,2)+'\n');console.log(JSON.stringify(report));if(report.passed!==report.checks)process.exitCode=1;
