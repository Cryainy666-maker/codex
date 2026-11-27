"""Exercise file edits in isolated copies of an explicitly supplied test project."""
from pathlib import Path
import argparse,copy,json,shutil,subprocess,sys,uuid
import draft_ops as d

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--fixture-project',required=True);p.add_argument('--workdir',required=True);args=p.parse_args()
 source=Path(args.fixture_project).resolve();work=Path(args.workdir).resolve();d.require(not work.exists(),'Use a fresh isolated work directory');d.require(not work.is_relative_to(source),'Test work directory must be outside the source project');work.mkdir(parents=True)
 cfg=d.setting();state=d.read_project(source,cfg);watched={relative:d.sha(source/relative) for relative in state['watches']};project=work/'native-test-project';shutil.copytree(source,project,ignore=shutil.ignore_patterns('.locked','.backup','*.staged'))
 results=[];counter=0;receipts=[]
 def check(name,condition,detail=None):
  assert condition,name;results.append({'test':name,'passed':True,'detail':detail});print(name,flush=True)
 def call(*command,ok=True):
  r=subprocess.run([sys.executable,'-X','utf8',str(Path(d.__file__)),*map(str,command)],capture_output=True,encoding='utf8',timeout=180)
  try:result=json.loads(r.stdout)
  except ValueError:raise AssertionError('CLI returned non-JSON: '+r.stdout[-300:]+r.stderr[-300:])
  assert result['ok']==ok,(command,result)
  return result.get('result',result)
 def folder(label):
  nonlocal counter
  counter+=1;return work/f'{counter:02d}-{label}'
 def current(path=project):return d.read_project(path,cfg)['doc']
 def file_state(path=project):
  s=d.read_project(path,cfg);return {r:d.sha(path/r) for r in s['watches']}
 def same_files(hashes,path=project):return all(d.sha(path/r)==h for r,h in hashes.items())
 def put_doc(path,doc):
  s=d.read_project(path,cfg)
  for target in s['targets']:(path/target['relative']).write_bytes(d.encode_data(doc,target['encoding'],cfg))
 def apply(prepared):
  before=file_state();receipt=call('apply','--prepared',prepared);receipts.append((prepared,before));return receipt
 original=current();check('native_read_sparse_zero_fields',original==state['doc'])
 original_file_state=file_state();srt=work/'fixture.srt';srt.write_text('1\n00:00:01,000 --> 00:00:02,500\nrecord before\nretiring not his total\n\n2\n00:00:02,500 --> 00:00:04,000\nnumber of fights\n',encoding='utf8')
 imported=folder('subtitle-import');call('prepare-subtitles','--project',project,'--srt',srt,'--track-name','Skill验证字幕','--out',imported)
 check('prepare_does_not_mutate_project',same_files(original_file_state));apply(imported);after_import=current();track=d.find_track(after_import,name='Skill验证字幕',kind='text');tid=track['id']
 check('import_subtitles_preserves_original_tracks',after_import['tracks'][:len(original['tracks'])]==original['tracks'])
 check('import_subtitles_cues_and_native_font_position',len(track['segments'])==2 and track['segments'][0]['clip']['transform']['y']==-0.42857142857142855)
 check('apply_is_idempotent',call('apply','--prepared',imported)['status']=='already_applied')
 stable=file_state();call('prepare-subtitles','--project',project,'--srt',srt,'--track-name','Skill验证字幕','--out',folder('reject-nonempty'),ok=False);check('nonempty_caption_track_not_overwritten',same_files(stable))
 # Unknown/manual fields remain in place across subsequent mutations.
 a,b=track['segments'];patch=work/'patch.json';d.save(patch,{'preserve_words':True,'edits':[{'segment_id':a['id'],'expected_text':d.native_text(after_import,a),'text':'record before retiring','end_s':2},{'segment_id':b['id'],'expected_text':d.native_text(after_import,b),'text':'not his total\nnumber of fights','start_s':2}]})
 patched=folder('caption-boundary');call('prepare-patch','--project',project,'--patch',patch,'--out',patched);apply(patched);now=current();nt=d.find_track(now,track_id=tid)
 check('boundary_patch_keeps_all_words',d.norm(' '.join(d.native_text(after_import,s) for s in track['segments']))==d.norm(' '.join(d.native_text(now,s) for s in nt['segments'])))
 check('boundary_patch_times_and_style',d.time_range(nt['segments'][0])['start']+d.time_range(nt['segments'][0])['duration']==2_000_000 and d.time_range(nt['segments'][1])['start']==2_000_000 and [s['clip'] for s in nt['segments']]==[s['clip'] for s in track['segments']])
 check('boundary_patch_preserves_video_audio',now['tracks'][:len(original['tracks'])]==original['tracks'])
 exported=work/'style-export.json';call('export-style','--project',project,'--segment-id',a['id'],'--out',exported);style=d.read_json(exported);style['segment_template']['clip']['transform']['y']=-.25;rich=json.loads(style['material_template']['content']);rich['styles'][0]['size']=11;style['material_template']['content']=json.dumps(rich);style['material_template']['font_size']=11;custom=work/'custom-style.json';d.save(custom,style)
 styled=folder('apply-selected-style');call('prepare-style','--project',project,'--track-id',tid,'--segment-ids',a['id'],'--style',custom,'--out',styled);apply(styled);doc=current();st=d.find_track(doc,track_id=tid)
 check('style_is_parameterized_and_scoped',st['segments'][0]['clip']['transform']['y']==-.25 and st['segments'][1]==nt['segments'][1])
 check('style_preserves_caption_text_and_times',[d.native_text(doc,s) for s in st['segments']]==[d.native_text(now,s) for s in nt['segments']] and [d.time_range(s) for s in st['segments']]==[d.time_range(s) for s in nt['segments']])
 # Exercise native video import on a new track and a duration-changing metadata update.
 original_video=next(s for t,s in d.all_segments(original) if t['type']=='video');media=d.path_for_media(d.material_index(original)[original_video['material_id']][1]['path'],source)
 plan=work/'video-append.json';d.save(plan,{'operations':[{'type':'append_video','path':str(media),'track_name':'Skill视频验证','source_in_s':0,'source_out_s':2,'target_start_s':30}]})
 appended=folder('append-video');call('prepare-video','--project',project,'--plan',plan,'--out',appended);receipt=apply(appended);doc=current();vt=d.find_track(doc,name='Skill视频验证',kind='video');vid=vt['segments'][0]['id']
 check('new_video_path_and_source_ranges',d.material_index(doc)[vt['segments'][0]['material_id']][1]['path']==str(media) and doc['duration']==32_000_000)
 check('native_duration_metadata_synchronized','draft_meta_info.json' in receipt['after_hashes'])
 trim=work/'trim.json';d.save(trim,{'operations':[{'type':'trim','segment_id':vid,'source_in_s':.5,'source_out_s':1.5,'target_start_s':31}]})
 trimmed=folder('trim-video');call('prepare-video','--project',project,'--plan',trim,'--out',trimmed);apply(trimmed);doc=current();seg=d.find_segment(doc,vid)[1];check('trim_uses_actual_source_ranges',d.time_range(seg,'source_timerange')=={'start':500_000,'duration':1_000_000})
 move=work/'move.json';d.save(move,{'operations':[{'type':'move','segment_id':vid,'target_start_s':30}]});moved=folder('move-video');call('prepare-video','--project',project,'--plan',move,'--out',moved);apply(moved);check('move_preserves_source_audio',d.find_segment(current(),vid)[1].get('volume',1)==1 and d.time_range(d.find_segment(current(),vid)[1])['start']==30_000_000)
 sequence=work/'sequence.json';d.save(sequence,{'operations':[{'type':'sequence','track_id':original['tracks'][0]['id'],'keep':[{'segment_id':original_video['id'],'timeline_in_s':1,'timeline_out_s':4}],'retime_text_tracks':[tid]}]})
 sequenced=folder('sequence-with-subtitles');call('prepare-video','--project',project,'--plan',sequence,'--out',sequenced);before_sequence=current();apply(sequenced);doc=current();ts=d.find_track(doc,track_id=tid)
 check('sequence_retimes_complete_captions',[d.time_range(s)['start'] for s in ts['segments']]==[0,1_000_000] and [d.native_text(doc,s) for s in ts['segments']]==[d.native_text(before_sequence,s) for s in d.find_track(before_sequence,track_id=tid)['segments']])
 check('sequence_preserves_unselected_tracks',d.find_track(doc,name='Skill视频验证')==d.find_track(before_sequence,name='Skill视频验证'))
 badcut=work/'bad-cut.json';d.save(badcut,{'operations':[{'type':'sequence','track_id':original['tracks'][0]['id'],'keep':[{'segment_id':original_video['id'],'timeline_in_s':0,'timeline_out_s':.5}],'retime_text_tracks':[tid]}]});stable=file_state();call('prepare-video','--project',project,'--plan',badcut,'--out',folder('reject-dialogue-cut'),ok=False);check('cut_crossing_subtitles_is_rejected',same_files(stable))
 # Simulated locks and competing manual edits apply only to this isolated copy.
 empty=work/'noop.json';first=ts['segments'][0];d.save(empty,{'edits':[{'segment_id':first['id'],'expected_text':d.native_text(doc,first),'text':d.native_text(doc,first)}]})
 locked=folder('lock-guard');call('prepare-patch','--project',project,'--patch',empty,'--out',locked);marker=project/'.locked';marker.write_text('self_test_owned_marker',encoding='utf8');stable_hashes={r:d.sha(project/r) for r in file_state()};call('apply','--prepared',locked,ok=False);check('editor_lock_blocks_write',same_files(stable_hashes));marker.unlink()  # Only our own simulated marker.
 concurrent=folder('concurrent-edit-guard');call('prepare-patch','--project',project,'--patch',empty,'--out',concurrent);snapshot={t['relative']:(project/t['relative']).read_bytes() for t in d.read_project(project,cfg)['targets']};altered=current();altered['manual_test_note']='later manual edit';put_doc(project,altered);call('apply','--prepared',concurrent,ok=False);check('stale_prepare_preserves_new_manual_changes',current()['manual_test_note']=='later manual edit')
 for relative,payload in snapshot.items():(project/relative).write_bytes(payload)
 # Shared materials: editing a single caption must not change a manually linked track.
 shared=work/'shared-material-project';shutil.copytree(project,shared);base=current(shared);selected=d.find_track(base,track_id=tid)['segments'][0];manual=copy.deepcopy(selected);manual['id']=d.uid();manual['target_timerange']={'start':10_000_000,'duration':1_000_000};manual_track={'id':d.uid(),'type':'text','name':'手动注释','segments':[manual]};base['tracks'].append(manual_track);base['manual_unknown_field']={'keep':True};put_doc(shared,base)
 sp=work/'shared-patch.json';oldtext=d.native_text(base,selected);d.save(sp,{'preserve_words':True,'edits':[{'segment_id':selected['id'],'expected_text':oldtext,'text':oldtext.replace(' ','\n',1)}]});job=folder('shared-material-patch');call('prepare-patch','--project',shared,'--patch',sp,'--out',job);call('apply','--prepared',job);sd=current(shared)
 check('shared_text_material_copy_on_write',d.native_text(sd,manual)==oldtext and d.native_text(sd,d.find_segment(sd,selected['id'])[1])!=oldtext and sd['manual_unknown_field']=={'keep':True})
 call('restore','--prepared',job)
 # Multi-timeline targeting: explicitly edit a secondary timeline without touching root.
 alt=work/'multi-timeline-project';shutil.copytree(project,alt);altstate=d.read_project(alt,cfg);ad=copy.deepcopy(altstate['doc']);altid=d.uid();ad['id']=altid;af=alt/'Timelines'/altid/'draft_content.json';af.parent.mkdir(parents=True);af.write_bytes(d.encode_data(ad,altstate['targets'][0]['encoding'],cfg));tm=d.read_json(alt/'Timelines/project.json');tm['timelines'].append({'id':altid,'name':'Skill次时间线','is_marked_delete':False});d.save(alt/'Timelines/project.json',tm);root_hash=d.sha(alt/'draft_content.json');ap=work/'alternate-patch.json';seg=d.find_track(ad,track_id=tid)['segments'][0];oldtext=d.native_text(ad,seg);d.save(ap,{'edits':[{'segment_id':seg['id'],'expected_text':oldtext,'text':oldtext+' revised'}]});job=folder('secondary-timeline');call('prepare-patch','--project',alt,'--timeline-id',altid,'--patch',ap,'--out',job);call('apply','--prepared',job);check('secondary_timeline_does_not_overwrite_root',d.sha(alt/'draft_content.json')==root_hash);call('restore','--prepared',job)
 # Meaningful rollback test: fail after root replacement, before timeline replacement.
 job=folder('rollback');call('prepare-patch','--project',project,'--patch',empty,'--out',job);baseline=file_state();native_replace=d.os.replace;target=(project/'Timelines'/doc['id']/'draft_content.json').resolve()
 def fail_second(src,dst):
  if Path(dst).resolve()==target:raise OSError('self-test injected timeline replacement failure')
  return native_replace(src,dst)
 d.os.replace=fail_second
 try:
  try:d.apply(argparse.Namespace(prepared=str(job)),cfg)
  except OSError:pass
  else:raise AssertionError('Injected write failure did not happen')
 finally:d.os.replace=native_replace
 check('partial_write_rolls_back_exact_bytes',same_files(baseline) and (job/'failure.json').is_file())
 # Undo the successful chain in reverse order; every prior revision must be exact.
 for prepared,before in reversed(receipts):
  call('restore','--prepared',prepared);check('restore_'+prepared.name,same_files(before))
 check('restoration_returns_original_project',same_files(original_file_state))
 check('real_source_project_never_modified',all(d.sha(source/relative)==value for relative,value in watched.items()))
 check('unicode_style_range_uses_utf16',json.loads(d.material_for_text(d.read_json(d.setting()['default_style'])['material_template'],'A😀')['content'])['styles'][0]['range']==[0,3])
 report={'status':'passed','test_count':len(results),'source_project':str(source),'isolated_project':str(project),'original_source_unchanged':True,'native_codec_tested':True,'app_preview_performed':False,'speech_recognition_performed':False,'tests':results};d.save(work/'test-report.json',report);print(json.dumps({'status':'passed','test_count':len(results),'report':str(work/'test-report.json')},ensure_ascii=False),flush=True)

if __name__=='__main__':
 if hasattr(sys.stdout,'reconfigure'):sys.stdout.reconfigure(encoding='utf8')
 main()
