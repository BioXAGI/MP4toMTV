import io,json
from pathlib import Path
import pytest
from PIL import Image
import guided_creative as c
from guided_flow import Guided,verify_inputs
from durable_jobs import digest

class Fake:
 def __init__(self):self.plans=0;self.images=0;self.fail=None
 def plan(self,title,lyrics,count,refs):
  self.plans+=1
  if self.fail=='plan':raise c.Rejected('rejected')
  return {'shots':[{'image_prompt':'Scene '+str(i),'reference_indices':[]} for i in range(count)]},{'response_id':'mock-plan'}
 def image(self,prompt,refs):
  self.images+=1
  if self.fail=='unknown':raise c.Uncertain('unknown')
  if self.fail=='second' and self.images==2:raise c.Rejected('rate limited')
  buf=io.BytesIO();Image.new('RGB',(64,36),(30+self.images,70,100)).save(buf,format='PNG');return buf.getvalue(),{'request_id':'mock-'+str(self.images)}

@pytest.fixture
def project(tmp_path,monkeypatch):
 folder=tmp_path/'input'/'锦马超';folder.mkdir(parents=True)
 (folder/'A.flac').write_bytes(b'audio');(folder/'A.lyrics.txt').write_text('Verse A');(folder/'B.lyrics.txt').write_text('Verse B')
 (folder/'reviewed.srt').write_text('1\n00:00:00,000 --> 00:00:02,000\nTest\n')
 Image.new('RGB',(64,36),'blue').save(folder/'local.png')
 monkeypatch.setattr(c,'probe',lambda *a:{'format':{'duration':'2'}})
 monkeypatch.setattr(c,'catalog',lambda root:[])
 monkeypatch.setattr(c,'providers',lambda:{'provider':'mock','planner':'mock-plan','image_model':'mock-image','configured':True,'notice':'fixture'})
 fake=Fake();service=c.Creative(tmp_path,fake);calls=[];monkeypatch.setattr(service,'launch',lambda folder:calls.append(folder))
 p={'folder':'锦马超','audio':'A.flac','lyrics':'A.lyrics.txt','count':2,'confirmed':True,'reference_ids':[]}
 return service,fake,p,calls

def approved(project):
 s,f,p,calls=project;s.start(p);s.run(p['folder']);state=s.load(p['folder'])
 s.approve_plan({'folder':p['folder'],'revision':state['revision'],'reviewer':'Tester','reviewed':True});return s,f,p,calls

def test_real_planning_path_called_once_on_double_click(project):
 s,f,p,calls=project;a=s.start(p);b=s.start(p);assert a['request_hash']==b['request_hash'] and len(calls)==1
 s.run(p['folder']);state=s.load(p['folder']);assert state['state']=='plan_review' and f.plans==1 and state['provider_result']['response_id']=='mock-plan'
 assert 'Estimated' in state['timing_basis'] and state['shots'][-1]['end']==2

def test_missing_provider_or_consent_sends_nothing(project,monkeypatch):
 s,f,p,calls=project;p['confirmed']=False
 with pytest.raises(ValueError,match='Confirm'):s.start(p)
 p['confirmed']=True;monkeypatch.setattr(c,'providers',lambda:{'configured':False})
 with pytest.raises(ValueError,match='No planning'):s.start(p)
 assert not calls and f.plans==0

def test_lyric_variant_creates_new_version(project):
 s,f,p,calls=project;s.start(p);s.run(p['folder']);p['lyrics']='B.lyrics.txt';state=s.start(p)
 assert state['revision']==2 and state['inputs']['lyrics']['path'].endswith('B.lyrics.txt')

def test_restart_does_not_repeat_uncertain_plan(project):
 s,f,p,calls=project;s.start(p);state=s.load(p['folder']);state['plan_intent']='persisted-intent';s.save(state);s.run(p['folder'])
 assert s.load(p['folder'])['state']=='plan_uncertain' and f.plans==0

def test_plan_rejection_retry_is_bounded(project):
 s,f,p,calls=project;f.fail='plan';s.start(p);s.run(p['folder']);s.resume({'folder':p['folder'],'confirmed':True});s.run(p['folder'])
 with pytest.raises(ValueError):s.resume({'folder':p['folder'],'confirmed':True})
 assert f.plans==2

def test_images_require_current_review_and_batch_confirmation(project):
 s,f,p,calls=project;s.start(p);s.run(p['folder'])
 with pytest.raises(ValueError,match='Approve'):s.images({'folder':p['folder'],'confirmed':True})
 state=s.load(p['folder']);s.approve_plan({'folder':p['folder'],'revision':state['revision'],'reviewer':'T','reviewed':True})
 with pytest.raises(ValueError,match='Confirm'):s.images({'folder':p['folder']})
 assert not f.images

