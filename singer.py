"""三国歌手: lip-sync a character portrait to a song section with InfiniteTalk (ComfyUI, local GPU).

Characters come from character-registry/three-kingdoms (accepted and candidate images) or an uploaded Studio asset.
One job at a time; it waits for ComfyUI/Studio to be idle and renders window by window (see infinitetalk.py).
Jobs: work/singer/<id>/job.json. Results: finished/<song>/singer-<id>/singer.mp4.
"""
import hashlib, math, re, threading, time, uuid, subprocess
from pathlib import Path
from urllib.parse import parse_qs
from PIL import Image, ImageOps
from guided_flow import Guided, AUDIO, IMAGES
from mtv_timing import read_srt
from song_timing import display_cues

LOCK = threading.RLock(); THREADS = {}; CANCEL = {}
LIVE = {'queued', 'running', 'cancelling'}
SIZES = {'832x480': (832, 480), '480x832': (480, 832)}
PROMPTS = {
    'male': 'A Three Kingdoms general sings this song with clear, expressive mouth movements matching every word, natural head motion and blinking, '
            'heartfelt expression, facing the camera, steady camera, upper-body portrait, cinematic lighting.',
    'female': 'A Three Kingdoms lady sings this song with clear, expressive mouth movements matching every word, gentle natural head motion and blinking, '
              'emotional expression, facing the camera, steady camera, upper-body portrait, cinematic lighting.',
}


