"""Durable upstream shot planning and reference-locked image production."""
from __future__ import annotations
import base64,hashlib,io,json,os,subprocess,sys,time,uuid
from pathlib import Path
from PIL import Image,ImageOps
from durable_jobs import canonical,digest,worker_lock,contained
from durable_media import probe
from guided_flow import Guided,ROOT

class Rejected(RuntimeError):
    def __init__(self,message,evidence=None):super().__init__(message);self.evidence=evidence
class Uncertain(RuntimeError):pass

def providers():
    import web_bridge as b
    key,_=b.ai_keys()
    return {'provider':'OpenAI','planner':os.environ.get('OPENAI_STORYBOARD_MODEL','gpt-5.6-terra'),'image_model':'gpt-image-2','configured':bool(key),'notice':'Paid configured OpenAI API. Planning sends selected lyrics and reference descriptions; images send shot prompts and selected reference pixels. Audio is not uploaded. MiniMax H3 video settings are unchanged.'}

def single_request(method,url,**kwargs):
    import web_bridge as b
    try:r=b.api_request(method,url,**kwargs)
    except Exception as e:raise Uncertain('Provider outcome unknown; no automatic retry. Check provider activity before a new version.') from e
    if not r.ok:
        if r.status_code==429:
            from provider_failures import failure
            message,evidence=failure(r,url,kwargs);raise Rejected(message,evidence)
        if r.status_code in (400,401,403,404,422):raise Rejected('Provider rejected request (HTTP '+str(r.status_code)+'). Correct configuration or inputs before retrying.')
        raise Uncertain('Provider returned HTTP '+str(r.status_code)+'; outcome needs manual reconciliation. No automatic retry.')
    return r

class Provider:
    def plan(self,title,lyrics,count,refs):
        import web_bridge as b
        response_meta={}
        def once(key,payload):
            r=single_request('POST','https://api.openai.com/v1/responses',headers={'Authorization':'Bearer '+key,'Content-Type':'application/json'},json=payload,timeout=240)
            response_meta.update(request_id=r.headers.get('x-request-id'),response_id=r.json().get('id'))
            return r
        result=b.develop_storyboard(title,lyrics,'',count,main_character='None',additional_prompt='Use ONLY explicitly selected character identities and their exact approved outfits. If no character reference is selected, plan only environments/objects without recognizable people. Reference catalog: '+json.dumps([{k:x[k] for k in ('id','kind','name','version','role')} for x in refs],ensure_ascii=False),reference_roles=[x['role'] for x in refs],response_request=once,character_rule_override='MAIN CAST: '+(', '.join(r['name'] for r in refs if r['kind']=='character') or 'No recognizable people; environments and objects only')+'. No additional or substituted identities; preserve approved outfits.')
        return result,response_meta
    def image(self,prompt,refs):
        import web_bridge as b
        key,_=b.ai_keys();headers={'Authorization':'Bearer '+key}
        if refs:
            files=[]
            for ref in refs:
                picture=ImageOps.exif_transpose(Image.open(ref['path'])).convert('RGB');picture.thumbnail((1800,1800));buf=io.BytesIO();picture.save(buf,format='PNG')
                files.append(('image[]',(Path(ref['path']).name,buf.getvalue(),'image/png')))
            r=single_request('POST','https://api.openai.com/v1/images/edits',headers=headers,data={'model':'gpt-image-2','prompt':prompt,'size':'1536x1024','quality':'medium','output_format':'png'},files=files,timeout=300)
        else:
            r=single_request('POST','https://api.openai.com/v1/images/generations',headers=headers,json={'model':'gpt-image-2','prompt':prompt,'size':'1536x1024','quality':'medium','output_format':'png','n':1},timeout=300)
        data=r.json().get('data',[{}])[0]
        if not data.get('b64_json'):raise Uncertain('Provider response did not include image bytes; preserve request for reconciliation.')
        return base64.b64decode(data['b64_json']),{'request_id':r.headers.get('x-request-id'),'provider_created':r.json().get('created'),'revised_prompt':data.get('revised_prompt')}

