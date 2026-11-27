"""Durable, opt-in ComfyUI worker. No production batch is imported automatically."""
from __future__ import annotations
import argparse
import contextlib
import hashlib
import json
import math
import unicodedata
import os
from pathlib import Path
import re
import shutil
import sqlite3
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

ROOT = Path(__file__).resolve().parent

def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False)

def digest(path):
    with open(path, 'rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()

def safe_id(value):
    if not isinstance(value, str) or not re.fullmatch(r'[\w-]{1,100}', value) or re.fullmatch(r'(CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³])',value,re.IGNORECASE):
        raise ValueError('IDs must be 1-100 letters, numbers, underscores or hyphens')
    if value != unicodedata.normalize('NFC',value):
        raise ValueError('IDs must use NFC Unicode normalization')
    return value


def contained(base,*parts):
    base=Path(base).resolve()
    path=base.joinpath(*parts)
    if not path.resolve().is_relative_to(base):
        raise ValueError('Output path escapes its managed directory')
    return path


def record_spec(row):
    spec=json.loads(row['spec'])
    if hashlib.sha256(canonical(spec).encode()).hexdigest()!=row['hash']:
        raise ValueError('Approved workflow/manifest hash changed')
    return spec


def approved_spec(store,row):
    spec=record_spec(row)
    song=store.db.execute('SELECT * FROM songs WHERE id=?',(row['song'],)).fetchone()
    if not song: raise ValueError('Missing approved song')
    song_spec=record_spec(song)
    original=next((shot for shot in song_spec['shots'] if shot['id']==row['id']),None)
    if original!=spec: raise ValueError('Shot no longer matches approved song manifest')
    verify_spec(song_spec)
    verify_spec(spec)
    return spec


def approval_binding(store,row):
    song=store.db.execute('SELECT hash FROM songs WHERE id=?',(row['song'],)).fetchone()
    return {'sha256':row['output_hash'],'shot_hash':row['hash'],'song_hash':song['hash'],
            'prompt_id':row['prompt_id'],'token':row['token']}


def require_visual_approval(store,row):
    binding=approval_binding(store,row)
    event=store.db.execute("SELECT detail FROM events WHERE song=? AND shot=? AND kind='visual_approval' ORDER BY id DESC LIMIT 1",(row['song'],row['id'])).fetchone()
    detail=json.loads(event['detail']) if event else {}
    if not detail.get('reviewer') or any(detail.get(k)!=v for k,v in binding.items()):
        raise ValueError('Missing or stale hash-bound visual approval')
    if set(detail.get('checks',[]))!={'identity','anatomy','costume','continuation_seam'}:
        raise ValueError('Incomplete visual approval checks')

class Store:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, timeout=30)
        self.db.row_factory = sqlite3.Row
        version = self.db.execute('PRAGMA user_version').fetchone()[0]
        if version not in (0, 1):
            raise RuntimeError('Unsupported schema; database left unchanged')
        if version == 0:
            if self.db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchone():
                raise RuntimeError('Unknown unversioned database; refusing migration')
            # SQLite backup includes committed WAL content and preserves any empty prior DB.
            if self.path.stat().st_size:
                backup = sqlite3.connect(str(path) + '.pre-v1-' + uuid.uuid4().hex + '.bak')
                self.db.backup(backup)
                backup.close()
            self.db.executescript('''
            BEGIN IMMEDIATE;
            CREATE TABLE songs(id TEXT PRIMARY KEY, spec TEXT NOT NULL, hash TEXT NOT NULL,
              state TEXT NOT NULL, output TEXT, error TEXT);
            CREATE TABLE shots(song TEXT, id TEXT, spec TEXT NOT NULL, hash TEXT NOT NULL,
              state TEXT NOT NULL, token TEXT, prompt_id TEXT, attempts INTEGER NOT NULL DEFAULT 0,
              output TEXT, output_hash TEXT, qa TEXT, error TEXT, progress TEXT,
              PRIMARY KEY(song,id));
            CREATE TABLE lease(id INTEGER PRIMARY KEY CHECK(id=1), song TEXT, shot TEXT, token TEXT);
            CREATE TABLE events(id INTEGER PRIMARY KEY, at REAL, song TEXT, shot TEXT, kind TEXT, detail TEXT);
            PRAGMA user_version=1;
            COMMIT;
            ''')
        self.db.execute('PRAGMA journal_mode=WAL')
        self.db.execute('PRAGMA synchronous=FULL')

    @contextlib.contextmanager
    def tx(self):
        self.db.execute('BEGIN IMMEDIATE')
        try:
            yield
            self.db.commit()
        except BaseException:
            self.db.rollback()
            raise

    def event(self, song, shot, kind, detail):
        self.db.execute('INSERT INTO events(at,song,shot,kind,detail) VALUES(?,?,?,?,?)',
                        (time.time(), song, shot, kind, canonical(detail)))

    def shots(self, song=None):
        return self.db.execute('SELECT * FROM shots' + (' WHERE song=?' if song else ''), (song,) if song else ()).fetchall()

    def update(self, row, **fields):
        self.db.execute('UPDATE shots SET ' + ','.join(k+'=?' for k in fields) + ' WHERE song=? AND id=?',
                        (*fields.values(), row['song'], row['id']))

    def add(self, manifest, root=ROOT):
        spec = json.loads(canonical(manifest))
        song = safe_id(spec['id'])
        if not spec.get('approval', {}).get('reviewer') or not spec['approval'].get('version'):
            raise ValueError('Song requires reviewer and approved input version')
        for key in ('audio', 'captions'):
            pin(spec[key], root)
        if Path(spec['captions']['path']).suffix.lower() not in ('.ass', '.srt'):
            raise ValueError('Use approved timed ASS or SRT captions')
        if not spec.get('shots'):
            raise ValueError('No shots')
        ids = set()
        for shot in spec['shots']:
            sid = safe_id(shot['id'])
            if sid.casefold() in ids:
                raise ValueError('Duplicate shot ID')
            ids.add(sid.casefold())
            if not shot.get('approval', {}).get('reviewer') or not shot['approval'].get('version'):
                raise ValueError('Every shot requires explicit input approval')
            if not shot.get('workflow_version') or not isinstance(shot.get('workflow'), dict) or not shot['workflow']:
                raise ValueError('Versioned API workflow required')
            if any('class_type' not in node or 'inputs' not in node for node in shot['workflow'].values()):
                raise ValueError('Use flattened Comfy API graph, not UI workflow')
            if not math.isfinite(shot.get('duration',0)) or not math.isfinite(shot.get('trim_start',0)) or shot.get('duration', 0) <= 0 or shot.get('trim_start', 0) < 0:
                raise ValueError('Positive shot duration and nonnegative trim required')
            if str(shot['output_node']) not in shot['workflow']:
                raise ValueError('Explicit output node required')
            for item in shot.get('inputs', []):
                pin(item, root)
            for ref in shot.get('kg_refs', []):
                if ref.get('registry') not in ('character-registry','scene-registry','costume-registry') or not ref.get('id') or not ref.get('version'):
                    raise ValueError('KG reference needs registry, id, version, path and sha256')
                pin(ref, root)
                if not Path(ref['path']).is_relative_to((Path(root)/ref['registry']).resolve()):
                    raise ValueError('KG reference must belong to its registry')
                # Retain approved registry evidence and exact file hash, never rewrite identities.
            for node in shot['workflow'].values():
                if node['class_type'] in ('LoadImage', 'LoadImageMask'):
                    image = node['inputs'].get('image')
                    if not any(i.get('comfy_name') == image for i in shot.get('inputs', [])):
                        raise ValueError('Every LoadImage must have a hash-pinned input with comfy_name')
        encoded = canonical(spec)
        h = hashlib.sha256(encoded.encode()).hexdigest()
        with self.tx():
            collision=next((r['id'] for r in self.db.execute('SELECT id FROM songs') if r['id'].casefold()==song.casefold() and r['id']!=song),None)
            if collision: raise ValueError('Song ID collides on Windows with '+collision)
            old = self.db.execute('SELECT hash FROM songs WHERE id=?', (song,)).fetchone()
            if old:
                if old['hash'] != h:
                    raise ValueError('Approved song is immutable; create a new versioned song ID')
                return False
            self.db.execute('INSERT INTO songs(id,spec,hash,state) VALUES(?,?,?,?)', (song, encoded, h, 'approved'))
            for shot in spec['shots']:
                raw = canonical(shot)
                self.db.execute('INSERT INTO shots(song,id,spec,hash,state) VALUES(?,?,?,?,?)',
                    (song, shot['id'], raw, hashlib.sha256(raw.encode()).hexdigest(), 'approved'))
            self.event(song, None, 'approved_inputs', {**spec['approval'],'manifest_hash':h})
        return True

