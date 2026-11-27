import json,unittest,subprocess
from unittest.mock import patch,MagicMock
import song_folder_picker as p
class Tests(unittest.TestCase):
 def setUp(self):p.STATE={'id':'test','status':'starting','created':0,'cancel':False};p.PROCESS=None
 def test_selected_unicode_spaces(self):
  process=MagicMock(pid=123,returncode=0);process.communicate.return_value=(json.dumps({'status':'selected','path':'C:\\歌曲 文件夹\\测试'},ensure_ascii=False).encode(),b'')
  with patch.object(p.subprocess,'Popen',return_value=process) as call:p.worker('test')
  self.assertEqual(p.status('test')['path'],'C:\\歌曲 文件夹\\测试');self.assertIn('-STA',call.call_args.args[0]);process.communicate.assert_called_with(timeout=120)
 def test_native_cancel(self):
  process=MagicMock(pid=123,returncode=0);process.communicate.return_value=(b'{"status":"cancelled"}',b'')
  with patch.object(p.subprocess,'Popen',return_value=process):p.worker('test')
  self.assertEqual(p.status('test')['status'],'cancelled')
 def test_duplicate_and_owned_cancel(self):
  p.STATE['status']='open';p.PROCESS=MagicMock();p.PROCESS.poll.return_value=None
  with self.assertRaisesRegex(ValueError,'already open'):p.start()
  process=p.PROCESS;p.cancel('test');process.kill.assert_called_once();self.assertEqual(p.status('test')['status'],'cancelled')
 def test_timeout(self):
  process=MagicMock(pid=123);process.communicate.side_effect=[subprocess.TimeoutExpired('picker',120),(b'',b'')]
  with patch.object(p.subprocess,'Popen',return_value=process):p.worker('test')
  self.assertEqual(p.status('test')['status'],'timeout');process.kill.assert_called_once()
 def test_unsupported_host(self):
  p.STATE=None
  with patch.object(p.os,'name','posix'):
   with self.assertRaisesRegex(ValueError,'Windows'):p.start()
if __name__=='__main__':unittest.main()
