"""国风乐曲 MV: a looping instrument performer (alpha video) over a changing background slideshow + the song.

Built on ImageMV: the same song folders, background images, camera moves, transitions, 成片设置 effects and
optional lyrics. The only addition is the performer layer, composited before the effects.
Performers are character-library/character-movies/generated/<id>/ folders whose asset.json names an
alpha master (e.g. guzheng-performance-*). Lyrics are optional (instrumental music).
Work: work/chinese-music/<id>/, results: finished/<song>/chinese-music-<id>/.
"""
import hashlib, json, math, os, re, string, subprocess, sys, threading
from PIL import Image, ImageOps
from pathlib import Path
from urllib.parse import parse_qs
from image_mv import ImageMV, digest, canvas, find_executable, IMAGES

POSITIONS = ['left', 'center', 'right', 'custom']
LOOPS = ['pingpong', 'repeat']
VIDEO_EXTS = {'.mp4', '.mov', '.mkv', '.webm', '.m4v'}
# Generated alpha masters carry a faint matte haze (alpha ≈ 4–25 %) around the performer that shows as a dim rectangle
# over bright backgrounds; drop alpha below 30 % and re-stretch the rest so hair and silk edges stay soft.
MATTE = 'format=rgba64le,colorlevels=aimin=0.30:aimax=0.95'
# A performer cut off by an edge of the source frame has a hard straight edge there; once moved or rotated it shows.
# Fade alpha near each such side (bottom/top 15 % of the height, left/right 8 % of the width) so the cut dissolves.
FEATHER_RAMPS = {'bottom': 'min(1,(H-1-Y)/(H*0.15))', 'top': 'min(1,Y/(H*0.15))', 'left': 'min(1,X/(W*0.08))', 'right': 'min(1,(W-1-X)/(W*0.08))'}


def feather_filter(sides):
    if not sides: return ''
    ramp = '*'.join(FEATHER_RAMPS[s] for s in sides)
    return f",format=rgba,geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':a='alpha(X,Y)*{ramp}'"
ALPHA_FORMATS = ('yuva', 'rgba', 'bgra', 'argb', 'abgr', 'gbrap', 'ya8', 'ya16')


