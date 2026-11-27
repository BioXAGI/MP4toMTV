import unittest
from unittest.mock import patch,Mock
from pathlib import Path
import safe_json
import action_transfer as a

class MonitorRecoveryTests(unittest.TestCase):
 def test_transient_read_permission_retries(self):
  error=PermissionError('brief sharing lock');error.winerror=32
  with patch.object(Path,'read_text',side_effect=[error,' {"state":"complete"} ']) as read,patch.object(safe_json.time,'sleep'):
   self.assertEqual(a.read_json(Path('mock-job.json'))['state'],'complete')
  self.assertEqual(read.call_count,2)
 def test_read_retries_are_bounded(self):
  error=PermissionError('persistent');error.winerror=5
  with patch.object(Path,'read_text',side_effect=error) as read,patch.object(safe_json.time,'sleep'),self.assertRaises(PermissionError):
   a.read_json(Path('mock-job.json'))
  self.assertEqual(read.call_count,6)
 def test_monitor_survives_job_discovery_error(self):
  job={'id':'owned','state':'running'}
  with patch.object(a,'jobs',side_effect=[PermissionError('job.json busy'),[job]]),patch.object(a,'reconcile') as reconcile,patch.object(a.time,'sleep',side_effect=[None,KeyboardInterrupt]),patch('builtins.print'):
   with self.assertRaises(KeyboardInterrupt):a.monitor()
  reconcile.assert_called_once_with(job)
 def test_monitor_survives_error_record_write_failure(self):
  job={'id':'owned','state':'running'}
  with patch.object(a,'jobs',return_value=[job]),patch.object(a,'reconcile',side_effect=[ValueError('temporary'),None]) as reconcile,patch.object(a,'change',side_effect=PermissionError('write locked')),patch.object(a.time,'sleep',side_effect=[None,KeyboardInterrupt]),patch('builtins.print'):
   with self.assertRaises(KeyboardInterrupt):a.monitor()
  self.assertEqual(reconcile.call_count,2)

if __name__=='__main__':unittest.main()
