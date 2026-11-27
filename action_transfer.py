"""Local, isolated H3 action-transfer UI. No production scheduler is imported."""
import sys
import martial_arts
import walking
import studio_shell
import frame_tools
import director_r2v
import director_review
import mtv_studio
import image_mv
import chinese_music
import performer_studio
import mv_stitch
import singer
import youtube_studio
import candidate_picker
sys.path.append(r'D:\SongCover\ui')
import song_cover_bridge
import copy, hashlib, json, math, mimetypes, os, re, shutil, socket, subprocess, threading, time, uuid
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit, parse_qs, urlencode
import requests
from PIL import Image, ImageOps
from durable_ws import observe

ROOT = Path(__file__).resolve().parent
DATA = ROOT / 'work' / 'action-transfer'
TEMPLATE = ROOT / 'action-transfer' / 'workflow-api.json'
COMFY = 'http://127.0.0.1:8000'
PORT = 8795
LOCK = threading.RLock()
ACTIVE = {'preparing', 'submitting', 'uncertain', 'queued', 'running', 'cancelling', 'recovering'}
TOKEN = uuid.uuid4().hex
SESSION = requests.Session()
SESSION.trust_env = False

from safe_json import read_json, write_json

def ident(value):
    if not isinstance(value, str) or not re.fullmatch(r'[a-f0-9]{32}', value):
        raise ValueError('Invalid media or job ID')
    return value

def job_dir(jid): return DATA / 'jobs' / ident(jid)
def asset_dir(aid): return DATA / 'assets' / ident(aid)
def job(jid): return read_json(job_dir(jid) / 'job.json')
def save(j):
    j['updated'] = time.time()
    write_json(job_dir(j['id']) / 'job.json', j)
def change(jid, **values):
    with LOCK:
        j = job(jid); j.update(values); save(j); return j
def jobs():
    return sorted([read_json(p) for p in (DATA/'jobs').glob('*/job.json')], key=lambda j:j['created'], reverse=True)
def digest(path):
    h=hashlib.sha256()
    with open(path,'rb') as f:
        for b in iter(lambda:f.read(1024*1024), b''): h.update(b)
    return h.hexdigest()

def api(path, payload=None, timeout=15):
    r = SESSION.get(COMFY+path, timeout=timeout) if payload is None else SESSION.post(COMFY+path, json=payload, timeout=timeout)
    if not r.ok: raise RuntimeError(f'ComfyUI {r.status_code}: {r.text[:12000]}')
    return r.json()

def command(args, timeout=120):
    p = subprocess.run([str(x) for x in args], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=timeout)
    if p.returncode: raise ValueError(p.stderr[-6000:] or 'Media decoding failed')
    return p.stdout

def probe(path):
    return json.loads(command(['ffprobe','-v','error','-protocol_whitelist','file,pipe','-show_streams','-show_format','-of','json',path],30))

def fit_filter(width, height, pad=False):
    # scale preserves display aspect by updating SAR, even after the earlier
    # normalization. Reset SAR again AFTER the last scale/pad for square pixels.
    parts=['scale=trunc(iw*sar/2)*2:ih','setsar=1',f'scale={width}:{height}:force_original_aspect_ratio=decrease:force_divisible_by=2']
    if pad: parts.append(f'pad={width}:{height}:(ow-iw)/2:(oh-ih)/2')
    return ','.join(parts+['setsar=1'])

def preflight():
    if not shutil.which('ffmpeg') or not shutil.which('ffprobe'): raise ValueError('ffmpeg and ffprobe must be installed locally.')
    stats=api('/system_stats'); info=api('/object_info',timeout=30); graph=read_json(TEMPLATE)
    for node in graph.values():
        if node['class_type'] not in info: raise ValueError('Missing ComfyUI node: '+node['class_type'])
    for nid,key in [('1','unet_name'),('2','clip_name'),('3','vae_name')]:
        n=graph[nid]; options=info[n['class_type']]['input']['required'][key][0]
        if n['inputs'][key] not in options: raise ValueError('Missing installed model: '+n['inputs'][key])
    if not any(d.get('type')=='cuda' for d in stats.get('devices',[])): raise ValueError('ComfyUI is not using a CUDA GPU.')
    q=api('/queue')
    return {'ready':True,'device':stats['devices'][0]['name'],'running':len(q['queue_running']),'queued':len(q['queue_pending'])}

