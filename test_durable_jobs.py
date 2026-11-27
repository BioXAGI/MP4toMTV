import copy
import json
from pathlib import Path
import shutil
import subprocess
import threading
import socket
import base64
import hashlib
import pytest
from durable_jobs import Store,Worker,Rejected,canonical,digest,approve_media,retry,worker_lock
from durable_media import check_media,assemble_ready
from durable_ws import observe

@pytest.fixture
def setup(tmp_path):
    audio=tmp_path/'song.wav'; audio.write_bytes(b'audio')
    captions=tmp_path/'song.srt'; captions.write_text('1\n00:00:00,000 --> 00:00:01,000\nTest\n')
    manifest={'id':'test-v1','approval':{'version':'1','reviewer':'tester'},
      'audio':{'path':str(audio),'sha256':digest(audio)},'captions':{'path':str(captions),'sha256':digest(captions)},
      'width':160,'height':96,'fps':24,
      'shots':[{'id':'shot-1','approval':{'version':'1','reviewer':'tester'},'workflow_version':'test-1',
        'workflow':{'1':{'class_type':'SaveVideo','inputs':{}}},'output_node':'1','duration':1.0,'kg_refs':[]}]}
    store=Store(tmp_path/'jobs.sqlite3');store.add(manifest,tmp_path)
    return tmp_path,store,manifest

class Fake:
    def __init__(self): self.q=[];self.h={};self.calls=0;self.failure=None;self.source=None
    def queue(self): return self.q
    def history(self): return self.h
    def check_inputs(self,s): pass
    def progress(self,t): raise OSError('disconnected')
    def submit(self,g,t):
        self.calls+=1
        if self.failure=='rejected': raise Rejected('bad graph')
        self.q=[[1,'pid',g,{'mp4mtv_token':t},[]]]
        if self.failure=='lost': raise TimeoutError('lost ack')
        return 'pid'
    def done(self,error=False):
        self.h['pid']={'prompt':self.q[0],'status':{'status_str':'error' if error else 'success','completed':not error},
          'outputs':{'1':{'videos':[{'filename':'video.mp4','type':'output','subfolder':''}]}}}
        self.q=[]
    def download(self,m,p): shutil.copyfile(self.source,p)

def row(s): return s.shots()[0]

def test_idempotent_and_immutable(setup):
    root,s,m=setup
    assert s.add(m,root) is False
    changed=copy.deepcopy(m);changed['shots'][0]['workflow_version']='2'
    with pytest.raises(ValueError,match='immutable'): s.add(changed,root)
    assert len(s.shots())==1

def test_lost_ack_restart_no_duplicate(setup):
    root,s,m=setup;c=Fake();c.failure='lost';w=Worker(s,c,root)
    w.submit_one();assert row(s)['state']=='uncertain'
    s.db.close();s=Store(root/'jobs.sqlite3');w=Worker(s,c,root)
    w.reconcile();w.submit_one()
    assert row(s)['prompt_id']=='pid' and c.calls==1
    c.done();w.reconcile();assert row(s)['state']=='generated'
    assert not s.db.execute('SELECT * FROM lease').fetchall()

def test_missing_history_retains_lease(setup):
    root,s,m=setup;c=Fake();w=Worker(s,c,root);w.submit_one();c.q=[]
    w.reconcile();w.submit_one()
    assert row(s)['state']=='uncertain' and c.calls==1
    with pytest.raises(ValueError,match='uncertain'): retry(s,m['id'],'shot-1','tester')
    assert s.db.execute('SELECT * FROM lease').fetchone()

def test_intent_crash_before_post_is_held(setup):
    root,s,m=setup;c=Fake()
    with s.tx():
        s.update(row(s),state='submitting',token='crash')
        s.db.execute('INSERT INTO lease VALUES(1,?,?,?)',(m['id'],'shot-1','crash'))
    Worker(s,c,root).reconcile();Worker(s,c,root).submit_one()
    assert row(s)['state']=='uncertain' and c.calls==0

