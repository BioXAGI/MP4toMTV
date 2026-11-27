"""Read-only batch review for Director clips (e.g. one clip per MTV shot).

A batch is a JSON manifest in work/director-reviews/<name>.json:
  {"title": str, "master": "<path under finished/>" | null,
   "shots": [{"id", "start", "end", "lyric", "frame_asset" | "frame_job", "clip_job", "compare_job"?, "compare_label"?}]}
Media is served through existing routes (/media/<asset>/preview, /result/<job>/video); only the master needs a route here.
"""
import json, re
from pathlib import Path


def _dir(root): return Path(root) / 'work' / 'director-reviews'


def _name(name):
    if not isinstance(name, str) or not re.fullmatch(r'[a-z0-9-]{1,64}', name): raise ValueError('Invalid review name')
    return name


def batches(root):
    out = []
    for p in sorted(_dir(root).glob('*.json'), key=lambda p: p.stat().st_mtime, reverse=True):
        try:
            d = json.loads(p.read_text(encoding='utf-8'))
            out.append({'name': p.stem, 'title': d.get('title', p.stem), 'shots': len(d.get('shots', []))})
        except Exception:
            continue
    return out


def load(a, name):
    d = json.loads((_dir(a.ROOT) / (_name(name) + '.json')).read_text(encoding='utf-8'))
    states = {j['id']: j['state'] for j in a.jobs()}
    for s in d.get('shots', []):
        s['clip_state'] = states.get(s.get('clip_job'), 'missing')
        if s.get('compare_job'): s['compare_state'] = states.get(s['compare_job'], 'missing')
    master = d.get('master')
    d['master_ready'] = bool(master and _master_path(a, master).is_file())
    return d


def _master_path(a, master):
    base = (Path(a.ROOT) / 'finished').resolve(); p = (Path(a.ROOT) / master).resolve()
    if not p.is_relative_to(base) or p.suffix.lower() != '.mp4': raise ValueError('Invalid master path')
    return p


def master(a, name):
    d = json.loads((_dir(a.ROOT) / (_name(name) + '.json')).read_text(encoding='utf-8'))
    if not d.get('master'): raise ValueError('This batch has no master')
    return _master_path(a, d['master'])
