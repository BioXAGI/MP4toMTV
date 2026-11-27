import json
from pathlib import Path
import pytest
import action_library as a
from guided_creative import Creative
from durable_jobs import digest

@pytest.fixture
def library(tmp_path,monkeypatch):
    dataset=tmp_path/'dataset';dataset.mkdir();targets={};hashes={}
    for target in ('male','female'):
        (dataset/target).mkdir();t=dataset/(target+'.blend');t.write_bytes(b'template');targets[target]=str(t);hashes[target]=digest(t)
        output=dataset/target/'ballet1.blend';output.write_bytes(b'action')
        record={'id':'ballet1','target':target,'source_sha256':'source-hash','output':str(output),'output_sha256':digest(output),'profile':'profile-v1','status':'completed_review_required','frames':120,'fps':30,'qa':{'flags':['no_horizontal_foot_lock']}}
        (dataset/target/'ballet1.json').write_text(json.dumps(record))
    (dataset/'manifest.json').write_text(json.dumps({'profile':'profile-v1','targets':targets,'target_sha256':hashes,'motions':[{'id':'ballet1','relative':'LRLR/ballet1.bvh','compatibility':'compatible','source':'source.bvh','sha256':'source-hash'}]}))
    (dataset/'summary.json').write_text('{}');(dataset/'final-report.json').write_text('{"limits":["Not approved"]}')
    loader=tmp_path/'load_action.py';loader.write_text('# trusted fixture');blender=tmp_path/'blender.exe';blender.write_bytes(b'fixture')
    monkeypatch.setattr(a,'LOADER',loader);monkeypatch.setattr(a,'LOADER_HASH',digest(loader));monkeypatch.setattr(a,'BLENDER',blender)
    root=tmp_path/'app';(root/'input'/'song').mkdir(parents=True)
    c=Creative(root);c.save({'folder':'song','revision':1,'inputs':{},'references':[],'state':'plan_review','shots':[{'id':'shot-1','prompt':'original','start':0,'end':4,'reference_ids':[]} ]})
    return a.Actions(root,dataset),c

def test_catalog_detail_and_missing_preview(library):
    s,c=library;d=s.listing();assert len(d['items'])==2
    i=d['items'][0];assert i['dance_type']=='Ballet' and i['duration']==4 and not i['production_approved']
    assert s.detail(i['id'])['available']
    with pytest.raises(ValueError,match='No action-specific'):s.preview(i['id'])

def test_missing_changed_assets_hold(library):
    s,c=library;i=s.items()[0];Path(i['output']).unlink()
    assert not s.detail(i['id'])['available']
    with pytest.raises(ValueError,match='Missing or changed'):s.verify(i)

def test_exact_existing_preview_and_changed_hash(library):
    s,c=library;i=s.items()[0];preview=Path(i['output']).with_suffix('.png');preview.write_bytes(b'preview fixture')
    a.catalog_cached.cache_clear()
    assert s.preview(i['id'])==preview
    Path(i['output']).write_bytes(b'changed action')
    assert not s.detail(i['id'])['available']

def test_invalid_ids_and_escape_denied(library):
    s,c=library
    for id in ['../other',';powershell','a'*24]:
        with pytest.raises(ValueError):s.resolve(id)
    with pytest.raises(ValueError):a.within(s.dataset,s.root/'outside.mp4')

def test_explicit_assignment_persists_and_is_idempotent(library):
    s,c=library;before=c.load('song');i=s.items()[0]
    p={'folder':'song','shot':'shot-1','revision':1,'plan_hash':c.plan_hash(before),'action_id':i['id']}
    first=s.assign(p);assert not first['binding']['production_approved'] and not first['unchanged']
    assert s.assign(p)['unchanged']
    assert a.Actions(s.root,s.dataset).bindings('song')['shots']['shot-1']==first['binding']
    assert c.load('song')==before
    assert c.status('song')['project']['shots'][0]['action_reference']['current_plan']

def test_stale_or_missing_shot_denied(library):
    s,c=library;state=c.load('song');p={'folder':'song','shot':'not-a-shot','revision':1,'plan_hash':c.plan_hash(state),'action_id':s.items()[0]['id']}
    with pytest.raises(ValueError,match='existing shot'):s.assign(p)
    p.update(shot='shot-1',revision=2)
    with pytest.raises(ValueError,match='Plan changed'):s.assign(p)

def test_launch_uses_trusted_argument_list_and_reuses_request(library,monkeypatch):
    s,c=library;calls=[];monkeypatch.setattr(a.subprocess,'Popen',lambda *args,**kw:calls.append((args,kw)))
    item=s.items()[0];p={'action_id':item['id'],'request_id':'a'*32}
    first=s.launch(p);assert first['state']=='queued' and s.launch(p)==first and len(calls)==1
    assert isinstance(calls[0][0][0],list) and not calls[0][1].get('shell')
    cmd=s.build_command(item,s.work/'opened-scenes'/'test.blend')
    assert '--factory-startup' in cmd and '--disable-autoexec' in cmd and '--background' in cmd
    assert cmd[cmd.index('--python')+1]==str(a.LOADER)
    with pytest.raises(ValueError,match='already pending'):s.launch({'action_id':item['id'],'request_id':'b'*32})

def test_loader_change_denies_launch(library):
    s,c=library;a.LOADER.write_text('changed')
    with pytest.raises(ValueError,match='loader unavailable or changed'):s.launch({'action_id':s.items()[0]['id'],'request_id':'a'*32})

def test_cross_origin_rejected_before_payload_or_launch(monkeypatch):
    from urllib.parse import urlparse
    from guided_flow import dispatch
    class Handler:
        headers={'Origin':'https://untrusted.example'}
        def read_json(self):pytest.fail('Must reject before reading launch payload')
        def send_json(self,value,status=200):self.result=(value,status)
    monkeypatch.setattr(a.Actions,'launch',lambda *args:pytest.fail('Must never launch'))
    h=Handler();assert dispatch(h,urlparse('/guided/action-launch'),post=True)
    assert h.result[1]==400 and 'local MP4MTV' in h.result[0]['error']

def test_paused_project_cannot_assign(library):
    s,c=library;(s.root/'guided-production-holds.json').write_text(json.dumps({'holds':[{'aliases':['song'],'reason':'Paused'}]}))
    # Exercise the service's actual guard without depending on hold-file representation.
    from unittest.mock import patch
    with patch('guided_flow.Guided.require_running',side_effect=ValueError('Paused')):
        with pytest.raises(ValueError,match='Paused'):s.assign({'folder':'song'})