def local_source(path, kind):
    if not isinstance(path,str) or len(path)>2000: raise ValueError('Choose a local media file.')
    # Only ordinary drive paths. Reject URLs, UNC, device paths and NTFS streams.
    if not re.match(r'^[A-Za-z]:[\\/]',path) or ':' in path[2:]: raise ValueError('Use an absolute local drive path, not a URL or network path.')
    p=Path(path).resolve(strict=True)
    allowed={ 'image':{'.png','.jpg','.jpeg','.webp'}, 'video':{'.mp4','.mov','.mkv','.webm'} }
    if kind not in allowed or p.suffix.lower() not in allowed[kind] or not p.is_file(): raise ValueError('Unsupported media type. Use PNG/JPG/WebP or MP4/MOV/MKV/WebM.')
    if p.stat().st_size>300*1024*1024: raise ValueError('Media must be under 300 MB.')
    return p

def register(path, kind, label=None):
    aid=uuid.uuid4().hex; folder=asset_dir(aid); folder.mkdir(parents=True)
    original=folder/('original'+path.suffix.lower()); shutil.copyfile(path,original)
    m={'id':aid,'kind':kind,'name':label or path.name,'sha256':digest(original),'original':original.name}
    if kind=='image':
        with Image.open(original) as im:
            if im.width*im.height>40_000_000: raise ValueError('Image exceeds 40 megapixels.')
            im=ImageOps.exif_transpose(im).convert('RGB'); m.update(width=im.width,height=im.height)
            im.save(folder/'preview.png')
        m['preview']='preview.png'
    else:
        p=probe(original); v=next((s for s in p.get('streams',[]) if s.get('codec_type')=='video'),None)
        if not v: raise ValueError('No decodable video stream.')
        duration=float(v.get('duration') or p.get('format',{}).get('duration',0))
        if not math.isfinite(duration) or not 2<=duration<=600: raise ValueError('Video must be between 2 seconds and 10 minutes.')
        if v['width']*v['height']>3840*2160: raise ValueError('Video exceeds 4K. Use a smaller reference.')
        m.update(width=v['width'],height=v['height'],duration=duration)
        # A browser-compatible proxy is also a full decode validation; never stretches.
        command(['ffmpeg','-v','error','-xerror','-protocol_whitelist','file,pipe','-i',original,'-map','0:v:0','-vf',fit_filter(960,540),'-an','-c:v','libx264','-preset','veryfast','-crf','24','-pix_fmt','yuv420p','-movflags','+faststart',folder/'preview.mp4'],300)
        m['preview']='preview.mp4'
    write_json(folder/'asset.json',m); return m

def parameters(d):
    if d.get("pipeline")=="director_r2v": return director_r2v.parameters(sys.modules[__name__],d)
    if d.get("pipeline") in ["frame_edit","first_last"]: return frame_tools.parameters(sys.modules[__name__],d)
    if d.get("pipeline")=="walking": return walking.parameters(sys.modules[__name__],d)
    if d.get("pipeline")=="martial": return martial_arts.parameters(sys.modules[__name__],d)
    if d.get("pipeline", "transfer")!="transfer": raise ValueError("Invalid pipeline")
    video=read_json(asset_dir(d.get('video'))/'asset.json'); image=read_json(asset_dir(d.get('image'))/'asset.json')
    if video['kind']!='video' or image['kind']!='image': raise ValueError('Choose one motion video and one appearance image.')
    start=float(d.get('start',0)); frames=int(d.get('frames',124)); steps=int(d.get('steps',20)); seed=int(d.get('seed',42))
    if not math.isfinite(start) or start<0 or frames not in [56,73,90,107,124]: raise ValueError('Invalid start or duration.')
    if start+frames/24>video['duration']+.015: raise ValueError('Selected segment runs past the end of the reference video.')
    if not 1<=steps<=30 or not 0<=seed<=2**53-1: raise ValueError('Steps must be 1–30; seed must be a nonnegative safe integer.')
    mode=d.get('mode','human')
    if mode not in ['human','mannequin']: raise ValueError('Invalid reference mode.')
    ref_image_size=d.get('ref_image_size','max')
    if ref_image_size not in ['max','match']: raise ValueError('Reference image size must be max or match.')
    prompt=d.get('prompt','').strip()
    if not 20<=len(prompt)<=8000: raise ValueError('Enter a prompt between 20 and 8000 characters.')
    return dict(video=video['id'],image=image['id'],start=start,frames=frames,steps=steps,seed=seed,mode=mode,prompt=prompt,ref_image_size=ref_image_size,width=512,height=288,fps=24)

