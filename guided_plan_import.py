"""Register a reviewed-source draft and hash-verified local candidates; never generate or approve."""
import argparse,copy,hashlib,json,shutil,time,uuid
from pathlib import Path
from PIL import Image
from guided_creative import Creative
from durable_jobs import canonical,digest

def import_draft(service, draft_path, manifest_path):
    draft_path=Path(draft_path).resolve(); manifest_path=Path(manifest_path).resolve()
    draft=json.loads(draft_path.read_text(encoding='utf-8'))
    manifest=json.loads(manifest_path.read_text(encoding='utf-8'))
    song=draft_path.parent.parent
    folder=service.g.folder_id(str(song))
    if not manifest_path.is_relative_to(song):raise ValueError('Manifest must be inside the selected song folder.')
    service.g.require_running(folder)
    inputs=draft['inputs']
    for v in inputs.values():
        path=Path(v['path']).resolve()
        if not path.is_relative_to(song) or digest(path)!=v['sha256']:raise ValueError('Selected recording or lyric hash mismatch.')
    refs=service.references(list(dict.fromkeys(r for s in draft['shots'] for r in s['reference_ids'])))
    pinned={b['id']:b for s in draft['shots'] for b in s['kg_bindings']}
    for r in refs:
        if r['version']!=pinned[r['id']]['version']:raise ValueError('Draft KG version differs from current reference.')
        r['role']=pinned[r['id']]['role']
    mapped={int(m['shot']):m for m in manifest['shots']}
    if len(mapped)!=len(draft['shots']):raise ValueError('Candidate manifest must cover every shot.')
    candidates=[]
    for n,s in enumerate(draft['shots'],1):
        m=mapped[n]; expected=s['images'][0]['library_file_id']
        if m['library_file_id']!=expected:raise ValueError('Candidate Library identity mismatch.')
        name=m['file_name']
        if Path(name).name!=name:raise ValueError('Candidate filename must be a basename.')
        source=song/'images'/name
        if source.exists():
            if digest(source)!=m['sha256']:raise ValueError('Candidate hash mismatch: '+name)
            with Image.open(source) as im:im.load();dimensions=list(im.size)
            if m.get('dimensions') and dimensions!=m['dimensions']:raise ValueError('Candidate dimensions mismatch.')
        else:source=None
        candidates.append((m,source))
    token=hashlib.sha256(canonical({'draft':digest(draft_path),'manifest':digest(manifest_path),'local':[m['sha256'] if p else None for m,p in candidates]}).encode()).hexdigest()
    with service.lock(folder):
        old=service.load(folder)
        if old and old.get('import_token')==token:return old
        if old and old['state'] in ('planning','imaging'):raise ValueError('Active worker must finish before importing.')
        if old and (old.get('plan_approval') or any(s.get('selected') for s in old['shots'])):raise ValueError('Existing approvals require explicit new-version review before reimport.')
        if old and old['inputs']!=inputs:raise ValueError('Live selected recording/lyrics differ from draft.')
        revision=max(draft.get('proposed_revision',1), (old or {}).get('revision',0)+1)
        history=None
        if old:
            history=service.base/(service.key(folder)+'-history-'+uuid.uuid4().hex+'.json')
            history.write_text(json.dumps(old,ensure_ascii=False,indent=2),encoding='utf-8')
        state={'folder':folder,'request_hash':'import-'+token,'import_token':token,'revision':revision,'inputs':inputs,'count':len(draft['shots']),'references':refs,'duration':draft['verified_audio_duration'],'timing_basis':draft['timing_basis'],'providers':{'provider':'Imported Codex candidate plan','planner':'existing KG draft','image_model':'existing Library candidates'},'state':'plan_review','plan_approval':None,'plan_attempts':0,'shots':[],'global_prompt':draft['global_prompt'],'continuity':draft.get('continuity'),'generation_hold':'Existing Library candidates are already generated. Import missing originals; do not regenerate.','import_source':{'draft':str(draft_path),'manifest':str(manifest_path),'history':str(history) if history else None},'events':[{'kind':'local_draft_import','at':time.time(),'provider_called':False}]}
        for n,(original,(m,source)) in enumerate(zip(draft['shots'],candidates),1):
            shot={k:copy.deepcopy(original[k]) for k in ('id','title','prompt','start','end','reference_ids','kg_bindings','lyric_basis','camera_composition') if k in original}
            shot.update(images=[],selected=None,attempts=0,external_candidate={**m,'local_available':bool(source)},image_state='candidate_unapproved' if source else 'local_original_missing')
            if source:
                dest=song/'guided-assets'/('plan-r'+str(revision))/(shot['id']+'-'+m['sha256']+'.png');dest.parent.mkdir(parents=True,exist_ok=True)
                if dest.exists() and digest(dest)!=m['sha256']:raise ValueError('Existing immutable copy changed.')
                if not dest.exists():shutil.copy2(source,dest)
                shot['images']=[{'path':str(dest),'sha256':m['sha256'],'library_file_id':m['library_file_id'],'source_path':str(source),'provenance':'Extracted candidate; bytes verified against delivered provenance manifest. Unapproved.','imported_at':time.time()}]
            state['shots'].append(shot)
        count=sum(bool(s['images']) for s in state['shots'])
        state['notice']=f'Imported existing KG plan: {count}/{len(candidates)} local candidates verified, {len(candidates)-count} originals missing. All images unapproved. Review this plan before image approval. Earlier rejected request is archived.'
        service.check(state);service.validate_shots(state['shots'],state);service.invalidate(state);service.save(state)
        return state

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('draft');parser.add_argument('manifest');args=parser.parse_args()
    s=import_draft(Creative(),args.draft,args.manifest)
    print(json.dumps({'state':s['state'],'revision':s['revision'],'shots':len(s['shots']),'local_candidates':sum(bool(x['images']) for x in s['shots']),'approved':sum(bool(x.get('selected')) for x in s['shots']),'history':s['import_source']['history']},ensure_ascii=True))
