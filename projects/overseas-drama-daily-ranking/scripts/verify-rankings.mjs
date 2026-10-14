import assert from 'node:assert/strict';
import fs from 'node:fs';
import {DatabaseSync} from 'node:sqlite';
import initial from '../app/lib/initial-data.mjs';
import {BOARDS,handleRankingRequest,normalizePublic,parseDisplayedCount,sourceUrl,safeLink,localDate,compareObserved,validateRevision,authorizedWriter} from '../app/lib/rankings.mjs';
const sql=fs.readFileSync(new URL('../drizzle/0000_complete_steve_rogers.sql',import.meta.url),'utf8');
const sqlite=new DatabaseSync(':memory:');sqlite.exec(sql);
const binding={
 prepare(query){return {bind(...args){return {
  async first(){return sqlite.prepare(query).get(...args)||null},
  async all(){return {results:sqlite.prepare(query).all(...args)}},
  async run(){const r=sqlite.prepare(query).run(...args);return {meta:{changes:r.changes}}}
 };}}},
 async batch(queries){sqlite.exec('BEGIN');try{for(const q of queries)await q.run();sqlite.exec('COMMIT');}catch(e){sqlite.exec('ROLLBACK');throw e;}}
};
let clock=Date.parse('2026-10-14T06:00:00Z'),network=0,fail=false,detailOverride=null;
const fixture=JSON.parse(fs.readFileSync(new URL('../testdata/netshort-public-20261014.json',import.meta.url),'utf8'));
const calls=[];
const fetcher=async(url,options)=>{
 calls.push(url);network++;assert.equal(options.headers.Accept,'application/json');assert.equal(options.headers.Authorization,undefined);
 if(fail)return new Response('temporarily unavailable',{status:503});
 if(url.includes('/rankings?'))return new Response(JSON.stringify(fixture));
 const id=decodeURIComponent(new URL(url).pathname.split('/').at(-1)),r=fixture.data.items.find(r=>r.id===id);
 return new Response(JSON.stringify({code:200,data:{id,platform:'netshort',name:{zh:r.title,original:r.original_name},detail_url:detailOverride||'https://netshort.com/episode/example-'+r.rank_no}}));
};
const options={clock:()=>clock,fetcher,access:{localPreview:true}},origin='https://ranking.test',checks=[];
const check=async(name,fn)=>{await fn();checks.push({name,passed:true});};
const get=path=>handleRankingRequest(new Request(origin+path),binding,options);
const post=(path,value,headers={})=>handleRankingRequest(new Request(origin+path,{method:'POST',headers:{'Content-Type':'application/json',Origin:origin,...headers},body:JSON.stringify(value)}),binding,options);
await check('真实截图160条与公开40条分开，排名、语言、纠错和原显示精度保留',()=>{
 assert.equal(initial.snapshots.filter(s=>s.source_kind==='screenshot').reduce((n,s)=>n+s.rows.length,0),160);
 assert.equal(initial.snapshots.filter(s=>s.source_kind==='api').reduce((n,s)=>n+s.rows.length,0),40);
 for(const s of initial.snapshots){assert.equal(new Set(s.rows.map(r=>r.id)).size,s.rows.length);s.rows.forEach((r,i)=>assert.equal(r.rank,i+1));}
 assert.equal(initial.snapshots.find(s=>s.board_id==='netshort-collection'&&s.source_kind==='screenshot').rows[0].title_zh,'恐怖游戏：她是怪物，我却看到辣妹');
 assert.equal(initial.snapshots.find(s=>s.board_id==='reelshort-play'&&s.source_kind==='screenshot').rows[1].episodes,50);
 assert.equal(initial.snapshots.find(s=>s.board_id==='dramabox-play'&&s.source_kind==='screenshot').rows[0].delta.raw,'290.00万');
});
await check('播放与收藏来源参数独立且只请求第一页5条',()=>{for(const b of BOARDS){const u=new URL(sourceUrl(b,'2026-10-14'));assert.equal(u.searchParams.get('page'),'1');assert.equal(u.searchParams.get('size'),'5');assert.equal(u.origin,'https://www.manjuyoushu.com');}assert.equal(BOARDS.filter(b=>b.metric==='collection').length,2);});
await check('来源日期、指标、平台、顺序和公开范围错误被拒绝',()=>{
 const b=BOARDS.find(b=>b.platform==='netshort');
 for(const mutate of [f=>f.data.board.data_updated_at='2026-10-13',f=>f.data.board.rank_type='play_delta',f=>f.data.items.reverse(),f=>f.data.items.push({...f.data.items[0],rank_no:6}),f=>f.data.items[0].collection_count=-1,f=>f.data.items[0].id='',f=>f.data.items[0].id='  ']){
 const f=structuredClone(fixture);mutate(f);assert.throws(()=>normalizePublic(b,'2026-10-14',f));}
 const f=structuredClone(fixture);f.data.items[0].language='id-ID';assert.equal(normalizePublic(b,'2026-10-14',f).rows[0].language,'印尼语');
});
await check('万亿原文保留且未知链接不转成可执行或本机地址',()=>{assert.equal(parseDisplayedCount('1.25亿').value,125000000);assert.equal(parseDisplayedCount('609').value,609);for(const v of ['javascript:alert(1)','https://127.0.0.1/x','https://user:pass@example.com'])assert.equal(safeLink(v),null);});
await check('首读持久化完整历史，读取目标版本且无个人数据',async()=>{const data=await(await get('/api/boards')).json();assert.equal(data.boards.length,8);assert.equal(data.plan.status,'pending');const s=data.boards[0].snapshots.find(s=>s.kind==='screenshot');const d=await(await get('/api/board?board_id=tiktok-play&snapshot='+encodeURIComponent(s.id))).json();assert.equal(d.snapshot.rows.length,20);assert.equal(d.snapshot.source_kind,'screenshot');});
await check('8榜完整Top20与最新公开5分开，20条是真实结构数据且不套用不同身份的原片链接',async()=>{
 for(const b of BOARDS){const full=await(await get('/api/board?board_id='+b.id+'&view=top20')).json(),latest=await(await get('/api/board?board_id='+b.id)).json();assert.equal(full.snapshot.rows.length,20);assert.equal(full.snapshot.board_date,'2026-10-13');assert.equal(full.snapshot.source_kind,'screenshot');assert.ok(full.snapshot.rows.every(r=>r.entry_url===null));assert.equal(latest.snapshot.rows.length,5);assert.equal(latest.snapshot.board_date,'2026-10-14');}
});
await check('无任意URL抓取入口，未来日期及跨站写入拒绝',async()=>{assert.equal((await post('/api/update',{board_id:'netshort-collection',url:'https://example.com'})).status,400);assert.equal((await post('/api/update',{board_id:'netshort-collection',date:'2099-01-01'})).status,400);assert.equal((await post('/api/update',{board_id:'netshort-collection'},{Origin:'https://other.test'})).status,403);});
await check('未启用的每日任务拒绝定时写入，手动读取仍可运行',async()=>{assert.equal((await post('/api/update',{board_id:'netshort-collection',mode:'scheduled'})).status,409);const r=await post('/api/update',{board_id:'netshort-collection'});assert.equal(r.status,200);assert.equal((await r.json()).snapshot.rows[0].total.value,1264400);});
await check('短冷却防止重复调用来源',async()=>{const n=network;assert.equal((await post('/api/update',{board_id:'netshort-collection'})).status,429);assert.equal(network,n);});
await check('同源同内容重复读取不造新版本，但记录成功读取',async()=>{
 clock+=21000;const before=await(await get('/api/board?board_id=netshort-collection')).json();
 const r=await(await post('/api/update',{board_id:'netshort-collection'})).json();const after=await(await get('/api/board?board_id=netshort-collection')).json();
 assert.equal(r.run.unchanged,true);assert.equal(r.run.changed_count,0);assert.equal(after.meta.snapshots.length,before.meta.snapshots.length);assert.equal(after.recent.reads,2);
});
await check('来源变化保留新修订与旧截图，不合并成完整榜',async()=>{clock+=21000;fixture.data.items[0].trend_cnt+=1;const r=await(await post('/api/update',{board_id:'netshort-collection'})).json();assert.equal(r.run.changed_count,1);const data=await(await get('/api/board?board_id=netshort-collection')).json();assert.equal(data.snapshot.rows.length,5);assert.ok(data.meta.snapshots.some(s=>s.kind==='screenshot'&&s.count===20));});
await check('同日累计或日增回退及公开样本缩减拒绝替换当前成功榜',async()=>{
 const before=await(await get('/api/board?board_id=netshort-collection')).json();
 for(const field of ['trend_cnt','collection_count']){clock+=21000;fixture.data.items[0][field]--;assert.equal((await post('/api/update',{board_id:'netshort-collection'})).status,502);fixture.data.items[0][field]++;assert.equal((await(await get('/api/board?board_id=netshort-collection')).json()).snapshot.id,before.snapshot.id);}
 clock+=21000;const removed=fixture.data.items.pop();assert.equal((await post('/api/update',{board_id:'netshort-collection'})).status,502);fixture.data.items.push(removed);assert.equal((await(await get('/api/board?board_id=netshort-collection')).json()).snapshot.id,before.snapshot.id);
 const later=structuredClone(before.snapshot);later.board_date='2026-10-15';later.rows.pop();later.rows[0].total.value--;assert.doesNotThrow(()=>validateRevision(before.snapshot,later));assert.deepEqual(compareObserved(before.snapshot,later),{changed_count:0,new_in_board:0,left_board:0,new_period:true});
});
await check('正常同日更替记录新入榜和离榜，旧作品仍可在历史版本读取',async()=>{
 clock+=21000;const before=await(await get('/api/board?board_id=netshort-collection')).json(),oldId=fixture.data.items[4].id;fixture.data.items[4].id='isolated-new-work-id';
 const r=await(await post('/api/update',{board_id:'netshort-collection'})).json();assert.equal(r.run.new_in_board,1);assert.equal(r.run.left_board,1);
 const old=await(await get('/api/board?board_id=netshort-collection&snapshot='+encodeURIComponent(before.snapshot.id))).json();assert.equal(old.snapshot.rows[4].id,oldId);
});
await check('同日A→B→A→A默认指针准确且仅两次顺位变化，指纹复用不误报未变',async()=>{
 clock+=21000;const highDelta=Math.max(fixture.data.items[0].trend_cnt,fixture.data.items[1].trend_cnt),highTotal=Math.max(fixture.data.items[0].collection_count,fixture.data.items[1].collection_count);
 fixture.data.items.slice(0,2).forEach(r=>{r.trend_cnt=highDelta;r.collection_count=highTotal;});const a=await(await post('/api/update',{board_id:'netshort-collection'})).json();const starting=(await(await get('/api/board?board_id=netshort-collection')).json()).recent;
 function swap(){[fixture.data.items[0],fixture.data.items[1]]=[fixture.data.items[1],fixture.data.items[0]];fixture.data.items[0].rank_no=1;fixture.data.items[1].rank_no=2;}
 clock+=21000;swap();const b=await(await post('/api/update',{board_id:'netshort-collection'})).json();assert.equal(b.run.changed_count,2);
 clock+=21000;swap();const back=await(await post('/api/update',{board_id:'netshort-collection'})).json();assert.equal(back.run.changed_count,2);assert.equal(back.run.unchanged,false);assert.equal(back.run.reused_snapshot,true);
 assert.equal((await(await get('/api/board?board_id=netshort-collection')).json()).snapshot.id,a.snapshot.id);
 clock+=21000;const again=await(await post('/api/update',{board_id:'netshort-collection'})).json();assert.equal(again.run.changed_count,0);assert.equal(again.run.unchanged,true);assert.equal((await(await get('/api/board?board_id=netshort-collection')).json()).recent.changed-starting.changed,4);
});
await check('读取失败保留成功快照且如实记录失败',async()=>{clock+=21000;const before=await(await get('/api/board?board_id=netshort-collection')).json();fail=true;assert.equal((await post('/api/update',{board_id:'netshort-collection'})).status,502);const after=await(await get('/api/board?board_id=netshort-collection')).json();assert.equal(after.snapshot.id,before.snapshot.id);assert.equal(after.meta.last_status,'failed');assert.equal(after.recent.failures,before.recent.failures+1);fail=false;});
await check('小时量保持未知，不用日增或零代替，时间窗口为北京时间对应UTC一小时',async()=>{const d=await(await get('/api/board?board_id=netshort-collection')).json();assert.equal(d.recent.hourly_play_count,null);assert.equal(d.recent.hourly_collection_count,null);assert.equal(d.recent.hourly_supported,false);assert.equal(Date.parse(d.recent.window_end)-Date.parse(d.recent.window_start),3600000);assert.equal(localDate(new Date('2026-10-13T16:20:00Z')),'2026-10-14');});
await check('每日任务登记不含凭据，启用后能读公开源并回读',async()=>{clock+=21000;assert.equal((await post('/api/plan',{status:'active',automation_id:'test-only-automation'})).status,200);assert.equal((await post('/api/update',{board_id:'netshort-collection',mode:'scheduled'})).status,200);const contract=await(await get('/api/update')).json();assert.equal(contract.plan.status,'active');assert.equal(contract.contract.free_limit,5);assert.equal(contract.boards.length,8);});
await check('链接补全独立于排名快照，拒绝数据会员页、错误语言及跨平台映射',async()=>{
 const before=await(await get('/api/board?board_id=netshort-collection')).json(),row=before.snapshot.rows[0],link={board_id:'netshort-collection',work_id:row.id,original_title:row.original_title,language:row.language,url:'https://netshort.com/episode/isolated-link-verification-fixture',kind:'platform_episode',evidence_url:'https://netshort.com/episode/isolated-link-verification-fixture',verified_title:row.original_title+' EP 1'};
 assert.equal((await post('/api/links',{...link,url:'https://www.manjuyoushu.com/dramas/member',evidence_url:'https://www.manjuyoushu.com/dramas/member'})).status,400);
 assert.equal((await post('/api/links',{...link,language:'wrong-language'})).status,400);assert.equal((await post('/api/links',{...link,work_id:'unrelated-work'})).status,409);
 assert.equal((await post('/api/links',{...link,url:'https://netshort.com/',evidence_url:'https://netshort.com/'})).status,400);
 assert.equal((await post('/api/links',link)).status,200);const after=await(await get('/api/board?board_id=netshort-collection')).json();assert.equal(after.snapshot.id,before.snapshot.id);assert.equal(after.meta.snapshots.length,before.meta.snapshots.length);assert.equal(after.snapshot.rows[0].entry_url,link.url);
 const contract=await(await get('/api/update')).json();assert.equal(contract.contract.link_writer,'/api/links');assert.ok(contract.links_to_verify.every(r=>r.work_id&&r.board_id&&r.original_title));
});
await check('自动详情导入拒绝会员资料页、官方首页与跨平台作品链接，同时正常保存榜单',async()=>{
 for(const url of ['https://www.manjuyoushu.com/dramas/member','https://netshort.com/','https://netshort.com/membership','https://www.goodshort.com/episode/unrelated/001-1']){
  clock+=21000;detailOverride=url;const updated=await(await post('/api/update',{board_id:'netshort-collection'})).json();assert.equal(updated.ok,true);assert.ok(updated.snapshot.rows.every(r=>r.entry_url===null));assert.equal(updated.snapshot.link_notes.length,5);
  const readback=await(await get('/api/board?board_id=netshort-collection')).json();assert.equal(readback.snapshot.rows.length,5);assert.ok(readback.snapshot.rows.slice(1).every(r=>r.entry_url===null&&r.entry_kind===null));
 }
 detailOverride=null;clock+=21000;const corrected=await(await post('/api/update',{board_id:'netshort-collection'})).json();assert.equal(corrected.ok,true);assert.ok(corrected.snapshot.rows.every(r=>r.entry_url.startsWith('https://netshort.com/episode/')));
});
await check('公开写端缺配置、匿名、假服务密钥或仅邮箱均拒绝，平台身份和服务哈希分别验收',async()=>{
 const token='isolated-test-service-token-32-characters',hash=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(token)))).map(n=>n.toString(16).padStart(2,'0')).join(''),access={ownerEmail:'owner@isolated.test',serviceTokenHash:hash};
 const request=headers=>new Request(origin+'/api/update',{headers});
 assert.equal(await authorizedWriter(request({}),access),false);assert.equal(await authorizedWriter(request({'oai-authenticated-user-email':'owner@isolated.test'}),access),false);
 assert.equal(await authorizedWriter(request({'oai-authenticated-user-id':'isolated-viewer','oai-authenticated-user-email':'viewer@isolated.test'}),access),false);
 assert.equal(await authorizedWriter(request({'X-Ranking-Service-Authorization':'Bearer wrong-isolated-token'}),access),false);
 assert.equal(await authorizedWriter(request({'X-Ranking-Service-Authorization':'Bearer '+token}),access),true);
 assert.equal(await authorizedWriter(request({'oai-authenticated-user-id':'isolated-owner','oai-authenticated-user-email':'owner@isolated.test'}),access),true);
 for(const p of ['/api/update','/api/plan','/api/links'])assert.equal((await handleRankingRequest(new Request(origin+p,{method:'POST',body:JSON.stringify({board_id:'netshort-collection'})}),binding,{...options,access})).status,403);
 const publicData=await(await handleRankingRequest(request({}),binding,{...options,access})).json();
 const overview=await(await handleRankingRequest(new Request(origin+'/api/boards'),binding,{...options,access})).json();assert.equal(overview.can_update,false);assert.equal(JSON.stringify(publicData).includes(token),false);assert.equal(JSON.stringify(overview).includes(access.ownerEmail),false);
});
assert.ok(calls.every(u=>new URL(u).origin==='https://www.manjuyoushu.com'));
const result={fixture:'Isolated in-memory storage and official public payload copies; network links in the behavioral fixture are synthetic and not link acceptance.',passed:checks.length,total:checks.length,checks};
console.log(JSON.stringify(result,null,2));sqlite.close();