def test_partial_batch_retries_only_rejected_missing_image(project):
 s,f,p,calls=approved(project);f.fail='second';s.images({'folder':p['folder'],'confirmed':True});s.images({'folder':p['folder'],'confirmed':True});s.run(p['folder'])
 state=s.load(p['folder']);assert state['shots'][0]['images'] and state['shots'][1]['image_state']=='rejected'
 f.fail=None;s.images({'folder':p['folder'],'confirmed':True});s.run(p['folder']);assert f.images==3 and len(s.load(p['folder'])['shots'][0]['images'])==1

def test_uncertain_images_never_retried(project):
 s,f,p,calls=approved(project);f.fail='unknown';s.images({'folder':p['folder'],'confirmed':True});s.run(p['folder'])
 with pytest.raises(ValueError,match='Uncertain'):s.images({'folder':p['folder'],'confirmed':True})
 assert f.images==2

def test_restart_image_intent_becomes_uncertain_without_post(project):
 s,f,p,calls=approved(project);s.images({'folder':p['folder'],'confirmed':True});state=s.load(p['folder'])
 for shot in state['shots']:shot['image_state']='submitting';shot['attempts']=1
 s.save(state);s.run(p['folder']);assert f.images==0 and all(x['image_state']=='uncertain' for x in s.load(p['folder'])['shots'])

def test_selected_images_only_and_edits_invalidate_assembly(project,monkeypatch):
 s,f,p,calls=approved(project);s.images({'folder':p['folder'],'confirmed':True});s.run(p['folder']);state=s.load(p['folder'])
 with pytest.raises(ValueError,match='Approve'):s.prepare(p['folder'])
 for shot in state['shots']:s.approve_image({'folder':p['folder'],'revision':state['revision'],'shot':shot['id'],'sha256':shot['images'][0]['sha256'],'reviewer':'Tester','reviewed':True})
 prepared=s.prepare(p['folder']);assert len([k for k in prepared['extra_inputs'] if k.startswith('selected_')])==2
 scenes=Path(prepared['extra_inputs']['scenes']['path']).read_text(encoding='utf-8');assert all(x['images'][0]['path'] in scenes for x in state['shots'])
 g=Guided(s.root);monkeypatch.setattr(g,'launch',lambda id:None)
 job=g.start({'folder':p['folder'],'mode':'still','audio':p['audio'],'lyrics':p['lyrics'],'captions':'reviewed.srt','creative':True,'reviewer':'Tester','reviewed':True})
 verify_inputs(job)
 state=s.load(p['folder']);state['shots'][0]['prompt']='Edited scene';s.edit({'folder':p['folder'],'revision':state['revision'],'shots':state['shots']})
 assert not s.load(p['folder'])['shots'][0].get('images')
 with pytest.raises(ValueError,match='input changed'):verify_inputs(job)

def test_existing_image_needs_separate_visual_approval(project):
 s,f,p,calls=approved(project);state=s.existing({'folder':p['folder'],'revision':1,'shot':'shot-1','image':'local.png'})
 assert state['shots'][0]['images'] and not state['shots'][0].get('selected') and f.images==0
 with pytest.raises(ValueError):s.prepare(p['folder'])

def test_missing_unapproved_or_changed_reference_blocks(project,monkeypatch):
 s,f,p,calls=project;file=s.g.folder(p['folder'])/'local.png';ref={'id':'character:test:v1','kind':'character','name':'Test','version':digest(file),'path':str(file),'available':True,'allowed':False,'role':'identity','approval':None}
 monkeypatch.setattr(c,'catalog',lambda root:[ref]);p['reference_ids']=[ref['id']]
 with pytest.raises(ValueError,match='unapproved'):s.start(p)
 ref.update(allowed=True,approval={'id':'review-1'});s.start(p);file.write_bytes(b'changed')
 with pytest.raises(ValueError,match='pixels changed'):s.run(p['folder'])

def test_biyue_stop_blocks_every_mutating_entry(project):
 s,f,p,calls=project;folder=s.root/'input'/'Biyue';folder.mkdir();p['folder']='Biyue'
 with pytest.raises(ValueError,match='Stopped'):s.start(p)
 for method in [s.edit,s.approve_plan,s.images,s.resume,s.approve_image,s.existing]:
  with pytest.raises((ValueError,TypeError)):method({'folder':'Biyue'})
 assert not calls

def test_edited_timing_gaps_rejected(project):
 s,f,p,calls=approved(project);state=s.load(p['folder']);state['shots'][1]['start']=1.5
 with pytest.raises(ValueError,match='gaps'):s.edit({'folder':p['folder'],'revision':1,'shots':state['shots']})


