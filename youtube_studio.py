"""YouTube 发布 tab: upload finished Studio videos with the existing youtube_publish helpers.

Shares the OAuth token (work/youtube-token.json) and .env settings with web_bridge.py, so a channel connected there
stays connected here. Uploading always needs an explicit confirmation from the page; privacy defaults to private.
"""
import hashlib, json, re, subprocess, threading, time, uuid, webbrowser
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from PIL import Image, ImageFilter, ImageOps
import youtube_publish as yp

LOCK = threading.RLock(); THREADS = {}
AUTH = {'state': 'idle'}
LIVE = {'queued', 'uploading'}
PRIVACY = ['private', 'unlisted', 'public']
DEFAULT_HANDLE = '@music_story_ch'; DEFAULT_URL = 'https://www.youtube.com/@music_story_ch'
COVERS = ('youtube-cover-bilingual', 'ai-cover', '00-ai-cover', 'cover')


def read_env(root):
    values = {}; path = Path(root) / '.env'
    if not path.exists(): return values
    for line in path.read_text(encoding='utf-8-sig').splitlines():
        line = line.strip()
        if not line or line.startswith('#'): continue
        if line.startswith('export '): line = line[7:].lstrip()
        k, sep, v = line.partition('=')
        if sep and re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', k.strip()): values[k.strip()] = v.strip().strip('"').strip("'")
    return values


def footer(root, description):
    """Same channel footer as web_bridge.ensure_youtube_channel_footer: appended once, 5000-char limit."""
    env = read_env(root); handle = env.get('YOUTUBE_CHANNEL_HANDLE', DEFAULT_HANDLE).strip(); url = env.get('YOUTUBE_CHANNEL_URL', DEFAULT_URL).strip()
    plist = env.get('YOUTUBE_PLAYLIST_URL', '').strip()
    lines = [x for x in (f'🎵 更多原創音樂：{handle}' if handle else '', f'頻道主頁：{url}' if url else '', f'播放清單：{plist}' if plist else '') if x]
    cur = description.strip()
    if not lines or (url and url.casefold() in cur.casefold()): return cur[:5000]
    f = '\n'.join(lines); sep = '\n\n' if cur else ''
    return f'{cur[:max(0, 5000 - len(sep) - len(f))].rstrip()}{sep}{f}'[:5000]


def digest(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''): h.update(b)
    return h.hexdigest()