def pin(item, root):
    p = Path(item['path'])
    p = (Path(root)/p).resolve() if not p.is_absolute() else p.resolve()
    if not item.get('sha256') or digest(p) != item['sha256']:
        raise ValueError('Missing/mismatched approved SHA256: '+str(p))
    item['path'] = str(p)

def verify_spec(spec):
    items = [spec[k] for k in ('audio','captions') if k in spec]
    items += spec.get('inputs', []) + spec.get('kg_refs', [])
    for item in items:
        if digest(item['path']) != item['sha256']:
            raise ValueError('Approved input changed: '+item['path'])

class Rejected(Exception):
    pass

class Comfy:
    def __init__(self, url='http://127.0.0.1:8000'):
        parsed = urllib.parse.urlsplit(url)
        if parsed.scheme != 'http' or parsed.hostname not in ('localhost','127.0.0.1'):
            raise ValueError('This worker supports loopback HTTP ComfyUI only')
        self.url = url.rstrip('/')
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def request(self, route, data=None):
        req = urllib.request.Request(self.url+route, data=canonical(data).encode() if data is not None else None,
                                     headers={'Content-Type':'application/json'})
        with self.opener.open(req, timeout=30) as response:
            return json.load(response)

    def queue(self):
        q = self.request('/queue')
        return q['queue_running'] + q['queue_pending']

    def history(self):
        return self.request('/history')

    def submit(self, graph, token):
        try:
            result = self.request('/prompt', {'prompt':graph,'client_id':token,
                'extra_data':{'mp4mtv_token':token}})
        except urllib.error.HTTPError as e:
            # Only a definite validation rejection is safe to release. All other errors are uncertain.
            if e.code == 400:
                raise Rejected(e.read().decode(errors='replace')) from e
            raise
        if not result.get('prompt_id'):
            raise RuntimeError('Submission outcome uncertain: response omitted prompt_id')
        return result['prompt_id']

    def download(self, metadata, path):
        query = {k:metadata[k] for k in ('filename','subfolder','type') if k in metadata}
        with self.opener.open(self.url+'/view?'+urllib.parse.urlencode(query), timeout=120) as response, open(path,'wb') as f:
            shutil.copyfileobj(response, f)

    def check_inputs(self, spec):
        for item in spec.get('inputs', []):
            if 'comfy_name' not in item:
                continue
            name = item['comfy_name'].replace('\\','/')
            query = urllib.parse.urlencode({'filename':name.rsplit('/',1)[-1],
                'subfolder':name.rsplit('/',1)[0] if '/' in name else '', 'type':'input'})
            with self.opener.open(self.url+'/view?'+query, timeout=30) as response:
                if hashlib.sha256(response.read()).hexdigest() != item['sha256']:
                    raise ValueError('Comfy input differs from approved local source: '+name)

    def progress(self, token):
        # Short-lived websocket observation; history is authoritative even if this fails.
        from durable_ws import observe
        return observe(self.url, token)