def test_actual_provider_adapters_send_one_request_without_reference_fallback(project,monkeypatch):
 import web_bridge as b
 calls=[]
 class Response:
  ok=False;status_code=429;headers={}
 def request(method,url,**kwargs):calls.append((method,url,kwargs));return Response()
 monkeypatch.setattr(b,'api_request',request);monkeypatch.setattr(b,'ai_keys',lambda:('fake-test-key',''))
 with pytest.raises(c.Rejected):c.Provider().image('Exact prompt',[])
 assert len(calls)==1 and calls[0][1].endswith('/images/generations')
 assert calls[0][2]['json']['model']=='gpt-image-2'
 with pytest.raises(c.Rejected):c.Provider().plan('Song','Lyrics',2,[])
 assert len(calls)==2 and calls[-1][1].endswith('/responses')
 assert 'No recognizable people' in str(calls[-1][2]['json'])
 assert 'one adult man and one adult woman' not in str(calls[-1][2]['json'])

def test_reference_preview_is_read_only_and_hash_bound(tmp_path,monkeypatch):
 image=tmp_path/'registry.png';Image.new('RGB',(10,10),'red').save(image)
 ref={'id':'character:test','path':str(image),'version':digest(image),'allowed':False}
 monkeypatch.setattr(c,'catalog',lambda root:[ref])
 service=c.Creative(tmp_path)
 assert service.reference_preview(ref['id'],ref['version'])==image.resolve()
 assert not service.base.exists()  # viewing unapproved assets never creates approval/job state
 with pytest.raises(ValueError):service.reference_preview(str(image),ref['version'])
 with pytest.raises(ValueError):service.reference_preview('../registry.png',ref['version'])
 with pytest.raises(ValueError):service.reference_preview(ref['id'],'old-version')
 image.write_bytes(b'changed')
 with pytest.raises(ValueError,match='changed'):service.reference_preview(ref['id'],ref['version'])
 image.unlink()
 with pytest.raises(ValueError,match='missing'):service.reference_preview(ref['id'],ref['version'])

def test_reference_preview_rejects_non_image(tmp_path,monkeypatch):
 file=tmp_path/'secret.txt';file.write_text('private')
 monkeypatch.setattr(c,'catalog',lambda root:[{'id':'bad','path':str(file),'version':digest(file)}])
 with pytest.raises(ValueError,match='unsupported'):c.Creative(tmp_path).reference_preview('bad',digest(file))

def test_legacy_approval_requires_exact_manifest_evidence(tmp_path):
 base=tmp_path/'character-registry';(base/'exports').mkdir(parents=True)
 v={'id':'legacy','path':'source.png','sha256':'hash','status':'accepted_existing_reference','approval':{'scope':'exact source only'}}
 index={'characters':[{'name':'Legacy','variants':[v]}]}
 manifest=base/'exports'/'approved-only-manifest.json'
 (base/'index.json').write_text(json.dumps(index))
 manifest.write_text(json.dumps({'references':[v]}))
 assert c.catalog(tmp_path)[0]['allowed']
 manifest.write_text(json.dumps({'references':[{**v,'sha256':'different'}]}))
 assert not c.catalog(tmp_path)[0]['allowed']
 manifest.write_text(json.dumps({'references':[v]}))
 v['visual_approval']='rejected';(base/'index.json').write_text(json.dumps(index))
 assert not c.catalog(tmp_path)[0]['allowed']
 v.pop('visual_approval');v['id']='new-derivative';(base/'index.json').write_text(json.dumps(index))
 assert not c.catalog(tmp_path)[0]['allowed']

def test_snapshot_approval_does_not_transfer_to_changed_or_future_asset(tmp_path):
 base=tmp_path/'character-registry';base.mkdir()
 v={'id':'current','path':'source.png','sha256':'original','visual_approval':'approved','approval':{'asset_id':'current','sha256':'original'}}
 def write(): (base/'index.json').write_text(json.dumps({'characters':[{'name':'Name','variants':[v]}]}))
 write();assert c.catalog(tmp_path)[0]['allowed']
 v['sha256']='new-pixels';write();assert not c.catalog(tmp_path)[0]['allowed']
 v['sha256']='original';v['id']='future-copy';write();assert not c.catalog(tmp_path)[0]['allowed']

def test_quota_evidence_survives_restart_without_retry(project):
 s,f,p,calls=project
 def quota(*args):raise c.Rejected('Quota exhausted',{'http_status':429,'category':'quota','retryable':False,'code':'insufficient_quota'})
 f.plan=quota;s.start(p);s.run(p['folder']);state=s.load(p['folder'])
 assert state['provider_error']['code']=='insufficient_quota' and len(state['provider_failures'])==1
 resumed=c.Creative(s.root,f)
 with pytest.raises(ValueError,match='Quota'):resumed.resume({'folder':p['folder'],'confirmed':True})
 assert resumed.load(p['folder'])['plan_attempts']==1
