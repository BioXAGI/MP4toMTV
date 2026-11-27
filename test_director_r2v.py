"""No GPU: all ComfyUI submissions mocked, isolated durable job directories."""
import copy,json,tempfile,unittest,uuid,sys
from pathlib import Path
from unittest.mock import patch
from PIL import Image
sys.path.insert(0,str(Path(__file__).parent))
import action_transfer as a
import director_r2v as d

class DirectorTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.data=patch.object(a,'DATA',Path(self.tmp.name));self.data.start()
  self.refs=[]
  for i in range(2):
   ident=uuid.uuid4().hex;folder=a.asset_dir(ident);folder.mkdir(parents=True)
   Image.new('RGB',(40+i*4,70),(i*100,20,40)).save(folder/'preview.png')
   a.write_json(folder/'asset.json',{'id':ident,'kind':'image','name':'reference '+str(i),'width':40+i*4,'height':70,'preview':'preview.png'})
   self.refs.append({'kind':'asset','id':ident})
  self.request=dict(request_id=uuid.uuid4().hex,pipeline='director_r2v',references=self.refs,segments=[dict(prompt='The person in <Picture 1> waves.',frames=56),dict(prompt='The person in <Picture 2> turns.',frames=56)],seed=42)
 def tearDown(self):self.data.stop();self.tmp.cleanup()
 def test_bounds_and_tags(self):
  self.assertEqual(a.parameters(self.request)['frames'],112)
  bad=[dict(width=1024),dict(fps=30),dict(seed=-1),dict(steps=30),dict(refine=True),dict(references=[]),dict(references=[self.refs[0]]*2),dict(references=[{'kind':'asset','id':'../x'}]),dict(segments=[dict(prompt='no tags',frames=56)]),dict(segments=[dict(prompt='<Picture 3>',frames=56)]),dict(segments=[dict(prompt='<Picture 1> <Video 1>',frames=56)]),dict(segments=[dict(prompt='<Picture 1>',frames=57)]),dict(segments=[dict(prompt='<Picture 1>',frames=124)]*3)]
  for extra in bad:
   with self.subTest(extra=extra),self.assertRaises(ValueError):a.parameters({**self.request,**extra})
 def test_studio_requires_canonical_tag_without_rewriting(self):
  for tag in ['<image1>','<picture1>','<picture 1>','<Picture 01>']:
   with self.subTest(tag=tag),self.assertRaisesRegex(ValueError,'valid <Picture'):
    a.parameters({**self.request,'segments':[dict(prompt=tag+' waves.',frames=56)]})
  self.assertEqual(a.parameters({**self.request,'segments':[dict(prompt='<Picture 1> waves.',frames=56)]})['segments'][0]['prompt'],'<Picture 1> waves.')
 def test_pasted_prompt_boundaries_and_internal_whitespace(self):
  body='<Picture 1> waves.\n\nKeep  two spaces.\n  Indented line.'
  raw=' \n\t'+body+'\n\r\n '
  request={**self.request,'segments':[dict(prompt=raw,frames=56)]}
  p=a.parameters(request)
  self.assertEqual(p['segments'][0]['prompt'],body)
  self.assertEqual(request['segments'][0]['prompt'],raw)
  g=d.graph(a,p,['one.png','two.png'],uuid.uuid4().hex)
  self.assertEqual(json.loads(g['12']['inputs']['timeline_data'])['segments'][0]['prompt'],body)
  with self.assertRaisesRegex(ValueError,'enter a prompt'):
   a.parameters({**self.request,'segments':[dict(prompt=' \n\t ',frames=56)]})
 def test_exact_graph_and_prompt(self):
  raw='A <Picture 1> waves. <script>literal text</script>';req={**self.request,'segments':[dict(prompt=raw,frames=39)]};p=a.parameters(req)
  g=d.graph(a,p,['one.png','two.png'],uuid.uuid4().hex);base=a.read_json(d.TEMPLATE)
  for nid in ['1','2','3','4','6','8']:self.assertEqual(g[nid],base[nid])
  timeline=json.loads(g['12']['inputs']['timeline_data']);self.assertEqual(timeline['segments'][0]['prompt'],raw);self.assertEqual(timeline['segments'][0]['refs'][1]['imageFile'],'two.png');self.assertEqual(timeline['totalFrames'],39);self.assertFalse(timeline['output']['continuityEnabled'])
 def test_native_hd_and_original_director_motion_context(self):
  for width,height in d.CANVASES:
   for motion in [False,True]:
    p=a.parameters({**self.request,'width':width,'height':height,'continuity':motion})
    g=d.graph(a,p,['first.png','second.png'],uuid.uuid4().hex);node=g['12']['inputs'];t=json.loads(node['timeline_data'])
    self.assertEqual((node['width'],node['height']),(width,height))
    self.assertEqual((t['output']['width'],t['output']['height']),(width,height))
    self.assertEqual(t['output']['continuityEnabled'],motion)
    self.assertEqual(t['output']['continuityOverlapFrames'],22)
    self.assertEqual(t['output']['continuityMode'],'guide')
    self.assertFalse(t['output']['continuityKeepTail'])
    self.assertFalse(t['segments'][0]['continuityFromPrev'])
    self.assertEqual(t['segments'][1]['continuityFromPrev'],motion)
    self.assertEqual([r['imageFile'] for r in t['segments'][1]['refs']],['first.png','second.png'])
    self.assertEqual(p['frames'],112)
    self.assertEqual(set(g),set(a.read_json(d.TEMPLATE)))
 def test_reject_unsupported_hd_or_motion_configuration(self):
  for extra in [dict(width=1280,height=720),dict(width=1920,height=1080),dict(continuity='true'),dict(continuity=True,segments=[self.request['segments'][0]]),dict(refine=True)]:
   with self.subTest(extra=extra),self.assertRaises(ValueError):a.parameters({**self.request,**extra})
 def test_three_shot_motion_length_matches_installed_phase_alignment(self):
  import ast,logging
  source=Path(r'C:\Users\difen\Documents\ComfyUI\custom_nodes\ComfyUI_MiniMaxH3_Director\director\h3_motion_context.py').read_text(encoding='utf8')
  names={'pixel_frames_for_latent_t','steps_for_frames','_phase_aligned_tail_start'}
  module=ast.parse(source);functions=[n for n in module.body if isinstance(n,ast.FunctionDef) and n.name in names]
  env={'FRAME_PER_TOKEN':(1,4,4,4,4),'log':logging.getLogger('test')}
  exec(compile(ast.Module(body=functions,type_ignores=[]),'<installed H3 phase helpers>','exec'),env)
  for visible in d.FRAMES:
   sample=visible+34
   self.assertEqual(env['_phase_aligned_tail_start'](env['steps_for_frames'](visible),env['steps_for_frames'](22),visible)[2],0)
   self.assertEqual(env['_phase_aligned_tail_start'](env['steps_for_frames'](sample),env['steps_for_frames'](22),22+visible)[2],5)
  request={**self.request,'continuity':True,'segments':[{'prompt':'<Picture 1> walks.','frames':56}]*3}
  p=a.parameters(request);self.assertEqual(p['frames'],163);self.assertEqual(p['requested_frames'],168)
  t=json.loads(d.graph(a,p,['a.png','b.png'],uuid.uuid4().hex)['12']['inputs']['timeline_data']);self.assertEqual(t['totalFrames'],168)
 def test_prepare_hashes_and_binding(self):
  p=a.parameters(self.request);folder=a.job_dir(uuid.uuid4().hex);folder.mkdir(parents=True)
  with patch.object(a,'upload',side_effect=['one.png','two.png']) as upload:g=d.prepare(a,p,folder)
  self.assertEqual(upload.call_count,2);proof=a.read_json(folder/'provenance.json');self.assertEqual(proof['references'][0]['sha256'],p['reference_hashes'][0]);self.assertEqual(proof['references'][1]['tag'],'<Picture 2>')
  Image.new('RGB',(40,70),'blue').save(a.asset_dir(self.refs[0]['id'])/'preview.png')
  with patch.object(a,'upload') as upload,self.assertRaisesRegex(ValueError,'changed'):d.prepare(a,p,folder)
  upload.assert_not_called()
 def test_submit_once_refresh_and_actual_error(self):
  with patch.object(d,'preflight',return_value={'ready':True,'running':0,'queued':0}),patch.object(a.threading,'Thread') as worker:j=a.create_job(self.request)
  with patch.object(a,'upload',side_effect=['one.png','two.png']),patch.object(a,'api',return_value={'prompt_id':'owned','node_errors':{}}) as call:a.prepare(j['id'])
  call.assert_called_once();self.assertEqual(call.call_args.args[0],'/prompt');self.assertEqual(a.job(j['id'])['state'],'queued')
  with patch.object(a.threading,'Thread') as worker:self.assertEqual(a.create_job(self.request)['id'],j['id']);worker.assert_not_called()
  with self.assertRaisesRegex(ValueError,'different references'):a.create_job({**self.request,'seed':43})
  with self.assertRaisesRegex(ValueError,'already active'):a.create_job({**self.request,'request_id':uuid.uuid4().hex})
  with patch.object(a,'api',side_effect=[{'queue_running':[],'queue_pending':[]},{'owned':{'status':{'status_str':'error','messages':[['execution_error',{'exception_message':'CUDA test error'}]]}}}]):a.reconcile(a.job(j['id']))
  self.assertIn('CUDA test error',a.job(j['id'])['error'])
 def test_no_submit_offline_or_busy(self):
  for result in [RuntimeError('offline'),{'ready':True,'running':1,'queued':0}]:
   with patch.object(d,'preflight',side_effect=result if isinstance(result,Exception) else None,return_value=result),patch.object(a.threading,'Thread') as worker,self.assertRaises((ValueError,RuntimeError)):a.create_job(self.request)
   worker.assert_not_called();self.assertEqual(a.jobs(),[])
 def test_terminal_jobs_allow_new_edited_snapshot_and_retry(self):
  with patch.object(d,'preflight',return_value={'ready':True,'running':0,'queued':0}),patch.object(a.threading,'Thread'):
   first=a.create_job(self.request);first['state']='complete';a.save(first)
   edited=copy.deepcopy(self.request);edited['request_id']=uuid.uuid4().hex
   edited['segments'][0]['prompt']='The person in <Picture 1> bows.'
   edited['references']=list(reversed(self.refs))
   second=a.create_job(edited)
   self.assertNotEqual(first['id'],second['id'])
   self.assertEqual(second['parameters']['segments'][0]['prompt'],edited['segments'][0]['prompt'])
   self.assertEqual(second['parameters']['references'],edited['references'])
   self.assertEqual(a.job(first['id'])['parameters']['segments'][0]['prompt'],self.request['segments'][0]['prompt'])
   second['state']='failed';a.save(second)
   retry=a.create_job({**edited,'request_id':uuid.uuid4().hex})
   self.assertNotEqual(retry['id'],second['id'])
   self.assertEqual(retry['parameters'],second['parameters'])
 def test_validated_output_from_savevideo_7(self):
  p=a.parameters(self.request);jid=uuid.uuid4().hex;j=dict(id=jid,request_id=self.request['request_id'],client_id='client',created=1,state='queued',parameters=p,prompt_id='owned');a.save(j)
  h={'status':{'status_str':'success'},'outputs':{'7':{'images':[{'filename':'unrelated.mp4','type':'output'}]}}}
  with patch.object(a,'api',side_effect=[{'queue_running':[],'queue_pending':[]},{'owned':h}]),self.assertRaisesRegex(ValueError,'provenance'):a.reconcile(j)
 def test_success_node_7_downloads_and_checks_existing_fixture(self):
  p=a.parameters(self.request);jid=uuid.uuid4().hex;j=dict(id=jid,request_id=self.request['request_id'],client_id='client',created=1,state='queued',parameters=p,prompt_id='owned');a.save(j)
  h={'status':{'status_str':'success'},'outputs':{'7':{'images':[{'filename':'action_transfer_'+jid+'_00001_.mp4','subfolder':'director_studio','type':'output'}]},'8':{'text':['official R2V report']}}}
  class Response:
   content=(Path(__file__).parent/'action-transfer'/'director-example.mp4').read_bytes()
   def raise_for_status(self):pass
  with patch.object(a,'api',side_effect=[{'queue_running':[],'queue_pending':[]},{'owned':h}]),patch.object(a.SESSION,'get',return_value=Response()):a.reconcile(j)
  self.assertEqual(a.job(jid)['state'],'complete');self.assertEqual(a.probe(a.job_dir(jid)/'result.mp4')['streams'][0]['nb_frames'],'112');self.assertEqual(d.audit(a,jid)['report'],['official R2V report'])
 def test_preflight_requires_installed_nodes_models(self):
  info={}
  for n in a.read_json(d.TEMPLATE).values():info.setdefault(n['class_type'],{'input':{'required':{}}})
  for nid,key in [('1','unet_name'),('2','clip_name'),('3','vae_name'),('4','vae_name')]:
   n=a.read_json(d.TEMPLATE)[nid];info[n['class_type']]['input']['required'].setdefault(key,[[]])[0].append(n['inputs'][key])
  def api(path,**kw):return info if path=='/object_info' else {'queue_running':[],'queue_pending':[]} if path=='/queue' else {'devices':[{'type':'cuda'}]}
  with patch.object(a,'api',side_effect=api):self.assertTrue(d.preflight(a)['ready']);info.pop('MiniMaxH3Director');self.assertIn('MiniMaxH3Director',d.preflight(a)['error'])

if __name__=='__main__':unittest.main()
