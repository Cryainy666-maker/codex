import assert from 'node:assert/strict';
import {DatabaseSync} from 'node:sqlite';
import fs from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {OwnedStore} from '../app/lib/owned-store.mjs';
import {createOwnedJob,executeOwnedJob,handleOwnedRequest} from '../app/lib/owned-engine.mjs';
import {createStrictD1Binding} from './testing/strict-d1-binding.mjs';
import {createSyntheticSource} from './testing/synthetic-source.mjs';
import {createSyntheticCohort} from './testing/synthetic-cohort.mjs';
import {chunkPrefixFor} from '../app/lib/bounded-json.mjs';
import {handleRankingRequest,BOARDS} from '../app/lib/rankings.mjs';

const root=path.dirname(path.dirname(fileURLToPath(import.meta.url))),results=[];
function database(){const db=new DatabaseSync(':memory:');db.exec('CREATE TABLE ranking_state(key TEXT PRIMARY KEY NOT NULL,value TEXT NOT NULL)');const binding=createStrictD1Binding(db);return {db,binding,store:new OwnedStore(binding)};}
async function check(name,fn){try{const evidence=await fn();results.push({name,passed:true,evidence});}catch(error){results.push({name,passed:false,error:error.stack});}}
async function completedWithFault(kind) {
  const {db,binding,store}=database(),source=createSyntheticSource({count:24}),poolPrefix=await chunkPrefixFor('own:catalog:dramabox');let injected=false;
  binding.setFaultHooks({beforeStatement(context){
    const {sql,params}=context;
    const match=kind==='write'?params[0]==='own:view:dramabox:cumulative'&&sql.startsWith('INSERT '):kind==='cleanup'?params[0]==='own:projection-build:dramabox'&&sql.startsWith('DELETE '):params[0]===poolPrefix&&sql.startsWith('SELECT key FROM ranking_state WHERE key>=?');
    if(match&&!injected){injected=true;const error=new Error('Offline optional-cache fault');error.code='OFFLINE_CACHE_FAULT';throw error;}
  }});
  try {
    const made=await createOwnedJob(store,'dramabox',{clock:source.clock});let job=made.job;
    do{job=await executeOwnedJob(store,job,{...source,budgetMs:120000});}while(job.status==='partial');
    assert.equal(injected,true);assert.equal(job.status,'completed',job.error);assert.ok(job.observed_at);assert.equal((await store.history('dramabox')).length,1);
    assert.equal((await store.get('own:meta:dramabox')).last_status,'success');assert.equal((await store.get('own:source-backoff:dramabox')).consecutive_failures,0);
    assert.equal((await store.board('dramabox')).candidate_count,24);
    if(kind==='write'){assert.equal(job.projection_ready,false);assert.ok(job.projection_warnings.some(w=>w.phase==='write'&&w.code==='OFFLINE_CACHE_FAULT'));}
    else if(kind==='cleanup')assert.ok(job.projection_warnings.some(w=>w.phase==='cleanup'));
    else assert.ok(job.maintenance_warnings.some(w=>w.phase==='catalog_prune'));
    return {formal_observations:1,projection_ready:job.projection_ready,projection_warnings:job.projection_warnings,maintenance_warnings:job.maintenance_warnings};
  }finally{db.close();}
}
for(const kind of ['write','cleanup','pool_prune'])await check('optional '+kind+' fault does not turn a committed source observation into failure',()=>completedWithFault(kind));
await check('confirmed non-displayed formal corruption still fails full validation rather than becoming an optional warning',async()=>{
  const {db,binding,store}=database(),at=Date.parse('2026-10-15T12:00:00Z'),catalog=await createSyntheticCohort(root,{count:24,readAt:at}),made=await createOwnedJob(store,'dramabox',{clock:()=>at});let injected=false;
  binding.setFaultHooks({afterStatement({sql,params}){if(!injected&&params[0]==='own:meta:dramabox'&&sql.startsWith('INSERT ')){injected=true;const item=db.prepare("SELECT key,value FROM ranking_state WHERE key GLOB 'own:content:dramabox:*' ORDER BY key LIMIT 1").get(),body=JSON.parse(item.value);body.row.original_title+=' INVALID';db.prepare('UPDATE ranking_state SET value=? WHERE key=?').run(JSON.stringify(body),item.key);}}});
  try{await assert.rejects(store.capture(catalog,at,made.job,{clock:()=>at}),/作品静态引用/);assert.equal(injected,true);await assert.rejects(store.board('dramabox'),/作品静态引用/);}finally{db.close();}
});
await check('trigger-inclusive D1 change counts accept a guarded commit and still refuse a zero-change expired owner',async()=>{
  const {db,binding,store}=database(),starts=new Map(),barriers=[],at=Date.parse('2026-10-15T12:00:00Z');
  binding.setFaultHooks({beforeStatement(c){starts.set(c.statement_sequence,Number(db.prepare('SELECT total_changes() AS n').get().n));},afterStatement(c){const changes=Number(db.prepare('SELECT total_changes() AS n').get().n)-starts.get(c.statement_sequence);c.result.meta.changes=changes;if(c.params[0]==='own:meta:dramabox')barriers.push(changes);}});
  try {
    const made=await createOwnedJob(store,'dramabox',{clock:()=>at}),catalog=await createSyntheticCohort(root,{count:24,readAt:at}),result=await store.capture(catalog,at,made.job,{clock:()=>at});
    assert.equal(result.projection_ready,true);assert.ok(barriers.some(changes=>changes>1));const prior=(await store.get('own:meta:dramabox')).current_observation_id;
    await assert.rejects(store.capture(await createSyntheticCohort(root,{count:24,readAt:at+121000,counterDelta:1}),at+121000,made.job,{clock:()=>at+121000}),/发布写入权/);
    assert.equal((await store.history('dramabox')).length,1);assert.equal((await store.get('own:meta:dramabox')).current_observation_id,prior);assert.ok(barriers.includes(0));return {barrier_changes:barriers};
  }finally{db.close();}
});
await check('all cold GET endpoints are read-only and never install triggers or import historical seeds',async()=>{
  const {db,binding}=database();try{
    for(const endpoint of ['contract','overview','board','board?sort=168h','history','job?id=missing','storage','scheduler','missing']){
      binding.resetMetrics();const response=await handleOwnedRequest(new Request('https://owned.test/api/owned/'+endpoint),binding);
      assert.ok([200,404].includes(response.status),endpoint);assert.equal(binding.snapshotMetrics().sqlite_committed_total_changes,0,endpoint);
    }
    assert.equal(db.prepare('SELECT count(*) AS n FROM ranking_state').get().n,0);assert.equal(db.prepare("SELECT count(*) AS n FROM sqlite_master WHERE type='trigger' AND name GLOB 'owned_projection_*'").get().n,0);
  }finally{db.close();}
});
await check('unauthorized, cross-site and invalid POST requests do not initialize or mutate a cold database',async()=>{
  const {db,binding}=database();try{
    for(const [body,headers,access,status]of [[{platform:'dramabox'},{},undefined,403],[{platform:'dramabox'},{Origin:'https://outside.test'},{localPreview:true},403],[{platform:'fake'},{},{localPreview:true},400]]){
      binding.resetMetrics();const request=new Request('https://owned.test/api/owned/jobs',{method:'POST',headers:{'Content-Type':'application/json',...headers},body:JSON.stringify(body)});
      assert.equal((await handleOwnedRequest(request,binding,{access})).status,status);assert.equal(binding.snapshotMetrics().sqlite_committed_total_changes,0);
    }
    assert.equal(db.prepare('SELECT count(*) AS n FROM ranking_state').get().n,0);
  }finally{db.close();}
});
await check('retired archive renders all eight bundled historical Top20 boards without initializing a cold database',async()=>{
  const {db,binding}=database();try{
    const list=await handleRankingRequest(new Request('https://owned.test/api/boards'),binding);assert.equal(list.status,200);assert.equal((await list.json()).plan.status,'retired');
    for(const board of BOARDS){binding.resetMetrics();const response=await handleRankingRequest(new Request('https://owned.test/api/board?board_id='+board.id+'&view=top20'),binding);assert.equal(response.status,200);const body=await response.json();assert.equal(body.snapshot.rows.length,20);assert.equal(body.snapshot.board_date,'2026-10-13');assert.equal(binding.snapshotMetrics().sqlite_committed_total_changes,0);}
    assert.equal(db.prepare('SELECT count(*) AS n FROM ranking_state').get().n,0);assert.equal(db.prepare("SELECT count(*) AS n FROM sqlite_master WHERE type='trigger' AND name GLOB 'owned_projection_*'").get().n,0);
  }finally{db.close();}
});
await check('persisted legacy metadata with a missing snapshot is refused instead of being patched from bundled history',async()=>{
  const {db,binding}=database();try{
    const url='https://owned.test/api/board?board_id=reelshort-play&view=top20',body=await (await handleRankingRequest(new Request(url),binding)).json();
    db.prepare('INSERT INTO ranking_state(key,value) VALUES(?,?)').run('meta:reelshort-play',JSON.stringify(body.meta));binding.resetMetrics();
    assert.equal((await handleRankingRequest(new Request(url),binding)).status,503);assert.equal(binding.snapshotMetrics().sqlite_committed_total_changes,0);
    assert.equal(db.prepare('SELECT count(*) AS n FROM ranking_state').get().n,1);
  }finally{db.close();}
});
const report={checks:results.length,passed:results.filter(result=>result.passed).length,results,synthetic:true,network_requests:0,actual_cloud_runtime_verified:false};
console.log(JSON.stringify(report,null,2));if(report.checks!==report.passed)process.exitCode=1;
