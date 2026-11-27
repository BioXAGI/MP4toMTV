import pytest,time,json
from provider_failures import failure,retry_guard
class R:
 status_code=429;headers={'x-request-id':'req_test','Retry-After':'60'}
 def __init__(self,code,kind=None):self.code=code;self.kind=kind
 def json(self):return {'error':{'code':self.code,'type':self.kind,'message':'secret prompt sk-private'}}
@pytest.mark.parametrize('code,kind,category,retryable',[('rate_limit_exceeded',None,'rate_limit',True),('slow_down','rate_limit_error','rate_limit',True),('insufficient_quota',None,'quota',False),('credit_balance_exhausted','insufficient_quota','quota',False),('project_spend_limit_exceeded',None,'quota',False),(None,None,'unknown_429',False),('unknown','rate_limit_error','unknown_429',False)])
def test_classification(code,kind,category,retryable):
 message,e=failure(R(code,kind),'https://api.openai.com/v1/responses',{'json':{'model':'gpt-5.6-terra','input':'secret'}})
 assert e['category']==category and e['retryable']==retryable and e['request_id']=='req_test'
 assert 'secret' not in json.dumps(e).replace('secrets','') and e['retry_after_seconds']==60
 with pytest.raises(ValueError):retry_guard({'error':message,'provider_error':json.loads(json.dumps(e))})
 if retryable:
  e['retry_not_before']=time.time()-1;retry_guard({'provider_error':e})
def test_legacy_429_is_held():
 with pytest.raises(ValueError,match='not retained'):retry_guard({'error':'Provider rejected request (HTTP 429).'})
def test_bad_body_and_headers():
 r=R(None);r.headers={'x-request-id':'sk-private','Retry-After':'bad'};r.json=lambda:(_ for _ in ()).throw(ValueError())
 _,e=failure(r,'https://api.openai.com/v1/images/edits',{'data':{'model':'gpt-image-2'}})
 assert e['category']=='unknown_429' and e['request_id'] is None and e['retry_after_seconds'] is None
