"""CPU-only tests; never contact a GPU or submit a prompt."""
import copy, json, tempfile, unittest, uuid
from pathlib import Path
from unittest.mock import patch
from PIL import Image
import action_transfer as a
import martial_arts as m

class MartialTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.patches=[patch.object(a,'DATA',self.root),patch.object(m,'LORA_ROOTS',[self.root/'loras'])]
        for p in self.patches:p.start()
        self.i=uuid.uuid4().hex;a.write_json(a.asset_dir(self.i)/'asset.json',{'id':self.i,'kind':'image','name':'user.png'})
        Image.new('RGB',(100,200),'red').save(a.asset_dir(self.i)/'preview.png')
        self.d=dict(pipeline='martial',request_id=uuid.uuid4().hex,image=self.i,prompt='Keep the red robe and high tied hair; perform controlled punches.',preset='wushu_v5')
        self.info=json.loads(Path('action-transfer/martial-review/object-info.json').read_text())
    def tearDown(self):
        for p in self.patches:p.stop()
        self.tmp.cleanup()
    def test_prompt_roles_and_triggers(self):
        for key,trigger in [('wushu_v5','wushu_action'),('kungfu_4500','kungfu combat')]:
            p=a.parameters({**self.d,'preset':key,'people':'two'})
            self.assertTrue(p['full_prompt'].startswith(trigger+', Exactly two'))
            self.assertIn(self.d['prompt'],p['full_prompt']);self.assertNotIn('<Picture',p['full_prompt'])
    def test_validation_rejects_crossbase_and_motion(self):
        for k,v in [('preset','ref2va'),('video','anything'),('people','three'),('strength',float('nan')),('strength',0),('frames',90),('prompt','short'),('seed',-1)]:
            with self.subTest(k=k),self.assertRaises(ValueError):a.parameters({**self.d,k:v})
    def test_graph_uses_fl2va_and_model_lora_for_both_consumers(self):
        p=a.parameters(self.d);g=m.graph(a,p,'actual-user.png','a'*32)
        self.assertEqual(g['1']['inputs']['unet_name'],m.BASE)
        self.assertEqual(g['4']['inputs']['image'],'actual-user.png')
        self.assertEqual(g['9']['inputs']['first_frame'],['4',0])
        self.assertEqual(g['9']['inputs']['prompt'],p['full_prompt'])
        self.assertEqual(g['18']['inputs']['strength_model'],.5)
        for n in ['10','13']:self.assertEqual(g[n]['inputs']['model'],['18',0])
        self.assertFalse(any(n['class_type'] in ['LoadVideo','MiniMaxH3ReferenceToVideo'] for n in g.values()))
        for n in g.values():self.assertIn(n['class_type'],self.info)
        # Verify each ordinary link output type against the installed API schema.
        for n in g.values():
            inputs=self.info[n['class_type']]['input']; specs={**inputs.get('required',{}),**inputs.get('optional',{})}
            for key,value in n['inputs'].items():
                if isinstance(value,list):
                    self.assertEqual(self.info[g[value[0]]['class_type']]['output'][value[1]],specs[key][0])
    def responses(self,path,**kwargs):
        return {'/object_info':self.info,'/system_stats':{'devices':[{'type':'cuda'}]},'/queue':{'queue_running':[],'queue_pending':[]}}[path]
    def test_missing_adapter_disabled_and_no_job(self):
        with patch.object(a,'api',side_effect=self.responses):
            status=m.preflight(a,'wushu_v5');self.assertFalse(status['ready']);self.assertIn(m.PRESETS['wushu_v5']['file'],status['error'])
            with self.assertRaisesRegex(ValueError,'Missing installed model'):a.create_job(self.d)
        self.assertEqual(a.jobs(),[])
    def test_wrong_adapter_bytes_fail_even_if_filename_listed(self):
        name=m.PRESETS['wushu_v5']['file'];self.root.joinpath('loras').mkdir();self.root.joinpath('loras',name).write_bytes(b'wrong')
        self.info['LoraLoaderModelOnly']['input']['required']['lora_name'][0].append(name)
        with patch.object(a,'api',side_effect=self.responses):self.assertIn('bytes do not match',m.preflight(a,'wushu_v5')['error'])
    def test_offline_fails_without_job(self):
        with patch.object(a,'api',side_effect=ConnectionError('offline')):
            with self.assertRaises(ConnectionError):a.create_job(self.d)
        self.assertEqual(a.jobs(),[])
    def test_padding_no_stretch_and_provenance(self):
        p=a.parameters(self.d);folder=self.root/'jobs'/('b'*32);folder.mkdir(parents=True)
        with patch.object(a,'upload',return_value='uploaded.png') as upload:
            g=m.prepare(a,p,folder);self.assertEqual(upload.call_count,1)
        with Image.open(folder/'appearance.png') as im:
            self.assertEqual(im.size,(512,288));self.assertEqual(im.getpixel((0,144)),(0,0,0));self.assertEqual(im.getpixel((256,144)),(255,0,0))
        self.assertEqual(a.read_json(folder/'provenance.json')['parameters']['prompt'],self.d['prompt'])
    def test_duplicate_and_changed_request(self):
        j=dict(id='c'*32,request_id=self.d['request_id'],parameters=a.parameters(self.d),state='complete',created=1);a.save(j)
        with patch.object(a.threading,'Thread') as worker:
            self.assertEqual(a.create_job(self.d)['id'],j['id']);worker.assert_not_called()
            with self.assertRaisesRegex(ValueError,'different references'):a.create_job({**self.d,'preset':'kungfu_4500'})
    def test_progress_label_uses_submitted_martial_graph(self):
        jid='f'*32;p=a.parameters(self.d)
        a.save(dict(id=jid,request_id=self.d['request_id'],parameters=p,state='running',created=1,prompt_id='pilot'))
        a.write_json(a.job_dir(jid)/'workflow-api.json',m.graph(a,p,'im.png',jid))
        a.record_progress(jid,{'type':'executing','data':{'prompt_id':'pilot','node':'9'}})
        self.assertEqual(a.job(jid)['message'],'Executing MiniMaxH3ImageToVideo')
    def test_native_resolution_graph_preparation_and_fingerprint(self):
        for w,h in sorted(m.RESOLUTIONS):
            with self.subTest(size=(w,h)):
                p=a.parameters({**self.d,'width':w,'height':h});g=m.graph(a,p,'user.png','a'*32)
                self.assertEqual((p['width'],p['height']),(w,h))
                self.assertEqual((g['9']['inputs']['width'],g['9']['inputs']['height']),(w,h))
                folder=self.root/f'{w}x{h}'/('a'*32);folder.mkdir(parents=True)
                with patch.object(a,'upload',return_value='user.png'):m.prepare(a,p,folder)
                with Image.open(folder/'appearance.png') as im:
                    self.assertEqual(im.size,(w,h));self.assertEqual(im.getpixel((0,h//2)),(0,0,0));self.assertEqual(im.getpixel((w//2,h//2)),(255,0,0))
                self.assertEqual(a.read_json(folder/'provenance.json')['parameters']['width'],w)
                self.assertEqual(g['18']['inputs']['strength_model'],.5)
        old=a.parameters(self.d);a.save(dict(id='1'*32,request_id=self.d['request_id'],parameters=old,state='complete',created=1))
        with self.assertRaisesRegex(ValueError,'different references'):a.create_job({**self.d,'width':1024,'height':576})
    def test_rejects_unsupported_or_misaligned_native_sizes(self):
        for w,h in [(1280,720),(1920,1080),(512,576),(0,0),(1024.5,576),(float('nan'),288)]:
            with self.subTest(size=(w,h)),self.assertRaises(ValueError):a.parameters({**self.d,'width':w,'height':h})
    def test_hd_output_validation_uses_job_dimensions(self):
        import requests
        for actual,passes in [((1024,576),True),((512,288),False)]:
            jid=uuid.uuid4().hex;p=a.parameters({**self.d,'width':1024,'height':576})
            j=dict(id=jid,request_id=uuid.uuid4().hex,parameters=p,state='running',created=1,prompt_id=jid);a.save(j)
            h={jid:{'status':{'status_str':'success'},'outputs':{'17':{'images':[{'filename':'action_transfer_'+jid+'_00001.mp4','type':'output','subfolder':'video'}]}}}}
            response=requests.Response();response.status_code=200;response._content=b'test'
            with patch.object(a,'api',side_effect=[{'queue_running':[],'queue_pending':[]},h]),patch.object(a.SESSION,'get',return_value=response),patch.object(a,'probe',return_value={'streams':[{'codec_type':'video','width':actual[0],'height':actual[1],'nb_frames':'124'}]}),patch.object(a,'command',return_value=''):
                if passes:a.reconcile(j);self.assertEqual(a.job(jid)['state'],'complete')
                else:
                    with self.assertRaisesRegex(ValueError,'dimensions'):a.reconcile(j)
    def test_existing_transfer_job_blocks_martial(self):
        j=dict(id='d'*32,request_id='e'*32,parameters={'mode':'human'},state='running',created=1);a.save(j)
        with patch.object(a.threading,'Thread') as worker:
            self.assertEqual(a.create_job(self.d)['id'],j['id']);worker.assert_not_called()

if __name__=='__main__':unittest.main()
