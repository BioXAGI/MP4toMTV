"""Local MTV orchestration. Uses existing Studio jobs; never interrupts ComfyUI.

Only explicit start/resume launches work. JSON snapshots pin all inputs and prompts.
"""
import copy, hashlib, json, math, os, re, shutil, subprocess, sys, threading, time, uuid
from pathlib import Path
from urllib.parse import parse_qs
from guided_flow import Guided, AUDIO
from guided_creative import catalog
import mtv_render_settings as render_settings
from lyric_sync import parse_srt, read_lyrics, find_executable

LOCK = threading.RLock()
THREADS = {}
LIVE = {'running','waiting','pausing','cancelling'}

def song_choices(p):
    files=[x for x in p.iterdir() if x.is_file() and not x.is_symlink()]
    audio=sorted(x.name for x in files if x.suffix.lower() in AUDIO)
    lyrics=sorted(x.name for x in files if x.suffix.lower() in ['.srt','.lrc'] or (x.suffix.lower()=='.txt' and x.name not in ['render-audio.txt','title.txt','style.txt','scenes.txt','lyric-start.txt'] and not x.name.lower().endswith('.style.txt')))
    lock=p/'render-audio.txt'
    preferred=lock.read_text(encoding='utf-8-sig').strip() if lock.exists() else ''
    if preferred and (Path(preferred).name!=preferred or preferred not in audio):
        raise ValueError('Official audio in render-audio.txt is missing or invalid; refusing fallback.')
    selected=preferred or (audio[0] if len(audio)==1 else '')
    matching=Path(selected).stem+'.lyrics.txt' if selected else ''
    lyric=matching if matching in lyrics else 'lyrics.txt' if 'lyrics.txt' in lyrics else lyrics[0] if len(lyrics)==1 else ''
    return {'audio':audio,'lyrics':lyrics,'default_audio':selected,'default_lyrics':lyric,'audio_locked':bool(preferred)}

def fingerprint(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()).hexdigest()

