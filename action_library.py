"""Read-only motion catalog, explicit shot references, and bounded trusted Blender loader."""
import copy,hashlib,json,os,re,subprocess,sys,time,uuid
from pathlib import Path
from functools import lru_cache
from durable_jobs import digest,worker_lock
from guided_flow import ROOT

DATASET=Path(r'C:\Users\difen\Documents\Codex\2026-10-09\task\truebones-dance-batch-v2')
BLENDER=Path(r'C:\Program Files\Blender Foundation\Blender 4.3\blender.exe')
LOADER=Path(r'C:\Users\difen\.codex\skills\base21-rest-retarget\scripts\load_action.py')
LOADER_HASH='ca7435f9ddf7b1b4fbb7d81e3401a88d19d96de1cdcc5cd9aa876a1fc7b80b47'

def read(path):return json.loads(Path(path).read_text(encoding='utf-8-sig'))
def write(path,value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True);temp=path.with_suffix('.'+uuid.uuid4().hex+'.tmp')
    with temp.open('w',encoding='utf-8') as f:json.dump(value,f,ensure_ascii=False,indent=2);f.flush();os.fsync(f.fileno())
    os.replace(temp,path)
def within(root,path):
    p=Path(path).resolve()
    if not p.is_relative_to(Path(root).resolve()):raise ValueError('Asset outside the configured action library.')
    return p
def dance_type(name):
    for key,label in [('ballet','Ballet'),('hip.?hop','Hip hop'),('salsa','Salsa'),('waltz','Waltz'),('jazz','Jazz'),('break','Breakdance'),('disco','Disco'),('tango','Tango'),('samba','Samba'),('irish|jig','Irish / jig'),('swing','Swing'),('tapdanc|tapdance','Tap')]:
        if re.search(key,name,re.I):return label
    return 'Unclassified'

@lru_cache(maxsize=4)
def catalog_cached(root,stamp):
    base=Path(root);manifest=read(base/'manifest.json');items=[]
    for motion in manifest['motions']:
        if motion.get('compatibility')!='compatible':continue
        mid=motion['id']
        if not re.fullmatch(r'[A-Za-z0-9_.-]+',mid):raise ValueError('Invalid manifest motion identifier.')
        for target in ('male','female'):
            record=within(base,base/target/(mid+'.json'))
            if not record.is_file():continue
            r=read(record)
            if r.get('id')!=mid or r.get('target')!=target or r.get('source_sha256')!=motion['sha256']:raise ValueError('Action provenance mismatch: '+mid)
            output=within(base,r['output']);template=within(base,manifest['targets'][target])
            preview=next((base/target/(mid+s) for s in ('.mp4','.webm','.png','.jpg') if (base/target/(mid+s)).is_file()),None)
            aid=hashlib.sha256((target+':'+mid).encode()).hexdigest()[:24]
            items.append({'id':aid,'motion_id':mid,'name':motion['relative'].replace('\\','/'),'target':target,'dance_type':dance_type(mid),'classification':'filename-inferred, not verified choreography','source_family':motion['relative'].replace('\\','/').split('/')[0],'frames':r['frames'],'fps':r['fps'],'duration':round(r['frames']/r['fps'],3),'status':r['status'],'review_status':'unreviewed','production_approved':False,'flags':r.get('qa',{}).get('flags',[]),'qa':r.get('qa',{}),'version':r.get('profile',manifest['profile']),'sha256':r.get('output_sha256'),'source_sha256':motion['sha256'],'source':motion['source'],'output':str(output),'template':str(template),'template_sha256':manifest['target_sha256'][target],'record':str(record),'record_sha256':digest(record),'preview':str(preview) if preview else None})
    return items