def build_graph(p, image_name, video_name, jid):
    g=copy.deepcopy(read_json(TEMPLATE))
    g['4']['inputs']['image']=image_name; g['5']['inputs']['file']=video_name
    g['9']['inputs'].update(prompt=p['prompt'],length=p['frames'],width=512,height=288,ref_image_size=p.get('ref_image_size','max'))
    g['11']['inputs']['noise_seed']=p['seed']; g['13']['inputs']['steps']=p['steps']
    g['17']['inputs']['filename_prefix']='video/action_transfer_'+ident(jid)
    return g

def upload(path, name):
    with open(path,'rb') as f:
        r=SESSION.post(COMFY+'/upload/image',files={'image':(name,f)},data={'type':'input','overwrite':'false'},timeout=90)
    if not r.ok: raise RuntimeError(f'ComfyUI upload {r.status_code}: {r.text[:5000]}')
    d=r.json(); return (d.get('subfolder','').strip('/')+'/' if d.get('subfolder') else '')+d['name']

def create_job(d):
    key=ident(d.get('request_id'))
    with LOCK:
        existing=jobs()
        for j in existing:
            if j['request_id']==key:
                previous=j['parameters'] if j['parameters'].get('pipeline') in ['martial','walking','frame_edit','first_last','director_r2v'] else {**j['parameters'],'ref_image_size':j['parameters'].get('ref_image_size','match')}
                if previous.get('pipeline')=='frame_edit':previous={**previous,'model':previous.get('model','qwen')}
                if parameters(d)!=previous: raise ValueError('This request ID already belongs to different references or settings. Refresh the page before starting a new job.')
                return j
        for j in existing:
            if j['state'] in ACTIVE:
                if d.get('pipeline')=='director_r2v': raise ValueError('A Studio job is already active; this Director draft was not submitted.')
                return j
        p=parameters(d)
        if p.get('pipeline')=='director_r2v':
            check=director_r2v.preflight(sys.modules[__name__])
            if not check['ready']: raise ValueError(check['error'])
            if check['running'] or check['queued']: raise ValueError('ComfyUI has another job; wait until its queue is empty.')
        elif p.get('pipeline') in ['frame_edit','first_last']:
            check=frame_tools.preflight(sys.modules[__name__],p['pipeline'],p.get('model','qwen'))
            if not check['ready']: raise ValueError(check['error'])
        elif p.get('pipeline')=='walking':
            check=walking.preflight(sys.modules[__name__])
            if not check['ready']: raise ValueError(check['error'])
        elif p.get('pipeline')=='martial':
            check=martial_arts.preflight(sys.modules[__name__],p['preset'])
            if not check['ready']: raise ValueError(check['error'])
        else: preflight()
        jid=uuid.uuid4().hex
        j=dict(id=jid,request_id=key,client_id=uuid.uuid4().hex,created=time.time(),state='preparing',message='Preparing Director image references' if p.get('pipeline')=='director_r2v' else 'Preparing first-frame image' if p.get('pipeline') in ['martial','walking','frame_edit','first_last'] else 'Preparing an aspect-fit motion segment',parameters=p,prompt_id=None,output=None,error=None)
        save(j)
        threading.Thread(target=prepare,args=(jid,),daemon=True).start()
        return j

