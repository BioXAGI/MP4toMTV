"""Explicit, immutable MTV shot revisions. No automatic assembly or startup work."""
import copy, re, shutil, threading, time
from pathlib import Path
from fractions import Fraction
import frame_tools
from PIL import Image
import mtv_render_settings as settings
from mtv_studio import MTV, LOCK, THREADS, LIVE, fingerprint

# A repair edits the shot's existing first frame in place with the local Qwen editor (image stage only).
# Without the explicit edit framing Qwen treats the instruction as a new generation and over-processes the whole frame.
REPAIR_FRAME = '编辑这张电影剧照，只修正一个错误：'
REPAIR_KEEP = '除此之外画面完全不变：人物、马匹、位置、距离、姿势、光线、背景和构图都保持原样。无文字。'


def repair_prompt(instruction):
    text = instruction.strip()
    return ('' if text.startswith(REPAIR_FRAME) else REPAIR_FRAME) + text + ('' if REPAIR_KEEP in text else REPAIR_KEEP)


def repair_seed(instruction):
    # Shot seeds were chosen for generation; some collapse into over-processed edits (葭萌夜战 019, seed 60).
    # Derive the seed from the instruction so rewording a failed repair naturally retries with a new seed.
    return int(fingerprint({'repair': instruction.strip()})[:8], 16) % 1_000_000


def stages(op):
    return ('image', 'video') if op == 'both' else ('image',) if op in ('image', 'repair') else ('video',)


def guard(a, exclude=None, children=False, owned=()):
    for engine in (MTV(a), Revisions(a)):
        if any(j['id'] != exclude and (j['state'] in LIVE or (THREADS.get(j['id']) and THREADS[j['id']].is_alive())) for j in engine.listing()):
            raise ValueError('Another MTV production/revision is active or needs recovery. Pause/cancel it first; no jobs were interrupted.')
    if children:
        jobs=a.jobs()
        if any(j['state'] in a.ACTIVE and j.get('request_id') not in owned for j in jobs):
            raise ValueError('A Studio job is active or uncertain. Wait for it to finish/reconcile.')
        q = a.api('/queue')
        prompts={j.get('prompt_id') for j in jobs if j.get('request_id') in owned and j.get('prompt_id')}
        if any(row[1] not in prompts for row in q['queue_running']+q['queue_pending']):
            raise ValueError('ComfyUI has other work. Wait before starting this revision; its queue was not changed.')


