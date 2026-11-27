import json
import pytest
from PIL import Image
from guided_plan_import import import_draft
from guided_creative import Creative
from durable_jobs import digest

@pytest.fixture
def imported(tmp_path,monkeypatch):
    song=tmp_path/'input'/'song';(song/'images').mkdir(parents=True)
    audio=song/'A.flac';audio.write_bytes(b'audio');lyrics=song/'A.lyrics.txt';lyrics.write_text('lyrics')
    service=Creative(tmp_path);monkeypatch.setattr(service,'references',lambda ids:[])
    monkeypatch.setattr(service,'launch',lambda *args:pytest.fail('Must not launch provider'))
    draft={'inputs':{k:{'path':str(p),'sha256':digest(p)} for k,p in [('audio',audio),('lyrics',lyrics)]},'proposed_revision':3,'verified_audio_duration':2,'timing_basis':'Estimated, not aligned','global_prompt':'Non-graphic bedside','shots':[]}
    manifest={'shots':[]}
    for i in range(2):
        filename=f'shot{i+1}.png';local=song/'images'/filename;Image.new('RGB',(64,36),'blue').save(local)
        manifest['shots'].append({'shot':i+1,'file_name':filename,'sha256':digest(local),'dimensions':[64,36],'library_file_id':f'libfile_{i}'})
        draft['shots'].append({'id':f'shot-{i+1}','title':'Title','prompt':'Prompt','start':i,'end':i+1,'reference_ids':[],'kg_bindings':[],'lyric_basis':['lyrics'],'camera_composition':'wide','images':[{'library_file_id':f'libfile_{i}'}]})
    (song/'images'/'shot2.png').unlink()
    dp=song/'images'/'draft.json';dp.write_text(json.dumps(draft));mp=song/'manifest.json';mp.write_text(json.dumps(manifest))
    service.save({'folder':'song','inputs':draft['inputs'],'state':'plan_rejected','revision':1,'shots':[],'provider_error':{'http_status':429},'plan_attempts':1})
    return service,dp,mp

def test_import_preserves_failure_partial_local_and_qa_hold(imported):
    c,dp,mp=imported;s=import_draft(c,dp,mp)
    assert s['state']=='plan_review' and s['revision']==3 and len(s['shots'])==2
    assert len(s['shots'][0]['images'])==1 and not s['shots'][1]['images']
    assert not s['plan_approval'] and not any(x['selected'] for x in s['shots'])
    from pathlib import Path
    assert json.loads(Path(s['import_source']['history']).read_text())['provider_error']['http_status']==429
    c.preview('song','shot-1',s['shots'][0]['images'][0]['sha256'])
    assert import_draft(c,dp,mp)==s
    assert Creative(c.root).load('song')==s
    with pytest.raises(ValueError,match='already generated'):c.images({'folder':'song','confirmed':True})
    with pytest.raises(ValueError,match='Approve the current shot plan'):c.approve_image({'folder':'song','revision':3,'reviewed':True,'reviewer':'Test','shot':'shot-1','sha256':s['shots'][0]['images'][0]['sha256']})

def test_bad_local_hash_does_not_replace_failed_state(imported):
    c,dp,mp=imported;(dp.parent/'shot1.png').write_bytes(b'wrong')
    with pytest.raises(ValueError,match='hash mismatch'):import_draft(c,dp,mp)
    assert c.load('song')['state']=='plan_rejected'

def test_input_mismatch_rejected(imported):
    c,dp,mp=imported;(dp.parent.parent/'A.flac').write_bytes(b'changed')
    with pytest.raises(ValueError,match='hash mismatch'):import_draft(c,dp,mp)

def test_library_identity_mismatch_rejected(imported):
    c,dp,mp=imported;m=json.loads(mp.read_text());m['shots'][0]['library_file_id']='wrong';mp.write_text(json.dumps(m))
    with pytest.raises(ValueError,match='identity mismatch'):import_draft(c,dp,mp)

def test_active_project_not_overwritten(imported):
    c,dp,mp=imported;s=c.load('song');s['state']='imaging';c.save(s)
    with pytest.raises(ValueError,match='Active worker'):import_draft(c,dp,mp)

def test_edit_preserves_kg_context_and_invalidates_approvals(imported):
    c,dp,mp=imported;s=import_draft(c,dp,mp)
    edited=c.edit({'folder':'song','revision':3,'shots':s['shots']})
    assert edited['shots'][0]['lyric_basis']==['lyrics']
    assert edited['shots'][0]['kg_bindings']==[]
    assert edited['shots'][1]['external_candidate']['library_file_id']=='libfile_1'
    assert edited['generation_hold'] and edited['plan_approval'] is None
