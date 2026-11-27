import copy,json,unittest
from unittest.mock import patch
from test_mtv_studio import Tests as Base
import mtv_studio as m
import mtv_timing as t
class TimingTests(Base):
    def fixture(self):
        j=self.m.start(self.plan);j['captions']=self.m.captions(j);j['state']='timing_review';self.m.save(j);return j
    def body(self,j,cues=None):return {'id':j['id'],'revision':j.get('timing_revision',0),'caption_sha256':j['captions']['sha256'],'cues':cues or [[123,1789,'中文歌词\n第二行']]}
    def test_independent_session_preserves_source_and_cannot_render(self):
        data={'folder':'Demo','audio':'song.wav','lyrics':'lyrics.srt'};src=self.root/'input/Demo/lyrics.srt';before=self.a.digest(src)
        j=t.create(self.m,data);self.assertTrue(j['timing_only']);self.assertEqual(j['shots'],[])
        d=t.save(self.m,self.body(j));self.assertEqual(d['revision'],1);self.assertEqual(self.a.digest(src),before)
        for action in ['resume','approve_timing','retry']:
            with self.assertRaisesRegex(ValueError,'cannot start'):self.m.control(j['id'],action)
        self.assertEqual(self.a.created,[])
    def test_roundtrip_no_gpu_preserve(self):
        j=self.fixture();before=copy.deepcopy(j);original=self.a.digest(j['captions']['path'])
        with patch.object(self.m,'launch',side_effect=AssertionError('no launch')):d=t.save(self.m,self.body(j))
        now=self.m.load(j['id']);self.assertEqual(d['revision'],1);self.assertEqual(now['spec'],before['spec']);self.assertEqual(now['shots'],before['shots']);self.assertEqual(now['state'],'timing_review');self.assertIsNone(now['timing_approved']);self.assertEqual(self.a.digest(j['captions']['path']),original);self.assertEqual(t.read_srt(d['srt']),d['cues']);self.assertEqual(t.get(self.m,j['id'])['revision'],1);self.assertEqual(self.a.created,[])
    def test_invalid_bounds_order_and_overlap_warning(self):
        for cues in [[[-1,1,'x']],[[0,0,'x']],[[0,2001,'x']],[[900,1100,'a'],[500,800,'b']],[[0,100,'']]]:
            with self.assertRaises(ValueError):t.validate(cues,2)
        cues=[[0,1000,'甲'],[500,1500,'乙']];out,w=t.validate(cues,2);self.assertEqual(out,cues);self.assertEqual(len(w),1)
        j=self.fixture();d=t.save(self.m,self.body(j,cues));self.assertEqual(d['cues'],cues);self.assertTrue(d['warnings'])
    def test_conflict_and_locked(self):
        j=self.fixture();t.save(self.m,self.body(j))
        with self.assertRaisesRegex(ValueError,'Version conflict'):t.save(self.m,self.body(j))
        now=self.m.load(j['id']);now['state']='running';self.m.save(now)
        with self.assertRaisesRegex(ValueError,'locked'):t.save(self.m,self.body(now))
    def test_unicode_ms_and_bad_srt(self):
        cues=[[123,1876,'城门开，\n你好🌅']];self.assertEqual(t.read_srt('\ufeff'+t.srt(cues).replace('\n','\r\n')),cues)
        for value in ['bad','1\n00:61:00,000 --> 00:62:00,000\ntext','1\n00:00:00 --> 00:00:01\ntext']:
            with self.assertRaises(ValueError):t.read_srt(value)
    def test_api_dispatch_save_import_get(self):
        j=self.fixture()
        class H:
            def send_json(self,d):self.result=d
        h=H();m.dispatch(h,self.a,'/api/mtv/timing-import',data={'id':j['id'],'srt':'1\n00:00:00,123 --> 00:00:01,876\n测试'});self.assertEqual(h.result['cues'][0][0],123)
        m.dispatch(h,self.a,'/api/mtv/timing-save',data=self.body(j,h.result['cues']));self.assertEqual(h.result['revision'],1)
        m.dispatch(h,self.a,'/api/mtv/timing',query='id='+j['id']);self.assertEqual(h.result['cues'][0][2],'测试')
    def test_completed_children_and_output_invalidated_only(self):
        j=self.fixture();child=self.a.create_job({'pipeline':'director_r2v','request_id':'test'});j['shots'][0]['video']={'job_id':child['id'],'state':'complete'};j['shots'][0]['state']='complete';j.update(state='complete',output='saved-master',qa={'ok':True});self.m.save(j)
        t.save(self.m,self.body(j));now=self.m.load(j['id']);self.assertEqual(now['shots'],j['shots']);self.assertIsNone(now['output']);self.assertEqual(now['superseded_outputs'][0]['output'],'saved-master')
if __name__=='__main__':unittest.main()
