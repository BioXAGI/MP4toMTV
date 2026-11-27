"""Small guided-home adapter. Existing professional endpoints remain untouched."""
from __future__ import annotations
import hashlib,json,mimetypes,os,shutil,subprocess,sys,time,uuid
from pathlib import Path
from urllib.parse import parse_qs,urlparse
from durable_jobs import Store,Worker,Comfy,worker_lock,digest,canonical,safe_id,approve_media,retry,contained
from durable_media import check_media,probe
from lyric_sync import find_executable,parse_srt

ROOT=Path(__file__).resolve().parent
AUDIO={'.wav','.mp3','.m4a','.aac','.flac','.ogg'}
IMAGES={'.png','.jpg','.jpeg','.webp','.bmp'}
PROCESSES={}

class Guided:
    def __init__(self,root=ROOT):
        self.root=Path(root).resolve();self.jobs=self.root/'work'/'guided-jobs'
    def production_hold(self,name):
        config=json.loads((ROOT/"guided-production-holds.json").read_text(encoding="utf-8"))
        return next((h["reason"] for h in config["holds"] if any(a.casefold() in name.casefold() for a in h["aliases"])),None)
    def require_running(self,name):
        reason=self.production_hold(name)
        if reason:raise ValueError(reason)
    def folder(self,name):
        base=(self.root/'input').resolve()
        raw=str(name).strip().strip('"')
        path=Path(raw.replace('\\','/'))
        if not raw or '..' in path.parts:raise ValueError('Choose a folder inside MP4MTV/input; parent traversal is not allowed.')
        p=(path if path.is_absolute() else base/path).resolve()
        if p==base or not p.is_relative_to(base):raise ValueError('Song folder must stay inside MP4MTV/input.')
        if not p.is_dir():raise ValueError('Song folder does not exist. Check the pasted path or refresh the list.')
        return p
    def folder_id(self,name):
        return self.folder(name).relative_to((self.root/'input').resolve()).as_posix()
    def projects(self):
        base=(self.root/'input').resolve();projects=[]
        if base.exists():
            for current,dirs,_ in os.walk(base,followlinks=False):
                dirs[:]=[d for d in dirs if not (Path(current)/d).is_symlink() and not (Path(current)/d).is_junction() and (Path(current)/d).resolve().is_relative_to(base)]
                for d in dirs:projects.append((Path(current)/d).relative_to(base).as_posix())
        return {'projects':sorted(projects),'gpu_enabled':os.environ.get('MP4MTV_GUIDED_GPU_ENABLED')=='1'}
    def inspect(self,name):
        folder=self.folder(name);files=[p for p in folder.iterdir() if p.is_file()]
        result={'folder':self.folder_id(name),'audio':[p.name for p in files if p.suffix.lower() in AUDIO],
          'images':[p.name for p in files if p.suffix.lower() in IMAGES],
          'lyrics':[p.name for p in files if p.suffix.lower()=='.txt' and ('lyric' in p.stem.lower() or '歌词' in p.stem or '歌詞' in p.stem)],
          'captions':[p.name for p in files if p.suffix.lower() in ('.srt','.ass')],
          'manifests':[p.name for p in files if p.name=='approved-manifest.json' or p.name.endswith('.durable.json')],
          'notices':[],'styles':['neon-particles','dots','neon-blocks','mirror-bars'],'missing_tools':[]}
        for name in ('ffmpeg','ffprobe'):
            try:find_executable(name,self.root/'tools')
            except FileNotFoundError:result['missing_tools'].append(name)
        for key,label in (('audio','Audio recording'),('images','Approved image'),('lyrics','Lyric text')):
            if not result[key]:result['notices'].append(label+' is missing from this folder. Files from parent or sibling folders are not selected automatically.')
        if len(result['audio'])>1:result['notices'].append('Several audio files were found. Choose the exact recording; nothing is selected automatically.')
        for key in ('audio-lock.json','render-audio.txt','style.txt','visual-dna.json'):
            p=folder/key
            if p.exists():result['notices'].append('Existing '+key+' is preserved. Guided selections create a separate version.')
        if not result['captions']:result['notices'].append('Timed captions are missing. Prepare and review an SRT in the professional subtitle editor, then save it in this song folder.')
        if not result['manifests']:result['notices'].append('Native video needs an approved shot manifest with locked characters, outfits and workflows. A folder of images alone cannot start native generation.')
        result['production_hold']=self.production_hold(result['folder'])
        if result['production_hold']:result['notices'].insert(0,result['production_hold'])
        return result
    def file(self,folder,name):
        base=self.folder(folder);p=contained(base,name)
        if Path(name).name!=name or not p.is_file():raise ValueError('Selected file no longer exists. Refresh the folder.')
        return p
    def job_path(self,id):return contained(self.jobs,safe_id(id)+'.json')
    def save(self,job):
        self.jobs.mkdir(parents=True,exist_ok=True)
        p=self.job_path(job['id']);temp=p.with_suffix('.'+uuid.uuid4().hex+'.tmp')
        with open(temp,'w',encoding='utf-8') as f:json.dump(job,f,ensure_ascii=False,indent=2);f.flush();os.fsync(f.fileno())
        os.replace(temp,p)
    def load(self,id):return json.loads(self.job_path(id).read_text(encoding='utf-8'))
    def launch(self,id):
        process=PROCESSES.get(id)
        if process and process.poll() is None:return
        log=open(self.jobs/(id+'.log'),'ab')
        try:
            PROCESSES[id]=subprocess.Popen([sys.executable,str(ROOT/'guided_flow.py'),'--worker',str(self.root),id],cwd=ROOT,stdout=log,stderr=log,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        finally:log.close()
    def start(self,payload):
        folder=payload['folder'];mode=payload['mode'];reviewer=str(payload.get('reviewer','')).strip()
        if mode not in ('still','native'):raise ValueError('Choose still-image or native-video MV.')
        if not reviewer or payload.get('reviewed') is not True:raise ValueError('Review the recording, captions and approved visual selection before starting.')
        self.require_running(folder)
        folder=self.folder_id(folder)
        self.require_running(folder)
        info=self.inspect(folder)
        if info['missing_tools']:raise ValueError('Install/configure these existing prerequisites first: '+', '.join(info['missing_tools']))
        if mode=='native':
            if os.environ.get('MP4MTV_GUIDED_GPU_ENABLED')!='1':raise ValueError('Native generation is disabled until the active production GPU handoff. No job has been submitted.')
            if Comfy().queue():raise ValueError('The GPU is busy with another production. Wait for its owner to hand it over; no job was registered.')
            path=self.file(folder,payload.get('manifest',''))
            if path.name not in info['manifests']:raise ValueError('Choose an approved shot manifest.')
            manifest=json.loads(path.read_text(encoding='utf-8-sig'))
            selected=self.file(folder,payload.get('audio',''))
            if digest(selected)!=manifest['audio']['sha256']:raise ValueError('Selected recording differs from the approved native plan. Choose its recording or approve a new plan.')
            id=manifest['id']
            with worker_lock(self.root/'work'/'durable-gpu'):
                store=Store(self.root/'work'/'durable-jobs.sqlite3')
                try:store.add(manifest,self.root)
                finally:store.db.close()
            job={'id':id,'folder':folder,'mode':mode,'state':'queued','reviewer':reviewer,'manifest_hash':digest(path),'manifest':str(path),'created':time.time()}
        else:
            prepared=None
            if payload.get('creative'):
                from guided_creative import Creative
                prepared=Creative(self.root).prepare(folder)
            selected={}
            for key in ('audio','image','lyrics','captions'):
                p=Path(prepared['image']) if key=='image' and prepared else self.file(folder,payload.get(key,''));selected[key]={'path':str(p),'sha256':digest(p)}
            if Path(selected['audio']['path']).suffix.lower() not in AUDIO or Path(selected['image']['path']).suffix.lower() not in IMAGES:raise ValueError('Choose a supported recording and image.')
            if Path(selected['captions']['path']).suffix.lower()!='.srt':raise ValueError('The existing still renderer requires reviewed SRT captions. Use Advanced to convert ASS.')
            if not parse_srt(Path(selected['captions']['path'])):raise ValueError('The selected SRT has no valid timed cues.')
            if prepared:
                if selected['audio']!=prepared['audio'] or selected['lyrics']!=prepared['lyrics']:raise ValueError('Recording/lyrics differ from the approved shot plan.')
                selected.update(prepared['extra_inputs'])
            style=payload.get('style','neon-particles')
            if style not in info['styles']:raise ValueError('Choose an available still-image style.')
            spec={'folder':folder,'mode':mode,'inputs':selected,'style':style}
            id='still-'+hashlib.sha256(canonical(spec).encode()).hexdigest()[:24]
            job={'id':id,**spec,'state':'queued','reviewer':reviewer,'created':time.time(),'attempts':0,'events':[{'kind':'input_approval','reviewer':reviewer,'at':time.time(),'spec_hash':hashlib.sha256(canonical(spec).encode()).hexdigest()}]}
        with worker_lock(self.root/'work'/'guided-index'):
            if self.job_path(id).exists():
                existing=self.load(id)
                if existing['folder']!=folder or existing['mode']!=mode:raise ValueError('This production ID belongs to another folder or mode. Use a new approved version.')
                return self.status(id)
            self.save(job);self.launch(id)
        return self.status(id)
    def status(self,id):
        job=self.load(id)
        if job['mode']=='native':
            store=Store(self.root/'work'/'durable-jobs.sqlite3')
            try:
                song=store.db.execute('SELECT * FROM songs WHERE id=?',(id,)).fetchone()
                job['state']=song['state'];job['error']=song['error'] or job.get('error');job['output']=song['output']
                job['shots']=[{k:r[k] for k in ('id','state','output_hash','error','prompt_id')} for r in store.shots(id)]
                job['approved']=sum(r['state']=='media_approved' for r in job['shots']);job['total']=len(job['shots'])
                if job['state']=='approved' and any(r['state']=='visual_hold' for r in job['shots']):job['state']='visual_hold'
            finally:store.db.close()
        else:
            try:
                with worker_lock(self.jobs/(id+'-run')):
                    if job['state']=='rendering':job['state']='interrupted';job['error']='The previous worker stopped. Resume safely from pinned inputs.'
            except OSError:pass
        job['production_hold']=self.production_hold(job['folder'])
        return job
    def list_jobs(self,folder):
        folder=self.folder_id(folder)
        return {'jobs':[self.status(p.stem) for p in sorted(self.jobs.glob('*.json')) if json.loads(p.read_text(encoding='utf-8')).get('folder')==folder]}
    def resume(self,id):
        job=self.status(id)
        self.require_running(job['folder'])
        if job['state'] in ('completed','finished','final_review'):return job
        if job['mode']=='still' and job.get('attempts',0)>=2:raise ValueError('Two render attempts used. Read the error and create a corrected input version.')
        self.launch(id);return self.status(id)
    def approve(self,payload):
        id=payload['id'];job=self.status(id);reviewer=str(payload.get('reviewer','')).strip()
        if not reviewer or payload.get('reviewed') is not True:raise ValueError('Complete visual review and enter your name.')
        if job['mode']=='native':
            with worker_lock(self.root/'work'/'durable-gpu'):
                store=Store(self.root/'work'/'durable-jobs.sqlite3')
                try:approve_media(store,id,payload['shot'],reviewer,payload['sha256'])
                finally:store.db.close()
            return self.status(id)
        with worker_lock(self.jobs/(id+'-run')):
            job=self.load(id)
            if job['state']=='completed':return job
            if job['state']!='final_review' or not job.get('qa',{}).get('pass') or payload.get('sha256')!=job.get('output_hash') or digest(job['output'])!=job['output_hash']:raise ValueError('Preview changed or is not ready for approval. Refresh before reviewing.')
            verify_inputs(job)
            dest=contained(self.root,'finished',Path(job['folder']).parts[0],id)
            if dest.exists():
                receipt=dest/'approval.json'
                saved=json.loads(receipt.read_text(encoding='utf-8')) if receipt.is_file() else {}
                if saved.get('id')!=id or saved.get('inputs')!=job['inputs'] or saved.get('output_hash')!=job['output_hash'] or digest(dest/'master.mp4')!=job['output_hash']:
                    raise ValueError('Finished folder already exists with different evidence; preserving it.')
                if not any(e.get('kind')=='visual_approval' and e.get('sha256')==job['output_hash'] for e in saved.get('events',[])):raise ValueError('Existing output has no matching visual approval.')
                job.update(state='completed',output=str(dest/'master.mp4'),events=saved['events']);self.save(job);return job
            stage=contained(self.root,'work','guided-media',id,'publish');stage.mkdir(parents=True,exist_ok=True)
            shutil.copy2(job['output'],stage/'master.mp4')
            shutil.copy2(job['inputs']['captions']['path'],stage/'captions.srt')
            job['events'].append({'kind':'visual_approval','at':time.time(),'reviewer':reviewer,'sha256':job['output_hash'],'checks':['identity','anatomy','costume','captions']})
            (stage/'approval.json').write_text(json.dumps(job,ensure_ascii=False,indent=2),encoding='utf-8')
            dest.parent.mkdir(parents=True,exist_ok=True);os.rename(stage,dest)
            job.update(state='completed',output=str(dest/'master.mp4'));self.save(job)
        return job
    def media(self,id,shot=''):
        job=self.status(id)
        if job['mode']=='native' and shot:
            store=Store(self.root/'work'/'durable-jobs.sqlite3')
            try:r=store.db.execute('SELECT output FROM shots WHERE song=? AND id=?',(id,shot)).fetchone();p=Path(r['output']) if r and r['output'] else None
            finally:store.db.close()
        else:p=Path(job['output']) if job.get('output') else None
        if not p or not p.is_file() or not p.resolve().is_relative_to(self.root):raise ValueError('No preview is available yet.')
        return p
    def open_finished(self,id):
        job=self.status(id)
        if job['state'] not in ('finished','completed'):raise ValueError('Finish the required reviews before opening the final folder.')
        folder=self.media(id).parent
        os.startfile(str(folder))
        return {'message':'Opened finished folder.'}

def verify_inputs(job):
    spec={k:job[k] for k in ('folder','mode','inputs','style')}
    fingerprint=hashlib.sha256(canonical(spec).encode()).hexdigest()
    if job['id']!='still-'+fingerprint[:24] or not any(e.get('kind')=='input_approval' and e.get('spec_hash')==fingerprint and e.get('reviewer') for e in job.get('events',[])):
        raise ValueError('Approved input version changed. Create a newly reviewed version.')
    for item in job['inputs'].values():
        if digest(item['path'])!=item['sha256']:raise ValueError('An approved input changed. Refresh and start a new version.')

def run_job(root,id):
    service=Guided(root)
    with worker_lock(service.jobs/(id+'-run')):
        job=service.load(id)
        if service.production_hold(job['folder']):return
        if job['mode']=='native':
            failures=0
            while True:
                if service.production_hold(job['folder']):return
                try:
                    with worker_lock(service.root/'work'/'durable-gpu'):
                        store=Store(service.root/'work'/'durable-jobs.sqlite3')
                        try:Worker(store,Comfy(),service.root).tick(submit=os.environ.get('MP4MTV_GUIDED_GPU_ENABLED')=='1',song=id)
                        finally:store.db.close()
                    failures=0
                    job.pop('error',None);service.save(job)
                except Exception as e:
                    failures+=1;job['error']='Recovery paused: '+str(e);service.save(job)
                    if failures>=3:return
                if service.status(id)['state']=='finished':return
                time.sleep(min(60,10*2**failures))
        if job['state'] in ('completed','final_review'):return
        try:
            verify_inputs(job)
            if job['attempts']>=2:raise ValueError('Two render attempts exhausted.')
            job.update(state='rendering',attempts=job['attempts']+1,error=None);service.save(job)
            folder=contained(service.root,'work','guided-media',id);folder.mkdir(parents=True,exist_ok=True)
            output=folder/('attempt-'+str(job['attempts'])+'.mp4')
            shutil.copy2(job['inputs']['captions']['path'],output.with_suffix('.srt'))
            command=[sys.executable,str(ROOT/'lyric_sync.py'),job['inputs']['image']['path'],job['inputs']['lyrics']['path'],'--audio',job['inputs']['audio']['path'],'-o',str(output),'--reuse-subtitles','--preserve-audio','--equalizer-style',job['style'],'--image-motion','static','--title',job['folder']]
            if 'scenes' in job['inputs']:command.extend(['--scenes',job['inputs']['scenes']['path']])
            subprocess.run(command,check=True,cwd=ROOT)
            expected=float(probe(job['inputs']['audio']['path'],service.root)['format']['duration'])
            qa=check_media(output,expected,service.root,True)
            qa['issues']=[i for i in qa['issues'] if i!='frozen_output'];qa['pass']=not qa['issues'];qa['intentional_still_image']=True
            verify_inputs(job)
            job.update(state='final_review' if qa['pass'] else 'technical_hold',output=str(output),output_hash=digest(output),qa=qa)
        except Exception as e:job.update(state='failed',error=str(e))
        service.save(job)

def dispatch(handler,request,post=False):
    if not request.path.startswith('/guided/'):return False
    service=Guided(os.environ.get('MP4MTV_GUIDED_ROOT',str(ROOT)));query=parse_qs(request.query);get=lambda key:query.get(key,[''])[0]
    try:
        route=request.path.removeprefix('/guided/')
        if post:
            origin=handler.headers.get('Origin','')
            if origin and urlparse(origin).hostname not in ('127.0.0.1','localhost'):raise ValueError('Use the local MP4MTV app for production actions.')
            data=handler.read_json()
            if route in ('action-assign','action-launch'):
                from action_library import Actions
                actions=Actions(service.root)
                result=actions.assign(data) if route=='action-assign' else actions.launch(data)
            elif route.startswith('creative-'):
                from guided_creative import Creative
                creative=Creative(service.root);method={'creative-start':'start','creative-edit':'edit','creative-approve-plan':'approve_plan','creative-images':'images','creative-resume':'resume','creative-approve-image':'approve_image','creative-existing':'existing'}.get(route)
                if not method:raise ValueError('Unknown planning action')
                result=getattr(creative,method)(data)
            elif route=='start':result=service.start(data)
            elif route=='resume':result=service.resume(data['id'])
            elif route=='approve':result=service.approve(data)
            elif route=='open':result=service.open_finished(data['id'])
            else:raise ValueError('Unknown guided action')
        else:
            if route in ('actions','action-detail','action-targets','action-bindings','action-launch-status'):
                from action_library import Actions
                actions=Actions(service.root)
                if route=='actions':result=actions.listing()
                elif route=='action-detail':result=actions.detail(get('id'))
                elif route=='action-targets':result=actions.targets()
                elif route=='action-bindings':result=actions.bindings(get('folder'))
                else:result=actions.launch_status(get('id'))
            elif route=='creative':
                from guided_creative import Creative
                result=Creative(service.root).status(get('folder'))
            elif route=='projects':result=service.projects()
            elif route=='project':result=service.inspect(get('folder'))
            elif route=='jobs':result=service.list_jobs(get('folder'))
            elif route in ('asset','media','creative-image','reference-image','action-preview'):
                if route=='action-preview':
                    from action_library import Actions
                    p=Actions(service.root).preview(get('id'))
                elif route=='reference-image':
                    from guided_creative import Creative
                    p=Creative(service.root).reference_preview(get('id'),get('version'))
                elif route=='creative-image':
                    from guided_creative import Creative
                    p=Creative(service.root).preview(get('folder'),get('shot'),get('hash'))
                else:p=service.file(get('folder'),get('name')) if route=='asset' else service.media(get('id'),get('shot'))
                if p.suffix.lower() not in AUDIO|IMAGES|{'.mp4','.webm','.srt','.ass','.txt'}:raise ValueError('This file type cannot be previewed.')
                size=p.stat().st_size;start=0;end=size-1;status=200
                range_header=handler.headers.get('Range','')
                if range_header:
                    import re
                    match=re.fullmatch(r'bytes=(\d+)-(\d*)',range_header)
                    if not match:raise ValueError('Unsupported media range')
                    start=int(match[1]);end=min(int(match[2]) if match[2] else end,end);status=206
                    if start>end:raise ValueError('Media range is outside the file')
                handler.send_response(status);handler.send_header('Content-Type',mimetypes.guess_type(p.name)[0] or 'application/octet-stream');handler.send_header('Content-Length',str(end-start+1));handler.send_header('Accept-Ranges','bytes')
                if status==206:handler.send_header('Content-Range',f'bytes {start}-{end}/{size}')
                handler.cors();handler.end_headers()
                with open(p,'rb') as f:
                    f.seek(start);remaining=end-start+1
                    while remaining:
                        block=f.read(min(1024*1024,remaining))
                        if not block:break
                        handler.wfile.write(block);remaining-=len(block)
                return True
            else:raise ValueError('Unknown guided page')
        handler.send_json(result)
    except (ValueError,OSError,KeyError,json.JSONDecodeError) as e:handler.send_json({'error':str(e)},400)
    except Exception as e:handler.send_json({'error':str(e)},500)
    return True

if __name__=='__main__':
    if len(sys.argv)==4 and sys.argv[1]=='--worker':run_job(Path(sys.argv[2]),sys.argv[3])
