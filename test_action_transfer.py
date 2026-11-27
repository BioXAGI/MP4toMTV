"""Isolated tests: mocked ComfyUI only; never queue a real generation."""
import importlib.util, json, tempfile, threading, unittest, uuid, sys
from pathlib import Path
from unittest.mock import patch
import requests

sys.path.insert(0,str(Path(__file__).resolve().parent))
import action_transfer as a

class ActionTransferTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.root=Path(self.tmp.name)
        self.data_patch=patch.object(a,'DATA',self.root); self.data_patch.start()
        self.video=uuid.uuid4().hex; self.image=uuid.uuid4().hex
        a.write_json(a.asset_dir(self.video)/'asset.json',{'id':self.video,'kind':'video','duration':18})
        a.write_json(a.asset_dir(self.image)/'asset.json',{'id':self.image,'kind':'image'})
        self.d=dict(request_id=uuid.uuid4().hex,video=self.video,image=self.image,start=0,frames=124,steps=20,seed=42,mode='human',prompt='Use <Picture 1> for identity and <Video 1> for movement.')
    def tearDown(self): self.data_patch.stop();self.tmp.cleanup()
    def make_job(self,**extra):
        j=dict(id=uuid.uuid4().hex,request_id=self.d['request_id'],client_id=uuid.uuid4().hex,created=1,state='queued',parameters=a.parameters(self.d),prompt_id='owned-comfy-id',error=None)
        j.update(extra);a.save(j);return j
    def test_defaults_and_segment_end(self):
        self.assertEqual(a.parameters(self.d)['frames'],124)
        self.assertEqual(a.parameters(self.d)['ref_image_size'],'max')
        for k,v in [('start',15),('start',float('nan')),('frames',125),('steps',99),('mode','unknown'),('seed',-1)]:
            with self.subTest(k=k,v=v),self.assertRaises(ValueError):a.parameters({**self.d,k:v})
    def test_wrong_media_roles(self):
        with self.assertRaises(ValueError):a.parameters({**self.d,'image':self.video})
    def test_no_arbitrary_paths(self):
        for path in ['../secret','https://example.com/x.mp4',r'\\server\share\x.mp4',r'C:\x.mp4:secret']:
            with self.subTest(path=path),self.assertRaises(ValueError):a.local_source(path,'video')
        with self.assertRaises(ValueError):a.asset_dir('../x')
    def test_graph_only_changes_validated_inputs(self):
        p=a.parameters(self.d);jid=uuid.uuid4().hex;g=a.build_graph(p,'im.png','v.mp4',jid);base=a.read_json(a.TEMPLATE)
        self.assertEqual(g['9']['inputs']['length'],124)
        self.assertEqual(g['4']['inputs']['image'],'im.png')
        for nid in ['1','2','3','6','10','12','14','15','16']:self.assertEqual(g[nid],base[nid])
        self.assertEqual(g['9']['inputs']['ref_image_size'],'max')
    def test_reference_detail_validation_and_actual_graph(self):
        for detail in ['max','match']:
            p=a.parameters({**self.d,'ref_image_size':detail})
            self.assertEqual(a.build_graph(p,'im.png','v.mp4',uuid.uuid4().hex)['9']['inputs']['ref_image_size'],detail)
        with self.assertRaises(ValueError):a.parameters({**self.d,'ref_image_size':'unknown'})
    def test_changed_references_cannot_reuse_old_request(self):
        self.make_job(state='complete')
        new_image=uuid.uuid4().hex
        a.write_json(a.asset_dir(new_image)/'asset.json',{'id':new_image,'kind':'image'})
        with self.assertRaisesRegex(ValueError,'different references'):
            a.create_job({**self.d,'image':new_image})
    def test_duplicate_request_and_different_request_do_not_spawn(self):
        j=self.make_job()
        with patch.object(a.threading,'Thread') as worker:
            self.assertEqual(a.create_job(self.d)['id'],j['id'])
            self.assertEqual(a.create_job({**self.d,'request_id':uuid.uuid4().hex})['id'],j['id'])
            worker.assert_not_called()
    def test_disconnected_preflight_makes_no_job(self):
        with patch.object(a,'preflight',side_effect=requests.ConnectionError('ComfyUI offline')):
            with self.assertRaises(requests.ConnectionError):a.create_job(self.d)
        self.assertEqual(a.jobs(),[])
    def test_cancel_uses_only_atomic_owned_endpoint(self):
        j=self.make_job()
        with patch.object(a,'api',return_value={'cancelled':True}) as call:
            self.assertEqual(a.cancel(j['id'])['state'],'cancelling')
            call.assert_called_once_with('/api/jobs/owned-comfy-id/cancel',{})
    def test_cancel_has_no_global_fallback(self):
        j=self.make_job()
        with patch.object(a,'api',side_effect=RuntimeError('404 unavailable')) as call:
            with self.assertRaises(RuntimeError):a.cancel(j['id'])
            self.assertEqual(call.call_count,1)
    def test_cancel_before_submission(self):
        j=self.make_job(state='preparing',prompt_id=None)
        with patch.object(a,'api') as call:
            self.assertEqual(a.cancel(j['id'])['state'],'cancelled');call.assert_not_called()
    def test_uncertain_cancel_refuses(self):
        j=self.make_job(state='uncertain',prompt_id=None)
        with patch.object(a,'api') as call:
            with self.assertRaises(ValueError):a.cancel(j['id'])
            call.assert_not_called()
    def test_actual_execution_error_retained(self):
        j=self.make_job();h={'owned-comfy-id':{'status':{'status_str':'error','messages':[['execution_error',{'exception_message':'CUDA out of memory'}]]}}}
        with patch.object(a,'api',side_effect=[{'queue_running':[],'queue_pending':[]},h]):a.reconcile(j)
        saved=a.job(j['id']);self.assertEqual(saved['state'],'failed');self.assertIn('CUDA out of memory',saved['error'])
    def test_unrelated_queue_not_adopted(self):
        j=self.make_job(state='uncertain',prompt_id=None)
        with patch.object(a,'api',side_effect=[{'queue_running':[[1,'other',{}, {'client_id':'unrelated'}]],'queue_pending':[]},{}]):a.reconcile(j)
        self.assertIsNone(a.job(j['id'])['prompt_id'])
    def test_ambiguous_submission_reconciles_by_client(self):
        j=self.make_job(state='uncertain',prompt_id=None)
        q={'queue_running':[[1,'recovered',{}, {'client_id':j['client_id']}]],'queue_pending':[]}
        with patch.object(a,'api',side_effect=[q,{},{}]):a.reconcile(j)
        self.assertEqual(a.job(j['id'])['prompt_id'],'recovered')
    def test_output_provenance_rejects_unrelated_video(self):
        j=self.make_job();h={'owned-comfy-id':{'status':{'status_str':'success'},'outputs':{'17':{'images':[{'filename':'other.mp4','type':'output'}]}}}}
        with patch.object(a,'api',side_effect=[{'queue_running':[],'queue_pending':[]},h]):
            with self.assertRaisesRegex(ValueError,'provenance'):a.reconcile(j)
    def test_persisted_job_survives_re_read(self):
        j=self.make_job();a.change(j['id'],progress={'value':5,'max':20})
        self.assertEqual(a.jobs()[0]['progress'],{'value':5,'max':20})
    def test_new_progress_state_and_node_transition(self):
        j=self.make_job(state='running')
        event={'type':'progress_state','data':{'prompt_id':j['prompt_id'],'nodes':{'9':{'state':'finished','value':1,'max':1},'14':{'state':'running','value':7,'max':20}}}}
        a.record_progress(j['id'],event)
        self.assertEqual(a.job(j['id'])['message'],'Sampling 7 / 20')
        self.assertEqual(a.job(j['id'])['progress'],{'value':7,'max':20})
        a.record_progress(j['id'],{'type':'executing','data':{'prompt_id':j['prompt_id'],'node':'15'}})
        self.assertIsNone(a.job(j['id'])['progress']);self.assertEqual(a.job(j['id'])['message'],'Executing VAEDecodeTiled')
    def test_progress_cannot_modify_unrelated_or_completed_job(self):
        j=self.make_job(state='complete');event={'type':'progress','data':{'prompt_id':j['prompt_id'],'node':'14','value':9,'max':20}}
        a.record_progress(j['id'],event);self.assertNotIn('progress',a.job(j['id']))
        a.change(j['id'],state='running');event['data']['prompt_id']='unrelated';a.record_progress(j['id'],event);self.assertNotIn('progress',a.job(j['id']))
    def test_http_origin_guard_and_output_ranges(self):
        server=a.LocalServer(('127.0.0.1',0),a.Handler)
        port=server.server_address[1]
        j=self.make_job(state='complete');(a.job_dir(j['id'])/'result.mp4').write_bytes(b'0123456789')
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        s=requests.Session();s.trust_env=False
        try:
            with patch.object(a,'PORT',port):
                base=f'http://127.0.0.1:{port}'
                self.assertEqual(s.get(base+'/api/state').status_code,200)
                self.assertEqual(s.get(base+'/api/state',headers={'Origin':'https://evil.example'}).status_code,400)
                self.assertEqual(s.post(base+'/api/run',json=self.d).status_code,400)
                self.assertEqual(s.get(base+'/media/../../secret/preview').status_code,404)
                r=s.get(base+'/result/'+j['id']+'/video',headers={'Range':'bytes=2-5'})
                self.assertEqual((r.status_code,r.content),(206,b'2345'))
                self.assertEqual(r.headers['Content-Range'],'bytes 2-5/10')
                self.assertEqual(s.get(base+'/result/'+j['id']+'/video',headers={'Range':'bytes=99-100'}).status_code,416)
        finally:server.shutdown();server.server_close();thread.join()
    def test_success_download_decode_and_durable_output(self):
        j=self.make_job();fixture=self.root/'fixture.mp4'
        # Tiny CPU-only encoding fixture; no model or ComfyUI request.
        a.command(['ffmpeg','-v','error','-f','lavfi','-i','color=c=blue:s=512x288:r=24','-frames:v','124','-c:v','libx264','-pix_fmt','yuv420p',fixture])
        h={'owned-comfy-id':{'status':{'status_str':'success'},'outputs':{'17':{'images':[{'filename':'action_transfer_'+j['id']+'_00001_.mp4','subfolder':'video','type':'output'}]}}}}
        response=requests.Response();response.status_code=200;response._content=fixture.read_bytes()
        with patch.object(a,'api',side_effect=[{'queue_running':[],'queue_pending':[]},h]),patch.object(a.SESSION,'get',return_value=response):a.reconcile(j)
        result=a.job(j['id']);self.assertEqual(result['state'],'complete');self.assertTrue(Path(result['output']).exists());self.assertEqual(result['output_sha256'],a.digest(fixture))
    def test_fit_final_square_pixels_after_rounding(self):
        output=self.root/'fit.mp4'
        a.command(['ffmpeg','-v','error','-f','lavfi','-i','color=c=blue:s=910x512:r=24','-vf',a.fit_filter(512,288,pad=True),'-frames:v','1','-c:v','libx264','-pix_fmt','yuv420p',output])
        stream=a.probe(output)['streams'][0]
        self.assertEqual(stream['sample_aspect_ratio'],'1:1');self.assertEqual(stream['display_aspect_ratio'],'16:9')
    def test_anamorphic_reference_is_fitted_without_stretch(self):
        output=self.root/'anamorphic.png'
        a.command(['ffmpeg','-v','error','-f','lavfi','-i','color=c=blue:s=720x576:r=24','-vf','setsar=16/15,'+a.fit_filter(512,288,pad=True),'-frames:v','1',output])
        with a.Image.open(output) as image:
            blue=image.convert('RGB').getchannel('B').point(lambda x:255 if x>100 else 0)
            # 720x576 at 16:15 SAR is 4:3: fit to 384x288, pad 64px on each side.
            self.assertEqual(blue.getbbox(),(64,0,448,288))

if __name__=='__main__':unittest.main(verbosity=2)
