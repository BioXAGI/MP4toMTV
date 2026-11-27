"""Explicit immutable main-editor drafts; only image/video actions launch work."""
import copy,time
from mtv_studio import LOCK,fingerprint
from mtv_planning import Planning
from mtv_revisions import Revisions
from version_song_context import resolve
from mtv_prompt_contract import validate_storyboard
def load(a,kind,id):
 if kind=='plan':
  j=Planning(a).load(id)
  if j.get('state')!='complete' or not j.get('result',{}).get('shots'):raise ValueError('Plan unavailable')
  resolve(a,kind,id);return j
 m=Revisions(a);source=m.view_source(kind,id);context=resolve(a,kind,id)
 if source['state'] in ['running','waiting','pausing','cancelling'] or source.get('worker_alive'):raise ValueError('Source is active; load after it stops')
 spec=source['spec'];d=copy.deepcopy(spec)
 for field in ['audio','lyrics','translation']:d[field]=context[field]
 d.update(source_inputs=copy.deepcopy(context['inputs']),review_only=True,main_workflow=True,reference_ids=list(dict.fromkeys(r for s in spec['shots'] for r in s['reference_ids'])),notice='主流程独立草稿；歌曲、38镜头和参考已恢复。先生成图片供审核，视频须明确继续。',main_source={'kind':kind,'id':id,'spec_hash':source['spec_hash']},song_snapshot=context)
 d.pop('revision',None)
 for s in d['shots']:s['revision_refs']=copy.deepcopy(source['editable_refs'][s['id']])
 d['planning']={**d.get('planning',{}),'review_only':True,'kind':'main_workflow_copy','source_kind':kind,'source_id':id,'source_spec_hash':source['spec_hash']}
 return persist(a,d,'main-load:'+kind+':'+id+':'+source['spec_hash'])
def persist(a,d,key=None):
 id=fingerprint(key or d)[:32];p=Planning(a)
 with LOCK:
  path=p.base/id/'planning.json'
  if path.exists():return p.load(id)
  j={'id':id,'kind':'main_workflow_copy','folder':d['folder'],'inputs':d['source_inputs'],'duration':d['duration'],'created':time.time(),'state':'complete','error':None,'result':copy.deepcopy(d)}
  j['result']['saved_plan_id']=id;p.save(j);return j
def save(a,d):
 if not isinstance(d,dict) or not d.get('main_workflow'):raise ValueError('Expected main-workflow draft')
 src=d['main_source'];m=Revisions(a);source=m.view_source(src['kind'],src['id']);context=resolve(a,src['kind'],src['id'])
 if source['spec_hash']!=src['spec_hash'] or d['source_inputs']!=context['inputs']:raise ValueError('Source inputs changed')
 for f in ['folder','audio','lyrics','translation']:
  if d.get(f)!=context[f]:raise ValueError('Song snapshot differs: '+f)
 if d.get('render_settings')!=source['spec'].get('render_settings'):raise ValueError('This imported version retains its saved canvas settings; start from a separately configured plan to change canvas.')
 if len(d['shots'])!=len(source['spec']['shots']):raise ValueError('Shot count changed')
 clean=copy.deepcopy(d);clean.pop('saved_plan_id',None);clean.pop('main_dirty',None);clean.pop('main_batch',None)
 for s,old in zip(clean['shots'],source['spec']['shots']):
  if any(s[k]!=old[k] for k in ['id','start','end','frames']):raise ValueError('Saved timing cannot change here')
  s['revision_refs']=m.ordered_refs(s['revision_refs'],s['image_model']);s['reference_ids']=[r['id'] for r in s['revision_refs']]
  if not isinstance(s.get('image_prompt'),str) or not 0<len(s['image_prompt'])<=12000:raise ValueError('Invalid image prompt')
  if not isinstance(s.get('prompt'),str) or not 0<len(s['prompt'])<=6000 or '<Picture 1>' not in s['prompt']:raise ValueError('Invalid video prompt')
  validate_storyboard(s)
 return persist(a,clean)
def images(a,d):
 plan=save(a,d);p=plan['result'];src=p['main_source'];m=Revisions(a)
 request={'request_id':fingerprint(['main-images',plan['id']])[:32],'source_kind':src['kind'],'source_id':src['id'],'source_spec_hash':src['spec_hash'],'operation':'image','review_images':True,'review_note':'主流程：仅生成全部图片供审核，停在 images_review；视频须另行明确继续。','selected':[s['id'] for s in p['shots']],'changes':{s['id']:{'image_prompt':s['image_prompt'],'prompt':s['prompt'],'image_model':s['image_model'],'references':s['revision_refs'],'storyboard':s['storyboard']} for s in p['shots']}}
 j=m.create(request)
 if j['state']=='draft':j=m.control(j['id'],'start')
 return {'plan':plan,'batch':j}
def videos(a,d):
 m=Revisions(a);parent=m.load(a.ident(d['batch_id']))
 if parent['state']!='images_review':raise ValueError('Review completed images before continuing video')
 request={'request_id':fingerprint(['main-videos',parent['id'],parent['spec_hash']])[:32],'source_kind':'revision','source_id':parent['id'],'source_spec_hash':parent['spec_hash'],'operation':'video','selected':[s['id'] for s in parent['spec']['shots']],'changes':{s['id']:{'prompt':s['prompt']} for s in parent['spec']['shots']}}
 j=m.create(request)
 if j['state']=='draft':j=m.control(j['id'],'start')
 return j