class Actions:
    def __init__(self,root=ROOT,dataset=DATASET):self.root=Path(root).resolve();self.dataset=Path(dataset).resolve();self.work=self.root/'work'/'action-library'
    def items(self):
        stamp=tuple((self.dataset/p).stat().st_mtime_ns for p in ['manifest.json','summary.json','male','female'])
        return catalog_cached(str(self.dataset),stamp)
    def resolve(self,aid):
        if not re.fullmatch(r'[a-f0-9]{24}',str(aid)):raise ValueError('Invalid action ID.')
        item=next((i for i in self.items() if i['id']==aid),None)
        if not item:raise ValueError('Action not found.')
        return copy.deepcopy(item)
    def verify(self,item):
        for name,expected in [('output','sha256'),('template','template_sha256'),('record','record_sha256')]:
            p=within(self.dataset,item[name])
            if not p.is_file() or digest(p)!=item[expected]:raise ValueError('Missing or changed '+name+'; reference held for review.')
        if item['status']!='completed_review_required':raise ValueError('Action is not structurally converted.')
    def listing(self):
        return {'items':[{k:v for k,v in i.items() if k not in ('qa','output','template','record','preview')}|{'available':Path(i['output']).is_file(),'has_preview':bool(i['preview'])} for i in self.items()],'summary':read(self.dataset/'summary.json'),'limits':read(self.dataset/'final-report.json')['limits']}
    def detail(self,aid):
        i=self.resolve(aid)
        try:self.verify(i);i['available']=True
        except (OSError,ValueError) as e:i['available']=False;i['availability_error']=str(e)
        i['has_preview']=bool(i['preview']);i['preview_type']='video' if i['preview'] and Path(i['preview']).suffix in ('.mp4','.webm') else 'image'
        return {k:v for k,v in i.items() if k not in ('output','template','record','preview')}
    def preview(self,aid):
        i=self.resolve(aid)
        if not i['preview']:raise ValueError('No action-specific preview exists.')
        p=within(self.dataset,i['preview'])
        if not p.is_file():raise ValueError('Preview is missing.')
        return p
    def targets(self):
        from guided_creative import Creative
        c=Creative(self.root);result=[]
        for p in sorted(c.base.glob('*.json')):
            if '-history-' in p.name:continue
            s=read(p)
            if not s.get('shots') or not s.get('folder'):continue
            result.append({'folder':s['folder'],'revision':s['revision'],'plan_hash':c.plan_hash(s),'hold':c.g.production_hold(s['folder']),'shots':[{'id':x['id'],'title':x.get('title',x['id'])} for x in s['shots']]})
        return {'projects':result}
    def bindings(self,folder):
        from guided_creative import Creative
        c=Creative(self.root);folder=c.g.folder_id(folder);p=self.work/'shot-references'/(c.key(folder)+'.json')
        return read(p) if p.is_file() else {'folder':folder,'shots':{}}
    def assign(self,p):
        from guided_creative import Creative
        c=Creative(self.root);folder=c.g.folder_id(p['folder']);c.g.require_running(folder)
        with c.lock(folder):
            state=c.load(folder);c.check(state)
            if state['state'] in ('planning','imaging'):raise ValueError('Wait for active planning or image work.')
            if int(p['revision'])!=state['revision'] or p['plan_hash']!=c.plan_hash(state):raise ValueError('Plan changed; refresh song and shot choices.')
            if not any(x['id']==p['shot'] for x in state['shots']):raise ValueError('Choose an existing shot.')
            item=self.resolve(p['action_id']);self.verify(item)
            binding={k:item[k] for k in ('id','motion_id','name','target','version','sha256','source','source_sha256','template_sha256','record_sha256','flags')}
            binding.update(role='Action/motion reference only; never character identity, outfit, scene or pose approval.',status='unreviewed',production_approved=False,plan_revision=state['revision'],plan_hash=c.plan_hash(state))
            data=self.bindings(folder);old=data['shots'].get(p['shot'])
            if old and {k:v for k,v in old.items() if k!='assigned_at'}==binding:return {'binding':old,'unchanged':True}
            if old:data.setdefault('history',[]).append({'shot':p['shot'],'binding':old})
            binding['assigned_at']=time.time();data['shots'][p['shot']]=binding
            write(self.work/'shot-references'/(c.key(folder)+'.json'),data)
            return {'binding':binding,'unchanged':False}
    def launch(self,p):
        aid=p['action_id'];key=p['request_id']
        if not re.fullmatch(r'[a-f0-9-]{32,36}',str(key)):raise ValueError('Invalid launch request ID.')
        item=self.resolve(aid);self.verify(item)
        if not BLENDER.is_file() or not LOADER.is_file() or digest(LOADER)!=LOADER_HASH:raise ValueError('Trusted Blender loader unavailable or changed.')
        self.work.mkdir(parents=True,exist_ok=True)
        with worker_lock(self.work/'launch-state'):
            path=self.work/'launches'/(key+'.json')
            if path.exists():
                saved=read(path)
                if saved['action_id']!=aid:raise ValueError('Request ID already belongs to another action.')
                return saved
            for previous in (self.work/'launches').glob('*.json'):
                if read(previous)['state'] in ('queued','building','opening'):raise ValueError('A loader is already pending. Check its saved status before starting another.')
            receipt={'id':key,'action_id':aid,'state':'queued','created':time.time(),'action_sha256':item['sha256'],'dataset':str(self.dataset)};write(path,receipt)
            try:
                subprocess.Popen([sys.executable,str(Path(__file__).resolve()),'--worker',str(self.root),key],cwd=self.root,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            except OSError as e:receipt.update(state='failed',error=str(e));write(path,receipt)
            return receipt
    def launch_status(self,key):
        if not re.fullmatch(r'[a-f0-9-]{32,36}',str(key)):raise ValueError('Invalid launch request ID.')
        return read(self.work/'launches'/(key+'.json'))
    def build_command(self,item,dest):
        self.verify(item)
        if digest(LOADER)!=LOADER_HASH:raise ValueError('Trusted loader changed.')
        return [str(BLENDER),'--background','--factory-startup','--disable-autoexec','--threads','1',item['template'],'--python',str(LOADER),'--','--action',item['output'],'--output',str(dest)]

def run_loader(root,key):
    svc=Actions(root);r=svc.launch_status(key);p=svc.work/'launches'/(key+'.json')
    with worker_lock(svc.work/'loader-worker'):
        if r['state']!='queued':return
        r['state']='building';write(p,r)
        try:
            item=svc.resolve(r['action_id'])
            if item['sha256']!=r['action_sha256']:raise ValueError('Action changed after request.')
            dest=svc.work/'opened-scenes'/(key+'.blend');dest.parent.mkdir(parents=True,exist_ok=True)
            if dest.exists():raise ValueError('Preserve existing editable scene; no overwrite.')
            with dest.with_suffix('.log').open('w',encoding='utf-8') as log:
                subprocess.run(svc.build_command(item,dest),stdout=log,stderr=subprocess.STDOUT,check=True,timeout=180,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            if not dest.is_file():raise ValueError('Loader did not create a scene.')
            r.update(state='opening',scene=str(dest));write(p,r)
            subprocess.Popen([str(BLENDER),'--disable-autoexec',str(dest)])
            r.update(state='opened',scene=str(dest))
        except Exception as e:r.update(state='failed',error=str(e))
        write(p,r)

if __name__=='__main__' and len(sys.argv)==4 and sys.argv[1]=='--worker':run_loader(Path(sys.argv[2]),sys.argv[3])
