import json
from pathlib import Path
import pytest
import guided_flow as g
from durable_jobs import digest,worker_lock

@pytest.fixture
def guided(tmp_path,monkeypatch):
 p=tmp_path/'input'/'Song';p.mkdir(parents=True)
 for name,data in [('song.wav',b'audio'),('image.png',b'image'),('lyrics.txt',b'Test'),('reviewed.srt',b'1\n00:00:00,000 --> 00:00:01,000\nTest\n')]: (p/name).write_bytes(data)
 service=g.Guided(tmp_path);calls=[]
 monkeypatch.setattr(service,'launch',lambda id:calls.append(id))
 payload={'folder':'Song','mode':'still','audio':'song.wav','image':'image.png','lyrics':'lyrics.txt','captions':'reviewed.srt','style':'dots','reviewer':'Fixture reviewer','reviewed':True}
 return service,payload,calls

def test_discovery_does_not_choose_multiple_recordings(guided):
 s,p,c=guided;(s.root/'input'/'Song'/'other.wav').write_bytes(b'other')
 info=s.inspect('Song');assert len(info['audio'])==2 and any('Several audio' in n for n in info['notices'])

def test_double_start_creates_one_job_and_process(guided):
 s,p,c=guided;a=s.start(p);b=s.start(p)
 assert a['id']==b['id'] and len(c)==1 and len(list(s.jobs.glob('*.json')))==1

def test_missing_review_and_caption_block(guided):
 s,p,c=guided;p['reviewed']=False
 with pytest.raises(ValueError,match='Review'):s.start(p)
 p['reviewed']=True;p['captions']='missing.srt'
 with pytest.raises(ValueError,match='no longer'):s.start(p)
 assert not c

def test_missing_dependency_blocks(guided,monkeypatch):
 s,p,c=guided
 def fail(*a):raise FileNotFoundError('missing')
 monkeypatch.setattr(g,'find_executable',fail)
 with pytest.raises(ValueError,match='prerequisites'):s.start(p)
 assert not c

def test_native_gpu_hold_prevents_registration(guided,monkeypatch):
 s,p,c=guided;monkeypatch.delenv('MP4MTV_GUIDED_GPU_ENABLED',raising=False);p['mode']='native'
 with pytest.raises(ValueError,match='handoff'):s.start(p)
 assert not (s.root/'work'/'durable-jobs.sqlite3').exists() and not c

def test_path_escape_rejected(guided):
 s,p,c=guided
 with pytest.raises(ValueError):s.file('Song','../outside')
 with pytest.raises(ValueError):s.folder('../outside')

def test_resume_does_not_resubmit_final_review(guided):
 s,p,c=guided;job=s.start(p);job['state']='final_review';s.save(job)
 assert s.resume(job['id'])['state']=='final_review' and len(c)==1

def test_resume_bounded_after_failure(guided):
 s,p,c=guided;job=s.start(p);job.update(state='failed',attempts=2);s.save(job)
 with pytest.raises(ValueError,match='Two render'):s.resume(job['id'])
 assert len(c)==1

def test_approve_blocks_hash_change_and_preserves_originals(guided):
 s,p,c=guided;job=s.start(p);output=s.root/'test.mp4';output.write_bytes(b'fixture')
 job.update(state='final_review',output=str(output),output_hash=digest(output),qa={'pass':True});s.save(job)
 with pytest.raises(ValueError):s.approve({'id':job['id'],'reviewer':'tester','reviewed':True,'sha256':'wrong'})
 before=(s.root/'input'/'Song'/'image.png').read_bytes()
 result=s.approve({'id':job['id'],'reviewer':'tester','reviewed':True,'sha256':job['output_hash']})
 assert result['state']=='completed' and Path(result['output']).read_bytes()==b'fixture'
 assert (s.root/'input'/'Song'/'image.png').read_bytes()==before

def test_interrupted_worker_can_resume_without_new_id(guided):
 s,p,c=guided;job=s.start(p);job.update(state='rendering',attempts=1);s.save(job)
 assert s.status(job['id'])['state']=='interrupted'
 s.resume(job['id']);assert c==[job['id'],job['id']]

def test_still_version_edit_invalidates_approval(guided):
 s,p,c=guided;job=s.start(p);job['style']='mirror-bars'
 with pytest.raises(ValueError,match='version changed'):g.verify_inputs(job)

def test_still_publish_crash_recovers_matching_receipt(guided):
 s,p,c=guided;job=s.start(p);out=s.root/'fixture.mp4';out.write_bytes(b'fixture')
 job.update(state='final_review',output=str(out),output_hash=digest(out),qa={'pass':True});s.save(job)
 payload={'id':job['id'],'reviewer':'tester','reviewed':True,'sha256':job['output_hash']}
 s.approve(payload);s.save(job)
 assert s.approve(payload)['state']=='completed'

