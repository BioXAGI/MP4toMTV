import copy,json,sys,types,unittest
from pathlib import Path
from unittest.mock import patch
import mtv_prompt_contract as c
import mtv_planning as p
import test_mtv_studio as base
ROOT=Path(r'C:\Users\difen\MP4MTV')
def story(ids=['char']):
    return dict(cast='One adult resident',setting='Clean kitchen, table on left',initial_state='Holds bowl above reachable table',camera='C1 eye-level medium, fixed, left of axis',action=['Lowers bowl until it touches table','Releases both hands'],end_state='Bowl rests on table; hands withdrawn',continuity='Keep face, outfit, table and left/right geography',reference_bindings=[{'reference_id':i,'role':'identity and approved outfit'} for i in ids],unresolved=[])
def raw():return {'treatment':'A calm homecoming','production_notes':['Mix original song and captions in assembly only.'],'shots':[dict(id='shot-001',lyric_basis='home',reference_ids=['char'],make_frame=True,image_prompt='Image 1: adult holding bowl above table, fixed medium view',prompt='<Picture 1> The adult lowers bowl onto table, releases hands. Fixed camera. Bowl remains still.',storyboard=story())]}
class ContractTests(unittest.TestCase):
    setUp=base.Tests.setUp
    tearDown=base.Tests.tearDown
    def test_actual_request_skill_kg_and_raw_audit(self):
        context={'slots':[{'id':'shot-001','start':0,'end':2}],'skill_context':c.bundle(ROOT),'project_context':c.project_context(ROOT,'Demo'),'references':[{'id':'char','role':'identity','version':'hash','description':'approved face'}]}
        response={'id':'mock-response','status':'completed','usage':{'output_tokens':400},'output':[{'content':[{'type':'output_text','text':json.dumps(raw())}]}]}
        sent=[];audit={};fake=types.SimpleNamespace(ai_keys=lambda:('secret-example',''),api_request=lambda *a,**k:(sent.append(k) or types.SimpleNamespace(status_code=200,json=lambda:response,headers={'x-request-id':'mock-request'})))
        with patch.dict(sys.modules,{'web_bridge':fake}):result,meta=p.semantic_call(context,'mock-model',lambda n,v:audit.update({n:v}))
        request=sent[0]['json'];self.assertEqual(audit['provider-request.json'],request);self.assertEqual(audit['provider-response.json'],raw());self.assertEqual(audit['provider-envelope.json'],response)
        (Path(__file__).parent/'mock-request-audit.json').write_text(json.dumps({'fixture_only':True,'audit':audit},ensure_ascii=False,indent=2),encoding='utf-8')
        self.assertIn(context['skill_context']['sha256'],request['input'][0]['content']);self.assertIn('camera ledger',request['input'][0]['content']);self.assertEqual(json.loads(request['input'][1]['content'])['references'],context['references'])
        fields=request['text']['format']['schema']['properties']['shots']['items']['properties']['storyboard']['required'];self.assertIn('end_state',fields);self.assertIn('action',fields);self.assertNotIn('secret-example',json.dumps(audit));self.assertEqual(meta['usage']['output_tokens'],400)
    def test_missing_empty_and_wrong_binding_rejected(self):
        svc=p.Planning(self.a)
        for field in ['cast','setting','initial_state','camera','action','end_state','continuity','reference_bindings']:
            r=raw();del r['shots'][0]['storyboard'][field]
            with self.subTest(field=field),self.assertRaisesRegex(ValueError,'shot-001'):svc.apply(self.plan,r,self.refs,strict=True)
        r=raw();r['shots'][0]['storyboard']['end_state']=' '
        with self.assertRaisesRegex(ValueError,'end_state'):svc.apply(self.plan,r,self.refs,strict=True)
        r=raw();r['shots'][0]['storyboard']['reference_bindings'][0]['reference_id']='wrong'
        with self.assertRaisesRegex(ValueError,'reference bindings'):svc.apply(self.plan,r,self.refs,strict=True)
    def test_preservation_and_legacy_load(self):
        svc=p.Planning(self.a);before=copy.deepcopy(self.plan);out=svc.apply(self.plan,raw(),self.refs,strict=True);self.assertEqual(self.plan,before)
        out['planning']={'contract_version':c.VERSION};spec=self.m.validate(out);self.assertEqual(spec['shots'][0]['storyboard'],story());self.assertEqual(spec['shots'][0]['prompt'],raw()['shots'][0]['prompt'])
        self.m.validate(before);self.assertNotIn('storyboard',before['shots'][0])
        r=raw();r.pop('production_notes');r['shots'][0].pop('storyboard');self.assertEqual(svc.apply(before,r,self.refs)['shots'][0]['prompt'],r['shots'][0]['prompt'])
    def test_project_scope_and_missing_skill(self):
        a=c.project_context(ROOT,'成都门开');b=c.project_context(ROOT,'Demo');self.assertIn('真人',a['direction']);self.assertIn('三国蜀国',a['scene_directory']);self.assertNotIn('scene_directory',b);self.assertTrue(a['scene_candidates'])
        with self.assertRaisesRegex(ValueError,'skill missing'):c.bundle(self.root)
    def test_worker_real_mock_api_wiring_and_invalid_response_retained(self):
        svc=p.Planning(self.a);folder,inputs,duration=self.m.inputs(self.plan)
        for valid in [True,False]:
            jid=('a' if valid else 'b')*32;r=raw()
            if not valid:del r['shots'][0]['storyboard']['end_state']
            svc.save({'id':jid,'kind':'semantic','folder':folder,'inputs':inputs,'duration':duration,'refs':self.refs,'direction':'home','model':'mock','state':'running','skill_context':c.bundle(ROOT),'project_context':c.project_context(ROOT,'Demo')})
            fake=types.SimpleNamespace(ai_keys=lambda:('secret-example',''),api_request=lambda *a,**k:types.SimpleNamespace(status_code=200,json=lambda:{'status':'completed','output':[{'content':[{'type':'output_text','text':json.dumps(r)}]}]},headers={}))
            with patch.dict(sys.modules,{'web_bridge':fake}),patch.object(p,'provider_status',return_value={'model_available':True}):svc.worker(jid,{**self.plan,'reference_ids':['char']})
            j=svc.load(jid);self.assertEqual(j['state'],'complete' if valid else 'failed');self.assertTrue((svc.folder(jid)/'provider-envelope.json').exists());self.assertTrue((svc.folder(jid)/'provider-response.json').exists());self.assertEqual(self.a.created,[])
            if valid:self.assertEqual(j['result']['shots'][0]['storyboard'],story())
            else:self.assertIn('end_state',j['error']);self.assertIsNone(j.get('result'))
    def test_no_silent_treatment_truncation(self):
        r=raw();r['treatment']='x'*12001
        with self.assertRaisesRegex(ValueError,'not be truncated'):p.Planning(self.a).apply(self.plan,r,self.refs,strict=True)
    def test_production_notes_not_generation_text(self):
        r=raw();r['shots'][0]['prompt']+=' 音轨后续使用原歌曲'
        with self.assertRaisesRegex(ValueError,'production_notes'):p.Planning(self.a).apply(self.plan,r,self.refs,strict=True)
    def test_request_version_dedup_and_no_direction_truncation(self):
        import shutil
        shutil.copytree(ROOT/'.agents/skills/mtv-shot-prompts',self.root/'.agents/skills/mtv-shot-prompts')
        svc=p.Planning(self.a);d={**self.plan,'reference_ids':['char'],'provider_confirmed':True}
        with patch.object(p,'provider_status',return_value={'configured':True,'model':'mock','alignment':{'available':True}}),patch.object(p.threading.Thread,'start'):
            first=svc.start(d,'semantic');again=svc.start(d,'semantic');self.assertEqual(first['id'],again['id'])
            skill=self.root/'.agents/skills/mtv-shot-prompts/SKILL.md';skill.write_text(skill.read_text(encoding='utf-8')+'\nUpdated test guidance',encoding='utf-8')
            changed=svc.start(d,'semantic');self.assertNotEqual(first['id'],changed['id']);self.assertEqual(svc.load(first['id'])['skill_context'],first['skill_context'])
            with self.assertRaisesRegex(ValueError,'not be truncated'):svc.start({**d,'direction':'x'*6001},'semantic')
if __name__=='__main__':unittest.main()