def catalog(root):
    result=[]
    approved_path=Path(root)/'character-registry'/'exports'/'approved-only-manifest.json'
    approved=json.loads(approved_path.read_text(encoding='utf-8-sig')).get('references',[]) if approved_path.exists() else []
    def approval_matches(v):
        a=v.get('approval') or {}
        return ('asset_id' not in a or a['asset_id']==v['id']) and ('sha256' not in a or a['sha256']==v.get('sha256'))
    def character_allowed(v):
        if not approval_matches(v):return False
        if v.get('visual_approval') is not None:return v['visual_approval']=='approved' and bool(v.get('approval'))
        return bool(v.get('approval')) and v.get('status')=='accepted_existing_reference' and any(a.get('id')==v['id'] and a.get('sha256')==v.get('sha256') and a.get('approval')==v['approval'] for a in approved)
    def add(item,kind,base,path,name,allowed,role):
        p=Path(path);p=p if p.is_absolute() else base/p
        result.append({'id':item['id'],'kind':kind,'name':name,'version':item.get('sha256',''),'path':str(p),'available':p.is_file(),'allowed':bool(allowed),'role':role,'registry':str(base/'index.json'),'approval':item.get('approval'),'description':' · '.join(str(item[k]) for k in ('description','potential_use','location_type','mood','era_caveat') if item.get(k)), 'reason':None if allowed else ('Unassigned costume construction reference. Review this exact image and name the intended character/outfit assignment before production approval.' if kind=='costume' else 'This exact character variant has no matching visual approval. Review and approve this version; approval of another version does not transfer.')})
    for kind,dirname,key in [('character','character-registry','characters'),('scene','scene-registry','scenes'),('costume','costume-registry','costumes')]:
        base=Path(root)/dirname;path=base/'index.json'
        if not path.exists():continue
        data=json.loads(path.read_text(encoding='utf-8-sig'))
        for item in data.get(key,[]):
            if kind=='character':
                for v in item.get('variants',[]):
                    if v.get('path'):add(v,kind,base,v['path'],item['name']+' / '+v['id'].split(':')[-1],character_allowed(v),'Character identity and exact approved outfit')
            elif kind=='scene':
                add(item,kind,base,item['original_path'],item['name'],True,'Environment only; do not inherit source actors or outfits')
                if item.get('blocking'):
                    pose={**item,'id':item['id']+':pose'};add(pose,'pose',base,item['original_path'],item['name']+' / pose',True,'Pose/action only; never identity, outfit or style')
            else:add(item,kind,base,item['original_path'],item['name'],item.get('production_approved') is True and approval_matches(item),'Approved costume construction; do not change character outfit assignment')
    return result

