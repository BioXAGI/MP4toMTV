import copy, hashlib, json, tempfile, threading, unittest
from pathlib import Path
from unittest.mock import patch
import mtv_studio as m

class Fake:
    ACTIVE={'running','queued','uncertain','preparing'}
    def __init__(self,root):self.ROOT=Path(root);self.LOCK=threading.RLock();self.records=[];self.created=[];self.queue_busy=False;self.counter=0
    def ident(self,s):
        if not isinstance(s,str) or len(s)!=32 or any(c not in '0123456789abcdef' for c in s):raise ValueError('Invalid id')
        return s
    def read_json(self,p):return json.loads(Path(p).read_text())
    def write_json(self,p,d):p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(d))
    def digest(self,p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
    def probe(self,p):return {'format':{'duration':'2'},'streams':[{'codec_type':'audio'}]}
    def jobs(self):return copy.deepcopy(self.records)
    def job(self,i):return copy.deepcopy(next(j for j in self.records if j['id']==i))
    def api(self,p):return {'queue_running':[['unrelated']] if self.queue_busy else [],'queue_pending':[]}
    def asset_dir(self,i):return self.ROOT/'assets'/i
    def register(self,path,kind,label):
        i=hashlib.sha256(Path(path).read_bytes()).hexdigest()[:32];self.write_json(self.asset_dir(i)/'asset.json',{'id':i,'kind':kind});return {'id':i}
    def create_job(self,p):
        self.counter+=1;i=f'{self.counter:032x}';self.created.append(copy.deepcopy(p));out=self.ROOT/(i+('.png' if p['pipeline']=='frame_edit' else '.mp4'));out.write_bytes(b'output'+str(self.counter).encode());j={'id':i,'request_id':p['request_id'],'state':'complete','output':str(out),'output_sha256':self.digest(out),'message':'ok','parameters':p};self.records.append(j);return j

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.a=Fake(self.root);self.m=m.MTV(self.a)
        f=self.root/'input'/'Demo';f.mkdir(parents=True);(f/'song.wav').write_bytes(b'audio');(f/'lyrics.srt').write_text('1\n00:00:00,000 --> 00:00:02,000\n测试歌词\n',encoding='utf-8');ref=self.root/'ref.png';ref.write_bytes(b'ref')
        self.refs=[{'id':'char','path':str(ref),'version':self.a.digest(ref),'allowed':True,'available':True,'name':'Approved character','role':'identity and approved outfit'}]
        self.mock=patch.object(m,'catalog',lambda root:copy.deepcopy(self.refs));self.mock.start();self.hold=patch.object(m.Guided,'production_hold',lambda *a:None);self.hold.start();self.launch=patch.object(m.MTV,'launch',lambda *a:None);self.launch.start()
        self.plan=self.m.plan({'folder':'Demo','audio':'song.wav','lyrics':'lyrics.srt','reference_ids':['char']})
    def tearDown(self):self.launch.stop();self.hold.stop();self.mock.stop();self.tmp.cleanup()
    def test_latest_prompt_snapshot_duplicate_and_source_pins(self):
        self.plan['shots'][0]['prompt']='<Picture 1> EXACT EDIT\n  internal spaces';j=self.m.start(self.plan);again=self.m.start(self.plan);self.assertEqual(j['id'],again['id']);self.assertEqual(j['spec']['shots'][0]['prompt'],self.plan['shots'][0]['prompt']);self.plan['shots'][0]['prompt']='changed';self.assertNotEqual(j['spec']['shots'][0]['prompt'],self.plan['shots'][0]['prompt']);Path(j['spec']['inputs']['audio']['path']).write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'input changed'):self.m.check(j)
    def test_invalid_paths_times_refs_and_models(self):
        for changes in [{'folder':'../outside'},{'audio':'../song.wav'}]:
            with self.assertRaises(ValueError):self.m.validate({**self.plan,**changes})
        for key,value in [('end',3),('start',.1),('frames',38),('prompt','<Picture 2> wrong'),('image_model','unknown')]:
            d=copy.deepcopy(self.plan);d['shots'][0][key]=value
            with self.assertRaises(ValueError):self.m.validate(d)
        self.refs[0]['allowed']=False
        with self.assertRaisesRegex(ValueError,'unapproved'):self.m.validate(self.plan)
    def test_reconnect_existing_child_no_new_submission(self):
        j=self.m.start(self.plan);payload={'pipeline':'director_r2v','prompt':'visible'};key=m.fingerprint({'production':j['id'],'shot':0,'stage':'video','attempt':0})[:32];old=self.a.create_job({**payload,'request_id':key});result=self.m.child(j['id'],0,'video',payload);self.assertEqual(result['id'],old['id']);self.assertEqual(len(self.a.created),1)
    def test_busy_queue_pause_never_submits(self):
        j=self.m.start(self.plan);self.a.queue_busy=True
        def pause(_):self.m.control(j['id'],'pause')
        with patch.object(m.time,'sleep',pause):self.assertIsNone(self.m.child(j['id'],0,'video',{'pipeline':'director_r2v'}))
        self.assertEqual(self.a.created,[]);self.assertEqual(self.m.load(j['id'])['state'],'paused')
    def test_retry_failed_only_retains_completed_image(self):
        j=self.m.start(self.plan);im=self.a.create_job({'pipeline':'frame_edit','request_id':'1'*32});vid=self.a.create_job({'pipeline':'director_r2v','request_id':'2'*32});self.a.records[-1]['state']='failed';j['shots'][0]['image']={'job_id':im['id'],'request_id':'1'*32};j['shots'][0]['video']={'job_id':vid['id'],'request_id':'2'*32};j['state']='failed';self.m.save(j);r=self.m.control(j['id'],'retry');self.assertEqual(r['shots'][0]['image']['job_id'],im['id']);self.assertEqual(r['shots'][0]['video'],{'attempt':1});self.assertEqual(len(r['shots'][0]['attempt_history']),1)
    def test_uncertain_does_not_resubmit(self):
        j=self.m.start(self.plan);key=m.fingerprint({'production':j['id'],'shot':0,'stage':'video','attempt':0})[:32];self.a.create_job({'pipeline':'director_r2v','request_id':key});self.a.records[-1]['state']='uncertain'
        with self.assertRaisesRegex(RuntimeError,'uncertain'):self.m.child(j['id'],0,'video',{'pipeline':'director_r2v'})
        self.assertEqual(len(self.a.created),1)
    def test_full_mock_worker_skips_frame_reuses_on_resume(self):
        j=self.m.start(self.plan);out=self.root/'complete.mp4';out.write_bytes(b'complete')
        with patch.object(self.m,'assemble',return_value=(out,{'full_decode':True})):self.m.worker(j['id']);self.m.worker(j['id'])
        done=self.m.load(j['id']);self.assertEqual(done['state'],'complete');self.assertEqual(len(self.a.created),1);self.assertEqual(self.a.created[0]['segments'][0]['prompt'],self.plan['shots'][0]['prompt']);self.assertIn('微软雅黑' if False else 'Microsoft YaHei,56',Path(done['captions']['path']).read_text(encoding='utf-8-sig'))
    def test_generated_first_frame_payload_then_video(self):
        self.plan['shots'][0]['make_frame']=True;self.plan['shots'][0]['image_prompt']='EXACT visible image prompt';j=self.m.start(self.plan);out=self.root/'complete.mp4';out.write_bytes(b'complete')
        with patch.object(self.m,'assemble',return_value=(out,{})):self.m.worker(j['id'])
        self.assertEqual([p['pipeline'] for p in self.a.created],['frame_edit','director_r2v']);self.assertEqual(self.a.created[0]['prompt'],'EXACT visible image prompt')
    def test_caption_escape_and_invalid_timing(self):
        self.assertEqual(m.ass_text('{\\pos(1,1)}'),r'\{\\pos(1,1)\}')
        (self.root/'input/Demo/lyrics.srt').write_text('1\n00:00:03,000 --> 00:00:04,000\nlate\n');self.plan.pop('source_inputs',None);j=self.m.start(self.plan)
        with self.assertRaisesRegex(ValueError,'timing'):self.m.captions(j)
    def test_disconnected_comfy_keeps_request_for_safe_retry(self):
        j=self.m.start(self.plan)
        with patch.object(self.a,'api',side_effect=ConnectionError('ComfyUI disconnected')):self.m.worker(j['id'])
        failed=self.m.load(j['id']);self.assertEqual(failed['state'],'failed');self.assertIn('disconnected',failed['error']);self.assertEqual(self.a.created,[])
        key=failed['shots'][0]['video']['request_id'];retry=self.m.control(j['id'],'retry');self.assertEqual(retry['shots'][0]['video']['request_id'],key)
    def test_cancel_preserves_completed_work(self):
        j=self.m.start(self.plan);j['shots'][0]['state']='complete';self.m.save(j)
        cancelled=self.m.control(j['id'],'cancel');self.assertEqual(cancelled['state'],'cancelled');self.assertEqual(cancelled['shots'][0]['state'],'complete');self.assertEqual(self.a.created,[])
    def test_production_hold_and_tampered_snapshot(self):
        with patch.object(m.Guided,'production_hold',return_value='Stopped by user'):
            with self.assertRaisesRegex(ValueError,'Stopped'):self.m.start(self.plan)
        j=self.m.start(self.plan);j['spec']['seed']=99
        with self.assertRaisesRegex(ValueError,'specification changed'):self.m.check(j)
    def test_multiple_shots_preserve_each_prompt_and_seed(self):
        one=self.plan['shots'][0];one.update(start=0,end=1,frames=39,prompt='<Picture 1> first shot')
        two=copy.deepcopy(one);two.update(start=1,end=2,prompt='<Picture 1> second edited shot');self.plan['shots']=[one,two]
        j=self.m.start(self.plan);out=self.root/'complete.mp4';out.write_bytes(b'complete')
        with patch.object(self.m,'assemble',return_value=(out,{})):self.m.worker(j['id'])
        self.assertEqual([p['segments'][0]['prompt'] for p in self.a.created],['<Picture 1> first shot','<Picture 1> second edited shot']);self.assertEqual([p['seed'] for p in self.a.created],[42,43]);self.assertEqual(self.m.load(j['id'])['state'],'complete')

if __name__=='__main__':unittest.main()