@contextlib.contextmanager
def worker_lock(path):
    """OS lock releases on process death; persisted GPU lease does NOT expire."""
    path = Path(str(path)+'.worker.lock')
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, 'a+b') as f:
        f.seek(0)
        if not f.read(1):
            f.write(b'0'); f.flush()
        f.seek(0)
        if os.name == 'nt':
            import msvcrt
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            yield
        finally:
            f.seek(0)
            if os.name == 'nt':
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(f, fcntl.LOCK_UN)

class Worker:
    def __init__(self, store, comfy, root=ROOT):
        self.s, self.c, self.root = store, comfy, Path(root)

    def release(self, row, token=None):
        self.s.db.execute('DELETE FROM lease WHERE song=? AND shot=? AND token=?', (row['song'],row['id'],token or row['token']))

    def reconcile(self):
        queue, history = self.c.queue(), self.c.history()
        for row in self.s.shots():
            if row['state'] not in ('submitting','uncertain','queued','running'):
                continue
            matches = {q[1] for q in queue if len(q)>3 and q[3].get('mp4mtv_token') == row['token']}
            matches.update(pid for pid,h in history.items() if len(h.get('prompt', []))>3 and h['prompt'][3].get('mp4mtv_token') == row['token'])
            if row['prompt_id']:
                matches.add(row['prompt_id'])
            with self.s.tx():
                current=self.s.db.execute('SELECT * FROM shots WHERE song=? AND id=?',(row['song'],row['id'])).fetchone()
                if current['token']!=row['token'] or current['state'] not in ('submitting','uncertain','queued','running'): continue
                if len(matches) != 1:
                    self.s.update(row,state='uncertain',error='No unique durable submission match; GPU lease retained')
                    continue
                pid = next(iter(matches))
                h = history.get(pid)
                evidence=[q for q in queue if q[1]==pid]
                if h: evidence.append(h.get('prompt',[]))
                try:
                    spec=approved_spec(self.s,current)
                    if any(len(item)<4 or item[3].get('mp4mtv_token')!=row['token'] or item[2]!=spec['workflow'] for item in evidence):
                        raise ValueError('Server submission token/workflow differs from approved intent')
                except (ValueError,OSError) as e:
                    self.s.update(row,state='uncertain',error=str(e))
                    continue
                self.s.update(row,prompt_id=pid)
                if any(q[1]==pid for q in queue):
                    self.s.update(row,state='queued',error=None)
                    continue
                if h and h.get('status',{}).get('status_str') == 'success' and h.get('status',{}).get('completed') is True:
                    self.s.update(row,state='generated',progress=canonical(h),error=None)
                    self.release(row)
                    self.s.event(row['song'],row['id'],'generated',{'prompt_id':pid})
                elif h and h.get('status',{}).get('status_str') == 'error':
                    self.s.update(row,state='failed',error=canonical(h['status']))
                    self.release(row)
                    self.s.event(row['song'],row['id'],'execution_error',h['status'])
                elif any(q[1] == pid for q in queue):
                    self.s.update(row,state='queued',error=None)
                else:
                    self.s.update(row,state='uncertain',error='Prompt absent from queue/history; do not retry')

    def submit_one(self, song=None):
        if self.s.db.execute('SELECT 1 FROM lease').fetchone() or self.s.db.execute("SELECT 1 FROM shots WHERE state IN ('submitting','uncertain','queued','running')").fetchone() or self.c.queue():
            return
        row = next((r for r in self.s.shots(song) if r['state']=='approved'), None)
        if row is None:
            return
        try:
            spec = approved_spec(self.s,row)
            self.c.check_inputs(spec)
        except Exception as e:
            with self.s.tx():
                self.s.update(row,state='input_hold',error=str(e))
            return
        token = uuid.uuid4().hex
        with self.s.tx():
            current=self.s.db.execute('SELECT * FROM shots WHERE song=? AND id=?',(row['song'],row['id'])).fetchone()
            if self.s.db.execute('SELECT 1 FROM lease').fetchone() or current['state']!='approved' or current['hash']!=row['hash'] or current['spec']!=row['spec'] or current['attempts']!=row['attempts']:
                return
            if self.s.db.execute("SELECT 1 FROM shots WHERE state IN ('submitting','uncertain','queued','running')").fetchone(): return
            self.s.db.execute('INSERT INTO lease VALUES(1,?,?,?)', (row['song'],row['id'],token))
            self.s.update(row,state='submitting',token=token,prompt_id=None,attempts=row['attempts']+1,error=None)
            self.s.event(row['song'],row['id'],'submission_intent',{'token':token})
        try:
            # Intent is fsynced BEFORE the non-idempotent POST.
            pid = self.c.submit(spec['workflow'],token)
        except Rejected as e:
            with self.s.tx():
                self.s.update(row,state='rejected',error=str(e))
                self.release(row,token)
                self.s.event(row['song'],row['id'],'validation_rejection',str(e))
        except Exception as e:
            with self.s.tx():
                self.s.update(row,state='uncertain',error=str(e))
                self.s.event(row['song'],row['id'],'uncertain_submission',str(e))
        else:
            with self.s.tx():
                self.s.update(row,state='queued',prompt_id=pid)
                self.s.event(row['song'],row['id'],'submitted',{'prompt_id':pid})

    def collect(self):
        from durable_media import check_media
        for row in self.s.shots():
            if row['state'] != 'generated':
                continue
            try:
                spec = approved_spec(self.s,row)
                output = json.loads(row['progress'])['outputs'][str(spec['output_node'])]
                files = [v for key in ('videos','gifs','images') for v in output.get(key,[]) if Path(v.get('filename','')).suffix.lower() in ('.mp4','.mov','.webm','.mkv')]
                if len(files) != 1:
                    raise ValueError('Expected exactly one video on approved output node')
                folder = contained(self.root,'work','durable-media',safe_id(row['song']),safe_id(row['id']))
                folder.mkdir(parents=True,exist_ok=True)
                if not re.fullmatch(r'[0-9a-f]{32}',row['token']): raise ValueError('Invalid persisted submission token')
                dest = contained(folder,row['token']+Path(files[0]['filename']).suffix.lower())
                part = contained(folder,dest.with_suffix('.partial').name)
                self.c.download(files[0],part)
                qa = check_media(part, spec['duration']+spec.get('trim_start',0), self.root)
                os.replace(part,dest)
                with self.s.tx():
                    self.s.update(row,state='visual_hold' if qa['pass'] else 'technical_hold',output=str(dest),output_hash=digest(dest),qa=canonical(qa),error=None)
                    self.s.event(row['song'],row['id'],'technical_qa',qa)
            except Exception as e:
                with self.s.tx():
                    self.s.update(row,state='collection_hold',error=str(e))
                    self.s.event(row['song'],row['id'],'collection_error',str(e))

    def tick(self, submit=False, song=None):
        self.reconcile()
        self.collect()
        from durable_media import assemble_ready
        assemble_ready(self.s,self.root)
        if submit:
            self.submit_one(song)
        for row in self.s.shots():
            if row['state']=='queued':
                try:
                    event = self.c.progress(row['token'])
                    if event and event.get('data',{}).get('prompt_id') == row['prompt_id']:
                        with self.s.tx():
                            self.s.update(row,progress=canonical(event))
                except (OSError,ValueError,TimeoutError):
                    pass  # disconnect recovery is the next queue/history reconciliation


