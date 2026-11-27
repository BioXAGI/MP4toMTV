"""候选图 tab: browse candidate images and click to pick one.

Candidate sets live in input/<song>/candidates*/index.json:
- shot sets  {"production": id, "shots": [n, ...]}: files shot-NNN-current.png / shot-NNN-cK.png (+ .json {job_id, request_id}).
  Picking puts the chosen image into the paused MTV production (its video is cleared so it is regenerated).
- character sets {"kind": "character", "song": ..., "items": [{"key": slug, "name": "董卓", "aliases": [...], "note": ..., "dna": ...}]}:
  files <slug>-cK.png. Picking approves that exact image in the KG (character-registry) as the character's default variant;
  picking again in the same set replaces the earlier pick's variant. Registry is backed up before each change.
Picks are recorded in index.json.
"""
import datetime, hashlib, json, re, shutil, time
from pathlib import Path, PureWindowsPath
from urllib.parse import parse_qs

class Picker:
    def __init__(self, a): self.a = a; self.root = Path(a.ROOT)
    def sets(self):
        out = []
        for idx in sorted((self.root / 'input').glob('*/candidates*/index.json')):
            d = json.loads(idx.read_text(encoding='utf-8')); folder = idx.parent; picks = d.get('picks', {}); items = []
            if d.get('kind') == 'character':
                for it in d['items']:
                    k = it['key']; cands = sorted(int(m.group(1)) for p in folder.glob(f'{k}-c*.png') if (m := re.search(r'-c(\d+)\.png$', p.name)))
                    items.append({'key': k, 'label': it['name'], 'files': {str(c): f'{k}-c{c}.png' for c in cands}, 'pick': picks.get(k)})
                desc = 'KG 角色'
            else:
                for n in d['shots']:
                    cands = sorted(int(m.group(1)) for p in folder.glob(f'shot-{n:03}-c*.png') if (m := re.search(r'-c(\d+)\.png$', p.name)))
                    files = ({'current': f'shot-{n:03}-current.png'} if (folder / f'shot-{n:03}-current.png').is_file() else {}) | {str(c): f'shot-{n:03}-c{c}.png' for c in cands}
                    items.append({'key': str(n), 'label': f'shot-{n:03}', 'files': files, 'pick': picks.get(str(n))})
                desc = '制作 ' + d['production'][:8]
            out.append({'id': f'{folder.parent.name}/{folder.name}', 'title': f'{folder.parent.name} · {desc} · {len(items)} 项', 'kind': d.get('kind', 'shot'), 'items': items, 'updated': idx.stat().st_mtime})
        return sorted(out, key=lambda s: -s['updated'])
    def folder(self, sid):
        f = (self.root / 'input' / sid).resolve()
        if not f.is_relative_to((self.root / 'input').resolve()) or not f.name.startswith('candidates') or not (f / 'index.json').is_file(): raise ValueError('Unknown candidate set.')
        return f
    def image(self, sid, name):
        if not re.fullmatch(r'[a-z0-9-]+-(current|c\d+)\.png', name or ''): raise ValueError('Invalid image name.')
        p = self.folder(sid) / name
        if not p.is_file(): raise ValueError('Image not found.')
        return p
    def pick(self, d):
        f = self.folder(d.get('set')); idx = json.loads((f / 'index.json').read_text(encoding='utf-8')); key, choice = str(d.get('key')), str(d.get('choice'))
        result = self.pick_character(f, idx, key, choice) if idx.get('kind') == 'character' else self.pick_shot(f, idx, int(key), choice)
        idx.setdefault('picks', {})[key] = choice; (f / 'index.json').write_text(json.dumps(idx, ensure_ascii=False, indent=1), encoding='utf-8')
        return result
    def pick_shot(self, f, idx, n, k):
        import mtv_studio as ms
        jid = idx['production']
        if n not in idx['shots']: raise ValueError('Shot not in this candidate set.')
        m = ms.MTV(self.a)
        with ms.LOCK:
            j = m.load(jid)
            if j['state'] in ms.LIVE and not j.get('control'): raise ValueError('Production is running; pause it before changing images.')
            st = j['shots'][n - 1]
            if k == 'current':
                prev = next((h for h in reversed(st.get('attempt_history', [])) if h.get('note') == 'original before candidate pick'), None)
                if prev: st['image'] = prev['image']; st['video'] = {}
            else:
                meta = json.loads((f / f'shot-{n:03}-c{int(k)}.json').read_text(encoding='utf-8')); job = self.a.job(meta['job_id'])
                if job['state'] != 'complete': raise ValueError('Candidate image is not finished.')
                if not any(h.get('note') == 'original before candidate pick' for h in st.get('attempt_history', [])):
                    st.setdefault('attempt_history', []).append({'image': st['image'], 'video': st['video'], 'note': 'original before candidate pick'})
                # payload stays the production's own (worker recomputes and compares); request_id points at the chosen candidate job
                st['image'] = {'request_id': meta['request_id'], 'payload': st['image']['payload'], 'job_id': job['id'], 'state': 'complete',
                               'progress': job.get('progress'), 'message': job.get('message'), 'error': None}
                st['video'] = {}
            st['state'] = 'pending'; j['events'].append({'at': time.time(), 'event': f'candidate pick shot {n}: {k}'}); m.save(j)
        return {'ok': True, 'key': n, 'pick': k}
    def pick_character(self, f, idx, key, k):
        it = next((x for x in idx['items'] if x['key'] == key), None)
        if not it or not re.fullmatch(r'\d+', k): raise ValueError('Unknown character or candidate.')
        src = f / f'{key}-c{k}.png'
        if not src.is_file(): raise ValueError('Candidate image not found.')
        R = self.root / 'character-registry'; ts = datetime.datetime.now(datetime.UTC).strftime('%Y%m%dT%H%M%SZ')
        shutil.copy2(R / 'index.json', R / 'backups' / f'index-before-pick-{key}-{ts}.json')
        dst = R / 'three-kingdoms' / key / f'{key}-{f.parent.name}-c{k}.png'; dst.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(src, dst)
        sha = hashlib.sha256(dst.read_bytes()).hexdigest(); vid = f'character:registry:{key}:{f.parent.name}-c{k}'
        appr = {'id': f'approval:{key}:{ts}', 'timestamp_utc': ts, 'user_statement': f'Picked {key}-c{k} in the 候选图 tab (Video Studio).',
                'scope': f'Only this exact image and outfit as {it["name"]} identity reference.', 'asset_id': vid, 'sha256': sha}
        reg = json.loads((R / 'index.json').read_text(encoding='utf-8'))
        c = next((x for x in reg['characters'] if x['slug'] == key), None)
        if not c:
            c = {'id': f'character:registry:{key}', 'slug': key, 'name': it['name'], 'realm': 'three-kingdoms', 'aliases': it.get('aliases', []), 'evidence_basis': 'romance_of_three_kingdoms',
                 'identity_status': 'named_in_source', 'songs': [idx.get('song', f.parent.name)], 'identity_note': it.get('note', ''), 'variants': []}
            reg['characters'].append(c)
        c['variants'] = [v for v in c['variants'] if not v.get('picked_from') == str(f.relative_to(self.root))]  # replace an earlier pick from this set
        c['variants'].append({'id': vid, 'status': 'approved_visual_reference', 'visual_approval': 'approved', 'identity_version': f'{f.parent.name}-c{k}', 'path': str(PureWindowsPath('three-kingdoms', key, dst.name)),
                              'sha256': sha, 'generator': 'qwen frame_edit candidate', 'approval': appr, 'prompt_dna': it.get('dna', ''), 'role': 'identity_reference_not_shot_first_frame', 'picked_from': str(f.relative_to(self.root))})
        c['default_variant_id'] = vid
        (R / 'index.json').write_text(json.dumps(reg, ensure_ascii=False, indent=2), encoding='utf-8')
        (R / 'approvals' / f'{key}-pick-{ts}.json').write_text(json.dumps({'timestamp_utc': ts, 'registered': [{'id': vid, 'sha256': sha, 'approval': appr}]}, ensure_ascii=False, indent=2), encoding='utf-8')
        return {'ok': True, 'key': key, 'pick': k, 'kg_id': vid}

def dispatch(h, a, path, query='', data=None):
    if not path.startswith('/api/candidates/'): return False
    p = Picker(a); route = path.removeprefix('/api/candidates/'); q = parse_qs(query); get = lambda k: q.get(k, [''])[0]
    if data is not None:
        if route == 'pick': h.send_json(p.pick(data)); return True
        raise ValueError('Unknown candidates action.')
    if route == 'sets': h.send_json({'sets': p.sets()}); return True
    if route == 'image': h.file(p.image(get('set'), get('name'))); return True
    raise ValueError('Unknown candidates resource.')