class ChineseMusic(ImageMV):
    WORK = 'chinese-music'
    OUT_PREFIX = 'chinese-music-'
    REQUIRE_SRT = False

    # ---- performers ----
    def performer_root(self): return self.root / 'character-library' / 'character-movies' / 'generated'

    def performers(self):
        rows = []
        for meta_path in sorted(self.performer_root().glob('*/asset.json')):
            d = meta_path.parent
            try: meta = json.loads(meta_path.read_text(encoding='utf-8'))
            except (OSError, ValueError): continue
            master = d / str(meta.get('master', ''))
            if 'instrument' not in str(meta.get('action', '')) or not master.is_file() or master.parent != d: continue
            info = self.alpha_info(master)
            if not info: continue
            rows.append({'id': d.name, 'name': meta.get('name', d.name), 'action': meta.get('action', ''), 'width': info['width'], 'height': info['height'],
                         'duration': info['duration'], 'fps': info['fps'], 'has_poster': (d / 'poster.png').is_file()})
        return rows

    def alpha_info(self, path, cache={}):
        st = path.stat(); key = (str(path), st.st_mtime_ns, st.st_size)
        if key not in cache:
            meta = self.a.probe(path); v = next((s for s in meta['streams'] if s.get('codec_type') == 'video'), None)
            ok = v and v.get('pix_fmt', '').startswith(ALPHA_FORMATS)
            num, den = (v.get('r_frame_rate', '24/1') + '/1').split('/')[:2] if v else ('24', '1')
            cache[key] = {'width': v['width'], 'height': v['height'], 'duration': float(meta['format'].get('duration') or 0), 'fps': round(int(num) / max(int(den), 1), 3)} if ok else None
        return cache[key]

    def performer(self, pid):
        if not isinstance(pid, str) or not re.fullmatch(r'[A-Za-z0-9._-]{1,120}', pid): raise ValueError('Invalid performer.')
        d = (self.performer_root() / pid).resolve()
        if not d.is_relative_to(self.performer_root().resolve()) or not (d / 'asset.json').is_file(): raise ValueError('Unknown performer.')
        meta = json.loads((d / 'asset.json').read_text(encoding='utf-8')); master = d / str(meta.get('master', ''))
        if not master.is_file() or master.parent != d or not self.alpha_info(master): raise ValueError('This performer has no transparent (alpha) master video.')
        return d, master

    def cutout(self, pid, feather=True):
        """The performer's first frame, cropped to the same alpha bounds the export uses, as a transparent PNG for the
        placement widget (so what you drag matches what is rendered)."""
        _, master = self.performer(pid); ffmpeg = find_executable('ffmpeg', self.root / 'tools')
        cw, ch, cx, cy = self.alpha_bounds(master, ffmpeg); st = master.stat()
        fe = feather_filter(self.cut_sides(master, ffmpeg)) if feather else ''
        out = self.base / 'cutouts' / (hashlib.sha1(f'{master}|{st.st_mtime_ns}|{st.st_size}|{cw}x{ch}+{cx}+{cy}|{MATTE}|{fe}'.encode()).hexdigest()[:16] + '.png')
        if not out.is_file():
            out.parent.mkdir(parents=True, exist_ok=True); tmp = out.with_suffix('.part.png')
            subprocess.run([str(ffmpeg), '-y', '-v', 'error', '-i', str(master), '-frames:v', '1', '-vf', f'crop={cw}:{ch}:{cx}:{cy},{MATTE},scale=-2:{min(ch, 540)}{fe},format=rgba', str(tmp)],
                           check=True, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            tmp.replace(out)
        return out

    def poster(self, pid):
        d, _ = self.performer(pid); p = d / 'poster.png'
        if not p.is_file(): raise ValueError('No poster.')
        return p

    # Folder media remain read-only; video metadata is checked again at export.
    def folders(self):
        rows = super().folders()
        for row in rows:
            try: row['videos'] = sum(p.is_file() and not p.is_symlink() and p.suffix.lower() in VIDEO_EXTS for p in self.g.folder(row['folder']).iterdir())
            except (OSError, ValueError): row['videos'] = 0
        return rows

    def song(self, folder):
        # Backgrounds may come from any folder (see backgrounds()), so a song folder only needs audio.
        song = super().song(folder)
        song['images'] = self.backgrounds(folder)['images']
        song['ready'] = bool(song['audio'])
        song['missing'] = [] if song['audio'] else ['音频']
        return song

    # ---- background folders: an input folder id ("别知己/x") or any absolute folder on this PC ("D:/Videos/山水") ----
    @staticmethod
    def external(folder):
        raw = str(folder or '').strip().strip('"')
        return bool(re.match(r'^([A-Za-z]:[\\/]|[\\/]{2})', raw))

    def bg_dir(self, folder):
        if not self.external(folder): return self.g.folder(folder)
        p = Path(str(folder).strip().strip('"')).resolve()
        if not p.is_dir(): raise ValueError(f'找不到文件夹：{p}')
        return p

    def bg_id(self, folder):
        return str(self.bg_dir(folder)) if self.external(folder) else self.g.folder_id(folder)

    def bg_file(self, folder, name):
        """A background image/video directly inside the folder (no subpaths, no symlinks, media types only)."""
        base = self.bg_dir(folder); name = str(name or '')
        if not name or Path(name).name != name or name in ('.', '..'): raise ValueError('Invalid file name.')
        p = base / name
        if p.suffix.lower() not in IMAGES | VIDEO_EXTS or p.is_symlink() or not p.is_file(): raise ValueError('Selected file no longer exists. Refresh the folder.')
        return p

    def browse(self, path):
        """Server-side folder picker: drives + common places, or one folder's subfolders and media counts."""
        if not str(path or '').strip():
            home = Path.home(); places = [('MP4MTV 素材 input', self.root / 'input'), ('用户主目录', home), ('桌面', home / 'Desktop'), ('下载', home / 'Downloads'), ('视频', home / 'Videos'), ('图片', home / 'Pictures')]
            drives = [f'{c}:\\' for c in string.ascii_uppercase if os.path.exists(f'{c}:\\')]
            return {'path': '', 'parent': None, 'dirs': [{'name': n, 'path': str(p.resolve())} for n, p in places if p.is_dir()] + [{'name': d, 'path': d} for d in drives], 'images': 0, 'videos': 0}
        if not self.external(path): raise ValueError('请输入完整路径，例如 D:\\Videos\\山水。')
        p = self.bg_dir(path); dirs = []; images = videos = 0
        try: entries = sorted(os.scandir(p), key=lambda e: e.name.lower())
        except OSError as e: raise ValueError(f'无法读取该文件夹：{e.strerror or e}')
        for e in entries:
            try:
                if e.is_dir(follow_symlinks=False):
                    if not e.name.startswith(('.', '$')): dirs.append({'name': e.name, 'path': str(Path(e.path))})
                elif e.is_file(follow_symlinks=False):
                    ext = os.path.splitext(e.name)[1].lower(); images += ext in IMAGES; videos += ext in VIDEO_EXTS
            except OSError: continue
        return {'path': str(p), 'parent': str(p.parent) if p.parent != p else '', 'dirs': dirs[:1000], 'images': images, 'videos': videos}

    def backgrounds(self, folder):
        """Images and videos in the root of a background folder (no audio needed), in name order."""
        p = self.bg_dir(folder); items = []
        for x in sorted(p.iterdir(), key=lambda x: x.name):
            try:
                if x.suffix.lower() in IMAGES | VIDEO_EXTS and x.is_file() and not x.is_symlink():
                    items.append({'name': x.name, 'size': x.stat().st_size, 'kind': 'image' if x.suffix.lower() in IMAGES else 'video'})
            except OSError: continue
        return {'folder': self.bg_id(folder), 'external': self.external(folder), 'images': items}

    def image_clips(self, folder, cache={}):
        """Every finished local-model clip made from each image in a library folder (any page, any prompt), newest first,
        so the user can choose which one an export uses."""
        if self.external(folder): return {'clips': {}}
        by_sha = {}
        for x in self.backgrounds(folder)['images']:
            if x['kind'] != 'image': continue
            p = self.g.file(folder, x['name']); st = p.stat(); key = (str(p), st.st_mtime_ns, st.st_size)
            if key not in cache: cache[key] = digest(p)
            by_sha.setdefault(cache[key], []).append(x['name'])
        out = {}
        for j in self.a.jobs():
            prm = j.get('parameters', {})
            if prm.get('pipeline') != 'martial' or j['state'] != 'complete' or not j.get('output') or not Path(j['output']).is_file(): continue
            for name in by_sha.get(self.asset_sha(prm.get('image')), []):
                out.setdefault(name, []).append({**self.clip_public(j), 'seed': prm.get('seed')})
        for rows in out.values(): rows.sort(key=lambda r: r.get('created') or 0, reverse=True)
        return {'clips': out}

    def bg_folder(self, d, folder):
        return self.bg_id(d.get('bg_folder') or folder)

    def background_items(self, d, folder, song):
        return self.backgrounds(self.bg_folder(d, folder))['images']

    def background_root(self, spec):
        return self.bg_dir(spec.get('bg_folder') or spec['folder'])

    def thumb(self, folder, name):
        src = self.bg_file(folder, name)
        if src.suffix.lower() in IMAGES:
            st = src.stat(); key = hashlib.sha1(f'{src}|{st.st_mtime_ns}|{st.st_size}'.encode()).hexdigest()
            out = self.base / 'thumbs' / (key + '.jpg')
            if not out.exists():
                out.parent.mkdir(parents=True, exist_ok=True); tmp = out.with_suffix('.part.jpg')
                with Image.open(src) as im:
                    im = ImageOps.exif_transpose(im).convert('RGB'); im.thumbnail((360, 360)); im.save(tmp, quality=85)
                tmp.replace(out)
            return out
        st = src.stat(); key = hashlib.sha1(f'{src}|{st.st_mtime_ns}|{st.st_size}'.encode()).hexdigest()
        out = self.base / 'thumbs' / (key + '.jpg')
        if not out.exists():
            out.parent.mkdir(parents=True, exist_ok=True)
            tmp = out.with_suffix('.part.jpg')
            subprocess.run([str(find_executable('ffmpeg', self.root / 'tools')), '-y', '-v', 'error', '-i', str(src), '-frames:v', '1', '-vf', 'scale=360:-2', str(tmp)], check=True, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            tmp.replace(out)
        return out

    def media(self, folder, name):
        if Path(str(name or '')).suffix.lower() in VIDEO_EXTS: return self.bg_file(folder, name)
        return super().media(folder, name)

    def prepare_canvas(self, src, out, w, h, fit):
        if src.suffix.lower() not in VIDEO_EXTS:
            return super().prepare_canvas(src, out, w, h, fit)
        frame = out.with_suffix('.frame.png')
        subprocess.run([str(find_executable('ffmpeg', self.root / 'tools')), '-y', '-v', 'error', '-i', str(src), '-frames:v', '1', str(frame)],
                       check=True, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        try: canvas(frame, out, w, h, fit)
        finally: frame.unlink(missing_ok=True)

    def flexible_clip(self, item):
        # Folder videos and AI clips alike fill their weighted slot (looped/trimmed), instead of
        # playing once for their own few seconds next to a long still segment.
        return bool(item.get('clip'))

    def clip_source(self, item, i, k, span, w, h, fps, folder, ffmpeg):
        src = Path(item['clip']['path'])  # fixed and verified by validate()
        if not src.is_file() or digest(src) != item['clip']['sha256']: raise ValueError(f"背景视频 {item['name']} 在导出前已改变，请重新导出。")
        run = lambda args: subprocess.run([str(ffmpeg), '-y', '-v', 'error', *args], check=True, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        enc = ['-an', '-r', str(fps), '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '14', '-pix_fmt', 'yuv420p']
        dur = float(item['clip']['duration']); need = span / fps + 0.5
        if need > dur + 0.05 and dur >= 2:
            # Seamless loop unit: the clip's tail crossfades into its head, so the unit ends on the frame it starts with
            # and repeats have no visible jump. U = X[F:D] with its last F seconds faded into X[0:F]; length D-F.
            f = round(min(1.0, dur / 4), 3); unit = folder / f'bgloop-{k:04}.mp4'
            norm = f'fps={fps},scale=trunc(iw/2)*2:trunc(ih/2)*2,format=yuv420p,settb=AVTB'
            run(['-i', str(src), '-filter_complex',
                 f'[0:v]{norm},split[a][b];[a]trim=start={f},setpts=PTS-STARTPTS[t];[b]trim=end={f},setpts=PTS-STARTPTS[h];'
                 f'[t][h]xfade=transition=fade:duration={f}:offset={dur - 2 * f:.3f}[v]', '-map', '[v]', *enc, str(unit)])
            src = unit
        # Loop (or cut) to exactly this segment's length; fit/fps/trim happen in clip_filter.
        out = folder / f'bgvideo-{k:04}.mp4'
        run(['-stream_loop', '-1', '-i', str(src), '-map', '0:v:0', '-t', f'{need:.3f}', *enc, str(out)])
        return out

    def clip_ref(self, jid, i, upscale=False):
        if isinstance(jid, str) and jid.startswith('folder-video:'):
            # Only accept a file from the current song folder, fixed by validate().
            raise ValueError('Use a validated background video.')
        return super().clip_ref(jid, i, upscale)

    # ---- spec ----
    def validate(self, d):
        folder = self.g.folder_id(d.get('folder', '')); bg = self.bg_folder(d, folder)
        video_names = {x['name'] for x in self.backgrounds(bg)['images'] if x['kind'] == 'video'}
        items = d.get('images')
        if not isinstance(items, list): raise ValueError('Choose background images or videos.')
        # Let the shared image validator validate names/settings first; attach verified video refs afterward.
        sanitized = {**d, 'images': [{**it, 'clip': None} if isinstance(it, dict) and it.get('name') in video_names else it for it in items]}
        spec = super().validate(sanitized)
        for i, item in enumerate(spec['images']):
            if item['name'] not in video_names: continue
            src = self.bg_file(bg, item['name']); meta = self.a.probe(src)
            video = next((x for x in meta['streams'] if x.get('codec_type') == 'video'), None)
            duration = float((video or {}).get('duration') or meta.get('format', {}).get('duration') or 0)
            if not video or not 0 < duration <= 3600: raise ValueError(f"背景视频 {item['name']} 无法读取。")
            item['clip'] = {'job': 'folder-video', 'path': str(src), 'sha256': digest(src), 'duration': duration, 'preset': None, 'upscaled': False}
        pid = d.get('performer'); pos = d.get('position', 'right'); scale = d.get('performer_scale', 0.85); loop = d.get('loop', 'pingpong')
        spec['bg_folder'] = bg
        if pid in (None, '', 'none'):
            # No overlay: the backgrounds already contain the performer (e.g. 演奏者动画 step 4 scene clips).
            spec['performer'] = None; return spec
        _, master = self.performer(pid)
        if pos not in POSITIONS: raise ValueError('Invalid performer position.')
        if not isinstance(scale, (int, float)) or isinstance(scale, bool) or not 0.3 <= scale <= 1.0: raise ValueError('Performer height must be 30–100 % of the frame.')
        if loop not in LOOPS: raise ValueError('Invalid loop mode.')
        num = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)
        # Free placement: performer centre as a fraction of the frame (may hang partly off-screen) + rotation in degrees.
        cx, cy, angle = d.get('performer_x'), d.get('performer_y'), d.get('performer_rotation', 0)
        if pos == 'custom' and not (num(cx) and num(cy) and -0.5 <= cx <= 1.5 and -0.5 <= cy <= 1.5): raise ValueError('Invalid performer placement.')
        if not num(angle) or not -180 <= angle <= 180: raise ValueError('Performer rotation must be −180° to 180°.')
        spec['bg_folder'] = bg
        spec['performer'] = {'id': pid, 'master': master.name, 'sha256': digest(master), 'position': pos, 'scale': float(scale), 'loop': loop,
                             'rotation': float(angle), 'feather': bool(d.get('performer_feather', True)), **({'x': float(cx), 'y': float(cy)} if pos == 'custom' else {})}
        return spec

    def preview(self, d):
        out = super().preview(d); spec = self.validate(d); out['performer'] = spec['performer']; return out

    # ---- render hook ----
    def loop_clip(self, spec, w, h, fps, ffmpeg):
        """Cached performer loop at output size/fps: ProRes 4444 with alpha. Ping-pong drops the duplicated turn frames."""
        pf = spec['performer']; d, master = self.performer(pf['id'])
        if digest(master) != pf['sha256']: raise ValueError('The performer video changed after the export was requested.')
        cw, chh, cx, cy = self.alpha_bounds(master, ffmpeg)
        ph = max(2, round(h * pf['scale'] / 2) * 2)
        if cw * ph / chh > w * 0.96: ph = max(2, int(w * 0.96 * chh / cw) // 2 * 2)   # keep the performer inside the frame
        feather = feather_filter(self.cut_sides(master, ffmpeg)) if pf.get('feather', True) else ''
        key = hashlib.sha1(f"{pf['sha256']}|{ph}|{fps}|{pf['loop']}|crop1|{MATTE}{feather}".encode()).hexdigest()[:16]
        out = self.base / 'loops' / f"{pf['id']}-{key}.mov"
        if out.is_file(): return out
        out.parent.mkdir(parents=True, exist_ok=True); tmp = out.with_suffix('.part.mov')
        # Crop to where the performer actually is (union over all frames), so height % and position are exact.
        scale = f"crop={cw}:{chh}:{cx}:{cy},{MATTE},scale=-2:{ph}:flags=lanczos{feather},fps={fps},format=yuva444p10le"
        frames = round(self.alpha_info(master)['duration'] * fps)
        # Forward, then reversed without its first/last frame (they repeat the turn points), so the loop never stutters.
        graph = (f"[0:v]{scale},split[f][b];[b]reverse,trim=start_frame=1:end_frame={frames - 1},setpts=PTS-STARTPTS[r];"
                 f"[f][r]concat=n=2:v=1[v]") if pf['loop'] == 'pingpong' else f"[0:v]{scale}[v]"
        subprocess.run([str(ffmpeg), '-y', '-v', 'error', '-i', str(master), '-filter_complex', graph, '-map', '[v]', '-an',
                        '-c:v', 'prores_ks', '-profile:v', '4444', '-pix_fmt', 'yuva444p10le', str(tmp)], check=True,
                       creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        tmp.replace(out); return out

    def cut_sides(self, master, ffmpeg):
        """Sides where the performer runs off the source frame (the alpha box touches that edge)."""
        cw, ch, cx, cy = self.alpha_bounds(master, ffmpeg); info = self.alpha_info(master); pad = round(0.01 * max(info['width'], info['height'])) + 2
        return [s for s, cut in [('bottom', cy + ch >= info['height'] - pad), ('top', cy <= pad), ('left', cx <= pad), ('right', cx + cw >= info['width'] - pad)] if cut]

    def alpha_bounds(self, master, ffmpeg, cache={}):
        """Union bounding box of the non-transparent pixels over every frame (w, h, x, y), padded slightly."""
        st = master.stat(); ck = (str(master), st.st_mtime_ns, st.st_size)
        if ck not in cache: cache[ck] = self._alpha_bounds(master, ffmpeg)
        return cache[ck]

    def _alpha_bounds(self, master, ffmpeg):
        info = self.alpha_info(master); W, H = info['width'], info['height']; n = 16
        step = max(1, round(info['duration'] * info['fps'] / n))
        # 16 evenly spaced alpha masks as one raw gray stream; faint edge noise is ignored by the threshold.
        raw = subprocess.run([str(ffmpeg), '-v', 'error', '-i', str(master), '-vf', f"select='not(mod(n\\,{step}))',alphaextract,format=gray",
                              '-vsync', '0', '-frames:v', str(n), '-f', 'rawvideo', '-'], capture_output=True, check=True,
                             creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)).stdout
        from PIL import Image
        boxes = [Image.frombytes('L', (W, H), raw[i:i + W * H]).point(lambda v: 255 if v > 64 else 0).getbbox() for i in range(0, len(raw) - W * H + 1, W * H)]
        boxes = [b for b in boxes if b]
        if not boxes: return W - W % 2, H - H % 2, 0, 0
        x0 = min(b[0] for b in boxes); y0 = min(b[1] for b in boxes); x1 = max(b[2] for b in boxes); y1 = max(b[3] for b in boxes)
        info = {'width': W, 'height': H}; pad = round(0.01 * max(W, H))
        x0, y0 = max(0, x0 - pad), max(0, y0 - pad); x1, y1 = min(info['width'], x1 + pad), min(info['height'], y1 + pad)
        return (x1 - x0) // 2 * 2, (y1 - y0) // 2 * 2, x0, y0

    def composite(self, spec, folder, w, h, fps, ffmpeg):
        if not spec.get('performer'): return [], [], '[0:v]', []
        pf = spec['performer']; loop = self.loop_clip(spec, w, h, fps, ffmpeg); margin = round(w * 0.04)
        angle = pf.get('rotation', 0.0); rot = ''
        if angle:
            # Rotate about the performer's centre on a transparent canvas big enough for the turned box.
            a = f'{angle:.3f}*PI/180'; rot = f',format=yuva444p,rotate={a}:ow=rotw({a}):oh=roth({a}):c=none'
        if pf['position'] == 'custom':
            # Centre placement keeps the performer where it was dragged, whatever the rotation.
            x, y = f"{pf['x']:.4f}*W-w/2", f"{pf['y']:.4f}*H-h/2"
        else:
            x = {'left': f'{margin}', 'center': '(W-w)/2', 'right': f'W-w-{margin}'}[pf['position']]
            y = 'H-h' if not angle else f'H-{(h * pf["scale"]) / 2:.1f}-h/2'   # rotated presets keep the unrotated centre height
        # The performer sits in front of the equalizer/sparkles; only grain, lyrics and fades go over her.
        front = [f"[2:v]setpts=PTS-STARTPTS{rot}[perf];{{cur}}[perf]overlay=x={x}:y={y}:shortest=1:format=auto[front]"]
        return ['-stream_loop', '-1', '-i', str(loop)], [], '[0:v]', front


PICKER = r'''
import sys, tkinter as tk
from tkinter import filedialog
root = tk.Tk(); root.withdraw(); root.attributes('-topmost', True); root.update()
p = filedialog.askdirectory(parent=root, title='选择背景图片／视频所在的文件夹', initialdir=sys.argv[1] or None, mustexist=True)
sys.stdout.buffer.write((p or '').encode('utf-8'))
'''
PICKER_LOCK = threading.Lock()


def pick_folder(initial=''):
    """Open the Windows folder dialog on this PC (the studio is local-only) and return the chosen path, '' if cancelled."""
    initial = str(initial or '')
    if not (ChineseMusic.external(initial) and Path(initial).is_dir()): initial = ''
    if not PICKER_LOCK.acquire(blocking=False): raise ValueError('文件夹选择窗口已经打开，请先在弹出的窗口中选择或取消。')
    try:
        r = subprocess.run([sys.executable, '-I', '-c', PICKER, initial], capture_output=True, timeout=900)
    except subprocess.TimeoutExpired: return {'path': ''}
    finally: PICKER_LOCK.release()
    path = r.stdout.decode('utf-8', 'replace').strip()
    return {'path': str(Path(path).resolve()) if path else ''}


def dispatch(h, a, path, query='', data=None):
    if not path.startswith('/api/chinese-music/'): return False
    m = ChineseMusic(a); route = path.removeprefix('/api/chinese-music/'); q = parse_qs(query); get = lambda k: q.get(k, [''])[0]
    if data is not None:
        if route == 'preview': result = m.preview(data)
        elif route == 'start': result = m.start(data)
        elif route == 'cancel': result = m.cancel(data.get('id'))
        elif route == 'pick-folder': result = pick_folder(data.get('initial', ''))
        else: raise ValueError('Unknown Chinese-music action.')
    elif route == 'folders': result = {'folders': m.folders()}
    elif route == 'song': result = m.song(get('folder'))
    elif route == 'backgrounds': result = m.backgrounds(get('folder'))
    elif route == 'browse': result = m.browse(get('path'))
    elif route == 'image-clips': result = m.image_clips(get('folder'))
    elif route == 'performers': result = {'performers': m.performers()}
    elif route == 'jobs': result = {'jobs': [{k: v for k, v in j.items() if k != 'spec'} | {'folder': j['spec']['folder'], 'size': j['spec']['size']} for j in m.listing()]}
    elif route == 'job': result = m.status(get('id'))
    elif route == 'thumb': h.file(m.thumb(get('folder'), get('name'))); return True
    elif route == 'media': h.file(m.media(get('folder'), get('name'))); return True
    elif route == 'poster': h.file(m.poster(get('id'))); return True
    elif route == 'cutout': h.file(m.cutout(get('id'), get('feather') != '0')); return True
    elif route == 'output': h.file(m.output(get('id'))); return True
    else: raise ValueError('Unknown Chinese-music resource.')
    h.send_json(result); return True