def run(args,cwd=None,timeout=7200):
    p=subprocess.run([str(x) for x in args],cwd=cwd,capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=timeout,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    if p.returncode:raise RuntimeError((p.stderr or p.stdout)[-6000:])
    return p.stdout

def stamp(seconds):
    n=round(seconds*100);return f'{n//360000}:{n//6000%60:02}:{n//100%60:02}.{n%100:02}'

def ass_text(text):
    return text.replace('\\','\\\\').replace('{','\\{').replace('}','\\}').replace('\n','\\N')

class MTV:
    def __init__(self,a):
        self.a=a;self.root=a.ROOT;self.base=self.root/'work'/'mtv-studio';self.g=Guided(self.root)
    def folder(self,jid):return self.base/self.a.ident(jid)
    def load(self,jid):return self.a.read_json(self.folder(jid)/'manifest.json')
    def status(self,jid):
        j=self.load(jid);j['worker_alive']=bool(THREADS.get(jid) and THREADS[jid].is_alive())
        if j['state'] in LIVE and not j['worker_alive']:j['message']='Worker is stopped; Resume reconnects saved child jobs without duplicating them.'
        return j
    def save(self,j):
        j['updated']=time.time();self.a.write_json(self.folder(j['id'])/'manifest.json',j)
    def listing(self):
        with LOCK:return sorted([self.load(p.parent.name) for p in self.base.glob('*/manifest.json')],key=lambda j:j['created'],reverse=True)
    def references(self):
        # Reuse KG's approval rules, including exact variant/hash binding.
        return catalog(self.root)
    def public_refs(self):return [{k:v for k,v in r.items() if k not in ['path','registry','approval']} for r in self.references()]
    def refs(self,ids):
        index={r['id']:r for r in self.references()};out=[]
        if not isinstance(ids,list) or not 1<=len(ids)<=3 or len(set(ids))!=len(ids):raise ValueError('Select 1–3 distinct approved KG references per shot (identity includes its approved outfit).')
        for rid in ids:
            r=index.get(rid)
            if not r or not r['allowed'] or not r['available']:raise ValueError('Unavailable or unapproved KG reference: '+str(rid))
            if self.a.digest(r['path'])!=r['version']:raise ValueError('KG reference pixels changed: '+rid)
            out.append(r)
        return out
    def pin(self,path):return {'path':str(path),'sha256':self.a.digest(path)}
    def inputs(self,d):
        folder=self.g.folder_id(d['folder']);self.g.require_running(folder)
        audio=self.g.file(folder,d['audio']);lyric=self.g.file(folder,d['lyrics'])
        if audio.suffix.lower() not in AUDIO:raise ValueError('Select a song audio file.')
        if lyric.suffix.lower() not in ['.txt','.srt','.lrc']:raise ValueError('Lyrics must be UTF-8 TXT, SRT or LRC beside the selected audio.')
        meta=self.a.probe(audio);duration=float(meta['format']['duration'])
        if not any(s['codec_type']=='audio' for s in meta['streams']) or not 0.1<=duration<=1800:raise ValueError('Select audio between 0.1 seconds and 30 minutes.')
        inputs={'audio':self.pin(audio),'lyrics':self.pin(lyric)}
        if d.get('translation'):
            p=self.g.file(folder,d['translation'])
            if p.suffix.lower()!='.txt':raise ValueError('English translation must be a TXT file beside the song.')
            inputs['translation']=self.pin(p)
        return folder,inputs,duration
    def plan(self,d):
        folder,inputs,duration=self.inputs(d);refs=self.refs(d.get('reference_ids'))
        count=math.ceil(duration/(124/24));span=duration/count
        lines=read_lyrics(Path(inputs['lyrics']['path'])) if Path(inputs['lyrics']['path']).suffix.lower()=='.txt' else []
        binding=' '.join(f'Image {i+1}: {r["name"]}; role: {r["role"]}.' for i,r in enumerate(refs))
        model=d.get('image_model','qwen')
        if model not in ['qwen','klein']:raise ValueError('Select Qwen or Klein.')
        shots=[]
        for i in range(count):
            start=round(i*span,6);end=duration if i==count-1 else round((i+1)*span,6)
            frames=next(f for f in [39,56,73,90,107,124] if f/24+1e-6>=end-start)
            shots.append({'id':f'shot-{i+1:03}','start':start,'end':end,'frames':frames,'reference_ids':[r['id'] for r in refs],
                'make_frame':len(refs)>1,'image_model':model,'image_prompt':binding+' Compose one landscape cinematic first frame. Preserve the approved identity and outfit. Use the environment and pose only in their assigned roles. Clear face, natural anatomy, no text.',
                'prompt':'<Picture 1> The same subject moves naturally with a restrained, steady cinematic camera. Preserve the face, outfit and setting. No text.',
                'lyric_basis':lines[min(len(lines)-1,int(i*len(lines)/count))] if lines else ''})
        return {'folder':folder,'audio':d['audio'],'lyrics':d['lyrics'],'translation':d.get('translation',''),'source_inputs':inputs,'reference_versions':{r['id']:r['version'] for r in refs},'duration':duration,'seed':42,'shots':shots,
                'notice':'Local deterministic timing scaffold, not semantic AI direction or beat detection. Edit the visible prompts before Start. TXT lyrics use installed Whisper alignment; timing quality is reported. H3 shots are 512×288; final 1280×720 is an explicit resize. No mist/visualizer. Only source song audio is mixed.'}
    def validate(self,d):
        folder,inputs,duration=self.inputs(d);shots=d.get('shots');seed=d.get('seed',42)
        if d.get('source_inputs') and d['source_inputs']!=inputs:raise ValueError('Plan inputs changed; regenerate the plan for the selected recording and lyrics.')
        if type(seed)!=int or not 0<=seed<=2**53-10000:raise ValueError('Seed must be a nonnegative safe integer.')
        if not isinstance(shots,list) or not 1<=len(shots)<=400:raise ValueError('Use 1–400 shots.')
        clean=[];allrefs={};end=0
        for i,s in enumerate(shots):
            start=float(s['start']);stop=float(s['end']);frames=s['frames']
            if not all(math.isfinite(x) for x in [start,stop]) or abs(start-end)>0.001 or stop<=start or stop>duration+0.001:raise ValueError('Shot times must cover the song consecutively, without gaps or overlaps.')
            if type(frames)!=int or frames not in [39,56,73,90,107,124] or frames/24+0.001<stop-start:raise ValueError('Shot frames must cover its edit duration on H3’s native grid.')
            refs=self.refs(s.get('reference_ids'));allrefs.update({r['id']:r for r in refs})
            for ref in refs:
                pinned=d.get('reference_versions',{}).get(ref['id'])
                if pinned and pinned!=ref['version']:raise ValueError('Planned KG reference version changed; regenerate the plan.')
            make=s.get('make_frame');model=s.get('image_model','qwen')
            if type(make)!=bool or model not in ['qwen','klein']:raise ValueError('Invalid first-frame choice.')
            if make and model=='klein' and len(refs)!=2:raise ValueError('Klein needs exactly two references; choose Qwen for one or three.')
            if not make and len(refs)!=1:raise ValueError('Direct reference reuse needs one finished frame. Generate a composite frame for multiple references.')
            prompt=s.get('prompt','');ip=s.get('image_prompt','')
            if not isinstance(prompt,str) or not prompt.strip() or len(prompt)>6000 or '<Picture 1>' not in prompt or re.search(r'<(?:Picture [^1]|Video|Audio)',prompt):raise ValueError('Each video prompt must use only <Picture 1>, with at most 6000 characters.')
            if not isinstance(ip,str) or (make and not ip.strip()) or len(ip)>12000:raise ValueError('Enter an image prompt up to 12000 characters.')
            clean.append({'id':f'shot-{i+1:03}','start':start,'end':stop,'frames':frames,'reference_ids':[r['id'] for r in refs],'make_frame':make,'image_model':model,'image_prompt':ip,'prompt':prompt,'lyric_basis':str(s.get('lyric_basis',''))[:2000]});end=stop
            if d.get('planning',{}).get('contract_version') or isinstance(s.get('storyboard'),dict) and 'end_state' in s['storyboard']:
                from mtv_prompt_contract import validate_storyboard
                clean[-1]['storyboard']=validate_storyboard(s)
        if abs(end-duration)>0.001:raise ValueError('The final shot must end at the exact song duration.')
        render=render_settings.validate(d.get('render_settings',render_settings.DEFAULT),clean)
        return {'folder':folder,'inputs':inputs,'duration':duration,'seed':seed,'shots':clean,'references':list(allrefs.values()),'render_settings':render,'output_size':render['output_size'],'fps':24,'font':'Microsoft YaHei','font_size':56,'english_font_size':11,'planning':d.get('planning',{'kind':'rough_local_scaffold'})}
    def check(self,j):
        s=j['spec'];self.g.require_running(s['folder'])
        if fingerprint(s)!=j['spec_hash']:raise ValueError('Saved production specification changed; refusing to run.')
        for item in s['inputs'].values():
            if self.a.digest(item['path'])!=item['sha256']:raise ValueError('Song or lyric input changed. Create a new plan; originals were preserved.')
        for shot in s['shots']:self.refs(shot['reference_ids'])
        index={r['id']:r for r in self.references()}
        for r in s['references']:
            if index[r['id']]['version']!=r['version']:raise ValueError('Selected KG version changed. Create a new plan.')
    def start(self,d):
        if d.get('review_only') or d.get('planning',{}).get('review_only'):raise ValueError('This storyboard is review-only. Review the full plan before explicitly authorizing a separate production version.')
        spec=self.validate(d);key=fingerprint(spec);jid=fingerprint({k:v for k,v in spec.items() if k!='planning'})[:32]
        with LOCK:
            if (self.folder(jid)/'manifest.json').exists():return self.load(jid)
            from mtv_revisions import guard
            guard(self.a)
            if any(j['state'] in LIVE for j in self.listing()):raise ValueError('An MTV production is active. Pause it before starting another.')
            j={'id':jid,'spec':spec,'spec_hash':key,'created':time.time(),'state':'running','stage':'captions','message':'Production accepted','error':None,'control':None,'shots':[{'id':s['id'],'state':'pending','image':{},'video':{}} for s in spec['shots']],'captions':None,'output':None,'events':[{'at':time.time(),'event':'explicit_start'}]}
            self.save(j);self.launch(jid);return j
    def launch(self,jid):
        t=THREADS.get(jid)
        if t and t.is_alive():return
        t=threading.Thread(target=self.worker,args=(jid,),daemon=True,name='MTV-'+jid);THREADS[jid]=t;t.start()
    def control(self,jid,action):
        with LOCK:
            j=self.load(jid)
            if j.get('timing_only'):raise ValueError('Independent subtitle sessions cannot start or resume video production.')
            if action in ['pause','cancel']:
                if j['state']=='complete':return j
                j['control']=action;j['state']='pausing' if action=='pause' else 'cancelling';j['message']='Stops after the current owned operation; never interrupts ComfyUI.'
                if not THREADS.get(jid) or not THREADS[jid].is_alive():j['state']='paused' if action=='pause' else 'cancelled'
            elif action in ['resume','retry','approve_timing']:
                if j['state']=='complete':return j
                if action=='retry' and j['state']!='failed':raise ValueError('Retry is only for failed work.')
                self.check(j)
                from mtv_revisions import guard
                guard(self.a,exclude=jid)
                if action=='approve_timing':
                    if j['state']!='timing_review' or not j.get('captions'):raise ValueError('No lyric timing review is pending.')
                    j['timing_approved']=j['captions']['sha256']
                if any(x['id']!=jid and x['state'] in LIVE for x in self.listing()):raise ValueError('Another MTV production is active.')
                for shot in j['shots']:
                    for stage in ['image','video']:
                        st=shot[stage]
                        if st.get('job_id'):
                            child=self.a.job(st['job_id'])
                            if child['state'] in ['failed','cancelled']:
                                if action!='retry':raise ValueError('An owned shot failed; use Retry failed work.')
                                shot.setdefault('attempt_history',[]).append(copy.deepcopy(st));shot[stage]={'attempt':st.get('attempt',0)+1}
                j.update(state='running',control=None,error=None)
            else:raise ValueError('Unknown production action.')
            j['events'].append({'at':time.time(),'event':action});self.save(j)
            if action in ['resume','retry','approve_timing']:self.launch(jid)
            return j
    def stopped(self,jid):
        with LOCK:
            j=self.load(jid)
            if j.get('control'):
                j['state']='paused' if j['control']=='pause' else 'cancelled';j['message']='Stopped safely; completed work retained.';self.save(j);return True
        return False
    def patch(self,jid,**values):
        with LOCK:j=self.load(jid);j.update(values);self.save(j);return j
    def worker(self,jid):
        try:
            j=self.load(jid);self.check(j)
            if j['state']=='complete':return
            if self.stopped(jid):return
            if not j['captions']:
                self.patch(jid,stage='captions',message='Preparing timed lyrics locally')
                captions=self.captions(j);self.patch(jid,captions=captions)
            latest=self.load(jid)
            if latest['captions'].get('review_required') and latest.get('timing_approved')!=latest['captions']['sha256']:
                self.patch(jid,state='timing_review',stage='captions',message='Lyric timing needs review before any GPU generation. Inspect the cue text/times and explicitly approve, or supply corrected SRT.');return
            render=render_settings.for_spec(j['spec'])
            for i,s in enumerate(j['spec']['shots']):
                if self.stopped(jid):return
                self.check(self.load(jid))
                if s['make_frame']:
                    refs=[]
                    for r in self.refs(s['reference_ids']):refs.append(self.asset(jid,r))
                    payload={'pipeline':'frame_edit','model':s['image_model'],'stage':'start','references':refs,'prompt':s['image_prompt'],'negative_prompt':'','width':render['image_size'][0],'height':render['image_size'][1],'seed':j['spec']['seed']+i,'steps':25 if s['image_model']=='qwen' else 20,'cfg':1 if s['image_model']=='qwen' else 5}
                    image=self.child(jid,i,'image',payload)
                    if image is None:return
                    ref=self.asset(jid,{'id':'generated-'+image['id'],'path':image['output'],'version':image['output_sha256']})
                else:ref=self.asset(jid,self.refs(s['reference_ids'])[0])
                if self.stopped(jid):return
                payload={'pipeline':'director_r2v','references':[ref],'segments':[{'prompt':s['prompt'],'frames':s['frames']}],'seed':j['spec']['seed']+i,'width':render['video_size'][0],'height':render['video_size'][1],'fps':24,'steps':20,'cfg':1,'continuity':False}
                video=self.child(jid,i,'video',payload)
                if video is None:return
                with LOCK:
                    latest=self.load(jid);latest['shots'][i]['state']='complete';self.save(latest)
            if self.stopped(jid):return
            self.patch(jid,stage='editing',message='Editing to song duration, replacing generated audio, burning lyrics')
            output,qa=self.assemble(self.load(jid))
            if self.stopped(jid):return
            self.patch(jid,state='complete',stage='complete',message='MTV rendered; technical QA passed. Review visual identity, motion and lyric timing.',output=str(output),output_sha256=self.a.digest(output),qa=qa,error=None)
        except Exception as e:self.patch(jid,state='failed',error=str(e),message='Stopped on explicit error; completed shots retained. Retry only after checking the cause.')
        finally:
            with LOCK:
                if THREADS.get(jid) is threading.current_thread():
                    THREADS.pop(jid,None)
                    latest=self.load(jid)
                    # Resume can arrive just as a paused worker exits. Honor it once.
                    if latest['state'] in LIVE and not latest.get('control'):self.launch(jid)
    def asset(self,jid,r):
        key=fingerprint({'id':r['id'],'version':r['version']})
        with LOCK:
            j=self.load(jid);saved=j.setdefault('assets',{}).get(key)
            if saved:
                meta=self.a.read_json(self.a.asset_dir(saved['id'])/'asset.json')
                if meta['kind']!='image':raise ValueError('Saved reference is not an image.')
                return saved
            if self.a.digest(r['path'])!=r['version']:raise ValueError('Reference changed before import.')
            m=self.a.register(Path(r['path']),'image',r.get('name',r['id']));ref={'kind':'asset','id':m['id']};j['assets'][key]=ref;self.save(j);return ref
    def child(self,jid,i,stage,payload):
        with LOCK:
            j=self.load(jid);st=j['shots'][i][stage]
            if st.get('payload') and st['payload']!=payload:raise ValueError('Saved shot payload differs from the approved production snapshot.')
            st.setdefault('request_id',fingerprint({'production':jid,'shot':i,'stage':stage,'attempt':st.get('attempt',0)})[:32]);st['payload']=payload
            j.update(stage=stage,message=f'{i+1}/{len(j["shots"])} · {stage}');j['shots'][i]['state']=stage;self.save(j)
        while True:
            j=self.load(jid);st=j['shots'][i][stage]
            with LOCK, self.a.LOCK:
                existing=next((x for x in self.a.jobs() if x['request_id']==st['request_id']),None)
                if not existing:
                    if self.stopped(jid):return None
                    # Never inherit the unrelated-job return behavior of legacy frame routes.
                    active=any(x['state'] in self.a.ACTIVE for x in self.a.jobs())
                    q=self.a.api('/queue');busy=active or q['queue_running'] or q['queue_pending']
                    if not busy:existing=self.a.create_job({**payload,'request_id':st['request_id']})
                if existing and existing['request_id']!=st['request_id']:raise RuntimeError('Unrelated job returned; refusing to claim it.')
            if existing:
                with LOCK:
                    latest=self.load(jid);latest['shots'][i][stage].update(job_id=existing['id'],state=existing['state'],progress=existing.get('progress'),message=existing.get('message'),error=existing.get('error'));self.save(latest)
                if existing['state']=='complete':
                    if self.a.digest(existing['output'])!=existing['output_sha256']:raise ValueError('Completed shot output hash changed.')
                    return existing
                if existing['state'] in ['failed','cancelled']:raise RuntimeError(f'Shot {i+1} {stage}: '+str(existing.get('error') or existing.get('message')))
                if existing['state']=='uncertain':raise RuntimeError('Submission outcome uncertain; reconcile the existing Studio job before Retry. No duplicate submitted.')
            else:self.patch(jid,message='Waiting for the existing Studio/ComfyUI queue; no interruption or queue clearing.')
            time.sleep(3)
    def captions(self,j,folder=None,cues_override=None):
        folder=folder or self.folder(j['id']);folder.mkdir(parents=True,exist_ok=True);src=Path(j['spec']['inputs']['lyrics']['path']);duration=j['spec']['duration'];report=None
        if cues_override is not None:
            from mtv_timing import validate
            cues,_=validate(cues_override,duration);basis='manual timing override'
        elif src.suffix.lower()=='.srt':cues=parse_srt(src);basis='supplied SRT (timing not independently verified)'
        elif src.suffix.lower()=='.lrc':
            entries=[]
            for line in src.read_text(encoding='utf-8-sig').splitlines():
                times=re.findall(r'\[(\d+):(\d+(?:\.\d+)?)\]',line);text=re.sub(r'\[[^]]*\]','',line).strip()
                if text:
                    for m,s in times:entries.append((round((int(m)*60+float(s))*1000),text))
            entries.sort();cues=[(t,entries[i+1][0] if i+1<len(entries) else round(duration*1000),text) for i,(t,text) in enumerate(entries)];basis='supplied LRC (timing not independently verified)'
        else:
            out=folder/'aligned.mp4'
            run([sys.executable,self.root/'lyric_sync.py',j['spec']['inputs']['audio']['path'],src,'-o',out,'--subtitles-only','--preserve-audio'],cwd=self.root)
            cues=parse_srt(out.with_suffix('.srt'));report=self.a.read_json(out.with_suffix('.alignment.json'));basis='local Whisper: '+str(report.get('source','unknown'))+' · '+str(report.get('status','review required'))
        if not cues:raise ValueError('No timed lyric cues were produced.')
        previous=-1;previous_end=0
        for start,end,text in cues:
            if start<0 or (cues_override is None and start<previous_end) or start<previous or end<=start or start>=duration*1000 or end>duration*1000+1000 or len(text)>2000:raise ValueError('Invalid or overlapping lyric timing or text length; correct the supplied timed lyrics.')
            previous=start;previous_end=end
        trans=[]
        if 'translation' in j['spec']['inputs']:
            trans=read_lyrics(Path(j['spec']['inputs']['translation']['path']))
            if len(trans)!=len(cues):raise ValueError('English translation must have one line for every lyric cue.')
        header='[Script Info]\nScriptType: v4.00+\nPlayResX: 1280\nPlayResY: 720\nWrapStyle: 0\n[V4+ Styles]\nFormat: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding\nStyle: Chinese,Microsoft YaHei,56,&H00FFFFFF,&H00FFFFFF,&H00101010,&H80000000,0,0,0,0,100,100,0,0,1,2,1,2,50,50,62,1\nStyle: English,Microsoft YaHei,11,&H00FFFFFF,&H00FFFFFF,&H00101010,&H80000000,0,0,0,0,100,100,0,0,1,1,0,2,50,50,34,1\n[Events]\nFormat: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text\n'
        rows=[]
        for i,(start,end,text) in enumerate(cues):
            rows.append(f'Dialogue: 0,{stamp(start/1000)},{stamp(min(end/1000,duration))},Chinese,,0,0,0,,{ass_text(text)}')
            if trans:rows.append(f'Dialogue: 1,{stamp(start/1000)},{stamp(min(end/1000,duration))},English,,0,0,0,,{ass_text(trans[i])}')
        path=folder/'captions.ass';path.write_text(header+'\n'.join(rows)+'\n',encoding='utf-8-sig')
        return {'path':str(path),'sha256':self.a.digest(path),'basis':basis,'cues':len(cues),'cue_rows':cues,'alignment_report':report,'review_required':bool(report and (report.get('review_required',True) or 'proportional' in str(report.get('source','')).lower())),'visual_review_required':True}
    def assemble(self,j):
        self.check(j);folder=self.folder(j['id']);s=j['spec'];parts=[];render=render_settings.for_spec(s)
        ffmpeg=find_executable('ffmpeg',self.root/'tools')
        for i,shot in enumerate(s['shots']):
            child=self.a.job(j['shots'][i]['video']['job_id']);source=Path(child['output'])
            if self.a.digest(source)!=child['output_sha256']:raise ValueError('Shot media changed before assembly.')
            out=folder/f'edit-{i:04}.mp4';n=round(shot['end']*24)-round(shot['start']*24)
            run([ffmpeg,'-y','-v','error','-xerror','-i',source,'-map','0:v:0','-an','-vf',render_settings.final_filter(render),'-frames:v',n,'-c:v','libx264','-preset','fast','-crf','18','-pix_fmt','yuv420p',out])
            parts.append(out)
        (folder/'concat.txt').write_text(''.join(f"file '{p.name}'\n" for p in parts),encoding='utf-8')
        if self.a.digest(j['captions']['path'])!=j['captions']['sha256']:raise ValueError('Caption artifact changed before assembly.')
        shutil.copy2(j['captions']['path'],folder/'assembly-captions.ass')
        output=folder/'master.mp4';temp=folder/'master.partial.mp4'
        run([ffmpeg,'-y','-v','error','-xerror','-f','concat','-safe','1','-i','concat.txt','-i',s['inputs']['audio']['path'],'-map','0:v:0','-map','1:a:0','-vf','ass=assembly-captions.ass','-t',s['duration'],'-c:v','libx264','-preset','fast','-crf','18','-pix_fmt','yuv420p','-c:a','aac','-b:a','320k','-movflags','+faststart',temp.name],cwd=folder)
        run([ffmpeg,'-v','error','-xerror','-i',temp,'-f','null','-']);meta=self.a.probe(temp);video=next(x for x in meta['streams'] if x['codec_type']=='video');audio=next(x for x in meta['streams'] if x['codec_type']=='audio')
        if (video['width'],video['height'])!=tuple(render['output_size']) or abs(float(video['duration'])-s['duration'])>1/24+.01 or abs(float(audio['duration'])-s['duration'])>.06:raise ValueError('Final duration/dimensions differ from the song (one-frame tolerance).')
        temp.replace(output);dest=(self.root/'finished'/Path(s['folder']).name/('mtv-'+j['id'])).resolve()
        if not dest.is_relative_to((self.root/'finished').resolve()):raise ValueError('Invalid output folder.')
        dest.mkdir(parents=True,exist_ok=True)
        for src in [output,Path(j['captions']['path'])]:shutil.copy2(src,dest/src.name)
        qa={'render_settings':render,'upscale_method':'ordinary FFmpeg resampling; no learned super-resolution','full_decode':True,'video':video,'audio':audio,'song_duration':s['duration'],'audio_source_sha256':s['inputs']['audio']['sha256'],'generated_audio_included':False,'caption_sha256':j['captions']['sha256'],'visual_review_required':True}
        self.a.write_json(dest/'production.json',{'spec':s,'spec_hash':j['spec_hash'],'shots':j['shots'],'captions':j['captions'],'qa':qa})
        return dest/'master.mp4',qa
    def media(self,jid,kind):
        j=self.load(jid)
        if kind=='video':
            if j['state']!='complete':raise ValueError('MTV is not complete.')
            path=Path(j['output']);base=(self.root/'finished').resolve()
        elif kind=='captions':path=Path(j['captions']['path']);base=self.folder(jid).resolve()
        else:raise ValueError('Unknown output.')
        if not path.resolve().is_relative_to(base):raise ValueError('Output path escaped managed folder.')
        return path

def dispatch(h,a,path,query='',data=None):
    if not path.startswith('/api/mtv/'):return False
    m=MTV(a);route=path.removeprefix('/api/mtv/');q=parse_qs(query);get=lambda k:q.get(k,[''])[0]
    if route.startswith('revisions/'):
        from mtv_revisions import dispatch as revision_dispatch
        return revision_dispatch(h,a,route.removeprefix('revisions/'),get,data)
    if route.startswith('song-timing/'):
        from song_timing import dispatch as song_dispatch
        return song_dispatch(h,a,route.removeprefix('song-timing/'),get,data)
    if route=='promote-plan' and data is not None:
        from mtv_promote import promote
        h.send_json(promote(a,data));return True
    if route in ['saved-plans','load-saved-plan']:
        from mtv_saved import listing, reuse
        if route=='saved-plans' and data is None: result={'plans':listing(a)}
        elif route=='load-saved-plan' and data is not None: result=reuse(a,data)
        else: raise ValueError('Invalid saved-plan method.')
        h.send_json(result);return True
    if data is not None:
        if route in ['semantic','prepare-lyrics','import-plan','provider-check']:
            from mtv_planning import Planning,provider_status
            p=Planning(a)
            if route=='provider-check':result=provider_status(a.ROOT,verify=True)
            elif route=='import-plan':result=p.import_plan(data)
            else:result=p.start(data,'semantic' if route=='semantic' else 'lyrics')
        elif route=='timing-create':
            from mtv_timing import create
            result=create(m,data)
        elif route=='timing-save':
            from mtv_timing import save
            result=save(m,data)
        elif route=='timing-import':
            from mtv_timing import read_srt,validate,srt
            j=m.load(data['id']);cues,warnings=validate(read_srt(data['srt']),j['spec']['duration']);result={'cues':cues,'warnings':warnings,'srt':srt(cues)}
        elif route=='plan':result=m.plan(data)
        elif route=='start':result=m.start(data)
        elif route=='control':result=m.control(data['id'],data['action'])
        else:raise ValueError('Unknown MTV action.')
    elif route in ['planning','capabilities']:
        from mtv_planning import Planning,provider_status
        result=Planning(a).status(get('id')) if route=='planning' else provider_status(a.ROOT)
    elif route=='catalog':result={'references':m.public_refs(),'projects':m.g.projects()['projects'],'jobs':m.listing()}
    elif route=='song':
        folder=m.g.folder_id(get('folder'));result=song_choices(m.g.folder(folder));result.update(folder=folder,hold=m.g.production_hold(folder))
    elif route=='timing':
        from mtv_timing import get as timing_get
        result=timing_get(m,get('id'))
    elif route=='job':result=m.status(get('id'))
    elif route=='reference':
        refs=m.refs([get('id')]);h.file(Path(refs[0]['path']));return True
    elif route=='song-media':
        p=m.g.file(get('folder'),get('name'))
        if p.suffix.lower() not in AUDIO|{'.txt','.srt','.lrc'}:raise ValueError('Unsupported song preview.')
        h.file(p);return True
    elif route=='output':h.file(m.media(get('id'),get('kind')));return True
    else:raise ValueError('Unknown MTV resource.')
    h.send_json(result);return True