class Revisions(MTV):
    def __init__(self, a):
        super().__init__(a)
        self.base = self.root/'work'/'mtv-revisions'

    def source(self, kind, jid):
        if kind not in ('production', 'revision'):
            raise ValueError('Choose a production or revision source.')
        j = (self if kind == 'revision' else MTV(self.a)).status(jid)
        if j.get('timing_only'):
            raise ValueError('A subtitle-only session has no production shots.')
        if fingerprint(j['spec']) != j['spec_hash']:
            raise ValueError('Source specification changed.')
        return j

    def reference(self, d):
        if not isinstance(d, dict): raise ValueError('Invalid reference.')
        if d.get('kind') == 'kg':
            r = self.refs([d.get('id')])[0]
            if d.get('version') and d['version'] != r['version']:
                raise ValueError('KG reference version changed; reload the source.')
            return {'kind':'kg', 'id':r['id'], 'version':r['version'], 'name':r['name'], 'role':r.get('role','')}
        if d.get('kind') == 'asset':
            path, meta = frame_tools.source(self.a, {'kind':'asset', 'id':d.get('id')})
            original = self.a.asset_dir(meta['id'])/meta['original']
            if original.parent.resolve() != self.a.asset_dir(meta['id']).resolve(): raise ValueError('Invalid imported asset path.')
            if self.a.digest(original) != meta['sha256']: raise ValueError('Imported original changed.')
            r = {'kind':'asset', 'id':meta['id'], 'version':self.a.digest(path), 'original_sha256':meta['sha256'], 'name':meta['name'], 'role':'job-local reference; not globally KG-approved'}
            if d.get('version') and d['version'] != r['version']: raise ValueError('Imported reference changed.')
            return r
        raise ValueError('Only approved KG or safely imported local images are supported.')

    def ordered_refs(self, refs, model):
        if not isinstance(refs,list) or not 1 <= len(refs) <= 3: raise ValueError('Qwen needs 1–3 ordered references.')
        out = [self.reference(r) for r in refs]
        if len({(r['kind'],r['id']) for r in out}) != len(out): raise ValueError('Duplicate references are not allowed.')
        if model not in ('qwen','klein'): raise ValueError('Choose Qwen or Klein.')
        if model == 'klein' and len(out) != 2: raise ValueError('Klein requires exactly two ordered references.')
        return out

    def source_refs(self, j, shot):
        if 'revision_refs' in shot: return copy.deepcopy(shot['revision_refs'])
        index = {r['id']:r for r in j['spec']['references']}
        return [{'kind':'kg','id':rid,'version':index[rid]['version'],'name':index[rid].get('name',rid),'role':index[rid].get('role','')} for rid in shot['reference_ids']]

    def view_source(self, kind, jid):
        j = self.source(kind,jid)
        j['editable_refs'] = {s['id']:self.source_refs(j,s) for s in j['spec']['shots']}
        return j

    def output_pin(self, jid, kind, spec, shot):
        child = self.a.job(self.a.ident(jid))
        if child['state'] != 'complete': raise ValueError('Referenced child is not complete.')
        p = child['parameters']; suffix = 'png' if kind == 'image' else 'mp4'
        path = self.a.job_dir(jid)/('result.'+suffix)
        if path.resolve() != Path(child['output']).resolve() or self.a.digest(path) != child['output_sha256']:
            raise ValueError('Completed child output hash/path changed.')
        render = settings.for_spec(spec)
        if kind == 'image':
            if p.get('pipeline') != 'frame_edit': raise ValueError('First frame must be a completed Frame Edit image.')
            frame_tools.source(self.a, {'kind':'job','id':jid})
            with Image.open(path) as im:
                if list(im.size) != render['image_size'] or [p.get('width'),p.get('height')] != render['image_size']:
                    raise ValueError('First frame canvas differs from source production.')
        else:
            if p.get('pipeline') != 'director_r2v' or [p.get('width'),p.get('height')] != render['video_size'] or p.get('fps') != 24 or p.get('segments') != [{'prompt':shot['prompt'],'frames':shot['frames']}]:
                raise ValueError('Reused clip parameters differ from the source shot timing, prompt or canvas.')
            meta = self.a.probe(path); stream = next(x for x in meta['streams'] if x['codec_type']=='video')
            if [stream['width'],stream['height']] != render['video_size'] or Fraction(stream['avg_frame_rate']) != 24 or int(stream['nb_frames']) != shot['frames']:
                raise ValueError('Reused clip dimensions, frame rate or frame count are invalid.')
        return {'kind':'job','id':jid,'media':kind,'path':str(path),'sha256':child['output_sha256'],'parameters_sha256':fingerprint(p)}

    def verify_pin(self, pin):
        if self.a.digest(pin['path']) != pin['sha256']: raise ValueError('Pinned media changed; refusing reuse.')
        if pin['kind'] == 'job':
            child = self.a.job(pin['id'])
            if child['state'] != 'complete' or child['output_sha256'] != pin['sha256'] or fingerprint(child['parameters']) != pin['parameters_sha256']:
                raise ValueError('Pinned child provenance changed.')
        elif pin['kind'] == 'asset':
            path,_ = frame_tools.source(self.a, {'kind':'asset','id':pin['id']})
            if str(path) != pin['path']: raise ValueError('Pinned frame path changed.')
        else: raise ValueError('Invalid media pin.')

    def inherit(self, j, shot, state):
        out = copy.deepcopy(state)
        if j.get('revision'):
            for key in ('frame_pin','clip_pin'):
                if out.get(key): self.verify_pin(out[key])
            return out
        out.update(frame_pin=None, clip_pin=None, video_stale=False)
        image,video = state.get('image',{}),state.get('video',{})
        if image.get('job_id') and self.a.job(image['job_id'])['state'] == 'complete':
            out['frame_pin'] = self.output_pin(image['job_id'],'image',j['spec'],shot)
        if video.get('job_id') and self.a.job(video['job_id'])['state'] == 'complete':
            out['clip_pin'] = self.output_pin(video['job_id'],'video',j['spec'],shot)
            if not out['frame_pin']:
                refs = self.a.job(video['job_id'])['parameters']['references']
                if len(refs) != 1: raise ValueError('Source video does not have exactly one first frame.')
                path,_ = frame_tools.source(self.a,refs[0])
                if refs[0]['kind'] == 'job': out['frame_pin'] = self.output_pin(refs[0]['id'],'image',j['spec'],shot)
                else: out['frame_pin'] = {**refs[0],'media':'image','path':str(path),'sha256':self.a.digest(path)}
        return out

    def check(self,j):
        s = j['spec']; self.g.require_running(s['folder'])
        if fingerprint(s) != j['spec_hash']: raise ValueError('Saved revision specification changed.')
        for pin in s['inputs'].values():
            if self.a.digest(pin['path']) != pin['sha256']: raise ValueError('Song or lyric input changed; originals preserved.')
        if not j.get('captions') or self.a.digest(j['captions']['path']) != j['captions']['sha256']:
            raise ValueError('Saved caption artifact is missing or changed.')
        for state in j['shots']:
            preserved=s['revision'].get('preserved_shots',{}).get(state['id'])
            if preserved is not None and state != preserved: raise ValueError('Unselected shot was changed; refusing revision.')
            frame=s['revision'].get('video_source_frames',{}).get(state['id'])
            if frame is not None and state.get('frame_pin') != frame: raise ValueError('Video-only first frame changed.')
            for key in ('frame_pin','clip_pin'):
                if state.get(key): self.verify_pin(state[key])
        if s['revision']['operation'] in ('image','both'):
            for shot in s['shots']:
                if shot['id'] in s['revision']['selected']:
                    for r in shot['revision_refs']:
                        if self.reference(r) != r: raise ValueError('Selected reference provenance changed.')
        if s['revision']['operation'] == 'repair':
            for shot in s['shots']:
                if shot['id'] in s['revision']['selected']: self.verify_pin(shot['repair_source'])

    def create(self,d):
        if set(d) - {'request_id','source_kind','source_id','source_spec_hash','operation','selected','changes','review_images','review_note'}: raise ValueError('Unknown revision fields; timing/canvas/audio cannot be changed here.')
        rid = self.a.ident(d.get('request_id')); request_hash = fingerprint(d)
        with LOCK:
            if (self.folder(rid)/'manifest.json').exists():
                old = self.load(rid)
                if old['request_hash'] != request_hash: raise ValueError('Duplicate request ID has different edits.')
                return old
            parent = self.source(d.get('source_kind'),d.get('source_id'))
            guard(self.a)
            if parent['spec_hash'] != d.get('source_spec_hash'): raise ValueError('Source changed; reload it.')
            if parent['state'] in LIVE or parent.get('worker_alive'): raise ValueError('Source is active; wait or pause it first.')
            op = d.get('operation'); review_images=d.get('review_images',False)
            if type(review_images)!=bool or review_images and op not in ('image','repair'):raise ValueError('Image review accepts image-only or repair work; videos require a separate explicit revision.')
            selected = d.get('selected'); changes = d.get('changes')
            if op not in ('image','video','both','repair'): raise ValueError('Choose image-only, video-only, image + video, or frame repair.')
            ids = [s['id'] for s in parent['spec']['shots']]
            if not isinstance(selected,list) or not selected or any(not isinstance(x,str) for x in selected) or len(set(selected)) != len(selected) or any(x not in ids for x in selected): raise ValueError('Select at least one distinct source shot.')
            if not isinstance(changes,dict) or set(changes) != set(selected): raise ValueError('Edits must belong exactly to the selected shots.')
            caps = parent.get('captions')
            if not caps or (caps.get('review_required') and parent.get('timing_approved') != caps['sha256']): raise ValueError('Source needs approved, saved captions before revision.')
            if self.a.digest(caps['path']) != caps['sha256']: raise ValueError('Source captions changed.')
            spec = copy.deepcopy(parent['spec']); states = []
            for i,shot in enumerate(spec['shots']):
                source_shot = parent['spec']['shots'][i]
                state = self.inherit(parent,source_shot,parent['shots'][i])
                if shot['id'] in selected:
                    edit = changes[shot['id']]
                    if not isinstance(edit,dict) or set(edit)-{'image_prompt','prompt','image_model','references','storyboard','repair_prompt'}: raise ValueError('Invalid selected shot edits.')
                    if 'repair_prompt' in edit and op != 'repair': raise ValueError('A repair instruction needs the frame-repair operation.')
                    refs = self.source_refs(parent,source_shot)
                    if op == 'repair':
                        if any(k in edit and edit[k] != source_shot[k] for k in ('image_prompt','image_model')) or ('references' in edit and edit['references'] != refs) or 'storyboard' in edit:
                            raise ValueError('Frame repair edits the existing first frame only; it cannot change image references, model, prompt or storyboard.')
                        if not state.get('frame_pin'): raise ValueError(shot['id']+': frame repair needs an existing verified first frame.')
                        repair = edit.get('repair_prompt')
                        if not isinstance(repair,str) or not repair.strip() or len(repair)>4000: raise ValueError(shot['id']+': describe the one defect to fix (up to 4000 characters).')
                        shot['repair_prompt'] = repair.strip(); shot['repair_source'] = copy.deepcopy(state['frame_pin'])
                    elif op == 'video':
                        if any(k in edit and edit[k] != source_shot[k] for k in ('image_prompt','image_model')) or ('references' in edit and edit['references'] != refs):
                            raise ValueError('Video-only cannot change image references/model/prompt. Choose “重做选中图片＋视频”, or run image-only first and use its resulting frame.')
                        if not state.get('frame_pin'): raise ValueError('Video-only requires a verified existing first frame; generate the image first.')
                    else:
                        shot['image_model'] = edit.get('image_model',shot['image_model'])
                        shot['revision_refs'] = self.ordered_refs(edit.get('references',refs),shot['image_model'])
                        shot['reference_ids'] = [r['id'] for r in shot['revision_refs']]
                        shot['image_prompt'] = edit.get('image_prompt',shot['image_prompt'])
                        if not isinstance(shot['image_prompt'],str) or not shot['image_prompt'].strip() or len(shot['image_prompt'])>12000: raise ValueError('Enter image prompt up to 12000 characters.')
                        shot['make_frame'] = True
                    shot['prompt'] = edit.get('prompt',shot['prompt'])
                    if not isinstance(shot['prompt'],str) or not shot['prompt'].strip() or len(shot['prompt'])>6000 or '<Picture 1>' not in shot['prompt'] or re.search(r'<(?:Picture (?!1>)[^>]*|Video|Audio)',shot['prompt']): raise ValueError('Video prompt must use only <Picture 1>, up to 6000 characters.')
                    if 'storyboard' in edit:
                        from mtv_prompt_contract import validate_storyboard
                        shot['storyboard']=copy.deepcopy(edit['storyboard']);validate_storyboard(shot)
                    state['previous'] = copy.deepcopy(state)
                    state['video_stale'] = True
                    if op in ('image','both','repair'): state.update(image={},frame_pin=None)
                    if op in ('video','both'): state['video'] = {}
                    state['state'] = 'pending_'+op
                states.append(state)
            settings.validate(settings.for_spec(spec),spec['shots'])
            spec['revision'] = {'source_kind':d['source_kind'],'source_id':parent['id'],'source_spec_hash':parent['spec_hash'],'source_manifest_sha256':self.a.digest((self if d['source_kind']=='revision' else MTV(self.a)).folder(parent['id'])/'manifest.json'),'operation':op,'selected':[x for x in ids if x in selected], 'inherited_assets_sha256':fingerprint(states), 'preserved_shots':{s['id']:copy.deepcopy(s) for s in states if s['id'] not in selected}, 'video_source_frames':{s['id']:copy.deepcopy(s['frame_pin']) for s in states if s['id'] in selected} if op=='video' else {}}
            if review_images:
                note=d.get('review_note',parent['spec'].get('revision',{}).get('review_note',''))
                if not isinstance(note,str) or len(note)>2000:raise ValueError('Review note must be text up to 2000 characters.')
                spec['revision'].update(review_images=True,review_note=note)
            j = {'id':rid,'revision':True,'request_hash':request_hash,'spec':spec,'spec_hash':fingerprint(spec),'created':time.time(),'state':'draft','stage':op,'control':None,'message':'Saved revision only. No GPU work submitted.','error':None,'shots':states,'captions':copy.deepcopy(caps),'timing_approved':parent.get('timing_approved'),'output':None,'events':[{'at':time.time(),'event':'save_revision'}]}
            # Every version owns an exact caption copy, never rewrites source captions.
            folder = self.folder(rid); folder.mkdir(parents=True,exist_ok=True)
            shutil.copy2(caps['path'],folder/'captions.ass'); j['captions']['path'] = str(folder/'captions.ass')
            self.check(j); self.save(j)
            return j

    def assembly_ready(self,j):
        self.check(j)
        for shot,state in zip(j['spec']['shots'],j['shots']):
            if state.get('video_stale') or not state.get('clip_pin'): raise ValueError(shot['id']+': video is stale or missing. Explicitly regenerate this video before assembly.')
            pin = self.output_pin(state['clip_pin']['id'],'video',j['spec'],shot)
            if pin != state['clip_pin']: raise ValueError('Clip provenance differs from saved revision.')

    def control(self,jid,action):
        with LOCK:
            j = self.load(jid)
            alive = bool(THREADS.get(jid) and THREADS[jid].is_alive())
            if action in ('pause','cancel'):
                if j['state'] in ('complete','ready','images_review'): return j
                j.update(control=action,state=('pausing' if action=='pause' else 'cancelling') if alive else ('paused' if action=='pause' else 'cancelled'),message='Stops after the owned operation; no global interrupt or queue clearing.')
            elif action in ('start','resume','retry','assemble'):
                if alive: return j
                if j['state']=='images_review':
                    if action=='assemble':raise ValueError('Images are awaiting review. Video generation requires a separate explicit video revision.')
                    return j
                if j['state']=='complete' or (j['state']=='ready' and action!='assemble'): return j
                if action=='start' and j['state']!='draft': raise ValueError('Use Resume or Retry for a saved interrupted operation.')
                if action=='retry' and j['state']!='failed': raise ValueError('Retry is only for failed revisions.')
                if action=='resume' and j['state']=='failed': raise ValueError('Inspect the error, then explicitly Retry failed work.')
                self.check(j)
                operation=j['spec']['revision']['operation']
                stage_list=stages(operation)
                owned=[s.get(stage,{}).get('request_id') for s in j['shots'] if s['id'] in j['spec']['revision']['selected'] for stage in stage_list]
                guard(self.a,exclude=jid,children=True,owned=[x for x in owned if x])
                if action=='assemble':
                    if j['state']!='ready': raise ValueError('Finish the selected operation before explicit assembly.')
                    self.assembly_ready(j); j['stage']='editing'
                elif j['stage']!='editing':
                    op = j['spec']['revision']['operation']
                    for state in j['shots']:
                        if state['id'] not in j['spec']['revision']['selected']: continue
                        for stage in stage_list:
                            st = state[stage]
                            # Reconcile each dependency by durable request_id, including a crash before job_id was saved.
                            child = next((x for x in self.a.jobs() if x.get('request_id')==st.get('request_id')),None) if st.get('request_id') else None
                            if child and child['state'] in ('failed','cancelled'):
                                if action!='retry': raise ValueError('Owned child failed; inspect error then Retry failed work.')
                                state.setdefault('attempt_history',[]).append({**copy.deepcopy(st),'stage':stage});state[stage]={'attempt':st.get('attempt',0)+1}
                    j['stage']=op
                j.update(state='running',control=None,error=None,message='Explicit '+action+' accepted')
            else: raise ValueError('Unknown revision action.')
            j['events'].append({'at':time.time(),'event':action});self.save(j)
            if action in ('start','resume','retry','assemble'): self.launch(jid)
            return j

    def worker(self,jid):
        try:
            j = self.load(jid)
            if j['state'] not in LIVE: return
            self.check(j)
            if self.stopped(jid): return
            if j['stage']=='editing':
                self.assembly_ready(j)
                output,qa = super().assemble(j)
                if self.stopped(jid): return
                self.patch(jid,state='complete',stage='complete',output=str(output),output_sha256=self.a.digest(output),qa=qa,message='Revision assembled separately; original master preserved.',error=None)
                return
            op = j['spec']['revision']['operation']; render = settings.for_spec(j['spec'])
            selected=j['spec']['revision']['selected']
            for stage in stages(op):
                current=self.load(jid)
                if self.stopped(jid): return
                if op=='both' and stage=='video':
                    # Batch barrier: no video may begin before every selected NEW image is verified.
                    for state in current['shots']:
                        if state['id'] not in selected:continue
                        if not state.get('frame_pin') or state['image'].get('state')!='complete' or state['frame_pin']['kind']!='job' or state['frame_pin']['id']!=state['image'].get('job_id'):
                            raise ValueError('Batch video phase blocked: '+state['id']+' has no verified new image. Finish all selected images first.')
                        self.verify_pin(state['frame_pin'])
                self.patch(jid,phase=stage,phase_progress={'complete':sum(s.get(stage,{}).get('state')=='complete' for s in current['shots'] if s['id'] in selected),'total':len(selected)})
                for i,shot in enumerate(j['spec']['shots']):
                    if shot['id'] not in selected: continue
                    if self.stopped(jid): return
                    current = self.load(jid); self.check(current); state = current['shots'][i]
                    if stage=='image':
                        # A completed dependency is immutable. Resume video without repainting it.
                        if op in ('image','both','repair') and state.get('frame_pin') and state.get('image',{}).get('state')=='complete':
                            if state['frame_pin']['id']!=state['image']['job_id']: raise ValueError('New first-frame provenance mismatch.')
                            self.verify_pin(state['frame_pin']);continue
                    if stage=='image' and op=='repair':
                        # Edit the pinned original frame in place: it is the only reference, the instruction names one defect.
                        source=shot['repair_source']; self.verify_pin(source)
                        payload={'pipeline':'frame_edit','model':'qwen','stage':'start','references':[{'kind':source['kind'],'id':source['id']}],'prompt':repair_prompt(shot['repair_prompt']),'negative_prompt':'','width':render['image_size'][0],'height':render['image_size'][1],'seed':repair_seed(shot['repair_prompt']),'steps':25,'cfg':1}
                    elif stage=='image':
                        refs=[]
                        for r in shot['revision_refs']:
                            self.reference(r)
                            refs.append({'kind':'asset','id':r['id']} if r['kind']=='asset' else self.asset(jid,self.refs([r['id']])[0]))
                        payload={'pipeline':'frame_edit','model':shot['image_model'],'stage':'start','references':refs,'prompt':shot['image_prompt'],'negative_prompt':'','width':render['image_size'][0],'height':render['image_size'][1],'seed':j['spec']['seed']+i,'steps':25 if shot['image_model']=='qwen' else 20,'cfg':1 if shot['image_model']=='qwen' else 5}
                    else:
                        if op=='both' and (not state.get('frame_pin') or state['image'].get('state')!='complete' or state['frame_pin']['kind']!='job' or state['frame_pin']['id']!=state['image'].get('job_id')):
                            raise ValueError('Video blocked: this revision has no successfully verified new first frame. Old frames are never used as fallback.')
                        self.verify_pin(state['frame_pin'])
                        ref={'kind':state['frame_pin']['kind'],'id':state['frame_pin']['id']}
                        payload={'pipeline':'director_r2v','references':[ref],'segments':[{'prompt':shot['prompt'],'frames':shot['frames']}],'seed':j['spec']['seed']+i,'width':render['video_size'][0],'height':render['video_size'][1],'fps':24,'steps':20,'cfg':1,'continuity':False}
                    child = self.child(jid,i,stage,payload)
                    if child is None: return
                    pin = self.output_pin(child['id'],stage,j['spec'],shot)
                    with LOCK:
                        latest=self.load(jid); state=latest['shots'][i]
                        state['frame_pin' if stage=='image' else 'clip_pin']=pin
                        state['video_stale']=stage=='image';state['state']=('pending_video' if op=='both' else 'video_stale') if stage=='image' else 'complete'
                        latest['phase_progress']={'complete':sum(s.get(stage,{}).get('state')=='complete' for s in latest['shots'] if s['id'] in selected),'total':len(selected)};self.save(latest)
            if self.stopped(jid): return
            if op in ('image','repair') and j['spec']['revision'].get('review_images'):
                self.patch(jid,state='images_review',stage='images_review',phase='images_review',message='全部图片已完成，等待逐镜审核。未启动视频或合成；后续视频需要单独明确操作。',error=None)
                return
            self.patch(jid,state='ready',stage='ready',phase='ready',message='Selected images ready; old videos are stale. Explicitly create video revisions next.' if op in ('image','repair') else 'Selected videos ready. Assembly requires a separate explicit click.',error=None)
        except Exception as e:
            self.patch(jid,state='failed',error=str(e),message='Revision stopped; originals and completed work retained.')
        finally:
            with LOCK:
                if THREADS.get(jid) is threading.current_thread(): THREADS.pop(jid,None)


def dispatch(h,a,route,get,data):
    m=Revisions(a)
    if data is not None:
        if route.startswith('main-'):
            import main_workflow as main
            if route=='main-load':result=main.load(a,data['kind'],data['id'])
            elif route=='main-save':result=main.save(a,data['draft'])
            elif route=='main-images':result=main.images(a,data['draft'])
            elif route=='main-videos':result=main.videos(a,data)
            else:raise ValueError('Unknown main workflow action')
        elif route=='create': result=m.create(data)
        elif route=='control': result=m.control(data['id'],data['action'])
        else: raise ValueError('Unknown revision action.')
    elif route=='list': result={'jobs':m.listing()}
    elif route=='song-context':
        from version_song_context import resolve
        result=resolve(a,get('kind'),get('id'))
    elif route=='source': result=m.view_source(get('kind'),get('id'))
    elif route=='job': result=m.status(get('id'))
    elif route=='output': h.file(m.media(get('id'),get('kind'))); return True
    else: raise ValueError('Unknown revision resource.')
    h.send_json(result);return True