class Creative:
    def __init__(self,root=ROOT,provider=None):
        self.g=Guided(root);self.root=self.g.root;self.base=self.root/'work'/'guided-creative';self.provider=provider or Provider()
    def key(self,folder):return hashlib.sha256(self.g.folder_id(folder).encode()).hexdigest()[:24]
    def path(self,folder):return self.base/(self.key(folder)+'.json')
    def lock(self,folder):return worker_lock(self.base/(self.key(folder)+'-state'))
    def load(self,folder):return json.loads(self.path(folder).read_text(encoding='utf-8')) if self.path(folder).exists() else None
    def save(self,state):
        self.base.mkdir(parents=True,exist_ok=True);p=self.path(state['folder']);temp=p.with_suffix('.'+uuid.uuid4().hex+'.tmp')
        with open(temp,'w',encoding='utf-8') as f:json.dump(state,f,ensure_ascii=False,indent=2);f.flush();os.fsync(f.fileno())
        os.replace(temp,p)
    def gate(self,folder):return self.g.folder(folder)/'guided-assets'/'approval-gate.json'
    def invalidate(self,state):
        p=self.gate(state['folder']);p.parent.mkdir(parents=True,exist_ok=True);p.write_text(canonical({'invalidated':time.time(),'revision':state['revision']}),encoding='utf-8')
    def launch(self,folder):
        self.base.mkdir(parents=True,exist_ok=True)
        with open(self.base/(self.key(folder)+'.log'),'ab') as log:
            subprocess.Popen([sys.executable,str(ROOT/'guided_creative.py'),'--worker',str(self.root),folder],cwd=ROOT,stdout=log,stderr=log,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    def status(self,folder):
        folder=self.g.folder_id(folder);state=self.load(folder)
        if state:
            from action_library import Actions
            refs=Actions(self.root).bindings(folder)['shots']
            current_hash=self.plan_hash(state)
            for shot in state['shots']:
                if shot['id'] in refs:shot['action_reference']={**refs[shot['id']],'current_plan':refs[shot['id']].get('plan_hash')==current_hash}
        if state and state['state'] in ('planning','imaging'):
            try:
                with worker_lock(self.base/(self.key(folder)+'-worker')):
                    if time.time()-state.get('launched',0)>15:
                        state={**state,'interrupted':True,'notice':'Worker stopped. Resume reconciles saved states; uncertain provider calls will not be repeated.'}
            except OSError:pass
        return {'project':state,'providers':providers(),'references':[{k:v for k,v in x.items() if k!='path'} for x in catalog(self.root)],'production_hold':self.g.production_hold(folder)}
    def references(self,ids):
        index={x['id']:x for x in catalog(self.root)};refs=[]
        if len(ids)>8:raise ValueError('Choose at most eight references for this plan.')
        for id in ids:
            ref=index.get(id)
            if not ref or not ref['allowed'] or not ref['available']:raise ValueError('Missing or unapproved reference: '+id)
            if digest(ref['path'])!=ref['version']:raise ValueError('Reference version changed: '+id)
            refs.append(ref)
        return refs
    def check(self,state):
        if not state:raise ValueError('No saved shot plan. Generate a plan first.')
        self.g.require_running(state['folder'])
        for item in state['inputs'].values():
            if digest(item['path'])!=item['sha256']:raise ValueError('Selected recording or lyric version changed. Generate a new plan.')
        for ref in state['references']:
            if digest(ref['path'])!=ref['version']:raise ValueError('Reference pixels changed; approve a new plan.')
        current={r['id']:r for r in catalog(self.root)}
        for ref in state['references']:
            if ref['id'] not in current or not current[ref['id']]['allowed'] or current[ref['id']]['version']!=ref['version']:raise ValueError('Reference approval/version changed; review the plan again.')
    def start(self,p):
        folder=self.g.folder_id(p['folder']);self.g.require_running(folder)
        if p.get('confirmed') is not True:raise ValueError('Confirm the named provider and data sent before generation.')
        if not providers()['configured']:raise ValueError('No planning/image provider configured. Use Professional workspace / AI setup.')
        count=int(p.get('count',6))
        if not 1<=count<=14:raise ValueError('Choose 1 to 14 shots.')
        inputs={k:{'path':str(self.g.file(folder,p[k])),'sha256':digest(self.g.file(folder,p[k]))} for k in ('audio','lyrics')}
        if Path(inputs['audio']['path']).suffix.lower() not in {'.wav','.mp3','.flac','.m4a','.aac','.ogg'}:raise ValueError('Choose an audio recording.')
        duration=float(probe(inputs['audio']['path'],self.root)['format']['duration']);refs=self.references(p.get('reference_ids',[]))
        spec={'inputs':inputs,'count':count,'references':refs,'providers':providers()};token=hashlib.sha256(canonical(spec).encode()).hexdigest()
        with self.lock(folder):
            old=self.load(folder)
            if old and old['request_hash']==token:return old
            if old and old['state'] in ('planning','imaging'):raise ValueError('Finish or reconcile the active request before changing inputs.')
            if old:
                (self.base/(self.key(folder)+'-history-'+uuid.uuid4().hex+'.json')).write_text(json.dumps(old,ensure_ascii=False,indent=2),encoding='utf-8')
            state={'folder':folder,'request_hash':token,'revision':(old or {}).get('revision',0)+1,'inputs':inputs,'count':count,'references':refs,'duration':duration,'timing_basis':'Estimated equal intervals from probed recording duration, not lyric alignment. Edit/review every boundary before approval.','providers':providers(),'state':'planning','plan_attempts':0,'shots':[],'events':[{'kind':'provider_consent','at':time.time()}],'launched':time.time()}
            self.invalidate(state);self.save(state)
        self.launch(folder);return state
    def plan_hash(self,state):return hashlib.sha256(canonical({'revision':state['revision'],'shots':[{k:v for k,v in s.items() if k not in ('images','selected','attempts','image_state','error','intent','provider_error','provider_failures')} for s in state['shots']],'references':state['references'],'inputs':state['inputs']}).encode()).hexdigest()
    def edit(self,p):
        folder=p['folder'];self.g.require_running(folder)
        with self.lock(folder):
            state=self.load(folder);self.check(state)
            if state['state'] in ('planning','imaging'):raise ValueError('Wait for the current request before editing.')
            if int(p['revision'])!=state['revision']:raise ValueError('Plan changed. Refresh before editing.')
            shots=p['shots'];self.validate_shots(shots,state)
            history=self.base/(self.key(folder)+'-history-'+uuid.uuid4().hex+'.json');history.write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding='utf-8')
            prior={s['id']:s for s in state['shots']}
            edited=[]
            for shot in shots:
                item={k:shot[k] for k in ('id','prompt','start','end','reference_ids')}
                original=prior.get(shot['id'],{})
                for key in ('title','lyric_basis','camera_composition','external_candidate'):
                    if key in original:item[key]=original[key]
                if 'kg_bindings' in original:item['kg_bindings']=[b for b in original['kg_bindings'] if b['id'] in item['reference_ids']]
                edited.append(item)
            state.update(shots=edited,revision=state['revision']+1,state='plan_review',plan_approval=None)
            self.invalidate(state);self.save(state);return state
    def validate_shots(self,shots,state):
        if not 1<=len(shots)<=14:raise ValueError('Plan needs 1 to 14 shots.')
        allowed={x['id'] for x in state['references']};last=0;ids=set()
        for s in shots:
            if s['id'] in ids or not str(s['prompt']).strip() or len(str(s['prompt']))>20000:raise ValueError('Each shot needs a unique ID and prompt.')
            ids.add(s['id'])
            if abs(float(s['start'])-last)>.05 or float(s['end'])<=float(s['start']):raise ValueError('Shot intervals must cover the song in order, without gaps or overlaps.')
            if not set(s['reference_ids']).issubset(allowed):raise ValueError('Shot references must come from this pinned plan.')
            last=float(s['end'])
        if abs(last-state['duration'])>.1:raise ValueError('Final shot must end at the selected song duration.')
    def approve_plan(self,p):
        self.g.require_running(p['folder'])
        with self.lock(p['folder']):
            s=self.load(p['folder']);self.check(s)
            if s['state']!='plan_review' or int(p['revision'])!=s['revision']:raise ValueError('Refresh the current plan before approval.')
            if not p.get('reviewed') or not p.get('reviewer','').strip():raise ValueError('Review prompts, timings, identities and outfits; enter your name.')
            self.validate_shots(s['shots'],s);s['plan_approval']={'hash':self.plan_hash(s),'reviewer':p['reviewer'],'at':time.time()};s['state']='plan_approved';self.save(s);return s
    def images(self,p):
        self.g.require_running(p['folder'])
        with self.lock(p['folder']):
            s=self.load(p['folder']);self.check(s)
            if s.get('generation_hold'):raise ValueError(s['generation_hold'])
            if not p.get('confirmed'):raise ValueError('Confirm the image batch count, provider and reference uploads.')
            if not providers()['configured']:raise ValueError('No configured image provider.')
            if not s.get('plan_approval') or s['plan_approval']['hash']!=self.plan_hash(s):raise ValueError('Approve the current edited plan before images.')
            if s['state']=='imaging':return s
            if any(x.get('image_state')=='uncertain' for x in s['shots']):raise ValueError('Uncertain image submission needs provider reconciliation. It will not be retried.')
            from provider_failures import retry_guard
            for shot in s['shots']:
                if not shot.get('images'):retry_guard(shot)
            pending=[x for x in s['shots'] if not x.get('images') and x.get('attempts',0)<2]
            if not pending:raise ValueError('No safely retryable missing images remain.')
            s.update(state='imaging',launched=time.time());self.save(s)
        self.launch(p['folder']);return s
    def resume(self,p):
        self.g.require_running(p['folder'])
        with self.lock(p['folder']):
            s=self.load(p['folder']);self.check(s)
            if s['state']=='plan_rejected' and s.get('plan_attempts',0)<2 and p.get('confirmed') is True:
                from provider_failures import retry_guard
                retry_guard(s)
                s.update(state='planning',plan_intent=None,error=None)
            if s['state'] not in ('planning','imaging'):raise ValueError('Use Generate images for safely rejected/missing images; other holds require review.')
            s['launched']=time.time();self.save(s)
        self.launch(p['folder']);return s
    def approve_image(self,p):
        self.g.require_running(p['folder'])
        with self.lock(p['folder']):
            s=self.load(p['folder']);self.check(s)
            if not s.get('plan_approval') or s['plan_approval']['hash']!=self.plan_hash(s):raise ValueError('Approve the current shot plan before approving images.')
            if s['state']=='imaging':raise ValueError('Wait for the batch to finish before selecting images.')
            if int(p['revision'])!=s['revision'] or not p.get('reviewed') or not p.get('reviewer','').strip():raise ValueError('Review this exact image and current plan before selecting it.')
            shot=next(x for x in s['shots'] if x['id']==p['shot']);item=next(x for x in shot.get('images',[]) if x['sha256']==p['sha256'])
            if digest(item['path'])!=item['sha256']:raise ValueError('Image changed after preview.')
            shot['selected']={'sha256':item['sha256'],'path':item['path'],'reviewer':p['reviewer'],'at':time.time(),'plan_hash':self.plan_hash(s)}
            s['state']='images_approved' if all(x.get('selected') for x in s['shots']) else 'image_review';self.invalidate(s);self.save(s);return s
    def existing(self,p):
        self.g.require_running(p['folder'])
        with self.lock(p['folder']):
            s=self.load(p['folder']);self.check(s)
            if s['state'] in ('planning','imaging') or int(p['revision'])!=s['revision'] or not s.get('plan_approval'):raise ValueError('Approve this plan and wait for active generation before adding a local image.')
            source=self.g.file(p['folder'],p['image'])
            if source.suffix.lower() not in {'.png','.jpg','.jpeg','.webp','.bmp'}:raise ValueError('Choose an existing project image.')
            with Image.open(source) as im:im.verify()
            shot=next(x for x in s['shots'] if x['id']==p['shot'])
            out=self.g.folder(p['folder'])/'guided-assets'/('plan-r'+str(s['revision']))/(shot['id']+'-local-'+uuid.uuid4().hex+source.suffix)
            out.parent.mkdir(parents=True,exist_ok=True)
            with open(out,'xb') as f:f.write(source.read_bytes())
            shot.setdefault('images',[]).append({'path':str(out),'sha256':digest(out),'provider':{'provider':'Existing local asset'},'source':str(source),'source_sha256':digest(source),'plan_hash':self.plan_hash(s),'references':[r for r in s['references'] if r['id'] in shot['reference_ids']]})
            shot.pop('selected',None);shot['image_state']='review';s['state']='image_review';self.invalidate(s);self.save(s);return s
    def reference_preview(self,reference_id,version):
        # Only registry-indexed, hash-pinned assets; never accept a filesystem path.
        ref=next((r for r in catalog(self.root) if r['id']==reference_id),None)
        if not ref or ref['version']!=version:raise ValueError('Reference not found or version changed.')
        p=Path(ref['path']).resolve()
        if p.suffix.lower() not in {'.png','.jpg','.jpeg','.webp','.bmp'} or not p.is_file():raise ValueError('Reference image is missing or unsupported.')
        if digest(p)!=version:raise ValueError('Reference image changed; refresh the registry before viewing.')
        return p
    def preview(self,folder,shot,image_hash):
        s=self.load(folder);item=next(i for x in s['shots'] if x['id']==shot for i in x.get('images',[]) if i['sha256']==image_hash)
        p=Path(item['path']).resolve()
        if not p.is_relative_to(self.g.folder(folder)/'guided-assets') or digest(p)!=image_hash:raise ValueError('Image is outside this project or changed.')
        return p
    def prepare(self,folder):
        with self.lock(folder):
            s=self.load(folder);self.check(s)
            if s['state']!='images_approved' or s['plan_approval']['hash']!=self.plan_hash(s):raise ValueError('Approve the current plan and one image for every shot.')
            for shot in s['shots']:
                sel=shot['selected']
                if sel['plan_hash']!=self.plan_hash(s) or digest(sel['path'])!=sel['sha256']:raise ValueError('Selected approval changed; review again.')
            assets=self.g.folder(folder)/'guided-assets';selection_hash=hashlib.sha256(canonical([x['selected'] for x in s['shots']]).encode()).hexdigest()[:12];scene=assets/('scenes-r'+str(s['revision'])+'-'+selection_hash+'.txt')
            content='\n'.join(str(x['start'])+' '+x['selected']['path'] for x in s['shots'])+'\n'
            if scene.exists() and scene.read_text(encoding='utf-8')!=content:raise ValueError('Published scene version changed; save a new plan version.')
            scene.write_text(content,encoding='utf-8');gate=self.gate(folder);gate.write_text(canonical({'plan_hash':self.plan_hash(s),'selected':[x['selected'] for x in s['shots']]}),encoding='utf-8')
            return {'image':s['shots'][0]['selected']['path'],'extra_inputs':{'scenes':{'path':str(scene),'sha256':digest(scene)},'creative_gate':{'path':str(gate),'sha256':digest(gate)},**{'selected_'+str(i):{'path':x['selected']['path'],'sha256':x['selected']['sha256']} for i,x in enumerate(s['shots'])}},'audio':s['inputs']['audio'],'lyrics':s['inputs']['lyrics']}
    def run(self,folder):
        with worker_lock(self.base/(self.key(folder)+'-worker')):
            s=self.load(folder);self.check(s)
            if s['state']=='planning':
                if s.get('plan_intent'):
                    s.update(state='plan_uncertain',error='Previous planning outcome is uncertain; do not repeat automatically.');self.save(s);return
                s['plan_attempts']+=1;s['plan_intent']=uuid.uuid4().hex;self.save(s)
                try:
                    result,meta=self.provider.plan(Path(folder).name,Path(s['inputs']['lyrics']['path']).read_text(encoding='utf-8-sig'),s['count'],s['references'])
                    raw=result['shots']
                    if len(raw)!=s['count']:raise ValueError('Provider returned the wrong shot count; result needs correction.')
                    s['shots']=[{'id':'shot-'+str(i+1),'prompt':x['image_prompt'],'start':round(i*s['duration']/len(raw),3),'end':round((i+1)*s['duration']/len(raw),3),'reference_ids':[s['references'][j-1]['id'] for j in x.get('reference_indices',[]) if isinstance(j,int) and 1<=j<=len(s['references'])]} for i,x in enumerate(raw)]
                    s.update(state='plan_review',provider_result=meta,raw_plan=result)
                except Rejected as e:
                    s.update(state='plan_rejected',error=str(e),provider_error=e.evidence)
                    s.setdefault('provider_failures',[]).append({'attempt':s['plan_attempts'],'message':str(e),'evidence':e.evidence})
                except Exception as e:s.update(state='plan_uncertain',error=str(e))
                self.save(s);return
            if s['state']!='imaging':return
            for shot in s['shots']:
                self.check(s)
                if shot.get('images') or shot.get('attempts',0)>=2:continue
                if shot.get('image_state')=='submitting':shot.update(image_state='uncertain',error='Worker ended after provider intent. No automatic resubmission.');self.save(s);continue
                if shot.get('image_state')=='uncertain':continue
                shot.update(image_state='submitting',intent=uuid.uuid4().hex,attempts=shot.get('attempts',0)+1);self.save(s)
                refs=[r for r in s['references'] if r['id'] in shot['reference_ids']]
                contract=' Preserve exact approved character identity and outfit. Never introduce or replace a character. Scene references control environment only; pose references control mechanics only. Do not copy source actors, text or watermarks. '+('No recognizable people.' if not any(r['kind']=='character' for r in refs) else '')
                prompt=shot['prompt']+contract+' Reference assignments: '+json.dumps([{k:r[k] for k in ('id','kind','role','version')} for r in refs],ensure_ascii=False)
                try:
                    data,meta=self.provider.image(prompt,refs)
                    with Image.open(io.BytesIO(data)) as im:im.verify()
                    out=self.g.folder(folder)/'guided-assets'/('plan-r'+str(s['revision']))/(shot['id']+'-'+shot['intent']+'.png');out.parent.mkdir(parents=True,exist_ok=True)
                    with open(out,'xb') as f:f.write(data)
                    shot.update(image_state='review',images=[{'path':str(out),'sha256':digest(out),'provider':s['providers'],'request':meta,'prompt':prompt,'references':refs,'plan_hash':self.plan_hash(s),'created':time.time()}],error=None)
                except Rejected as e:
                    shot.update(image_state='rejected',error=str(e),provider_error=e.evidence)
                    shot.setdefault('provider_failures',[]).append({'attempt':shot['attempts'],'message':str(e),'evidence':e.evidence})
                except Exception as e:shot.update(image_state='uncertain',error=str(e))
                self.save(s)
            s['state']='image_review';self.save(s)

if __name__=='__main__':
    if len(sys.argv)==4 and sys.argv[1]=='--worker':Creative(sys.argv[2]).run(sys.argv[3])
