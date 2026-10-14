import {DatabaseSync} from 'node:sqlite';
import fs from 'node:fs/promises';
import path from 'node:path';
import {sqliteBinding} from './sqlite-binding.mjs';
import {collectOwnedOnce,collectAllOwnedOnce} from '../app/lib/owned-engine.mjs';
import {SOURCES} from '../app/lib/source-registry.mjs';
import {OwnedStore} from '../app/lib/owned-store.mjs';
import {acquireDataLock,resetInterrupted} from './local-data.mjs';
const root=process.cwd(),dataDir=path.resolve(root,process.env.DRAMAPULSE_DATA_DIR||'data');
await fs.mkdir(dataDir,{recursive:true});
const dataLock=await acquireDataLock(dataDir),database=new DatabaseSync(dataLock.file);database.exec('PRAGMA journal_mode=WAL; CREATE TABLE IF NOT EXISTS ranking_state(key text PRIMARY KEY NOT NULL,value text NOT NULL)');resetInterrupted(database,Date.now(),{preserveOfficialSchedule:true});
const binding=sqliteBinding(database),store=new OwnedStore(binding);
const platform=process.argv[2]||'all';if(platform!=='all'&&!SOURCES.some(s=>s.id===platform&&s.enabled))throw new Error('平台未接入');
const job=await (platform==='all'?collectAllOwnedOnce(binding,{mode:'local'}):collectOwnedOnce(binding,{mode:'local',platform}));
const reports=[];
for(const source of SOURCES.filter(s=>s.enabled&&(platform==='all'||s.id===platform))){
 const board=await store.board(source.id,{limit:20}),catalog=board.observation_id?await store.get('own:snapshot:'+((await store.observations(source.id))[0]?.snapshot_id)):null;
 if(catalog){const entries=[...(await store.links(catalog.rows))].map(([key,entry])=>({row:catalog.rows.find(row=>'own:link:'+row.id===key),entry})).filter(e=>e.entry.status==='verified');await fs.writeFile(path.join(dataDir,source.id+'-verified-export.json'),JSON.stringify({catalog,observed_at:board.observed_at,entries},null,2));await fs.writeFile(path.join(dataDir,source.id+'-latest-board.json'),JSON.stringify(board,null,2));}
 reports.push({platform:source.id,observed_at:board.observed_at,candidate_count:board.candidate_count,top_records:board.rows.length,top_verified_links:board.verified_link_count,ranking_mode:board.metric?.ranking_mode||'counter',metric_precision:board.metric?.precision,first_episode_pages:board.rows.filter(r=>r.entry?.status==='verified'&&r.entry.kind==='platform_episode').length,official_work_pages:board.rows.filter(r=>r.entry?.status==='verified'&&r.entry.kind==='platform_work').length});
}
const {token,link_ids,...jobView}=job;
const result={job:jobView,platforms:reports,data_dir:dataDir};await fs.writeFile(path.join(dataDir,'last-collection-result.json'),JSON.stringify(result,null,2));console.log(JSON.stringify(result,null,2));
database.close();await dataLock.release();if(job.status==='failed'||job.failed_sources>0)process.exitCode=1;