def test_worker_submission_scope_does_not_take_other_song(guided):
 from durable_jobs import Store,Worker
 from test_durable_jobs import Fake
 s,p,c=guided;folder=s.root/'input'/'Song'
 m={'id':'unrelated','approval':{'version':'1','reviewer':'test'},'audio':{'path':str(folder/'song.wav'),'sha256':digest(folder/'song.wav')},'captions':{'path':str(folder/'reviewed.srt'),'sha256':digest(folder/'reviewed.srt')},'shots':[{'id':'one','approval':{'version':'1','reviewer':'test'},'workflow_version':'1','workflow':{'1':{'class_type':'Mock','inputs':{}}},'output_node':'1','duration':1}]}
 store=Store(s.root/'scope.sqlite3');store.add(m,s.root);m['id']='requested';store.add(m,s.root)
 fake=Fake();Worker(store,fake,s.root).submit_one('requested')
 assert store.shots('unrelated')[0]['state']=='approved' and store.shots('requested')[0]['state']=='queued'

def test_still_worker_reuses_reviewed_renderer_and_song_title(guided,monkeypatch):
 s,p,c=guided;job=s.start(p);commands=[]
 def render(command,**kwargs):
  commands.append(command);Path(command[command.index('-o')+1]).write_bytes(b'video fixture')
 monkeypatch.setattr(g.subprocess,'run',render)
 monkeypatch.setattr(g,'probe',lambda *a:{'format':{'duration':'1'}})
 monkeypatch.setattr(g,'check_media',lambda *a:{'pass':True,'issues':[]})
 g.run_job(s.root,job['id'])
 assert s.load(job['id'])['state']=='final_review'
 assert commands[0][-2:]==['--title','Song'] and '--reuse-subtitles' in commands[0]
 assert commands[0][1].endswith('lyric_sync.py')


def test_explicit_user_stop_blocks_start_resume_and_worker(guided,monkeypatch):
 s,p,c=guided
 for name in ('Biyue','Diaochan', '\u95ed\u6708'):
  assert s.production_hold(name)
 p['folder']='Biyue'
 with pytest.raises(ValueError,match='Stopped by the user'):s.start(p)
 s.save({'id':'stopped-fixture','folder':'Biyue','mode':'still','state':'queued'})
 assert s.status('stopped-fixture')['production_hold']
 with pytest.raises(ValueError,match='Stopped by the user'):s.resume('stopped-fixture')
 g.run_job(s.root,'stopped-fixture')
 assert not c and s.load('stopped-fixture')['state']=='queued'


def test_observed_nested_unicode_folder_and_pasted_path(guided):
 s,p,c=guided;name='\u9526\u9a6c\u8d85/full-song-20261007';folder=s.root/'input'/name;folder.mkdir(parents=True)
 for filename in ('lyrics.txt','settings.draft.json','style.txt','title.txt','workflow.api.json'):(folder/filename).write_text('fixture',encoding='utf-8')
 assert name in s.projects()['projects']
 info=s.inspect(str(folder));assert info['folder']==name and info['lyrics']==['lyrics.txt']
 assert not info['audio'] and not info['images'] and not info['captions'] and not info['manifests']
 assert any('Audio recording is missing' in n for n in info['notices'])
 assert s.inspect(name.replace('/','\\'))==info
 assert s.list_jobs(str(folder))=={'jobs':[]}


def test_nested_audio_only_does_not_borrow_assets(guided):
 s,p,c=guided;folder=s.root/'input'/'Song'/'audio-only';folder.mkdir()
 (folder/'take1.wav').write_bytes(b'a');(folder/'take2.wav').write_bytes(b'b')
 info=s.inspect('Song/audio-only')
 assert len(info['audio'])==2 and not info['lyrics'] and not info['images'] and not info['captions']
 assert any('Several audio' in n for n in info['notices'])
 assert any('Lyric text is missing' in n for n in info['notices'])


def test_nested_path_boundaries_and_missing_folder(guided):
 s,p,c=guided
 for name in ('Song/../Song',str(s.root),str(s.root/'input'),str(s.root/'input-sibling')):
  with pytest.raises(ValueError):s.folder(name)
 with pytest.raises(ValueError,match='does not exist'):s.folder('Song/missing')
 with pytest.raises(ValueError):s.file('Song','../Song/lyrics.txt')


def test_nested_alias_uses_same_approved_version(guided):
 s,p,c=guided;original=s.root/'input'/'Song';nested=original/'version';nested.mkdir()
 for file in list(original.iterdir()):
  if file.is_file():(nested/file.name).write_bytes(file.read_bytes())
 p['folder']='Song/version';a=s.start(p);p['folder']=str(nested);b=s.start(p)
 assert a['id']==b['id'] and len(c)==1
