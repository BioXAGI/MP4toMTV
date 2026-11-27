import copy,json,unittest
from pathlib import Path
from unittest.mock import patch
import test_mtv_studio as base
import mtv_saved as saved
from mtv_planning import Planning

class SavedTests(unittest.TestCase):
 setUp=base.Tests.setUp
 tearDown=base.Tests.tearDown
 def fixture(self):
  live=Path(r"C:\Users\difen\MP4MTV")
  original=json.loads((live/'work/mtv-planning/7835770c9c84422cb9ff634bf18a7c92/planning.json').read_text(encoding='utf-8'))
  d=original['result'];d.update(folder='Demo',audio='song.wav',lyrics='lyrics.srt',source_inputs=self.plan['source_inputs'],reference_versions=self.plan['reference_versions'])
  for shot in d['shots']:shot['reference_ids']=['char']
  self.a.probe=lambda path:{'format':{'duration':'172.8'},'streams':[{'codec_type':'audio'}]}
  session=json.loads((live/'work/song-timing/9dfeb6d1466a4bc8ac410b1bb259c697/session.json').read_text(encoding='utf-8'))
  (self.root/'input/Demo/corrected.srt').write_bytes(Path(session['outputs'][-1]['path']).read_bytes())
  original['result']=d;Planning(self.a).save(original)
  return original,{'id':original['id'],'mode':'current','folder':'Demo','audio':'song.wav','lyrics':'corrected.srt'}
 def test_chengdu_38_corrected_srt_preserves_prompts_slots_and_original(self):
  old,request=self.fixture();before=copy.deepcopy(Planning(self.a).load(old['id']))
  with patch.object(saved.Planning,'start',side_effect=AssertionError('No worker')),patch.object(type(self.m),'start',side_effect=AssertionError('No production')),patch.object(type(self.m),'control',side_effect=AssertionError('No approval')):
   result=saved.reuse(self.a,request)
  d=result['result'];self.assertEqual(len(d['shots']),38)
  for oldshot,new in zip(old['result']['shots'],d['shots']):
   for key in ['prompt','image_prompt','start','end','frames','reference_ids']:self.assertEqual(oldshot[key],new[key])
  self.assertEqual(d['source_inputs']['lyrics']['sha256'],self.a.digest(self.root/'input/Demo/corrected.srt'))
  self.assertNotEqual(d['shots'][3]['lyric_basis'],old['result']['shots'][3]['lyric_basis'])
  self.assertEqual(Planning(self.a).load(old['id']),before)
  self.assertEqual(Planning(self.a).load(result['id']),result)
  self.assertTrue(d['planning']['timing_story_review_required']);self.assertNotIn('timing_approved',result);self.assertEqual(self.a.created,[])
  self.assertEqual(saved.listing(self.a)[0]['shots'],38)
 def test_duration_mismatch_no_new_version(self):
  old,request=self.fixture();self.a.probe=lambda p:{'format':{'duration':'170'},'streams':[{'codec_type':'audio'}]}
  with self.assertRaisesRegex(ValueError,'170.000'):saved.reuse(self.a,request)
  self.assertEqual(len(saved.listing(self.a)),1)
 def test_missing_reference_and_invalid_slot_rejected(self):
  old,request=self.fixture();self.refs[0]['available']=False
  with self.assertRaises(ValueError):saved.reuse(self.a,request)
  self.refs[0]['available']=True;old['result']['shots'][2]['start']+=1;Planning(self.a).save(old)
  with self.assertRaisesRegex(ValueError,'consecutively'):saved.reuse(self.a,request)
 def test_original_mode_and_bad_id(self):
  old,request=self.fixture();r=saved.reuse(self.a,{'id':old['id'],'mode':'original'});self.assertEqual(r['result']['lyrics'],'lyrics.srt')
  with self.assertRaises(ValueError):saved.reuse(self.a,{'id':'../bad','mode':'original'})
if __name__=='__main__':unittest.main()
