import unittest
from mtv_planning import provider_error, ProviderError
class Response:
    status_code=429
    headers={'x-request-id':'req-test','Retry-After':'30'}
    def __init__(self,code=None,message='Limited'):self.code=code;self.message=message
    def json(self):return {'error':{'code':self.code,'type':self.code,'message':self.message}}
class Tests(unittest.TestCase):
    def test_quota(self):
        d=provider_error(Response('insufficient_quota'));self.assertEqual(d['category'],'quota_or_billing');self.assertFalse(d['automatic_retry'])
    def test_rate(self):
        d=provider_error(Response('rate_limit_exceeded'));self.assertEqual(d['retry_after_seconds'],30);self.assertIn('Retry-After: 30',str(ProviderError(d)))
    def test_unknown(self):
        self.assertEqual(provider_error(Response())['category'],'unclassified_429')
    def test_redact(self):
        d=provider_error(Response('rate_limit_exceeded','secret-value sk-ABC123 Bearer token https://host/?key=abc'),'secret-value');self.assertNotIn('secret-value',str(d));self.assertNotIn('ABC123',str(d));self.assertNotIn('key=abc',str(d))
    def test_html(self):
        r=Response();r.json=lambda: (_ for _ in ()).throw(ValueError());self.assertEqual(provider_error(r)['category'],'unclassified_429')
if __name__=='__main__':unittest.main()