def test_foreign_queue_not_submitted(setup):
    root,s,m=setup;c=Fake();c.q=[[1,'foreign',{},{}]]
    Worker(s,c,root).submit_one();assert c.calls==0

def test_terminal_errors_bounded_manual_retries(setup):
    root,s,m=setup;c=Fake();w=Worker(s,c,root);w.submit_one();c.done(True);w.reconcile()
    assert row(s)['state']=='failed'
    retry(s,m['id'],'shot-1','tester');c.failure='rejected';w.submit_one()
    assert row(s)['state']=='rejected'
    with pytest.raises(ValueError,match='exhausted'): retry(s,m['id'],'shot-1','tester')
    assert c.calls==2

def test_changed_input_prevents_submission(setup):
    root,s,m=setup;source=root/'frame.png';source.write_bytes(b'frame')
    changed=copy.deepcopy(m);changed['id']='new';changed['shots'][0]['inputs']=[{'path':str(source),'sha256':digest(source)}]
    s.add(changed,root)
    with s.tx(): s.update(row(s),state='visual_hold')
    source.write_bytes(b'changed');c=Fake();Worker(s,c,root).submit_one()
    assert s.shots('new')[0]['state']=='input_hold' and c.calls==0

def test_qa_cannot_be_bypassed(setup):
    root,s,m=setup
    with pytest.raises(ValueError): approve_media(s,m['id'],'shot-1','tester','x')
    assemble_ready(s,root)
    assert not (root/'finished').exists()

def test_kg_reference_pinning(setup):
    root,s,m=setup;p=root/'costume-registry'/'approved.json';p.parent.mkdir();p.write_text('{"id":"costume1","version":2}')
    m['id']='kg-v1';m['shots'][0]['kg_refs']=[{'registry':'costume-registry','id':'costume1','version':2,'path':str(p),'sha256':digest(p)}]
    s.add(m,root)
    assert json.loads(s.shots('kg-v1')[0]['spec'])['kg_refs'][0]['version']==2
    m['id']='kg-v2';m['shots'][0]['kg_refs'][0]['sha256']='wrong'
    with pytest.raises(ValueError):s.add(m,root)

def test_unknown_schema_preserved(tmp_path):
    import sqlite3
    p=tmp_path/'future.db';c=sqlite3.connect(p);c.execute('PRAGMA user_version=99');c.close()
    before=p.read_bytes()
    with pytest.raises(RuntimeError): Store(p)
    assert p.read_bytes()==before

def test_worker_lock_exclusive(tmp_path):
    with worker_lock(tmp_path/'gpu'):
        with pytest.raises(OSError):
            with worker_lock(tmp_path/'gpu'): pass

def make_media(root,name,source='testsrc2=size=160x96:rate=24',duration='1'):
    out=root/name
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i',source,'-t',duration,'-c:v','libx264','-pix_fmt','yuv420p',str(out)],check=True)
    return out

@pytest.mark.parametrize('source,issue',[('color=black:size=160x96:rate=24','black_output'),('color=red:size=160x96:rate=24','frozen_output')])
def test_black_and_frozen_hold(tmp_path,source,issue):
    p=make_media(tmp_path,'test.mp4',source)
    qa=check_media(p,1,tmp_path)
    assert not qa['pass'] and issue in qa['issues']

def test_decode_duration_failures(tmp_path):
    bad=tmp_path/'bad.mp4';bad.write_bytes(b'not video')
    assert not check_media(bad,1,tmp_path)['pass']
    p=make_media(tmp_path,'moving.mp4')
    assert 'duration_mismatch' in check_media(p,4,tmp_path)['issues']