def prepare(jid):
    try:
        j=job(jid); p=j['parameters']; folder=job_dir(jid)
        if p.get('pipeline')=='director_r2v':
            g=director_r2v.prepare(sys.modules[__name__],p,folder)
        elif p.get('pipeline') in ['frame_edit','first_last']:
            g=frame_tools.prepare(sys.modules[__name__],p,folder)
        elif p.get('pipeline')=='walking':
            g=walking.prepare(sys.modules[__name__],p,folder)
        elif p.get('pipeline')=='martial':
            g=martial_arts.prepare(sys.modules[__name__],p,folder)
        else:
            v=read_json(asset_dir(p['video'])/'asset.json'); im=read_json(asset_dir(p['image'])/'asset.json')
            src=asset_dir(v['id'])/v['original']
            command(['ffmpeg','-v','error','-xerror','-protocol_whitelist','file,pipe','-ss',p['start'],'-i',src,'-map','0:v:0','-vf','setpts=PTS-STARTPTS,fps=24,'+fit_filter(512,288,pad=True),'-frames:v',p['frames'],'-an','-c:v','libx264','-crf','16','-pix_fmt','yuv420p','-movflags','+faststart',folder/'motion.mp4'])
            vp=probe(folder/'motion.mp4')['streams'][0]
            if int(vp.get('nb_frames',0))!=p['frames']: raise ValueError('Decoded reference segment has fewer frames than requested.')
            shutil.copyfile(asset_dir(im['id'])/'preview.png',folder/'appearance.png')
            write_json(folder/'provenance.json',{'video':v,'image':im,'parameters':p,'template_sha256':digest(TEMPLATE),'motion_sha256':digest(folder/'motion.mp4'),'appearance_sha256':digest(folder/'appearance.png'),'processing':'Aspect-fit and black padding, original speed, silent; originals preserved.'})
            with LOCK:
                if job(jid)['state']=='cancelled': return
            image_name=upload(folder/'appearance.png','action_'+jid+'_appearance.png')
            video_name=upload(folder/'motion.mp4','action_'+jid+'_motion.mp4')
            g=build_graph(p,image_name,video_name,jid)
        write_json(folder/'workflow-api.json',g)
        with LOCK:
            if job(jid)['state']=='cancelled': return
            change(jid,state='submitting',message='Submitting once to ComfyUI')
            # Persist intent before sending. An ambiguous response is NEVER automatically retried.
            payload={'prompt':g,'client_id':j['client_id'],'extra_data':{'action_transfer_job':jid}}
            write_json(folder/'submission-intent.json',payload)
            try: result=api('/prompt',payload,timeout=60)
            except Exception as e:
                change(jid,state='uncertain',error=str(e),message='Submission response uncertain; reconciling without resubmission.'); return
            write_json(folder/'submission.json',result)
            if result.get('node_errors') or not result.get('prompt_id'): raise ValueError(json.dumps(result))
            change(jid,prompt_id=result['prompt_id'],state='queued',message='Queued in ComfyUI',error=None)
    except Exception as e:
        if job(jid)['state']!='cancelled': change(jid,state='failed',error=str(e),message='Preparation failed')

def reconcile(j):
    q=api('/queue'); pid=j.get('prompt_id'); jid=j['id']
    if not pid:
        candidates=q['queue_running']+q['queue_pending']
        history=api('/history?max_items=200')
        candidates += [h.get('prompt',[]) for h in history.values()]
        for row in candidates:
            if len(row)>3 and row[3].get('extra_pnginfo',{}).get('action_transfer_job')==jid: pid=row[1]
            if len(row)>3 and (row[3].get('action_transfer_job')==jid or row[3].get('client_id')==j['client_id']): pid=row[1]
        if not pid: return
        change(jid,prompt_id=pid,state='queued',error=None)
    h=api('/history/'+pid).get(pid)
    if h:
        write_json(job_dir(jid)/'history.json',h)
        status=h.get('status',{})
        if status.get('status_str')=='error':
            errors=[m[1] for m in status.get('messages',[]) if m[0] in ['execution_error','execution_interrupted']]
            cancelled=any(m[0]=='execution_interrupted' for m in status.get('messages',[]))
            change(jid,state='cancelled' if cancelled else 'failed',error=json.dumps(errors,ensure_ascii=False),message='Cancelled' if cancelled else 'ComfyUI execution failed'); return
        if status.get('status_str')=='success':
            if j['parameters'].get('pipeline')=='frame_edit':
                frame_tools.finish_image(sys.modules[__name__],j,h); return
            outputs=h.get('outputs',{}).get('7' if j['parameters'].get('pipeline')=='director_r2v' else '17',{})
            files=[f for values in outputs.values() if isinstance(values,list) for f in values if isinstance(f,dict) and f.get('filename','').endswith('.mp4')]
            if not files: raise ValueError('ComfyUI reported success but returned no MP4 from SaveVideo.')
            f=files[0]
            if f.get('type')!='output' or not f['filename'].startswith('action_transfer_'+jid): raise ValueError('Unexpected output provenance; refusing unrelated output.')
            r=SESSION.get(COMFY+'/view',params={k:f[k] for k in ['filename','subfolder','type'] if k in f},timeout=120); r.raise_for_status()
            out=job_dir(jid)/'result.mp4'; out.write_bytes(r.content)
            meta=probe(out); v=next(s for s in meta['streams'] if s['codec_type']=='video')
            if (v['width'],v['height'],int(v.get('nb_frames',0)))!=(j['parameters'].get('width',512),j['parameters'].get('height',288),j['parameters']['frames']): raise ValueError('Output dimensions/frame count differ from requested settings.')
            command(['ffmpeg','-v','error','-xerror','-i',out,'-f','null','-'])
            write_json(job_dir(jid)/'output-check.json',meta)
            change(jid,state='complete',message='Video rendered · technical checks passed',error=None,output=str(out),output_sha256=digest(out)); return
    running=any(r[1]==pid for r in q['queue_running']); pending=any(r[1]==pid for r in q['queue_pending'])
    latest=job(jid)
    if running:
        values={'state':'cancelling' if latest['state']=='cancelling' else 'running','connection':'connected'}
        if latest.get('connection')=='disconnected': values.update(error=None,message='Reconnected to the running ComfyUI job')
        change(jid,**values)
    elif pending: change(jid,state='cancelling' if latest['state']=='cancelling' else 'queued',message='Waiting in ComfyUI queue',connection='connected',error=None)
    elif j['state']=='cancelling': change(jid,state='cancelled',message='Removed from ComfyUI queue')
    else: change(jid,state='recovering',message='Job absent from queue/history; no automatic resubmission. Keep this record and inspect ComfyUI.',connection='connected')