def approve_media(store, song, shot, reviewer, expected_hash):
    from durable_media import check_media
    row = store.db.execute('SELECT * FROM shots WHERE song=? AND id=?',(song,shot)).fetchone()
    if not row or row['state'] != 'visual_hold' or not reviewer.strip():
        raise ValueError('Only technically passed media in visual_hold can be approved')
    if row['output_hash'] != expected_hash or digest(row['output']) != expected_hash:
        raise ValueError('Approval hash must match current output')
    spec = approved_spec(store,row)
    qa = check_media(row['output'],spec['duration']+spec.get('trim_start',0),ROOT)
    if not qa['pass']:
        raise ValueError('Technical QA no longer passes')
    with store.tx():
        current=store.db.execute('SELECT * FROM shots WHERE song=? AND id=?',(song,shot)).fetchone()
        if dict(current)!=dict(row) or digest(row['output'])!=expected_hash: raise ValueError('Media changed during approval')
        approved_spec(store,current)
        store.update(row,state='media_approved')
        store.event(song,shot,'visual_approval',{'reviewer':reviewer,**approval_binding(store,row),
            'checks':['identity','anatomy','costume','continuation_seam']})


def retry(store,song,shot,reviewer):
    row = store.db.execute('SELECT * FROM shots WHERE song=? AND id=?',(song,shot)).fetchone()
    if not row or row['state'] not in ('failed','rejected','collection_hold') or not reviewer.strip():
        raise ValueError('Only explicit terminal errors or collection errors may retry; uncertain jobs never retry')
    if row['attempts'] >= 2 and row['state'] != 'collection_hold':
        raise ValueError('Two submission attempts exhausted; use a revised approved song version')
    with store.tx():
        store.update(row,state='generated' if row['state']=='collection_hold' else 'approved',error=None)
        store.event(song,shot,'manual_retry',{'reviewer':reviewer,'previous_prompt_id':row['prompt_id']})


