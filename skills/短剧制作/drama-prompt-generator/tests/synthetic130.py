"""TEST FIXTURE compatibility only. Never import this from production commands.

The old 189 methods test other contracts. New source-oracle tests freeze these
explicitly synthetic facts before mutating the plan and disable this adapter.
"""
def adapt(f,w):
    if not getattr(f,'synthetic_auto_production',True):return
    f.p['config'].setdefault('camera_policy',{})
    if f.p['config']['camera_policy'].get('status')!='reviewed':
        f.p['config']['camera_policy']={'project_id':f.pid,'status':'reviewed','max_seconds':f.p['config']['shot_max'],
            'reviewer':'SYNTHETIC oracle','reason':'Synthetic current fixture policy; not real user approval','source':w.ref(f.evidence,f.pp.parent)}
    f.b.setdefault('change_control',{'mode':'initial'})
    rows=[];flat=[]
    for seg in f.b.get('segments',[]):
        for i,sh in enumerate(seg.get('shots',[])):
            target=w.shot_key(seg,i);flat.append((seg,i,sh))
            sh['source_fact_id']='synthetic:'+target
            sh['photography']={'unit_id':target,'relation':'opening' if len(flat)==1 else 'cut',
              'viewpoint_key':sh.get('angle_key'),'subject_ids':list(sh.get('visible_ids',[])),
              'body':w.body_for(sh.get('motion')),'optics':w.optics_for(sh.get('motion')),'time_mode':'normal','path_id':'synthetic:'+target,
              'reason':'Synthetic explicit distinct view declaration; not a real camera observation'}
            if getattr(f,'synthetic_direct_tail',False) and seg['label']=='B' and i==0:
                sh['photography']=dict(flat[-2][2]['photography'],relation='continue')
            state=sh.get('state_facts',{})
            rows.append({'id':sh['source_fact_id'],'target':target,'status':'reviewed','reviewer':'SYNTHETIC oracle',
              'basis':'Synthetic fixture declared design, not actual pixels/adoption','basis_type':'adopted_design',
              'evidence':w.ref(f.evidence,f.sources),'visible_ids':sh.get('visible_ids',[]),
              'people':state.get('people',{}),'start':state.get('start',{}),'end':state.get('end',{})})
    q=f.sources/'SYNTHETIC-source-facts.json'
    w.write(q,{'protocol':'prompt-source-facts/1','project_id':f.pid,'test_fixture':True,'items':rows})
    f.p['sources']['observations']=w.ref(q,f.pp.parent)
    for n,(seg,i,sh) in enumerate(flat):
        if n and i==0:
            previous=flat[n-1][2];following=flat[n+1][2] if n+1<len(flat) else None
            shared=set(previous.get('state_facts',{}).get('end',{}))&set(sh.get('state_facts',{}).get('start',{}))
            seg['continuation']['handoff']={'status':'reviewed','reviewer':'SYNTHETIC triad oracle',
             'reason':'Synthetic current previous-end/start/next comparison; not media review',
             'state_keys':sorted(shared),'no_shared_state_basis':'Synthetic old fixture has no required typed shared facts',
             'subject_sha256':w.triad_subject(previous,sh,following,f.p['sources']['observations']),
             'evidence':w.ref(f.evidence,f.pp.parent)}
            seg['continuation']['edit_plan']={'entry_relation':sh['photography']['relation'],
              'first_cut_target':next((w.shot_key(seg,j) for j,q in enumerate(seg['shots']) if q['photography']['relation']=='cut'),None),
              'reason':'SYNTHETIC show the adopted paper response after preserving the preceding action phase'}
    for seg in f.b.get('segments',[]):
        c=seg.get('continuation',{})
        if c.get('use') and c.get('status')=='adopted':c.setdefault('provenance',{'project_id':f.pid,'role':'generated_adopted_tail','source_segment':c.get('from')})