def monitor():
    while True:
        try:
            for j in jobs():
                if j['state'] not in ACTIVE or j['state'] in ['preparing','submitting']: continue
                try: reconcile(j)
                except requests.RequestException as e: change(j['id'],connection='disconnected',error=str(e),message='ComfyUI disconnected; reconnecting. No new job will be submitted.')
                except Exception as e: change(j['id'],error=str(e),message='Could not reconcile job; retained for recovery.')
        except Exception as e:
            # Includes discovery and error-record writes: neither may kill the
            # monitor permanently and strand a finished ComfyUI job as running.
            print(f'Studio monitor retrying after {type(e).__name__}: {e}',file=sys.stderr,flush=True)
        time.sleep(3)

def record_progress(jid,event):
    with LOCK:
        j=job(jid); d=event.get('data',{}); typ=event.get('type')
        if j['state'] not in ACTIVE or not j.get('prompt_id') or d.get('prompt_id')!=j['prompt_id']: return
        if typ=='progress_state':
            running=[(nid,n) for nid,n in d.get('nodes',{}).items() if n.get('state')=='running']
            if not running: return
            nid,n=running[-1]; d={'node':nid,'value':n.get('value',0),'max':n.get('max',0)}
        elif typ not in ['progress','executing']: return
        nid=str(d.get('node') or j.get('node') or '')
        graph_path=job_dir(jid)/'workflow-api.json'
        name=read_json(graph_path if graph_path.exists() else TEMPLATE).get(nid,{}).get('class_type',nid)
        values={'node':nid,'message':'Executing '+name,'progress':None,'progress_updated':time.time()}
        maximum=d.get('max',0);value=d.get('value',0)
        if maximum and maximum>1:
            label='Sampling' if nid=='14' else name
            values.update(progress={'value':value,'max':maximum},message=f'{label} {value:g} / {maximum:g}')
        change(jid,**values)

def progress():
    while True:
        active=next((j for j in jobs() if j['state'] in ACTIVE),None)
        if active:
            try:
                event=observe(COMFY,active['client_id'],timeout=20)
                if event: record_progress(active['id'],event)
            except Exception: pass
        else: time.sleep(2)

