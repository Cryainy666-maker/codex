// Offline fixture only: no request is made to these synthetic work URLs.
import fs from 'node:fs/promises';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
import {createHash} from 'node:crypto';
export const hashBytes=value=>createHash('sha256').update(value).digest('hex');
export async function createSyntheticCohort(sourceRoot,{count=3000,readAt=Date.parse('2026-10-15T12:00:00Z'),counterDelta=0,clockSpreadMs=100,uniqueTitles=false,languageFor=null}={}){
 const fixturePath=path.join(sourceRoot,'scripts/fixtures/v8/dramabox-fields.json');
 const fixtureBytes=await fs.readFile(fixturePath),fixtures=JSON.parse(fixtureBytes);
 const {parseDetail}=await import(pathToFileURL(path.join(sourceRoot,'app/lib/durable-catalog.mjs')).href);
 const rows=Array.from({length:count},(_,i)=>{
  const sample=fixtures.detail_samples[i%fixtures.detail_samples.length],work_id=String(42090000000+i);
  const source_url=sample.source_url.replace(sample.work_id,work_id),episode=sample.first_episode_url.replace(sample.work_id,work_id);
  const delta=typeof counterDelta==='function'?counterDelta(i):counterDelta;
  const sourceLanguage=languageFor?languageFor(i):'ENGLISH',language=sourceLanguage==='SPANISH'?'es':'en';
  const book={...sample.book,bookId:work_id,bookName:uniqueTitles?'Capacity Story '+String(i).padStart(4,'0'):sample.book.bookName,language:sourceLanguage,viewCount:sample.book.viewCount+i+delta};
  const html='<a href="'+episode+'"></a><script id="__NEXT_DATA__">'+JSON.stringify({props:{pageProps:{bookInfo:book,chapterList:[sample.first_episode_chapter]}}})+'</script>';
  const time=readAt-(count-1-i)*clockSpreadMs;
  const trace={source_url,request_started_at:new Date(time-200).toISOString(),response_headers_received_at:new Date(time-100).toISOString(),response_completed_at:new Date(time).toISOString(),response_sha256:hashBytes(html),http_date:null,statistics_updated_at:null,bytes:Buffer.byteLength(html)};
  const candidate={id:'dramabox:'+language+':'+work_id,platform:'dramabox',work_id,language,original_title:book.bookName,source_language:sourceLanguage,candidate_url:source_url,discovery_source_url:'https://www.dramabox.com/browse/0/'+(Math.floor(i/12)+1),discovery_read_at:new Date(readAt-3600000).toISOString()};
  return parseDetail('dramabox',candidate,{html,trace});
 });
 return {
  platform:'dramabox',source_kind:'official_work_details',source_url:'https://www.dramabox.com/browse/0',rows,
  metric:{field:'viewCount',label:'SYNTHETIC offline capacity fixture',precision:'public_integer',growth_supported:true,ranking_mode:'counter',semantic_version:'dramabox.viewCount.work-detail-public-v1'},
  coverage:{kind:'offline_sizing_model',read_complete:true,candidate_count:count,declared_scope_count:count,declared_scope_complete:true,platform_catalogue_complete:false,public_directory_complete:false,field_span_seconds:((count-1)*clockSpreadMs)/1000},
  fixture_provenance:{synthetic:true,network_requests:0,business_fields_fixture_sha256:hashBytes(fixtureBytes),distinct_id_count:new Set(rows.map(row=>row.id)).size,full_cohort_preserved:true,read_clock_per_work:true,source_URLs_synthetic_and_unfetched:true}
 };
}
