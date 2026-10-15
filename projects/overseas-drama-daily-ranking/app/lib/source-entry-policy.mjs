import {officialUrl} from './platform-adapters.mjs';
import {entryVersion} from './source-registry.mjs';
import {titleIdentity} from './source-adapters.mjs';

export const GOODSHORT_API_SEMANTIC='goodshort.viewCount.genres-search-public-v1';
export const GOODSHORT_API_ENTRY_METHOD='official_work_and_first_episode_identity_checked_v10';

export function entryMatchesRow(row,entry,episodeMetadata=row.episode_metadata){
 if(!entry||entry.original_title!==row.original_title||entry.language!==row.language||entry.work_id!==row.work_id)return false;
 if(entry.status!=='verified')return true;
 if(row.counter?.semantic_version===GOODSHORT_API_SEMANTIC){
  const url=officialUrl('goodshort',entry.url,'episode',row.work_id),work=officialUrl('goodshort',entry.work_evidence_url,'work',row.work_id);
  const chapter=url&&new URL(url).pathname.match(/\/0*1-(\d+)\/?$/)?.[1];
  return entry.platform==='goodshort'&&entry.kind==='platform_episode'&&entry.episode_number===1&&entry.verification_version===entryVersion('goodshort')&&entry.method===GOODSHORT_API_ENTRY_METHOD&&!!url&&url===entry.url&&entry.evidence_url===url&&!!work&&work===row.candidate_url&&entry.first_chapter_id===chapter&&Number.isFinite(Date.parse(entry.checked_at))&&titleIdentity(entry.evidence_title).includes(titleIdentity(row.original_title));
 }
 return row.counter?.semantic_version!==row.platform+'.viewCount.work-detail-public-v1'||entry.url===episodeMetadata?.actual_href;
}