def test_cpu_generation_qa_approval_assembly_and_recovery(setup,monkeypatch):
    root,s,m=setup
    # Replace initial placeholders before registering a new immutable input version.
    audio=root/'real.wav'
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','sine=frequency=440:sample_rate=48000','-t','1',str(audio)],check=True)
    m['id']='cpu-v1';m['audio']={'path':str(audio),'sha256':digest(audio)}
    s.add(m,root)
    with s.tx(): s.update(s.shots('test-v1')[0],state='visual_hold')
    c=Fake();c.source=make_media(root,'moving.mp4');w=Worker(s,c,root)
    w.submit_one();c.done();w.reconcile();w.collect()
    r=s.shots('cpu-v1')[0];assert r['state']=='visual_hold',dict(r)
    assemble_ready(s,root);assert not (root/'finished').exists()
    with pytest.raises(ValueError):approve_media(s,'cpu-v1','shot-1','tester','wrong')
    approve_media(s,'cpu-v1','shot-1','tester',r['output_hash'])
    import durable_jobs,sqlite3,sys
    active=root/'work'/'durable-jobs.sqlite3'
    active.parent.mkdir(exist_ok=True)
    target=sqlite3.connect(active);s.db.backup(target);target.close();s.db.close()
    monkeypatch.setattr(durable_jobs,'ROOT',root)
    monkeypatch.setattr(durable_jobs,'Comfy',lambda url:c)
    monkeypatch.setattr(sys,'argv',['durable_jobs.py','run','--once'])
    durable_jobs.main()
    s=Store(active)
    event=json.loads(s.db.execute("SELECT detail FROM events WHERE song='cpu-v1' AND kind='visual_approval'").fetchone()[0])
    assert event['sha256']==r['output_hash'] and event['shot_hash']==r['hash'] and event['reviewer']=='tester'
    assert set(event['checks'])=={'identity','anatomy','costume','continuation_seam'}
    song=s.db.execute("SELECT * FROM songs WHERE id='cpu-v1'").fetchone()
    assert song['state']=='finished',dict(song)
    master=Path(song['output']);assert master.is_relative_to(root);assert check_media(master,1,root,True)['pass']
    initial=digest(master)
    # Simulate crash between directory publication and DB commit.
    with s.tx():s.db.execute("UPDATE songs SET state='assembling' WHERE id='cpu-v1'")
    s.db.close();s=Store(active);assemble_ready(s,root)
    assert digest(master)==initial
    assert s.db.execute("SELECT state FROM songs WHERE id='cpu-v1'").fetchone()[0]=='finished'
    assert digest(c.source)==r['output_hash']

def test_websocket_real_loopback_handshake_and_progress():
    server=socket.socket();server.bind(('127.0.0.1',0));server.listen()
    port=server.getsockname()[1]
    def serve():
        client,_=server.accept()
        with client:
            header=b''
            while b'\r\n\r\n' not in header:header+=client.recv(4096)
            key=header.decode().split('Sec-WebSocket-Key: ')[1].split('\r\n')[0]
            accept=base64.b64encode(hashlib.sha1((key+'258EAFA5-E914-47DA-95CA-C5AB0DC85B11').encode()).digest()).decode()
            client.sendall(('HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: '+accept+'\r\n\r\n').encode())
            payload=json.dumps({'type':'progress','data':{'prompt_id':'pid','value':2,'max':10}}).encode()
            client.sendall(bytes([129,len(payload)])+payload)
        server.close()
    t=threading.Thread(target=serve);t.start()
    assert observe(f'http://127.0.0.1:{port}','token')['data']['value']==2
    t.join(2)

def test_ambiguous_token_does_not_release_lease(setup):
    root,s,m=setup;c=Fake();w=Worker(s,c,root);w.submit_one()
    duplicate=copy.deepcopy(c.q[0]);duplicate[1]='other';c.q.append(duplicate)
    w.reconcile()
    assert row(s)['state']=='uncertain' and s.db.execute('SELECT * FROM lease').fetchone()

def test_history_only_recovers_lost_ack(setup):
    root,s,m=setup;c=Fake();c.failure='lost';w=Worker(s,c,root);w.submit_one();c.done()
    s.db.close();s=Store(root/'jobs.sqlite3');Worker(s,c,root).reconcile()
    assert row(s)['state']=='generated' and row(s)['prompt_id']=='pid' and c.calls==1