class YouTube:
    def __init__(self, a, publisher=yp):
        self.a = a; self.root = a.ROOT; self.base = self.root / 'work' / 'youtube-studio'; self.finished = self.root / 'finished'; self.yp = publisher
        self.token = self.root / 'work' / 'youtube-token.json'

    def client_secret(self):
        raw = read_env(self.root).get('YOUTUBE_CLIENT_SECRET', './youtube-client-secret.json').strip(); p = Path(raw)
        return p if p.is_absolute() else self.root / p

    # ---- connection ----
    def status(self):
        out = {'client_configured': self.client_secret().is_file(), 'token': self.token.is_file(), 'connected': False, 'auth': {k: v for k, v in AUTH.items() if k != 'thread'}}
        if out['client_configured'] and out['token']:
            try: self.yp.credentials(self.client_secret(), self.token); out['connected'] = True
            except Exception as e: out['error'] = str(e)[:500]
        return out

    def connect(self):
        with LOCK:
            if AUTH.get('state') == 'waiting' and AUTH.get('thread') and AUTH['thread'].is_alive(): return self.status()
            if not self.client_secret().is_file(): raise ValueError('找不到 YouTube OAuth 客户端文件；请在 .env 设置 YOUTUBE_CLIENT_SECRET。')
            AUTH.clear(); AUTH.update(state='waiting', started=time.time(), url=None)
            def run():
                try:
                    self.yp.authorize(self.client_secret(), self.token, lambda url: AUTH.update(url=url))
                    AUTH.update(state='connected')
                except Exception as e: AUTH.update(state='failed', error=str(e)[:800])
            t = threading.Thread(target=run, daemon=True); AUTH['thread'] = t; t.start()
        return self.status()

    # ---- finished videos ----
    def kind(self, p):
        n = p.parent.name
        return '图片 MV' if n.startswith('image-mv-') else '三国歌手' if n.startswith('singer-') else '一键 MTV' if n.startswith('mtv-') else '成片'

    # Best-first master variants (lower = better). Anything else in finished/ (test clips, assets) ranks last.
    VARIANTS = [('master-seedvr2-crop-with-intro', 'SeedVR2 1080p 全幅 + 片头'), ('master-seedvr2-crop', 'SeedVR2 1080p 全幅'),
                ('master-seedvr2-with-intro', 'SeedVR2 1080p + 片头'), ('master-seedvr2', 'SeedVR2 1080p（两侧细黑边）'),
                ('master-with-intro', '1080p + 片头'), ('master-with-intro-5s', '1080p + 5 秒片头'), ('master', '1080p'),
                ('master-1280x736', '原生 1280×736'), ('singer', '对口型演唱')]

    def variant(self, p):
        for rank, (stem, label) in enumerate(self.VARIANTS):
            if p.stem == stem: return rank, label
        return 99, p.stem

    def videos(self):
        rows = []
        for p in self.finished.rglob('*.mp4'):
            if '.part' in p.name or not p.is_file(): continue
            st = p.stat(); rel = p.relative_to(self.finished).as_posix(); rank, label = self.variant(p)
            rows.append({'path': rel, 'song': rel.split('/')[0] if '/' in rel else p.stem, 'kind': self.kind(p), 'variant': label, 'rank': rank,
                         'size': st.st_size, 'modified': st.st_mtime, 'recommended': False})
        # One recommended upload per song and kind: best variant, newest export breaks ties.
        best = {}
        for r in rows:
            k = (r['song'], r['kind'])
            if 'test' in r['song'].casefold() or '测试' in r['song']: continue  # demo/test folders are never recommended
            if r['rank'] < 99 and (k not in best or (r['rank'], -r['modified']) < (best[k]['rank'], -best[k]['modified'])): best[k] = r
        for r in best.values(): r['recommended'] = True
        return sorted(rows, key=lambda r: r['modified'], reverse=True)[:300]

    def video(self, rel):
        if not isinstance(rel, str) or not rel or len(rel)>2000: raise ValueError('请选择视频或粘贴本地地址。')
        cover_root = Path('D:/SongCover/cover-mtv').resolve()
        if rel.startswith(('http://', 'https://')):
            u = urlsplit(rel)
            q = parse_qs(u.query)
            if u.scheme != 'http' or u.netloc not in {'127.0.0.1:8796', 'localhost:8796'} or u.path != '/output' or set(q) != {'id'} or len(q['id']) != 1 or not re.fullmatch('[a-f0-9]{32}',q['id'][0]):
                raise ValueError('仅支持本地翻唱视频输出地址。')
            folder = cover_root/q['id'][0]
            receipt = folder/'output.json'
            filename = 'cover-mtv.mp4'
            if receipt.is_file():
                filename = json.loads(receipt.read_text(encoding='utf-8'))['filename']
                if not isinstance(filename,str) or Path(filename).name != filename: raise ValueError('视频记录无效。')
            p=(folder/filename).resolve()
        else:
            if '..' in rel.replace('\\', '/').split('/'): raise ValueError('视频路径无效。')
            candidate=Path(rel)
            p=(candidate if candidate.is_absolute() else self.finished/candidate).resolve()
        if not (p.is_relative_to(self.finished.resolve()) or p.is_relative_to(cover_root)) or not p.is_file() or p.suffix.lower() != '.mp4':
            raise ValueError('只能选择 finished 或 D:/SongCover/cover-mtv 内的 MP4 文件。')
        return p

    def lyrics(self, p):
        """Lyric lines from the export's own record (图片 MV production.json / 三国歌手 singer.json)."""
        try:
            if (p.parent / 'singer.json').exists():
                return [x for x in json.loads((p.parent / 'singer.json').read_text(encoding='utf-8'))['spec'].get('lyrics', '').split(' / ') if x]
            if (p.parent / 'production.json').exists():
                spec = json.loads((p.parent / 'production.json').read_text(encoding='utf-8'))['spec']
                srt = spec.get('srt', {}).get('name') if isinstance(spec.get('srt'), dict) else None
                if not srt and isinstance(spec.get('inputs', {}).get('lyrics'), dict): srt = Path(spec['inputs']['lyrics']['path']).name  # 一键 MTV
                if srt:
                    from mtv_timing import read_srt
                    from song_timing import display_cues
                    f = self.root / 'input' / spec['folder'] / srt
                    if f.is_file(): return [c[2] for c in display_cues(read_srt(f.read_text(encoding='utf-8-sig'))) if c[2]]
        except Exception: pass
        return []

    def song_folder(self, p):
        if not p.is_relative_to(self.finished.resolve()): return None
        rel = p.relative_to(self.finished.resolve()).parts
        f = self.root / 'input' / rel[0] if len(rel) > 1 else None
        return f if f and f.is_dir() else None

    def images(self, p):
        f = self.song_folder(p)
        if not f: return []
        imgs = [x.name for x in sorted(f.iterdir()) if x.is_file() and x.suffix.lower() in {'.jpg', '.jpeg', '.png', '.webp'}]
        return sorted(imgs, key=lambda n: (0 if Path(n).stem.casefold() in COVERS else 1 if 'cover' in n.casefold() else 2, n))

    def probe(self, p):
        m = self.a.probe(p); v = next((s for s in m['streams'] if s['codec_type'] == 'video'), {})
        return {'duration': float(m['format'].get('duration', 0)), 'width': v.get('width'), 'height': v.get('height')}

    def suggest(self, rel):
        p = self.video(rel); song = (p.relative_to(self.finished.resolve()).parts[0] if len(p.relative_to(self.finished.resolve()).parts)>1 else p.stem) if p.is_relative_to(self.finished.resolve()) else p.stem; kind = self.kind(p); lines = self.lyrics(p)
        title = f'{song}｜{"三国歌手 · 对口型演唱" if kind == "三国歌手" else "MV"}'
        tags = [song, 'MV', '原创音乐', '三国'] if kind == '三国歌手' else [song, 'MV', '原创音乐']; intro = f'《{song}》{kind}'
        meta = (self.song_folder(p) or self.root / 'input' / '_none_') / 'youtube.json'
        if meta.is_file():  # per-song title/hook/tags, modelled on the best-performing upload (長坂孤骑)
            m = json.loads(meta.read_text(encoding='utf-8'))
            title = m.get('title_singer' if kind == '三国歌手' else 'title', title); tags = m.get('tags', tags); intro = m.get('intro', intro); lines = m.get('lyrics', lines)  # Traditional-Chinese lyrics for the description
        desc = intro + '\n\n' + ('歌詞：\n' + '\n'.join(lines[:80]) + '\n' if lines else '') + '\n' + ' '.join('#' + t for t in tags[:6])
        return {'path': rel, 'kind': kind, 'title': title[:100], 'description': footer(self.root, desc), 'tags': tags,
                'playlist': '', 'images': self.images(p), 'uploads': [u for u in self.uploads() if u.get('sha256') == self.sha(p)], **self.probe(p)}

    def sha(self, p, cache={}):
        st = p.stat(); key = (str(p), st.st_size, st.st_mtime_ns)
        if key not in cache: cache[key] = digest(p)
        return cache[key]

    # ---- thumbnail ----
    def thumbnail(self, d, p):
        src = d.get('thumbnail') or {}; out = self.base / 'thumbs' / (uuid.uuid4().hex + '.jpg'); out.parent.mkdir(parents=True, exist_ok=True)
        if src.get('kind') == 'none': return None
        if src.get('kind') == 'image':
            f = self.song_folder(p); name = src.get('name', '')
            if not f or Path(name).name != name or not (f / name).is_file(): raise ValueError('封面图不在该歌曲文件夹。')
            im = Image.open(f / name)
        else:
            t = float(src.get('time', 0) or 0); frame = out.with_suffix('.png')
            subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', f'{max(0, t):.2f}', '-i', str(p), '-frames:v', '1', str(frame)], check=True)
            im = Image.open(frame)
        im = ImageOps.exif_transpose(im).convert('RGB')
        if abs(im.width / im.height - 16 / 9) < 0.02: canvas = im.resize((1280, 720), Image.Resampling.LANCZOS)
        else:
            canvas = ImageOps.fit(im, (1280, 720), Image.Resampling.LANCZOS).filter(ImageFilter.GaussianBlur(24)).point(lambda v: int(v * 0.6))
            fg = ImageOps.contain(im, (1280, 720), Image.Resampling.LANCZOS); canvas.paste(fg, ((1280 - fg.width) // 2, (720 - fg.height) // 2))
        q = 92
        while True:
            canvas.save(out, quality=q)
            if out.stat().st_size <= 2_000_000 or q <= 50: break  # YouTube thumbnail limit is 2 MB
            q -= 8
        return out

    # ---- uploads ----
    def jpath(self, jid): return self.base / 'uploads' / (self.a.ident(jid) + '.json')
    def load(self, jid): return self.a.read_json(self.jpath(jid))
    def save(self, j): j['updated'] = time.time(); self.a.write_json(self.jpath(j['id']), j)
    def patch(self, jid, **v):
        with LOCK: j = self.load(jid); j.update(v); self.save(j); return j

    def uploads(self):
        d = self.base / 'uploads'
        if not d.exists(): return []
        out = []
        for f in d.glob('*.json'):
            j = self.a.read_json(f)
            if j['state'] in LIVE and not (THREADS.get(j['id']) and THREADS[j['id']].is_alive()):
                j = self.patch(j['id'], state='interrupted', message='Studio 重启，上传中断。YouTube 上可能已有未完成的视频；请在 YouTube Studio 检查后再决定是否重传。')
            out.append(j)
        return sorted(out, key=lambda j: j['created'], reverse=True)

    def validate(self, d):
        p = self.video(d.get('path'))
        title = str(d.get('title', '')).strip(); desc = str(d.get('description', '')); privacy = d.get('privacy', 'private')
        tags = d.get('tags', []); playlist = str(d.get('playlist', '')).strip()
        if not 1 <= len(title) <= 100 or any(c in title for c in '<>'): raise ValueError('标题需 1–100 个字符，且不能含 < 或 >。')
        if len(desc) > 5000 or '<' in desc or '>' in desc: raise ValueError('描述最多 5000 个字符，且不能含 < 或 >。')
        if privacy not in PRIVACY: raise ValueError('Invalid privacy.')
        if not isinstance(tags, list) or not all(isinstance(t, str) for t in tags) or sum(len(t) for t in tags) > 450: raise ValueError('标签总长度过长（YouTube 上限约 500 字符）。')
        if len(playlist) > 150: raise ValueError('播放列表名称过长。')
        if d.get('confirm') is not True: raise ValueError('请先勾选确认，再上传到 YouTube。')
        sha = self.sha(p)
        if not d.get('allow_duplicate') and any(u.get('sha256') == sha and u['state'] == 'complete' for u in self.uploads()):
            raise ValueError('这个文件已经上传过 YouTube。若确定要再传一次，请勾选“允许重复上传”。')
        return p, {'path': d['path'], 'title': title, 'description': footer(self.root, desc), 'tags': [t.strip() for t in tags if t.strip()][:25],
                   'playlist': playlist, 'privacy': privacy, 'sha256': sha}

    def start(self, d):
        key = d.get('request_id')
        if not isinstance(key, str) or not re.fullmatch(r'[a-f0-9]{32}', key): raise ValueError('Invalid request ID; refresh the page.')
        with LOCK:
            ups = self.uploads()
            for j in ups:
                if j.get('request_id') == key: return j
            if any(j['state'] in LIVE for j in ups): raise ValueError('已有一个视频在上传，请等待完成。')
            if not self.status()['connected']: raise ValueError('YouTube 未连接；请先点“连接 YouTube”。')
            p, spec = self.validate(d); thumb = self.thumbnail(d, p); jid = uuid.uuid4().hex
            j = {'id': jid, 'request_id': key, 'created': time.time(), 'state': 'queued', 'progress': 0, 'message': '准备上传', **spec,
                 'thumbnail': str(thumb) if thumb else None, 'video_id': None, 'url': None, 'error': None}
            self.save(j); t = threading.Thread(target=self.worker, args=(jid, p), daemon=True); THREADS[jid] = t; t.start(); return j

    def worker(self, jid, p):
        try:
            j = self.patch(jid, state='uploading', message='上传中… 0%')
            r = self.yp.upload_video(p, Path(j['thumbnail']) if j['thumbnail'] else None, j['title'], j['description'], j['tags'], j['playlist'], j['privacy'],
                                     self.client_secret(), self.token, lambda pct: self.patch(jid, progress=pct, message=f'上传中… {pct}%'))
            notes = []
            if j['thumbnail'] and not r.get('thumbnail_uploaded'): notes.append('封面未生效：' + str(r.get('thumbnail_error', ''))[:200])
            if r.get('playlist') and not r.get('playlist_added'): notes.append('已上传，但加入播放列表失败：' + str(r.get('playlist_error', ''))[:200])
            self.patch(jid, state='complete', progress=100, message='上传完成' + ('；' + '；'.join(notes) if notes else ''), video_id=r.get('video_id'), url=r.get('url'), result=r)
        except Exception as e: self.patch(jid, state='failed', message='上传失败', error=str(e)[-2000:])


def dispatch(h, a, path, query='', data=None):
    if not path.startswith('/api/youtube/'): return False
    m = YouTube(a); route = path.removeprefix('/api/youtube/'); q = parse_qs(query); get = lambda k: q.get(k, [''])[0]
    if data is not None:
        if route == 'connect': result = m.connect()
        elif route == 'upload': result = m.start(data)
        else: raise ValueError('Unknown YouTube action.')
    elif route == 'status': result = m.status()
    elif route == 'videos': result = {'videos': m.videos()}
    elif route == 'suggest': result = m.suggest(get('path'))
    elif route == 'uploads': result = {'uploads': m.uploads()}
    elif route == 'upload': result = m.load(get('id'))
    elif route == 'video': h.file(m.video(get('path'))); return True
    elif route == 'cover':
        p = m.video(get('path')); f = m.song_folder(p); n = get('name')
        if not f or Path(n).name != n or not (f / n).is_file(): raise ValueError('Image not found.')
        h.file(f / n); return True
    else: raise ValueError('Unknown YouTube resource.')
    h.send_json(result); return True
