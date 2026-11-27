import tempfile,unittest
from pathlib import Path
from test_mtv_studio import Fake
from song_timing import Editor
class Tests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.a=Fake(self.root);self.e=Editor(self.a)
  for name in ['TXT TEST','SRT TEST']:
   p=self.root/name;p.mkdir();(p/'song.wav').write_bytes(b'audio')
  (self.root/'TXT TEST/lyrics.txt').write_text('[verse]\n你好🌅\n[unrecognized]\n[chorus 2]\n第二句',encoding='utf8')
  (self.root/'SRT TEST/lyrics.srt').write_text('1\n00:00:00,123 --> 00:00:01,876\n中文歌词',encoding='utf8')
 def tearDown(self):self.tmp.cleanup()
 def select(self,name,filename):
  f=self.e.open({'path':str(self.root/name)});return self.e.select({'id':f['id'],'audio':'song.wav','lyrics':filename})
 def test_txt_no_invented_times_and_missing_rows(self):
  j=self.select('TXT TEST','lyrics.txt')
  expected=[[None,None,line] for line in (self.root/'TXT TEST/lyrics.txt').read_text(encoding='utf8').splitlines() if not line.startswith('[')]
  self.assertEqual(j['cues'],expected);self.assertEqual(j['ignored_tags'],['[verse]','[unrecognized]','[chorus 2]'])
  with self.assertRaisesRegex(ValueError,'缺少开始'):self.e.save({'id':j['id'],'revision':0,'cues':j['cues']})
 def test_srt_save_version_reload_and_original(self):
  j=self.select('SRT TEST','lyrics.srt');original=(self.root/'SRT TEST/lyrics.srt').read_bytes();d={'id':j['id'],'revision':0,'cues':[[234,1789,'改词🌅']]};one=self.e.save(d);self.assertEqual(one['revision'],1);self.assertEqual(self.e.load(j['id'])['cues'],d['cues']);self.assertEqual((self.root/'SRT TEST/lyrics.srt').read_bytes(),original);self.assertIn('00:00:00,234',self.e.media(j['id'],True).read_text(encoding='utf-8-sig'))
  two=self.e.save({**d,'revision':1});self.assertNotEqual(one['outputs'][0]['path'],two['outputs'][-1]['path']);self.assertEqual(self.a.created,[])
 def test_conflict_bounds_source_and_path(self):
  j=self.select('SRT TEST','lyrics.srt')
  with self.assertRaisesRegex(ValueError,'newer revision'):self.e.save({'id':j['id'],'revision':99,'cues':j['cues']})
  with self.assertRaisesRegex(ValueError,'Line 1'):self.e.save({'id':j['id'],'revision':0,'cues':[[1900,2100,'late']]})
  with self.assertRaises(ValueError):self.e.file(j['folder'],'../lyrics.srt',{'.srt'})
  (self.root/'SRT TEST/song.wav').write_bytes(b'changed')
  with self.assertRaisesRegex(ValueError,'Source file changed'):self.e.save({'id':j['id'],'revision':0,'cues':j['cues']})
if __name__=='__main__':unittest.main()