def main():
    p = argparse.ArgumentParser(description=__doc__)
    # One canonical store per project: alternate stores cannot bypass the durable GPU lease.
    p.add_argument('--url',default='http://127.0.0.1:8000')
    sub = p.add_subparsers(dest='command',required=True)
    sub.add_parser('status')
    sub.add_parser('recover',help='Reconcile known jobs and assemble approved media; never submit')
    a = sub.add_parser('retry-assembly'); a.add_argument('song'); a.add_argument('--reviewer',required=True)
    a = sub.add_parser('add'); a.add_argument('manifest',type=Path)
    a = sub.add_parser('run'); a.add_argument('--enable-submit',action='store_true'); a.add_argument('--once',action='store_true')
    for name in ('approve-media','retry'):
        a = sub.add_parser(name); a.add_argument('song'); a.add_argument('shot'); a.add_argument('--reviewer',required=True)
        if name=='approve-media':
            a.add_argument('--sha256',required=True)
            a.add_argument('--identity-anatomy-costume-seam-reviewed',action='store_true',required=True)
    args = p.parse_args()
    args.db = ROOT/'work'/'durable-jobs.sqlite3'
    if args.command=='status':
        if not args.db.exists():
            print('No durable jobs database; no jobs imported.'); return
        s=Store(args.db)
        print(json.dumps({'songs':[dict(r) for r in s.db.execute('SELECT id,state,output,error FROM songs')],
            'shots':[{k:r[k] for k in ('song','id','state','prompt_id','attempts','output','output_hash','qa','error','progress')} for r in s.shots()],
            'lease':[dict(r) for r in s.db.execute('SELECT * FROM lease')]},indent=2,ensure_ascii=False)); return
    lock = ROOT/'work'/'durable-gpu'
    if args.command in ('add','approve-media','retry','retry-assembly'):
        with worker_lock(lock):
            s=Store(args.db)
            if args.command=='add':
                print('Added' if s.add(json.loads(args.manifest.read_text(encoding='utf-8-sig'))) else 'Already registered')
            elif args.command=='approve-media':
                approve_media(s,args.song,args.shot,args.reviewer,args.sha256)
            elif args.command=='retry':
                retry(s,args.song,args.shot,args.reviewer)
            else:
                if not args.reviewer.strip(): raise ValueError('Reviewer required')
                with s.tx():
                    changed=s.db.execute("UPDATE songs SET state='approved',error=NULL WHERE id=? AND state='assembly_hold'",(args.song,))
                    if not changed.rowcount: raise ValueError('Song is not in assembly_hold')
                    s.event(args.song,None,'manual_assembly_retry',{'reviewer':args.reviewer})
            s.db.close()
        return
    failures=0
    while True:
        try:
            # Release between ticks so humans can add jobs and approve media while the worker runs.
            with worker_lock(lock):
                s=Store(args.db)
                try:
                    Worker(s,Comfy(args.url),ROOT).tick(submit=args.command=='run' and args.enable_submit)
                finally:
                    s.db.close()
            failures=0
        except (OSError,ValueError,RuntimeError) as e:
            failures+=1
            print('Worker paused:',str(e),flush=True)
            if failures>=3 or args.command=='recover' or args.once:
                raise
        if args.command=='recover' or args.once:
            return
        time.sleep(min(60,10*2**failures))

if __name__=='__main__':
    main()