def test_download_failure_never_resubmits(setup):
    root,s,m=setup;c=Fake();w=Worker(s,c,root);w.submit_one();c.done();w.reconcile();w.collect()
    assert row(s)['state']=='collection_hold'
    retry(s,m['id'],'shot-1','tester');assert row(s)['state']=='generated'
    w.submit_one();assert c.calls==1

def test_tampered_approved_media_blocks_assembly(setup):
    root,s,m=setup;p=root/'tampered.mp4';p.write_bytes(b'changed')
    with s.tx():s.update(row(s),state='media_approved',output=str(p),output_hash='wrong')
    assemble_ready(s,root)
    song=s.db.execute('SELECT * FROM songs').fetchone()
    assert song['state']=='assembly_hold' and 'changed' in song['error']

def test_read_network_failure_never_submits(setup):
    root,s,m=setup;c=Fake()
    def fail():raise TimeoutError('offline')
    c.history=fail
    with pytest.raises(TimeoutError):Worker(s,c,root).tick(True)
    assert c.calls==0

@pytest.mark.parametrize('name',['CON','com2','LPT9','com¹','..','../escape','song/name'])
def test_invalid_windows_output_names_rejected(setup,name):
    root,s,m=setup;m['id']=name
    with pytest.raises(ValueError):s.add(m,root)

def test_casefold_song_and_shot_collisions_rejected(setup):
    root,s,m=setup;m['id']='TEST-V1'
    with pytest.raises(ValueError,match='collides'):s.add(m,root)
    m['id']='new';other=copy.deepcopy(m['shots'][0]);other['id']='SHOT-1';m['shots'].append(other)
    with pytest.raises(ValueError,match='Duplicate'):s.add(m,root)

def test_parallel_claim_with_fast_rejection_sends_once(setup):
    from concurrent.futures import ThreadPoolExecutor
    root,s,m=setup;c=Fake();c.failure='rejected';barrier=threading.Barrier(2)
    c.check_inputs=lambda spec:barrier.wait(timeout=5)
    def submit():
        other=Store(root/'jobs.sqlite3')
        try:Worker(other,c,root).submit_one()
        finally:other.db.close()
    with ThreadPoolExecutor(max_workers=2) as pool:
        a=pool.submit(submit);b=pool.submit(submit);a.result();b.result()
    assert c.calls==1 and row(s)['state']=='rejected'

def test_stale_lease_token_cannot_release_new_claim(setup):
    root,s,m=setup;c=Fake();w=Worker(s,c,root);w.submit_one();old=row(s)
    with s.tx():s.db.execute("UPDATE lease SET token='new-owner'")
    with s.tx():w.release(old)
    assert s.db.execute('SELECT token FROM lease').fetchone()[0]=='new-owner'

def test_active_record_without_lease_blocks_new_submission(setup):
    root,s,m=setup;c=Fake();w=Worker(s,c,root);w.submit_one();c.q=[]
    with s.tx():s.db.execute('DELETE FROM lease')
    m['id']='another';s.add(m,root);w.submit_one()
    assert c.calls==1

def test_workflow_hash_mutation_blocks_submit(setup):
    root,s,m=setup;spec=json.loads(row(s)['spec']);spec['workflow']['1']['inputs']['seed']=99
    with s.tx():s.update(row(s),spec=canonical(spec))
    c=Fake();Worker(s,c,root).submit_one()
    assert c.calls==0 and row(s)['state']=='input_hold' and 'hash changed' in row(s)['error']

def mark_fake_approved(s,root):
    p=root/'clip.mp4';p.write_bytes(b'fixture')
    with s.tx():s.update(row(s),state='media_approved',output=str(p),output_hash=digest(p),qa=canonical({'pass':True}))
    return p

def test_state_without_visual_event_cannot_assemble(setup):
    root,s,m=setup;mark_fake_approved(s,root);assemble_ready(s,root)
    song=s.db.execute('SELECT * FROM songs').fetchone()
    assert song['state']=='assembly_hold' and 'visual approval' in song['error']
    assert not (root/'finished').exists()