def cancel(jid):
    with LOCK:
        j=job(jid)
        if j['state'] not in ACTIVE: return j
        if j['state']=='preparing': return change(jid,state='cancelled',message='Cancelled before submission')
        if not j.get('prompt_id'): raise ValueError('Submission is unresolved. Cancellation is unavailable until its exact ComfyUI job is known.')
        # This installed API atomically checks the ID under the queue lock.
        # There is deliberately no fallback to /interrupt or queue clear.
        result=api('/api/jobs/'+j['prompt_id']+'/cancel',{})
        return change(jid,state='cancelling',message='Cancellation requested for this job only',cancel_response=result)

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def send_json(self,data,status=200):
        body=json.dumps(data).encode(); self.send_response(status); self.send_header('Content-Type','application/json'); self.send_header('Content-Length',str(len(body))); self.send_header('Cache-Control','no-store'); self.end_headers(); self.wfile.write(body)
    def guard(self, post=False):
        host=self.headers.get('Host','')
        if host not in [f'127.0.0.1:{PORT}',f'localhost:{PORT}']: raise ValueError('Invalid local Host')
        origin=self.headers.get('Origin')
        if origin and origin not in [f'http://127.0.0.1:{PORT}',f'http://localhost:{PORT}']: raise ValueError('Cross-origin request denied')
        if self.headers.get('Sec-Fetch-Site')=='cross-site': raise ValueError('Cross-site request denied')
        if post and self.headers.get('X-Action-Token')!=TOKEN: raise ValueError('Refresh the page before submitting.')
    def file(self,path):
        total=path.stat().st_size; start=0; end=total-1; status=200
        rng=self.headers.get('Range')
        if rng:
            m=re.fullmatch(r'bytes=(\d+)-(\d*)',rng)
            if not m: self.send_error(416); return
            start=int(m[1]); end=min(int(m[2]) if m[2] else end,end); status=206
            if start>end: self.send_error(416); return
        self.send_response(status); self.send_header('Content-Type',mimetypes.guess_type(path.name)[0] or 'application/octet-stream')
        if path.suffix.lower() in ('.js','.css','.html'): self.send_header('Cache-Control','no-store')  # page scripts must never be stale
        self.send_header('Accept-Ranges','bytes'); self.send_header('Content-Length',str(end-start+1)); self.send_header('X-Content-Type-Options','nosniff')
        if status==206: self.send_header('Content-Range',f'bytes {start}-{end}/{total}')
        self.end_headers()
        with open(path,'rb') as f:
            f.seek(start); remaining=end-start+1
            while remaining:
                b=f.read(min(1024*1024,remaining)); self.wfile.write(b); remaining-=len(b)
    def do_GET(self):
        try:
            self.guard(); path=urlsplit(self.path).path; parts=path.strip('/').split('/')
            if song_cover_bridge.dispatch(self,sys.modules[__name__],path,urlsplit(self.path).query): return
            if mtv_studio.dispatch(self,sys.modules[__name__],path,urlsplit(self.path).query): return
            if image_mv.dispatch(self,sys.modules[__name__],path,urlsplit(self.path).query): return
            if chinese_music.dispatch(self,sys.modules[__name__],path,urlsplit(self.path).query): return
            if performer_studio.dispatch(self,sys.modules[__name__],path,urlsplit(self.path).query): return
            if mv_stitch.dispatch(self,sys.modules[__name__],path,urlsplit(self.path).query): return
            if singer.dispatch(self,sys.modules[__name__],path,urlsplit(self.path).query): return
            if youtube_studio.dispatch(self,sys.modules[__name__],path,urlsplit(self.path).query): return
            if candidate_picker.dispatch(self,sys.modules[__name__],path,urlsplit(self.path).query): return
            if path in studio_shell.PAGES:
                body=studio_shell.render(ROOT,path).encode('utf-8'); self.send_response(200); self.send_header('Content-Type','text/html; charset=utf-8'); self.send_header('Cache-Control','no-store'); self.send_header('Content-Length',str(len(body))); self.end_headers(); self.wfile.write(body)
            elif path=='/director-example.mp4': self.file(ROOT/'action-transfer'/'director-example.mp4')
            elif path=='/studio.css': self.file(ROOT/'action-transfer'/'studio.css')
            elif path in ['/frame-tools.css','/frame-common.js','/frame-edit.js','/first-last.js','/director-r2v.js','/mtv.js','/mtv-revisions.js','/image-mv.js','/chinese-music.js','/performer-studio.js','/mv-stitch.js','/singer.js','/youtube.js','/candidates.js']: self.file(ROOT/'action-transfer'/path[1:])
            elif path=='/api/director/preflight':
                try: self.send_json(director_r2v.preflight(sys.modules[__name__]))
                except Exception as e: self.send_json({'ready':False,'error':str(e)})
            elif path=='/api/director/assets': self.send_json(director_r2v.assets(sys.modules[__name__]))
            elif path=='/api/director/reviews': self.send_json({'batches':director_review.batches(ROOT)})
            elif len(parts)==4 and parts[:3]==['api','director','review']: self.send_json(director_review.load(sys.modules[__name__],parts[3]))
            elif len(parts)==4 and parts[:3]==['api','director','review-master']: self.file(director_review.master(sys.modules[__name__],parts[3]))
            elif len(parts)==3 and parts[0]=='result' and parts[2]=='director-audit': self.send_json(director_r2v.audit(sys.modules[__name__],parts[1]))
            elif len(parts)==4 and parts[0]=='result' and parts[2]=='director-reference':
                j=job(parts[1])
                if j['parameters'].get('pipeline')!='director_r2v' or parts[3] not in [str(i) for i in range(1,len(j['parameters']['references'])+1)]: raise ValueError('Invalid Director reference')
                self.file(job_dir(parts[1])/('reference-'+parts[3]+'.png'))
            elif path=='/api/frame/preset': self.send_json(read_json(ROOT/'action-transfer'/'frame-preset.json'))
            elif path=='/api/frame/preflight':
                try: self.send_json(frame_tools.preflight(sys.modules[__name__],parse_qs(urlsplit(self.path).query).get('pipeline',['frame_edit'])[0],parse_qs(urlsplit(self.path).query).get('model',['qwen'])[0]))
                except Exception as e: self.send_json({'ready':False,'error':str(e),'issues':[str(e)]})
            elif len(parts)==4 and parts[0]=='result' and parts[2]=='reference':
                if not parts[3].isdigit(): raise ValueError('Invalid reference slot')
                ref_path,_=frame_tools.original_reference(sys.modules[__name__],parts[1],int(parts[3])); self.file(ref_path)
            elif len(parts)==3 and parts[0]=='result' and parts[2]=='image':
                frame_tools.source(sys.modules[__name__],{'kind':'job','id':parts[1]}); self.file(job_dir(parts[1])/'result.png')
            elif path=='/api/walking/preflight':
                try: self.send_json(walking.preflight(sys.modules[__name__]))
                except Exception as e: self.send_json({'ready':False,'error':str(e),'issues':[str(e)]})
            elif path=='/api/martial/drafts/green-armored-corrected': self.send_json(read_json(ROOT/'action-transfer'/'drafts'/'green-armored-corrected.json'))
            elif path=='/api/martial/preflight':
                try: self.send_json(martial_arts.preflight(sys.modules[__name__],parse_qs(urlsplit(self.path).query).get('preset',['wushu_v5'])[0]))
                except Exception as e: self.send_json({'ready':False,'error':str(e),'issues':[str(e)]})
            elif path=='/api/state': self.send_json({'token':TOKEN,'jobs':jobs(),'output_root':str(DATA/'jobs')})
            elif path=='/api/example-prompt': self.send_json({'name':'Diaochan example — red/gold costume, green background, upper-body dance','mode':'human','prompt':read_json(TEMPLATE)['9']['inputs']['prompt']})
            elif path=='/api/preflight':
                try: self.send_json(preflight())
                except Exception as e: self.send_json({'ready':False,'error':str(e)})
            elif len(parts)==3 and parts[:2]==['api','asset']: self.send_json(read_json(asset_dir(parts[2])/'asset.json'))
            elif len(parts)==3 and parts[0]=='media' and parts[2]=='frame-preview':
                import io
                q=parse_qs(urlsplit(self.path).query); width=int(q.get('width',['1024'])[0]); height=int(q.get('height',['576'])[0])
                if (width,height) not in frame_tools.SIZES: raise ValueError('Invalid preview canvas')
                source_path,_=frame_tools.source(sys.modules[__name__],{'kind':'asset','id':parts[1]})
                with Image.open(source_path) as im:
                    preview=ImageOps.pad(im.convert('RGB'),(width,height),method=Image.Resampling.LANCZOS,color=(0,0,0)); buf=io.BytesIO(); preview.save(buf,format='PNG')
                body=buf.getvalue(); self.send_response(200); self.send_header('Content-Type','image/png'); self.send_header('Cache-Control','no-store'); self.send_header('Content-Length',str(len(body))); self.end_headers(); self.wfile.write(body)
            elif len(parts)==3 and parts[0]=='media' and parts[2]=='preview':
                folder=asset_dir(parts[1]); self.file(folder/read_json(folder/'asset.json')['preview'])
            elif len(parts)==3 and parts[0]=='result' and parts[2]=='video':
                j=job(parts[1])
                if j['state']!='complete': raise ValueError('Output is not ready')
                self.file(job_dir(j['id'])/'result.mp4')
            else: self.send_error(404)
        except (BrokenPipeError,ConnectionResetError,ConnectionAbortedError): pass
        except Exception as e: self.send_json({'error':str(e)},400)
    def do_POST(self):
        try:
            self.guard(True); path=urlsplit(self.path).path
            if song_cover_bridge.dispatch(self,sys.modules[__name__],path,urlsplit(self.path).query): return
            size=int(self.headers.get('Content-Length','0'))
            if path.startswith('/api/upload?'): raise ValueError('Invalid upload URL')
            if path=='/api/upload':
                if not 0<size<=300*1024*1024: raise ValueError('Upload limit is 300 MB')
                q=parse_qs(urlsplit(self.path).query); kind=q.get('kind',[''])[0]; ext=q.get('ext',[''])[0]
                if ext not in (['.png','.jpg','.jpeg','.webp'] if kind=='image' else ['.mp4','.mov','.mkv','.webm'] if kind=='video' else []): raise ValueError('Unsupported upload format')
                tmp=DATA/('upload-'+uuid.uuid4().hex+ext)
                try:
                    with open(tmp,'wb') as f:
                        remaining=size
                        while remaining:
                            b=self.rfile.read(min(1024*1024,remaining))
                            if not b: raise ValueError('Incomplete upload')
                            f.write(b); remaining-=len(b)
                    self.send_json(register(tmp,kind,q.get('name',['Uploaded reference'])[0][:200]))
                finally: tmp.unlink(missing_ok=True)
                return
            if not 0<size<=(2*1024*1024 if path.startswith(('/api/mtv/','/api/image-mv/','/api/chinese-music/','/api/performer-studio/','/api/mv-stitch/')) else 32768): raise ValueError('Invalid request size')
            d=json.loads(self.rfile.read(size))
            if mtv_studio.dispatch(self,sys.modules[__name__],path,data=d): return
            if image_mv.dispatch(self,sys.modules[__name__],path,data=d): return
            if chinese_music.dispatch(self,sys.modules[__name__],path,data=d): return
            if performer_studio.dispatch(self,sys.modules[__name__],path,data=d): return
            if mv_stitch.dispatch(self,sys.modules[__name__],path,data=d): return
            if singer.dispatch(self,sys.modules[__name__],path,data=d): return
            if youtube_studio.dispatch(self,sys.modules[__name__],path,data=d): return
            if candidate_picker.dispatch(self,sys.modules[__name__],path,data=d): return
            if path=='/api/import': self.send_json(register(local_source(d.get('path'),d.get('kind')),d['kind']))
            elif path=='/api/director/validate': self.send_json({'valid':True,'parameters':director_r2v.parameters(sys.modules[__name__],d),'submitted':False})
            elif path=='/api/run': self.send_json(create_job(d))
            elif path=='/api/cancel': self.send_json(cancel(d['id']))
            else: self.send_error(404)
        except Exception as e: self.send_json({'error':str(e)},400)

class LocalServer(ThreadingHTTPServer):
    allow_reuse_address = False
    def server_bind(self):
        if hasattr(socket, 'SO_EXCLUSIVEADDRUSE'):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

def main():
    DATA.mkdir(parents=True,exist_ok=True)
    # Bind first: prevents two workers acting on the same persisted jobs.
    server=LocalServer(('127.0.0.1',PORT),Handler)
    for j in jobs():
        if j['state']=='preparing': change(j['id'],state='failed',error='Service stopped during preparation; no submission was made.')
        elif j['state']=='submitting': change(j['id'],state='uncertain',message='Reconciling interrupted submission; never resubmitting automatically.')
    threading.Thread(target=monitor,daemon=True).start(); threading.Thread(target=progress,daemon=True).start()
    print(f'Action transfer: http://127.0.0.1:{PORT}',flush=True); server.serve_forever()

if __name__=='__main__': main()
