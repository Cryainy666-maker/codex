"""Synthetic video-to-script prerequisite; no real media transcription or review."""
import json
from pathlib import Path
from synthetic_adapt_prerequisite_fixture import adapt_prerequisite_fixture
from synthetic_extraction_fixture import ref,write

def video_script_prerequisite_fixture(base,prompt_ready=True):
    f=adapt_prerequisite_fixture(base,prompt_ready=prompt_ready);base=Path(base)
    video=write(base/'SYNTHETIC-original.mp4','SYNTHETIC not media')
    evidence=base/'evidence.txt';mapping=json.loads(f['mapping'].read_text(encoding='utf-8'))
    scope={**f['scope'],'production_episodes':['1']};f['scope']=scope;mapping['scope']=scope
    mapping['sources'][0]['source']=ref(video);mapping['sources'][0]['extraction_evidence']=ref(evidence)
    write(f['mapping'],mapping);map_sha=ref(f['mapping'])['sha256']
    intake=json.loads(f['intake'].read_text(encoding='utf-8'));intake['source_kind']='video';intake['localization']['mode']='preserve';intake['scope']=scope
    intake['sources'][0]={**ref(video),'role':'primary'}
    if prompt_ready:intake['paywall']['scan']['sources']=[ref(video)];intake['paywall']['scan']['scope']=scope
    write(f['intake'],intake);project=json.loads(f['project'].read_text(encoding='utf-8'));project['workflow_intake']=ref(f['intake']);write(f['project'],project)
    hand=json.loads(f['handoff'].read_text(encoding='utf-8'));hand['mode']='faithful_translation';hand['scope']=scope;hand['paywall_sensitive']=False;hand['mapping']=ref(f['mapping'])
    snap=Path(hand['intake_snapshot']['path']);snap.write_bytes(f['intake'].read_bytes());hand['intake_snapshot']=ref(snap);intake_sha=ref(snap)['sha256']
    adoption=json.loads(f['adoption'].read_text(encoding='utf-8'));adoption.update(mode='faithful_translation',scope=scope,paywall_sensitive=False,mapping_sha256=map_sha,intake_sha256=intake_sha)
    write(f['adoption'],adoption);hand['adoption_evidence']=ref(f['adoption'])
    for phase in ('author','main','buddy'):
        path=Path(hand['reviews'][phase]['path']);review=json.loads(path.read_text(encoding='utf-8'));review.update(mode='faithful_translation',scope=scope,paywall_sensitive=False,mapping_sha256=map_sha,intake_sha256=intake_sha)
        write(path,review);hand['reviews'][phase]=ref(path)
    path=Path(hand['reviews']['discussion']['path']);discussion=json.loads(path.read_text(encoding='utf-8'));discussion.update(mode='faithful_translation',scope=scope,paywall_sensitive=False,mapping_sha256=map_sha,intake_sha256=intake_sha)
    discussion['main_initial']=hand['reviews']['main'];discussion['buddy_initial']=hand['reviews']['buddy'];write(path,discussion);hand['reviews']['discussion']=ref(path)
    write(f['handoff'],hand);f['video']=video;return f
