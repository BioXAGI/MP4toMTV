import copy,json,math,types,sys
from pathlib import Path
from unittest.mock import patch
import test_mtv_studio as base
import unittest
import mtv_studio as m
import mtv_planning as p

class PlanningTests(unittest.TestCase):
    def setUp(self):
        base.Tests.setUp(self)
        import shutil
        shutil.copytree(Path(r'C:\Users\difen\MP4MTV\.agents\skills\mtv-shot-prompts'),self.root/'.agents/skills/mtv-shot-prompts')
    tearDown=base.Tests.tearDown
    def test_full_song_timeline_arithmetic_and_lyric_boundaries(self):
        for duration in [0.11,2,124/24,180.123,359.999,1800]:
            cues=[(i*4000,min((i+1)*4000,round(duration*1000)),str(i)) for i in range(math.ceil(duration/4))]
            slots=p.timed_slots(duration,cues)
            self.assertEqual(slots[0][0],0);self.assertAlmostEqual(slots[-1][1],duration)
            self.assertEqual(sum(round(b*24)-round(a*24) for a,b in slots),round(duration*24))
            for i,(a,b) in enumerate(slots):
                self.assertGreater(b,a);self.assertLessEqual(b-a,124/24+1e-6)
                if i:self.assertEqual(slots[i-1][1],a)
        self.assertEqual(p.timed_slots(12,[(0,4000,'a'),(4000,8000,'b'),(8000,12000,'c')]),[(0,4),(4,8),(8,12)])
    def test_image2_version_and_latest_edits(self):
        second=self.root/'second.png';second.write_bytes(b'second');self.refs.append({**self.refs[0],'id':'scene','path':str(second),'version':self.a.digest(second),'name':'Scene'})
        draft=self.m.plan({'folder':'Demo','audio':'song.wav','lyrics':'lyrics.srt','reference_ids':['char','scene']})
        second.write_bytes(b'changed second');self.refs[1]['version']=self.a.digest(second)
        with self.assertRaisesRegex(ValueError,'version changed'):self.m.validate(draft)
        draft=self.m.plan({'folder':'Demo','audio':'song.wav','lyrics':'lyrics.srt','reference_ids':['char','scene']});draft['shots'][0]['prompt']='<Picture 1> latest motion';draft['shots'][0]['image_prompt']='latest image2 binding'
        spec=self.m.validate(draft);self.assertEqual(spec['shots'][0]['image_prompt'],'latest image2 binding');self.assertEqual(spec['references'][1]['version'],self.a.digest(second))
    def test_semantic_context_grounded_and_import_rejects_unselected(self):
        service=p.Planning(self.a);folder,inputs,duration=self.m.inputs(self.plan);j={'id':'f'*32,'folder':folder,'inputs':inputs,'duration':duration,'refs':self.refs,'direction':'quiet memory'}
        context=service.context(self.plan,j);self.assertIn('测试歌词',context['lyrics']);self.assertEqual(context['references'][0]['id'],'char');self.assertEqual(context['slots'][0]['overlapping_lyrics'],['测试歌词']);self.assertIn('supplied SRT',context['timing_basis'])
        raw={'treatment':'lyric-linked memory','shots':[{k:v for k,v in self.plan['shots'][0].items() if k in ['id','lyric_basis','reference_ids','make_frame','image_prompt','prompt']}]}
        result=service.apply(self.plan,raw,self.refs);self.assertEqual(result['treatment'],'lyric-linked memory')
        raw['shots'][0]['reference_ids']=['unselected']
        with self.assertRaisesRegex(ValueError,'unselected'):service.apply(self.plan,raw,self.refs)
    def test_semantic_consent_missing_prevents_worker_and_provider(self):
        with patch.object(p,'provider_status',return_value={'configured':True,'model':'test','alignment':{'available':True}}),patch.object(p,'semantic_call') as call:
            with self.assertRaisesRegex(ValueError,'Confirm'):p.Planning(self.a).start({**self.plan,'reference_ids':['char']},'semantic')
            call.assert_not_called()
    def test_model_unavailable_is_explicit(self):
        fake=types.SimpleNamespace(ai_keys=lambda:('secret-not-printed',''),api_request=lambda *a,**k:types.SimpleNamespace(status_code=404))
        with patch.dict(sys.modules,{'web_bridge':fake}):status=p.provider_status(self.root,True)
        self.assertFalse(status['model_available']);self.assertIn('404',status['error']);self.assertNotIn('secret-not-printed',json.dumps(status))
    def test_planning_metadata_does_not_duplicate_identical_production(self):
        one=self.m.start(self.plan);draft=copy.deepcopy(self.plan);draft['planning']={'kind':'semantic','provenance':{'response_id':'new'}}
        two=self.m.start(draft);self.assertEqual(one['id'],two['id']);self.assertEqual(len(self.m.listing()),1)
    def test_rough_lyric_fallback_stops_before_gpu(self):
        j=self.m.start(self.plan);ass=self.root/'review.ass';ass.write_text('captions')
        timing={'path':str(ass),'sha256':self.a.digest(ass),'review_required':True,'basis':'proportional fallback','cue_rows':[[0,2000,'测试']]}
        with patch.object(self.m,'captions',return_value=timing):self.m.worker(j['id'])
        paused=self.m.load(j['id']);self.assertEqual(paused['state'],'timing_review');self.assertEqual(self.a.created,[])
        approved=self.m.control(j['id'],'approve_timing');self.assertEqual(approved['timing_approved'],timing['sha256'])
    def test_overlapping_lyrics_rejected(self):
        path=self.root/'input/Demo/lyrics.srt';path.write_text('1\n00:00:00,000 --> 00:00:01,500\nfirst\n\n2\n00:00:01,000 --> 00:00:02,000\nsecond\n')
        self.plan.pop('source_inputs');j=self.m.start(self.plan)
        with self.assertRaisesRegex(ValueError,'overlapping'):self.m.captions(j)
    def test_stale_recording_analysis_rejected(self):
        service=p.Planning(self.a);id='b'*32;service.save({'id':id,'kind':'lyrics','state':'complete','inputs':{'old':'recording'}})
        with patch.object(p,'provider_status',return_value={'configured':True,'model':'test','alignment':{'available':True}}):
            with self.assertRaisesRegex(ValueError,'stale'):service.start({**self.plan,'timing_id':id},'lyrics')
    def test_full_frame_padding_preserves_source_corners(self):
        from PIL import Image
        import frame_tools
        src=self.root/'full-frame.png';im=Image.new('RGB',(100,50),'blue');im.putpixel((0,0),(255,0,0));im.putpixel((99,49),(0,255,0));im.save(src);before=self.a.digest(src)
        folder=self.root/('c'*32);folder.mkdir();self.a.upload=lambda path,name:name;params={'pipeline':'frame_edit','references':[{'kind':'asset','id':'d'*32}],'width':512,'height':288}
        with patch.object(frame_tools,'source',return_value=(src,{})),patch.object(frame_tools,'template',return_value=src),patch.object(frame_tools,'graph',return_value={}):frame_tools.prepare(self.a,params,folder)
        out=Image.open(folder/'reference-1.png');self.assertEqual(out.size,(512,288));self.assertEqual(out.getpixel((250,0)),(0,0,0));self.assertGreater(out.getpixel((0,16))[0],150);self.assertGreater(out.getpixel((511,271))[1],150);self.assertEqual(self.a.digest(src),before)
    def test_semantic_worker_persists_real_provider_contract_without_rewriting(self):
        service=p.Planning(self.a);id='e'*32;folder,inputs,duration=self.m.inputs(self.plan)
        service.save({'id':id,'kind':'semantic','folder':folder,'inputs':inputs,'duration':duration,'refs':self.refs,'direction':'quiet memory','model':'test','state':'running'})
        raw={'treatment':'A memory grounded in the song','shots':[{'id':'shot-001','reference_ids':['char'],'image_prompt':'Exact model image prompt','prompt':'<Picture 1> Exact model action','make_frame':True,'lyric_basis':'测试歌词'}]}
        from test_prompt_contract import story
        raw['production_notes']=[];raw['shots'][0]['storyboard']=story();raw['shots'][0]['image_prompt']='Image 1: Exact model image prompt'
        with patch.object(p,'provider_status',return_value={'model_available':True}),patch.object(p,'semantic_call',return_value=(raw,{'model':'test','response_id':'mock'})) as call:service.worker(id,{**self.plan,'reference_ids':['char']})
        result=service.load(id);self.assertEqual(result['state'],'complete');self.assertEqual(result['result']['shots'][0]['prompt'],'<Picture 1> Exact model action');self.assertIn('测试歌词',call.call_args.args[0]['lyrics']);self.assertEqual(result['result']['planning']['kind'],'semantic');self.assertEqual(self.a.created,[])
