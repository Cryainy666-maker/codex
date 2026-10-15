import {DatabaseSync} from 'node:sqlite';
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {createHash} from 'node:crypto';
import {OwnedStore} from './source/app/lib/owned-store.mjs';
import {createOwnedJob,executeOwnedJob,handleOwnedRequest} from './source/app/lib/owned-engine.mjs';
import {createStrictD1Binding} from './source/scripts/testing/strict-d1-binding.mjs';
import {createSyntheticSource} from './source/scripts/testing/synthetic-source.mjs';
const dir=path.dirname(fileURLToPath(import.meta.url));
const dbNew=()=>{const db=new DatabaseSync(':memory:');db.exec('CREATE TABLE ranking_state(key TEXT PRIMARY KEY NOT NULL,value TEXT NOT NULL)');const binding=createStrictD1Binding(db);return {db,binding,store:new OwnedStore(binding)};};
const probes=[];
{
 const {db,binding,store}=dbNew(),source=createSyntheticSource({count:24}),job=(await createOwnedJob(store,'dramabox',{clock:source.clock})).job;
 const done=await executeOwnedJob(store,job,{fetcher:source.fetcher,clock:source.clock,sleeper:source.sleeper,budgetMs:120000});
 const before=await store.board('dramabox'),key='own:discovery-pass:dramabox:'+before.coverage.discovery_pass_id;
 const deleted=Number(db.prepare('DELETE FROM ranking_state WHERE key=?').run(key).changes);let projectedRows=null,projectedError=null,fullRows=null,fullError=null;
 try{projectedRows=(await store.board('dramabox')).rows.length;}catch(e){projectedError=e.message;}
 try{fullRows=(await store.board('dramabox',{limit:21})).rows.length;}catch(e){fullError=e.message;}
 probes.push({name:'missing_discovery_dependency_not_rejected',job_status:done.status,deleted,header_survives:!!await store.get('own:projection:dramabox'),projected_rows:projectedRows,projected_error:projectedError,fallback_rows:fullRows,fallback_error:fullError,classification:'independently reproduced known parent closure gap; normal full source fixture then delete proof',network_requests:0});db.close();
}
{
 const {db,store}=dbNew(),id='synthetic-discovery',body={version:8,platform:'dramabox',id,discovery:{complete:true,seen_ids:Array.from({length:3000},(_,i)=>'dramabox:en:'+String(42090000000+i)),pages:Object.fromEntries(Array.from({length:250},(_,i)=>['https://www.dramabox.com/browse/0/'+(i+1),{page:i+1,note:'offline directory evidence only'}]))}},value={...body,hash:createHash('sha256').update(JSON.stringify(body)).digest('hex')};
 let error=null;try{await store.set('own:discovery-pass:dramabox:'+id,value);}catch(e){error=e.message;}
 probes.push({name:'bounded_discovery_pass_owner_kind_missing',logical_bytes:Buffer.byteLength(JSON.stringify(value)),error,formal_root_present:db.prepare('SELECT 1 FROM ranking_state WHERE key=?').get('own:discovery-pass:dramabox:'+id)!==undefined,classification:'independently reproduced known parent P1 without any source request',network_requests:0});db.close();
}
{
 const {db,binding,store}=dbNew(),source=createSyntheticSource({count:24});let injected=0;
 const owner=(await createOwnedJob(store,'dramabox',{clock:source.clock})).job;
 binding.setFaultHooks({beforeCall({statements}){if(!injected&&statements.some(s=>s.params[0]==='own:view:dramabox:cumulative')){injected++;const e=new Error('SYNTHETIC_CACHE_WRITE_FAILURE');e.code='SYNTHETIC_CACHE_WRITE_FAILURE';throw e;}}});
 const job=await executeOwnedJob(store,owner,{fetcher:source.fetcher,clock:source.clock,sleeper:source.sleeper,budgetMs:120000});
 binding.setFaultHooks({});
 const meta=await store.get('own:meta:dramabox'),obs=await store.observations('dramabox');
 const board=await store.board('dramabox',{sort:'cumulative',limit:21});
 probes.push({name:'projection_write_failure_after_formal_commit',injected,job_status:job.status,job_stage:job.stage,job_error:job.error,job_observed_at:job.observed_at??null,formal_observation_count:obs.length,meta_last_status:meta.last_status,meta_last_error:meta.last_error,meta_current_observation_id:meta.current_observation_id,meta_last_success_at:meta.last_success_at,fallback_rows:board.rows.length,cache_header_present:!!await store.get('own:projection:dramabox'),source_requests:source.calls.length,network_requests:0});
 db.close();
}
{
 const {db,binding}=dbNew();binding.resetMetrics();
 const response=await handleOwnedRequest(new Request('https://example.test/api/owned/contract'),binding,{fetcher:()=>{throw new Error('No network allowed');}});
 const metrics=binding.snapshotMetrics();
 probes.push({name:'cold_GET_initialization_readonly_boundary',response_status:response.status,rows_after:db.prepare('SELECT count(*) AS n FROM ranking_state').get().n,trigger_count_after:db.prepare("SELECT count(*) AS n FROM sqlite_master WHERE type='trigger' AND name GLOB 'owned_projection_*'").get().n,committed_direct_changes:metrics.sqlite_committed_direct_changes,committed_total_changes:metrics.sqlite_committed_total_changes,scope:'pre-existing cold seed behavior now also installs v9 triggers; not presented as new v9 regression',network_requests:0});
 db.close();
}
const result={created_at:new Date().toISOString(),freeze_manifest_sha256:'e6c9a47f5edc1a763a04717b739e202df739e8b16599a652fa3a4ea05a6d793d',scope:'isolated in-memory synthetic fixture only; no production DB/source requests/browser/cloud',probes};
fs.writeFileSync(path.join(dir,'independent-probe-results.json'),JSON.stringify(result,null,2)+'\n');
console.log(JSON.stringify(result));
