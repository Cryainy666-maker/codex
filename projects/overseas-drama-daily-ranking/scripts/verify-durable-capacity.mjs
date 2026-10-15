import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {DatabaseSync} from 'node:sqlite';
import {performance} from 'node:perf_hooks';
import {OwnedStore} from '../app/lib/owned-store.mjs';
import {createOwnedJob,executeOwnedJob} from '../app/lib/owned-engine.mjs';
import {createStrictD1Binding} from './testing/strict-d1-binding.mjs';
import {createSyntheticSource} from './testing/synthetic-source.mjs';
import {validateDatabase} from './data-backup.mjs';

const root=path.dirname(path.dirname(fileURLToPath(import.meta.url))),base=path.join(root,'data','durable-capacity-verification');
await fs.mkdir(base,{recursive:true});const runDir=await fs.mkdtemp(path.join(base,'run-')),file=path.join(runDir,'dramapulse.sqlite');
const db=new DatabaseSync(file);db.exec('CREATE TABLE ranking_state(key TEXT PRIMARY KEY NOT NULL,value TEXT NOT NULL)');
const binding=createStrictD1Binding(db),store=new OwnedStore(binding),source=createSyntheticSource(),results=[],metrics=[];
const summarize=()=>{const {trace,sql_shapes,...compact}=binding.snapshotMetrics();return compact;};
async function check(name,fn){const started=performance.now();try{const evidence=await fn();results.push({name,passed:true,elapsed_ms:performance.now()-started,evidence});}catch(error){results.push({name,passed:false,error:error.stack});}}
async function run() {
  const made=await createOwnedJob(store,source.platform,{clock:source.clock});assert.ok(made.job);
  let job=made.job,chunks=0,sawGroups=false;
  do {
    job=await executeOwnedJob(store,job,{...source,budgetMs:120000});chunks++;
    if(job.status==='partial') {
      const pass=await store.get('own:catalog-pass:'+source.platform);
      if(pass?.measurement?.cursor) {
        assert.equal(pass.measurement.stage_encoding,'row-groups-v1');
        assert.equal(pass.measurement.ids.length,3000);
        const groupCount=db.prepare("SELECT count(*) AS n FROM ranking_state WHERE key GLOB 'own:catalog-pass-batch:*'").get().n;
        assert.ok(groupCount>0&&groupCount<=47);sawGroups=true;
      }
    }
    assert.ok(chunks<20,'offline collection must converge without losing its cursor');
  }while(job.status==='partial');
  assert.equal(job.status,'completed',job.error);return {job,chunks,sawGroups};
}
let first,second;
await check('actual collector traverses 250 adjacent pages, resumes grouped staging and promotes all 3000 counters',async()=>{
  binding.resetMetrics();first=await run();metrics.push({phase:'first_full_collection',...summarize()});
  const board=await store.board(source.platform,{sort:'cumulative'});
  assert.equal(first.job.candidate_count,3000);assert.equal(first.sawGroups,true);assert.equal(board.candidate_count,3000);assert.equal(board.rows.length,20);
  assert.equal(board.coverage.pages_read,250);assert.equal(board.coverage.public_directory_complete,true);assert.equal(board.ranking_completeness.complete_platform_top20,false);
  assert.equal(board.rows[0].counter.value,3999);assert.equal(board.metric.precision,'public_integer');
  assert.equal(source.calls.filter(call=>call.url.includes('/browse/')).length,250);
  return {chunks:first.chunks,source_requests:source.calls.length,observed:board.candidate_count};
});
await check('first episode verification is a separate official URL per selected work and never a search fallback',async()=>{
  const board=await store.board(source.platform,{sort:'cumulative'});assert.equal(first.job.verified_links,20);
  assert.ok(board.rows.every(row=>row.entry?.url===source.episode(source.books.find(book=>book.bookId===row.work_id))));
  assert.ok(board.rows.every(row=>row.entry.playback_verified===false));
});
await check('manual next-hour capture preserves the complete cohort and supplies true per-work observed growth',async()=>{
  const firstBoard=await store.board(source.platform,{sort:'cumulative'}),previous=(await store.get('own:catalog-pass:'+source.platform)).measurement;
  // Each work is reread one hour after its first corresponding counter read.
  const firstDetail=source.calls.find(call=>call.url===source.workUrl(source.books[0]));
  source.setAt(firstDetail.at+3600000);
  for(let i=0;i<source.books.length;i++)source.books[i].viewCount+=500+i;
  const before=source.calls.length;binding.resetMetrics();second=await run();metrics.push({phase:'manual_next_hour',...summarize()});
  const board=await store.board(source.platform,{sort:'1h'});
  assert.equal(board.candidate_count,3000);assert.equal(board.eligible_count,3000);assert.equal(board.rows.length,20);assert.equal(board.rows[0].growth_1h.value,3499);
  assert.ok(board.rows.every(row=>row.growth_1h.baseline_observation_id===firstBoard.observation_id&&Math.abs(row.growth_1h.window_hours-1)<1/6));
  const next=(await store.get('own:catalog-pass:'+source.platform)).measurement;
  assert.notEqual(next.id,previous.id);assert.equal((await store.history(source.platform)).length,2);
  assert.equal((await store.board(source.platform,{sort:'24h'})).rows.length,0);assert.equal((await store.board(source.platform,{sort:'168h'})).rows.length,0);
  return {chunks:second.chunks,new_source_requests:source.calls.length-before,eligible:board.eligible_count};
});
await check('reserved request accounting remains a conservative upper bound within hour and day caps',async()=>{
  const budget=await store.get('own:source-budget:'+source.platform),hour=Math.floor(source.clock()/3600000),day=Math.floor((source.clock()+8*3600000)/86400000);
  const hourCalls=source.calls.filter(call=>Math.floor(call.at/3600000)===hour).length,dayCalls=source.calls.filter(call=>Math.floor((call.at+8*3600000)/86400000)===day).length;
  assert.equal(budget.accounting,'conservative_reserved_upper_bound');assert.equal(budget.hour,hour);assert.equal(budget.day,day);
  assert.ok(budget.hour_count>=hourCalls&&budget.hour_count<=5000);assert.ok(budget.day_count>=dayCalls&&budget.day_count<=90000);
  return {hour_calls:hourCalls,hour_reserved:budget.hour_count,day_calls:dayCalls,day_reserved:budget.day_count};
});
await check('changing a directory dependency outside the displayed twenty invalidates cached results and rejects the full version',async()=>{
  const board=await store.board(source.platform,{sort:'1h'}),key='own:discovery-pass:'+source.platform+':'+board.coverage.discovery_pass_id,original=await store.raw(key);
  assert.ok(await store.get('own:projection:'+source.platform));
  const corrupt=structuredClone(original);corrupt.discovery.seen_ids.pop();await store.set(key,corrupt);
  assert.equal(await store.get('own:projection:'+source.platform),null);await assert.rejects(store.board(source.platform),/观测发现范围/);
  assert.throws(()=>validateDatabase(file),/发现范围/);await store.set(key,original);assert.equal((await store.board(source.platform)).candidate_count,3000);
});
await check('completed temporary row groups are pruned while both immutable observation closures remain valid',async()=>{
  assert.equal(db.prepare("SELECT count(*) AS n FROM ranking_state WHERE key GLOB 'own:catalog-pass-batch:*' OR key GLOB 'own:catalog-pass-row:*'").get().n,0);
  const history=await store.history(source.platform);assert.equal(history.length,2);
  for(const observation of history)assert.equal((await store.board(source.platform,{sort:'cumulative',observationId:observation.id})).candidate_count,3000);
  const validation=validateDatabase(file);assert.equal(validation.storage_version,9);return validation;
});
db.close();
const report={checks:results.length,passed:results.filter(result=>result.passed).length,results,metrics,runDir,synthetic:true,network_requests:0,actual_cloud_runtime_verified:false};
await fs.writeFile(path.join(runDir,'verification.json'),JSON.stringify(report,null,2));console.log(JSON.stringify(report,null,2));if(report.passed!==report.checks)process.exitCode=1;