class Singer:
    def __init__(self, a):
        self.a = a; self.root = a.ROOT; self.base = self.root / 'work' / 'singer'; self.g = Guided(self.root)
        self.reg = self.root / 'character-registry' / 'three-kingdoms'

    # ---- characters ----
    def characters(self):
        out = []
        if not self.reg.is_dir(): return out
        for d in sorted(p for p in self.reg.iterdir() if p.is_dir()):
            imgs = []
            for f in sorted(d.rglob('*'), key=lambda f: (f.relative_to(d).parts[0] != 'accepted', f.as_posix())):
                if f.is_file() and f.suffix.lower() in IMAGES:  # accepted first, then every candidate folder
                    imgs.append({'id': f.relative_to(self.reg).as_posix(), 'kind': 'accepted' if f.relative_to(d).parts[0] == 'accepted' else f.relative_to(d).parts[0], 'name': f.name})
            if imgs: out.append({'character': d.name, 'images': imgs})
        return out

    def char_path(self, rid):
        if not isinstance(rid, str) or '..' in rid.replace('\\', '/').split('/'): raise ValueError('Invalid character image.')
        p = (self.reg / rid).resolve()
        if not p.is_relative_to(self.reg.resolve()) or not p.is_file() or p.suffix.lower() not in IMAGES: raise ValueError('Character image not found.')
        return p

    def source(self, d):
        src = d.get('image') or {}
        if src.get('kind') == 'registry': return self.char_path(src.get('id'))
        if src.get('kind') == 'asset':
            m = self.a.read_json(self.a.asset_dir(src.get('id')) / 'asset.json')
            if m.get('kind') != 'image': raise ValueError('Choose an image.')
            return self.a.asset_dir(m['id']) / m['original']
        raise ValueError('请选择歌手角色图片或上传图片。')

    def thumb(self, rid):
        src = self.char_path(rid); st = src.stat(); key = hashlib.sha1(f'{src}|{st.st_mtime_ns}|{st.st_size}'.encode()).hexdigest()
        out = self.base / 'thumbs' / (key + '.jpg')
        if not out.exists():
            out.parent.mkdir(parents=True, exist_ok=True); tmp = out.with_suffix('.part.jpg')
            with Image.open(src) as im: im = ImageOps.exif_transpose(im).convert('RGB'); im.thumbnail((360, 360)); im.save(tmp, quality=85)
            tmp.replace(out)
        return out

    # ---- song ----
    def song(self, folder):
        p = self.g.folder(folder); files = sorted([x for x in p.iterdir() if x.is_file() and not x.is_symlink()], key=lambda x: x.name)
        lock = p / 'render-audio.txt'; pref = lock.read_text(encoding='utf-8-sig').strip() if lock.exists() else ''
        audio = [x.name for x in files if x.suffix.lower() in AUDIO]
        srts = [x.name for x in sorted([x for x in files if x.suffix.lower() == '.srt'], key=lambda x: x.stat().st_mtime, reverse=True)]
        durations = {}
        for name in audio:
            try:
                value = float(self.a.probe(p / name)['format']['duration'])
                if math.isfinite(value) and value > 0: durations[name] = value
            except (ValueError, TypeError, KeyError, OSError):
                continue
        return {'folder': self.g.folder_id(folder), 'audio': audio, 'default_audio': pref if pref in audio else (audio[0] if audio else ''), 'srt': srts, 'durations': durations}

    def cues(self, folder, srt):
        p = self.g.file(folder, srt)
        if p.suffix.lower() != '.srt' or p.stat().st_size > 1_000_000: raise ValueError('Choose an SRT file.')
        return [{'start': c[0] / 1000, 'end': c[1] / 1000, 'text': c[2]} for c in display_cues(read_srt(p.read_text(encoding='utf-8-sig'))) if c[2]]

    def media(self, folder, name):
        p = self.g.file(folder, name)
        if p.suffix.lower() not in AUDIO: raise ValueError('Unsupported preview.')
        return p

    # ---- jobs ----
    def jdir(self, jid): return self.base / self.a.ident(jid)
    def load(self, jid): return self.a.read_json(self.jdir(jid) / 'job.json')
    def save(self, j): j['updated'] = time.time(); self.a.write_json(self.jdir(j['id']) / 'job.json', j)
    def patch(self, jid, **v):
        with LOCK: j = self.load(jid); j.update(v); self.save(j); return j

    def status(self, jid):
        j = self.load(jid)
        if j['state'] in LIVE and not (THREADS.get(jid) and THREADS[jid].is_alive()):
            j = self.patch(jid, state='interrupted', message='Studio 重启，生成已停止。重新开始会从头渲染这一段。')
        return j

    def listing(self):
        if not self.base.exists(): return []
        return sorted([self.status(p.parent.name) for p in self.base.glob('*/job.json')], key=lambda j: j['created'], reverse=True)

    def validate(self, d):
        duet = d.get('duet', False)
        if not isinstance(duet, bool): raise ValueError('无效的演唱模式。')
        image = self.source({'image': d.get('female_image')}) if duet else self.source(d)
        male_image = self.source({'image': d.get('male_image')}) if duet else None
        folder = self.g.folder_id(d.get('folder', '')); song = self.song(folder)
        if d.get('audio') not in song['audio']: raise ValueError('请选择歌曲音频。')
        audio = self.g.folder(folder) / d['audio']
        dur = float(self.a.probe(audio)['format']['duration'])
        start, length = d.get('start'), d.get('duration')
        if not all(isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) for x in [start, length]): raise ValueError('Invalid section.')
        if start < 0 or length < 1 or start + length > dur + 0.05: raise ValueError(f'片段需在歌曲范围内（歌曲 {dur:.1f} 秒），且至少 1 秒。')
        mode = d.get('mode', 'fast')
        if mode not in ['fast', 'quality']: raise ValueError('Invalid mode.')
        size = d.get('size', '832x480'); steps = d.get('steps', 20) if mode == 'quality' else 4; seed = d.get('seed', 42); prompt = str(d.get('prompt', '')).strip()
        if size not in SIZES: raise ValueError('Invalid size.')
        if type(steps) != int or not 4 <= steps <= 40: raise ValueError('Steps must be 4–40.')
        if type(seed) != int or not 0 <= seed <= 2**53 - 1: raise ValueError('Invalid seed.')
        if not 10 <= len(prompt) <= 4000: raise ValueError('提示词需 10–4000 个字符。')
        schedule = []
        if duet:
            raw = d.get('schedule')
            if not isinstance(raw, list) or not raw or len(raw) > 500: raise ValueError('请填写男女轮唱的时间段。')
            end_limit = start + length
            cursor = float(start)
            for row in raw:
                if not isinstance(row, dict) or row.get('singer') not in ('male', 'female'): raise ValueError('每段须选择男声或女声。')
                a, b = row.get('start'), row.get('end')
                if not all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in (a, b)): raise ValueError('轮唱时间必须为数字。')
                if abs(a-cursor) > 0.02 or b-a < 1 or b > end_limit + 0.02: raise ValueError('轮唱时间须连续覆盖所选片段，每段至少 1 秒。')
                schedule.append({'start': round(a, 3), 'end': round(b, 3), 'singer': row['singer']}); cursor = b
            if abs(cursor-end_limit) > 0.02: raise ValueError('最后一段必须到达所选片段结尾。')
        return {'duet': duet, 'male_image': str(male_image) if male_image else '', 'schedule': schedule, 'image': str(image), 'image_label': (d.get('female_image') if duet else d.get('image', {})).get('id'), 'folder': folder, 'audio': d['audio'], 'audio_path': str(audio),
                'start': round(float(start), 3), 'duration': round(float(length), 3), 'size': size, 'mode': mode, 'steps': steps, 'seed': seed, 'prompt': prompt,
                'lyrics': str(d.get('lyrics', ''))[:2000]}

    def windows(self, duration, length=81, motion=9):
        total = math.ceil(duration * 25); return 1 if total <= length else 1 + math.ceil((total - length) / (length - motion))

    def start(self, d):
        key = d.get('request_id')
        if not isinstance(key, str) or not re.fullmatch(r'[a-f0-9]{32}', key): raise ValueError('Invalid request ID; refresh the page.')
        with LOCK:
            jobs = self.listing()
            for j in jobs:
                if j.get('request_id') == key: return j
            if any(j['state'] in LIVE for j in jobs): raise ValueError('已有一个演唱视频在生成，请等待完成或取消。')
            spec = self.validate(d); jid = uuid.uuid4().hex
            j = {'id': jid, 'request_id': key, 'created': time.time(), 'state': 'queued', 'message': '等待 GPU 空闲…', 'spec': spec,
                 'windows': sum(self.windows(x['end']-x['start']) for x in spec['schedule']) if spec['duet'] else self.windows(spec['duration']), 'output': None, 'error': None}
            self.jdir(jid).mkdir(parents=True); self.save(j); CANCEL[jid] = False
            t = threading.Thread(target=self.worker, args=(jid,), daemon=True); THREADS[jid] = t; t.start(); return j

    def cancel(self, jid):
        with LOCK:
            j = self.load(jid)
            if j['state'] not in LIVE: return j
            CANCEL[jid] = True; return self.patch(jid, state='cancelling', message='当前窗口完成后停止（不打断正在生成的窗口）。')

    def gpu_idle(self):
        q = self.a.api('/queue')
        if q['queue_running'] or q['queue_pending'] or any(x['state'] in self.a.ACTIVE for x in self.a.jobs()): return False
        import image_mv
        b = image_mv.ImageMV(self.a).batch_latest()
        return not (b and b['state'] in ['running', 'stopping'])

    def worker(self, jid):
        import infinitetalk
        try:
            j = self.load(jid); s = j['spec']; w, h = SIZES[s['size']]
            dest = (self.root / 'finished' / Path(s['folder']).name / ('singer-' + jid)).resolve()
            if not dest.is_relative_to((self.root / 'finished').resolve()): raise ValueError('Invalid output folder.')
            log = lambda m: self.patch(jid, state='cancelling' if CANCEL.get(jid) else 'running', message=m)
            if not s.get('duet'):
                out = infinitetalk.lipsync(s['image'], s['audio_path'], s['start'], s['duration'], dest / 'singer.mp4', s['prompt'], w=w, h=h, steps=s['steps'], mode=s.get('mode', 'quality'),
                                           seed=s['seed'], work=self.jdir(jid) / 'windows', idle_fn=self.gpu_idle, log=log, cancelled=lambda: CANCEL.get(jid))
            else:
                temp = self.jdir(jid) / 'duet'; temp.mkdir(parents=True, exist_ok=True)
                clips = []
                for idx, section in enumerate(s['schedule']):
                    if CANCEL.get(jid): raise InterruptedError()
                    role = section['singer']; image = s['male_image'] if role == 'male' else s['image']
                    clip = temp / f'clip-{idx:03}.mp4'
                    log(f'轮唱 {idx+1}/{len(s["schedule"])} · {role}')
                    infinitetalk.lipsync(image, s['audio_path'], section['start'], section['end']-section['start'], clip, s['prompt'], w=w, h=h, steps=s['steps'], mode=s.get('mode', 'quality'), seed=s['seed']+idx, work=temp/f'work-{idx:03}', idle_fn=self.gpu_idle, log=log, cancelled=lambda: CANCEL.get(jid))
                    clips.append(clip)
                if CANCEL.get(jid): raise InterruptedError()
                manifest = temp/'parts.txt'; manifest.write_text(''.join(f"file '{c.name}'\n" for c in clips), encoding='utf-8')
                dest.mkdir(parents=True, exist_ok=True); out=dest/'singer.mp4'
                subprocess.run(['ffmpeg','-v','error','-y','-f','concat','-safe','0','-i',str(manifest),'-ss',str(s['start']),'-t',str(s['duration']),'-i',s['audio_path'],'-map','0:v:0','-map','1:a:0','-c:v','libx264','-crf','18','-pix_fmt','yuv420p','-c:a','aac','-b:a','256k','-t',str(s['duration']),'-movflags','+faststart',str(out)], check=True)
            self.a.write_json(dest / 'singer.json', {'id': jid, 'spec': s, 'engine': 'InfiniteTalk single (Wan 2.1 I2V 14B 480p fp8), ComfyUI native' + (' + LightX2V 4-step' if s.get('mode') == 'fast' else '')})
            self.patch(jid, state='complete', message='完成', output=str(out))
        except InterruptedError: self.patch(jid, state='cancelled', message='已取消。')
        except Exception as e: self.patch(jid, state='failed', message='生成失败', error=str(e)[-3000:])
        finally: CANCEL.pop(jid, None)

    def output(self, jid):
        j = self.load(jid)
        if j['state'] != 'complete': raise ValueError('Not ready.')
        p = Path(j['output']).resolve()
        if not p.is_relative_to((self.root / 'finished').resolve()): raise ValueError('Output escaped managed folder.')
        return p


