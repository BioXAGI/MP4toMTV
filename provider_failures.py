"""Privacy-limited provider failure evidence; no request bodies or credentials."""
import re,time,random
from urllib.parse import urlsplit
from email.utils import parsedate_to_datetime

def token(value):
 return value if isinstance(value,str) and len(value)<=120 and re.fullmatch(r'[A-Za-z0-9_.:-]+',value) and not value.startswith(('sk-','Bearer')) else None

def failure(response,url,kwargs):
 try: raw=response.json().get('error',{});raw=raw if isinstance(raw,dict) else {}
 except Exception: raw={}
 code,kind=token(raw.get('code')),token(raw.get('type'))
 quota={'insufficient_quota','credit_balance_exhausted','organization_usage_limit_exceeded','organization_spend_limit_exceeded','project_spend_limit_exceeded','billing_hard_limit_reached'}
 category='quota' if code in quota or kind=='insufficient_quota' else 'rate_limit' if code in {'rate_limit_exceeded','slow_down'} or (not code and kind in {'rate_limit_error','rate_limit_exceeded'}) else 'unknown_429'
 retry=response.headers.get('Retry-After') or response.headers.get('retry-after')
 delay=None
 try: delay=max(0,float(retry))
 except (ValueError,TypeError):
  try:delay=max(0,parsedate_to_datetime(retry).timestamp()-time.time())
  except (ValueError,TypeError,OverflowError):pass
 if delay is not None and (delay!=delay or delay==float('inf')):delay=None
 wait=max(delay or 0,30+random.uniform(0,5))
 e={'http_status':response.status_code,'category':category,'endpoint':urlsplit(url).path,'model':token((kwargs.get('json') or kwargs.get('data') or {}).get('model')),'code':code,'type':kind,'request_id':token(response.headers.get('x-request-id')),'retry_after_seconds':delay,'retryable':category=='rate_limit','retry_not_before':time.time()+wait if category=='rate_limit' else None,'recorded_at':time.time(),'body':{'error':{'code':code,'type':kind,'message':'Omitted to avoid retaining prompts, identifiers or secrets.'}}}
 if category=='quota': message='OpenAI quota/billing limit (HTTP 429'+(': '+code if code else '')+'). Check this API project/organization billing balance and limits. Waiting or changing prompts will not resolve a quota limit. No automatic retry.'
 elif category=='rate_limit':message='OpenAI confirmed a transient rate limit (HTTP 429). Wait at least '+str(round(wait))+' seconds, then explicitly resume; at most two total attempts. No automatic retry.'
 else:message='OpenAI returned HTTP 429; the cause is unknown. Check provider activity and account limits before any new request. This is not evidence of invalid inputs. Retry is held.'
 return message,e

def retry_guard(record):
 e=record.get('provider_error') or {}
 if e.get('http_status')!=429:
  if 'HTTP 429' in record.get('error',''):raise ValueError('Previous HTTP 429 details were not retained; cause unknown. Check provider activity and limits before any new request. Retry is held.')
  return
 if not e.get('retryable'):raise ValueError(record.get('error') or 'Provider hold requires account/evidence review.')
 if time.time()<e.get('retry_not_before',0):raise ValueError('Rate-limit backoff is still active. Wait before explicitly resuming.')