def test_workflow_mutation_invalidates_assembly_approval(setup):
    root,s,m=setup;mark_fake_approved(s,root)
    spec=json.loads(row(s)['spec']);spec['workflow_version']='changed'
    with s.tx():s.update(row(s),spec=canonical(spec))
    assemble_ready(s,root)
    song=s.db.execute('SELECT * FROM songs').fetchone()
    assert song['state']=='assembly_hold' and 'hash changed' in song['error']

def test_output_hash_edit_does_not_reuse_old_approval(setup):
    from durable_jobs import approval_binding
    root,s,m=setup;p=mark_fake_approved(s,root)
    with s.tx():s.event(m['id'],'shot-1','visual_approval',{'reviewer':'tester',**approval_binding(s,row(s)),'checks':['identity','anatomy','costume','continuation_seam']})
    p.write_bytes(b'changed output')
    with s.tx():s.update(row(s),output_hash=digest(p))
    assemble_ready(s,root)
    assert 'stale' in s.db.execute('SELECT error FROM songs').fetchone()[0]

def test_managed_path_escape_rejected(tmp_path):
    from durable_jobs import contained
    with pytest.raises(ValueError,match='escapes'):contained(tmp_path,'..','foreign')

def test_approval_rechecks_output_after_technical_scan(setup,monkeypatch):
    import durable_media
    root,s,m=setup;p=mark_fake_approved(s,root)
    with s.tx():s.update(row(s),state='visual_hold')
    def change(*a,**k):p.write_bytes(b'during QA');return {'pass':True}
    monkeypatch.setattr(durable_media,'check_media',change)
    with pytest.raises(ValueError,match='during approval'):approve_media(s,m['id'],'shot-1','tester',row(s)['output_hash'])
    assert row(s)['state']=='visual_hold'

def test_existing_final_directory_is_preserved(setup):
    from durable_jobs import approval_binding
    root,s,m=setup;mark_fake_approved(s,root)
    with s.tx():s.event(m['id'],'shot-1','visual_approval',{'reviewer':'tester',**approval_binding(s,row(s)),'checks':['identity','anatomy','costume','continuation_seam']})
    dest=root/'finished'/m['id'];dest.mkdir(parents=True);original=dest/'master.mp4';original.write_bytes(b'original')
    assemble_ready(s,root)
    assert original.read_bytes()==b'original'
    assert 'preserved' in s.db.execute('SELECT error FROM songs').fetchone()[0]

def test_changed_server_workflow_cannot_be_adopted(setup):
    root,s,m=setup;c=Fake();w=Worker(s,c,root);w.submit_one()
    c.q[0][2]=copy.deepcopy(c.q[0][2]);c.q[0][2]['1']['inputs']['seed']=123
    c.done();w.reconcile()
    assert row(s)['state']=='uncertain' and 'workflow differs' in row(s)['error']
    assert s.db.execute('SELECT * FROM lease').fetchone()

def test_terminal_history_does_not_release_still_queued_prompt(setup):
    root,s,m=setup;c=Fake();w=Worker(s,c,root);w.submit_one()
    q=list(c.q);c.done();c.q=q;w.reconcile()
    assert row(s)['state']=='queued' and s.db.execute('SELECT * FROM lease').fetchone()
    c.q=[];w.reconcile()
    assert row(s)['state']=='generated' and not s.db.execute('SELECT * FROM lease').fetchone()

def test_output_tampering_invalidates_pending_visual_approval(setup):
    root,s,m=setup;p=mark_fake_approved(s,root)
    with s.tx():s.update(row(s),state='visual_hold')
    before=row(s)['output_hash'];p.write_bytes(b'changed after QA')
    with pytest.raises(ValueError,match='hash'):approve_media(s,m['id'],'shot-1','tester',before)
    assert row(s)['state']=='visual_hold'