def dispatch(h, a, path, query='', data=None):
    if not path.startswith('/api/singer/'): return False
    m = Singer(a); route = path.removeprefix('/api/singer/'); q = parse_qs(query); get = lambda k: q.get(k, [''])[0]
    if data is not None:
        if route == 'start': result = m.start(data)
        elif route == 'cancel': result = m.cancel(data.get('id'))
        else: raise ValueError('Unknown singer action.')
    elif route == 'characters': result = {'characters': m.characters(), 'prompts': PROMPTS}
    elif route == 'folders': result = {'folders': [f['folder'] for f in __import__('image_mv').ImageMV(a).folders() if f['audio']]}
    elif route == 'song': result = m.song(get('folder'))
    elif route == 'cues': result = {'cues': m.cues(get('folder'), get('srt'))}
    elif route == 'jobs': result = {'jobs': [{k: v for k, v in j.items() if k != 'spec'} | {'folder': j['spec']['folder'], 'start': j['spec']['start'], 'duration': j['spec']['duration']} for j in m.listing()]}
    elif route == 'job': result = m.status(get('id'))
    elif route == 'thumb': h.file(m.thumb(get('id'))); return True
    elif route == 'media': h.file(m.media(get('folder'), get('name'))); return True
    elif route == 'output': h.file(m.output(get('id'))); return True
    else: raise ValueError('Unknown singer resource.')
    h.send_json(result); return True
