"""长篇串联: stitch two or more finished MTVs into one long MV.

Inputs are any .mp4 under finished/ (MTV, Image MV, 国风乐曲 masters, older -with-lyrics exports). Each is normalised
to one size / fps / pixel format / 48 kHz stereo audio (letterboxed, never stretched; silent if it has no audio), then
joined with hard cuts or picture+audio crossfades. Writes finished/长篇串联/<title>-<time>/long-mv.mp4, chapters.txt
(YouTube chapter list) and production.json. Sources are never modified.
Work: work/mv-stitch/<id>/.
"""
import json, re, shutil, subprocess, threading, time, uuid
from pathlib import Path
from urllib.parse import parse_qs
from image_mv import find_executable

SIZES = {'1920x1080': (1920, 1080), '1280x720': (1280, 720)}
FPS = [24, 25, 30]
TRANSITIONS = ['none', 'fade', 'fadeblack']
LOCK = threading.Lock(); RUNNING = {}
FLAGS = getattr(subprocess, 'CREATE_NO_WINDOW', 0)


def clock(t):
    t = int(round(t)); h, m, s = t // 3600, t % 3600 // 60, t % 60
    return f'{h}:{m:02}:{s:02}' if h else f'{m:02}:{s:02}'


class Stitch:
    def __init__(self, a):
        self.a = a; self.root = a.ROOT; self.finished = (self.root / 'finished').resolve(); self.base = self.root / 'work' / 'mv-stitch'
        self.ffmpeg = str(find_executable('ffmpeg', self.root / 'tools'))

    # ---- sources ----
    def source(self, rel):
        p = (self.finished / str(rel or '')).resolve()
        if not p.is_relative_to(self.finished) or p.suffix.lower() != '.mp4' or not p.is_file(): raise ValueError(f'找不到视频：{rel}')
        return p

    def info(self, p, cache={}):
        st = p.stat(); key = (str(p), st.st_mtime_ns, st.st_size)
        if key not in cache:
            meta = self.a.probe(p); v = next((s for s in meta['streams'] if s.get('codec_type') == 'video'), None)
            au = any(s.get('codec_type') == 'audio' for s in meta['streams'])
            cache[key] = {'duration': float(meta['format'].get('duration') or 0), 'width': v and v.get('width'), 'height': v and v.get('height'), 'audio': au} if v else None
        return cache[key]

    def title_for(self, p):
        rel = p.relative_to(self.finished)
        # finished/<song>/<job>/master.mp4 -> song folder; finished/<song>-with-lyrics.mp4 -> song
        return rel.parts[0] if len(rel.parts) > 1 else re.sub(r'-with-lyrics.*$', '', p.stem)

    def sources(self):
        rows = []
        for p in sorted(self.finished.rglob('*.mp4'), key=lambda x: x.stat().st_mtime, reverse=True):
            if any(part.startswith(('.', '_')) for part in p.relative_to(self.finished).parts) or p.stat().st_size < 50_000: continue
            try: i = self.info(p)
            except Exception: continue
            # MVs only: with a soundtrack and at least 30 s (skips shot parts, silent clips and test snippets).
            if not i or not i['audio'] or i['duration'] < 30: continue
            rows.append({'path': p.relative_to(self.finished).as_posix(), 'title': self.title_for(p), 'modified': p.stat().st_mtime, 'size': p.stat().st_size, **i})
        return rows

    def thumb(self, rel):
        p = self.source(rel); st = p.stat()
        out = self.base / 'thumbs' / (re.sub(r'[^0-9a-f]', '', __import__('hashlib').sha1(f'{p}|{st.st_mtime_ns}'.encode()).hexdigest())[:16] + '.jpg')
        if not out.is_file():
            out.parent.mkdir(parents=True, exist_ok=True); dur = self.info(p)['duration']
            subprocess.run([self.ffmpeg, '-y', '-v', 'error', '-ss', f'{min(dur * 0.3, 20):.2f}', '-i', str(p), '-frames:v', '1', '-vf', 'scale=360:-2', str(out)],
                           check=True, creationflags=FLAGS)
        return out

    # ---- jobs ----
    def jdir(self, jid): return self.base / self.a.ident(jid)
    def load(self, jid): return self.a.read_json(self.jdir(jid) / 'job.json')
    def save(self, j): j['updated'] = time.time(); self.a.write_json(self.jdir(j['id']) / 'job.json', j)

    def start(self, d):
        items = d.get('items') or []
        if not isinstance(items, list) or not 2 <= len(items) <= 60: raise ValueError('请选择 2–60 个 MV。')
        size = d.get('size', '1920x1080'); fps = d.get('fps', 30); tr = d.get('transition', 'fade'); tsec = d.get('transition_seconds', 1.0)
        if size not in SIZES: raise ValueError('Invalid size.')
        if fps not in FPS: raise ValueError('Invalid fps.')
        if tr not in TRANSITIONS: raise ValueError('Invalid transition.')
        if not isinstance(tsec, (int, float)) or isinstance(tsec, bool) or not 0.2 <= tsec <= 3: raise ValueError('转场时长需 0.2–3 秒。')
        title = re.sub(r'[\\/:*?"<>|]+', '_', str(d.get('title') or '长篇MV')).strip()[:60] or '长篇MV'
        clips = []
        for it in items:
            p = self.source(it.get('path')); i = self.info(p)
            if not i: raise ValueError(f'无法读取：{it.get("path")}')
            if tr != 'none' and i['duration'] <= tsec * 2 + 0.5: raise ValueError(f'片段太短，无法转场：{it.get("path")}')
            clips.append({'path': p.relative_to(self.finished).as_posix(), 'title': str(it.get('title') or self.title_for(p))[:80], 'duration': i['duration'], 'audio': i['audio']})
        with LOCK:
            if any(self.load(x.name)['state'] in ('queued', 'running') for x in self.base.glob('*') if (x / 'job.json').exists()):
                raise ValueError('已有一个串联任务在运行，完成后再试。')
            jid = uuid.uuid4().hex; j = {'id': jid, 'created': time.time(), 'title': title, 'clips': clips, 'size': size, 'fps': fps, 'transition': tr,
                                         'transition_seconds': float(tsec), 'state': 'queued', 'message': '准备中', 'progress': 0, 'output': None, 'error': None}
            self.jdir(jid).mkdir(parents=True); self.save(j)
        threading.Thread(target=self.worker, args=(jid,), daemon=True).start()
        return j

    def run(self, jid, args, total, done_before, weight):
        """ffmpeg with -progress; progress maps this step to [done_before, done_before+weight] of the job."""
        proc = subprocess.Popen([self.ffmpeg, '-y', '-v', 'error', '-progress', 'pipe:1', '-nostats', *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True, encoding='utf-8', errors='replace', creationflags=FLAGS)
        RUNNING[jid] = proc; last = 0
        for line in proc.stdout:
            if line.startswith('out_time_us=') and line.strip()[12:].isdigit():
                t = int(line.strip()[12:]) / 1e6
                if time.time() - last > 2:
                    j = self.load(jid); j['progress'] = round(min(1, done_before + weight * min(1, t / max(total, 0.1))), 3); self.save(j); last = time.time()
        err = proc.stderr.read(); proc.wait(); RUNNING.pop(jid, None)
        if proc.returncode: raise RuntimeError(err.strip()[-800:] or 'FFmpeg failed.')

    def worker(self, jid):
        j = self.load(jid); folder = self.jdir(jid)
        try:
            j.update(state='running', message='统一画幅、帧率和音频'); self.save(j)
            w, h = SIZES[j['size']]; fps = j['fps']; n = len(j['clips']); total = sum(c['duration'] for c in j['clips'])
            norm = []; done = 0.0
            for k, c in enumerate(j['clips']):
                src = self.source(c['path']); out = folder / f'part-{k:03}.mp4'
                j = self.load(jid); j['message'] = f'处理第 {k + 1}/{n} 段：{c["title"]}'; self.save(j)
                vf = f'scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={fps},format=yuv420p'
                audio = ['-map', '1:a:0'] if not c['audio'] else ['-map', '0:a:0']
                extra = ['-f', 'lavfi', '-t', f'{c["duration"]:.3f}', '-i', 'anullsrc=r=48000:cl=stereo'] if not c['audio'] else []
                self.run(jid, ['-i', str(src), *extra, '-map', '0:v:0', *audio, '-vf', vf, '-af', 'aresample=48000,aformat=channel_layouts=stereo', '-c:v', 'libx264', '-preset', 'medium',
                               '-crf', '18', '-c:a', 'aac', '-b:a', '256k', '-ar', '48000', '-ac', '2', '-shortest', '-movflags', '+faststart', str(out)],
                         c['duration'], done, 0.7 * c['duration'] / total)
                norm.append(out); done += 0.7 * c['duration'] / total
            j = self.load(jid); j['message'] = '串联输出'; self.save(j)
            durs = [self.info(p)['duration'] for p in norm]
            out_dir = self.finished / '长篇串联' / f'{j["title"]}-{time.strftime("%Y%m%d-%H%M%S")}'; out_dir.mkdir(parents=True, exist_ok=True)
            out = out_dir / 'long-mv.mp4'
            if j['transition'] == 'none':
                lst = folder / 'concat.txt'; lst.write_text(''.join(f"file '{p.as_posix()}'\n" for p in norm), encoding='utf-8')
                self.run(jid, ['-f', 'concat', '-safe', '0', '-i', str(lst), '-c', 'copy', '-movflags', '+faststart', str(out)], sum(durs), 0.7, 0.3)
                starts = [sum(durs[:k]) for k in range(n)]; length = sum(durs)
            else:
                t = j['transition_seconds']; ins = []; fc = []; v = '[0:v]'; a = '[0:a]'; acc = durs[0]; starts = [0.0]
                for p in norm: ins += ['-i', str(p)]
                for k in range(1, n):
                    off = acc - t; starts.append(off)
                    fc.append(f'{v}[{k}:v]xfade=transition={j["transition"]}:duration={t}:offset={off:.3f}[v{k}]')
                    fc.append(f'{a}[{k}:a]acrossfade=d={t}:c1=tri:c2=tri[a{k}]')
                    v, a = f'[v{k}]', f'[a{k}]'; acc = off + durs[k]
                length = acc
                (folder / 'filter.txt').write_text(';'.join(fc), encoding='utf-8')
                self.run(jid, [*ins, '-filter_complex_script', str(folder / 'filter.txt'), '-map', v, '-map', a, '-c:v', 'libx264', '-preset', 'medium', '-crf', '18',
                               '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '256k', '-movflags', '+faststart', str(out)], length, 0.7, 0.3)
            chapters = '\n'.join(f'{clock(s)} {c["title"]}' for s, c in zip(starts, j['clips']))
            (out_dir / 'chapters.txt').write_text(chapters + '\n', encoding='utf-8')
            self.a.write_json(out_dir / 'production.json', {'type': 'mv-stitch', 'title': j['title'], 'created': time.strftime('%Y-%m-%d %H:%M:%S'),
                                                            'size': j['size'], 'fps': fps, 'transition': j['transition'], 'transition_seconds': j['transition_seconds'],
                                                            'clips': [{**c, 'start': round(s, 3)} for s, c in zip(starts, j['clips'])], 'duration': round(length, 3)})
            for p in norm: p.unlink(missing_ok=True)
            j = self.load(jid); j.update(state='complete', progress=1, message='完成', output=str(out), chapters=chapters, duration=round(length, 3)); self.save(j)
        except Exception as e:
            j = self.load(jid); j.update(state='cancelled' if j.get('cancel') else 'failed', error=None if j.get('cancel') else str(e), message='已取消' if j.get('cancel') else '失败'); self.save(j)

    def cancel(self, jid):
        j = self.load(jid); j['cancel'] = True; self.save(j)
        p = RUNNING.get(j['id'])
        if p: p.kill()
        return j

    def listing(self):
        rows = []
        if self.base.exists():
            for p in self.base.glob('*/job.json'):
                try: j = self.a.read_json(p)
                except Exception: continue
                if j['state'] in ('queued', 'running') and j['id'] not in RUNNING and time.time() - j.get('updated', 0) > 120: j.update(state='failed', error='串联被中断（Studio 重启）。')
                rows.append({k: j.get(k) for k in ['id', 'created', 'title', 'state', 'message', 'progress', 'error', 'output', 'chapters', 'duration', 'size', 'transition']} | {'count': len(j.get('clips', []))})
        return sorted(rows, key=lambda r: r['created'], reverse=True)

    def output(self, jid):
        j = self.load(jid)
        if j['state'] != 'complete': raise ValueError('还没有完成。')
        p = Path(j['output']).resolve()
        if not p.is_relative_to(self.finished): raise ValueError('Output path escaped finished/.')
        return p


def dispatch(h, a, path, query='', data=None):
    if not path.startswith('/api/mv-stitch/'): return False
    m = Stitch(a); route = path.removeprefix('/api/mv-stitch/'); q = parse_qs(query); get = lambda k: q.get(k, [''])[0]
    if data is not None:
        if route == 'start': result = m.start(data)
        elif route == 'cancel': result = m.cancel(data.get('id'))
        else: raise ValueError('Unknown mv-stitch action.')
    elif route == 'sources': result = {'sources': m.sources()}
    elif route == 'jobs': result = {'jobs': m.listing()}
    elif route == 'thumb': h.file(m.thumb(get('path'))); return True
    elif route == 'video': h.file(m.source(get('path'))); return True
    elif route == 'output': h.file(m.output(get('id'))); return True
    else: return False
    h.send_json(result); return True
