import unittest,tempfile,uuid,json
from pathlib import Path
from unittest.mock import patch
from PIL import Image
import action_transfer as a
import walking as w
class WalkingTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.p=patch.object(a,'DATA',self.root);self.p.start();self.aid=uuid.uuid4().hex;a.write_json(a.asset_dir(self.aid)/'asset.json',dict(id=self.aid,kind='image',name='fixture'));Image.new('RGB',(100,200),'red').save(a.asset_dir(self.aid)/'preview.png');self.d=dict(pipeline='walking',image=self.aid,prompt='Preserve this person and walk naturally away from the camera.',request_id=uuid.uuid4().hex)
 def tearDown(self):self.p.stop();self.tmp.cleanup()
 def test_defaults_trigger_and_invalid_inputs(self):
  p=a.parameters(self.d);self.assertEqual((p['width'],p['height'],p['frames'],p['fps'],p['seed']),(512,512,81,16,42));self.assertEqual(p['full_prompt'],self.d['prompt']);self.assertEqual(p['negative_prompt'],'')
  for k,v in [('frames',80),('width',513),('height',720),('seed',1.5),('seed',-1),('strength',float('nan')),('strength',1.1),('prompt','   '),('video','x')]:
   with self.subTest(k=k),self.assertRaises(ValueError):a.parameters({**self.d,k:v})
 def test_hd_dimensions_preparation_and_request_identity(self):
  for width,height in [(1280,720),(720,1280)]:
   with self.subTest(size=(width,height)):
    d={**self.d,'width':width,'height':height,'frames':49,'request_id':uuid.uuid4().hex};p=a.parameters(d)
    self.assertEqual((p['width'],p['height'],p['fps'],p['frames']),(width,height,16,49));self.assertEqual(width%16,0);self.assertEqual(height%16,0)
    folder=a.job_dir(uuid.uuid4().hex);folder.mkdir(parents=True)
    with patch.object(a,'upload',return_value='fixture.png'):g=w.prepare(a,p,folder)
    with Image.open(folder/'appearance.png') as im:
     self.assertEqual(im.size,(width,height));self.assertEqual(im.getpixel((0,height//2)),(0,0,0));self.assertEqual(im.getpixel((width//2,height//2)),(255,0,0))
    self.assertEqual((g['98']['inputs']['width'],g['98']['inputs']['height'],g['98']['inputs']['length']),(width,height,49));self.assertEqual(g['87']['class_type'],'VAEDecode')
    with patch.object(w,'preflight',return_value={'ready':True}),patch.object(a.threading,'Thread'):
     j=a.create_job(d);self.assertEqual(a.create_job(d)['id'],j['id'])
     with self.assertRaises(ValueError):a.create_job({**d,'width':height,'height':width})
     a.change(j['id'],state='cancelled')
  for width,height in [(1280,736),(1920,1080),(720,720)]:
   with self.assertRaises(ValueError):a.parameters({**self.d,'width':width,'height':height})
 def test_exact_prompts_empty_omitted_and_both_branches(self):
  for positive in ['Cat walks.', '  Front view.\nKeep the face.  ', 'walking from behind, intentionally authored']:
   for negative in ['', '  text, watermark\nextra limbs  ']:
    d={**self.d,'prompt':positive,'negative_prompt':negative};p=a.parameters(d);g=w.graph(a,p,'fixture','b'*32)
    self.assertEqual(p['prompt'],positive);self.assertEqual(p['full_prompt'],positive);self.assertEqual(p['negative_prompt'],negative)
    self.assertEqual(g['93']['inputs']['text'],positive);self.assertEqual(g['89']['inputs']['text'],negative)
    self.assertEqual(g['98']['inputs']['negative'],['89',0])
    for n in ['85','86']:self.assertEqual(g[n]['inputs']['negative'],['98',1])
  self.assertEqual(a.parameters(self.d),a.parameters({**self.d,'negative_prompt':''}))
  for key in ['prompt','negative_prompt']:
   for value in [None,123,[], 'x'*7001]:
    with self.assertRaises(ValueError):a.parameters({**self.d,key:value})
 def test_negative_request_identity_and_legacy_history_preserved(self):
  with patch.object(w,'preflight',return_value={'ready':True}),patch.object(a.threading,'Thread'):
   j=a.create_job({**self.d,'negative_prompt':'custom negative'});before=(a.job_dir(j['id'])/'job.json').read_bytes()
   for d in [{**self.d,'negative_prompt':''},{**self.d,'prompt':'New positive text','negative_prompt':'custom negative'}]:
    with self.assertRaises(ValueError):a.create_job(d)
   self.assertEqual((a.job_dir(j['id'])/'job.json').read_bytes(),before)
   legacy={**j,'parameters':{k:v for k,v in j['parameters'].items() if k!='negative_prompt'}};legacy['parameters']['full_prompt']='walking from behind, '+self.d['prompt'];a.save(legacy);before=(a.job_dir(j['id'])/'job.json').read_bytes()
   with self.assertRaises(ValueError):a.create_job(self.d)
   self.assertEqual((a.job_dir(j['id'])/'job.json').read_bytes(),before)
 def test_branches_and_controls(self):
  p=a.parameters({**self.d,'width':384,'height':640,'frames':49,'seed':7,'strength':.3});g=w.graph(a,p,'fixture.png','b'*32)
  for n,up in [('101','95'),('104','101'),('86','104'),('102','96'),('103','102'),('85','103')]:self.assertEqual(g[n]['inputs']['model'],[up,0])
  self.assertTrue(g['101']['inputs']['lora_name'].endswith('-H.safetensors'));self.assertTrue(g['102']['inputs']['lora_name'].endswith('-L.safetensors'));self.assertEqual(g['85']['inputs']['latent_image'],['86',0]);self.assertEqual(g['85']['inputs']['add_noise'],'disable');self.assertEqual(g['86']['inputs']['return_with_leftover_noise'],'enable');self.assertEqual(g['98']['inputs']['length'],49);self.assertEqual(g['98']['inputs']['width'],384);self.assertEqual(g['85']['inputs']['noise_seed'],7);self.assertEqual(g['17']['class_type'],'SaveVideo');self.assertEqual(g['17']['inputs']['filename_prefix'],'video/action_transfer_'+'b'*32)
 def test_preparation_pads_without_stretch(self):
  p=a.parameters(self.d);folder=a.job_dir('b'*32);folder.mkdir(parents=True)
  with patch.object(a,'upload',return_value='fixture.png'):g=w.prepare(a,p,folder)
  im=Image.open(folder/'appearance.png');self.assertEqual(im.size,(512,512));self.assertEqual(im.getpixel((0,256)),(0,0,0));self.assertEqual(im.getpixel((256,256)),(255,0,0));self.assertTrue((folder/'provenance.json').exists())
 def test_duplicate_changed_settings_and_shared_guard(self):
  with patch.object(w,'preflight',return_value={'ready':True}),patch.object(a.threading,'Thread') as worker:
   j=a.create_job(self.d);self.assertEqual(a.create_job(self.d)['id'],j['id']);self.assertEqual(worker.call_count,1)
   with self.assertRaises(ValueError):a.create_job({**self.d,'frames':49})
   self.assertEqual(a.create_job({**self.d,'request_id':uuid.uuid4().hex})['id'],j['id']);self.assertEqual(worker.call_count,1)
 def test_offline_and_missing_preflight_no_job(self):
  with patch.object(w,'preflight',side_effect=ConnectionError('offline')):
   with self.assertRaises(ConnectionError):a.create_job(self.d)
  with patch.object(w,'preflight',return_value={'ready':False,'error':'Missing model'}):
   with self.assertRaisesRegex(ValueError,'Missing model'):a.create_job(self.d)
  self.assertEqual(a.jobs(),[])
 def test_scoped_cancel_preparing_never_interrupts(self):
  with patch.object(w,'preflight',return_value={'ready':True}),patch.object(a.threading,'Thread'):j=a.create_job(self.d)
  with patch.object(a,'api') as api:a.cancel(j['id']);api.assert_not_called()
  self.assertEqual(a.job(j['id'])['state'],'cancelled')
 def test_actual_output_validation_and_playable_result(self):
  import requests
  for size,ok in [((1280,720),True),((720,1280),False),((512,512),False)]:
   jid=uuid.uuid4().hex;p=a.parameters({**self.d,'width':1280,'height':720,'frames':49});j=dict(id=jid,request_id=uuid.uuid4().hex,parameters=p,state='running',created=1,prompt_id=jid);a.save(j);h={jid:{'status':{'status_str':'success'},'outputs':{'17':{'images':[{'filename':'action_transfer_'+jid+'_00001.mp4','type':'output','subfolder':'video'}]}}}};r=requests.Response();r.status_code=200;r._content=b'isolated mock video'
   with patch.object(a,'api',side_effect=[{'queue_running':[],'queue_pending':[]},h]),patch.object(a.SESSION,'get',return_value=r),patch.object(a,'probe',return_value={'streams':[{'codec_type':'video','width':size[0],'height':size[1],'nb_frames':'49'}]}),patch.object(a,'command',return_value=''):
    if ok:a.reconcile(j);self.assertEqual(a.job(jid)['state'],'complete')
    else:
     with self.assertRaisesRegex(ValueError,'dimensions'):a.reconcile(j)
 def test_walking_progress_uses_saved_graph(self):
  jid=uuid.uuid4().hex;p=a.parameters(self.d);a.save(dict(id=jid,request_id=uuid.uuid4().hex,parameters=p,state='running',created=1,prompt_id='owned'));a.write_json(a.job_dir(jid)/'workflow-api.json',w.graph(a,p,'fixture',jid));a.record_progress(jid,{'type':'progress','data':{'prompt_id':'owned','node':'85','value':3,'max':10}});self.assertIn('KSamplerAdvanced',a.job(jid)['message']);self.assertEqual(a.job(jid)['progress']['value'],3)
 def test_prepare_submits_exact_wan_graph_once_with_durable_intent(self):
  with patch.object(w,'preflight',return_value={'ready':True}),patch.object(a.threading,'Thread'):j=a.create_job(self.d)
  with patch.object(a,'upload',return_value='fixture.png'),patch.object(a,'api',return_value={'prompt_id':'mock-only'}) as api:
   a.prepare(j['id']);self.assertEqual(api.call_count,1);self.assertEqual(api.call_args.args[0],'/prompt');payload=api.call_args.args[1];self.assertEqual(payload['prompt']['98']['class_type'],'WanImageToVideo');self.assertEqual(payload['prompt']['17']['class_type'],'SaveVideo');self.assertEqual(payload['extra_data']['action_transfer_job'],j['id'])
  self.assertTrue((a.job_dir(j['id'])/'submission-intent.json').exists());self.assertEqual(a.job(j['id'])['state'],'queued')
if __name__=='__main__':unittest.main()
