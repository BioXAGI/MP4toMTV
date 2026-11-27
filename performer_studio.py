"""演奏者动画: turn one character image into a short transparent performer loop for 国风乐曲 (or any foreground use).

Local only: the image is placed on a solid key colour, the local MiniMax H3 (FL2VA, no adapter) animates it with an
instrument-specific prompt that keeps that backdrop, then FFmpeg keys the colour out into an alpha master.
The result is saved like every other performer: character-library/character-movies/generated/<slug>/asset.json with an
action containing "instrument", so the 国风乐曲 tab lists it automatically.
Work: work/performer-studio/<id>/state.json.
"""
import json, math, re, shutil, subprocess, threading, time, uuid
import numpy as np
from pathlib import Path
from urllib.parse import parse_qs
from PIL import Image, ImageDraw, ImageFilter, ImageOps
from image_mv import find_executable

W, H = 1280, 736          # a native MiniMax H3 size; 124 frames = 5.2 s at 24 fps
SIZES = {'1280x736': (1280, 736), '512x288': (512, 288)}   # full quality / fast draft (≈6× fewer pixels)
KEYS = {'magenta': ('品红', (255, 0, 255)), 'blue': ('纯蓝', (0, 0, 255)), 'green': ('纯绿', (0, 255, 0))}
INSTRUMENTS = {
    'guzheng': ('古筝', '古筝：双手在琴弦上轻柔拨动，左右手交替，动作细腻流畅。'),
    'erhu': ('二胡', '二胡：右手缓慢拉弓，左手沿琴杆轻微移动，身体随旋律轻轻呼吸。'),
    'dizi': ('笛子', '笛子：双手稳定持笛，手指轻微按孔变化，头部与肩部有很小幅度呼吸感。'),
    'pipa': ('琵琶', '琵琶：右手快速但克制地拨弦，左手轻按琴颈，身体保持端正优雅。'),
    'guqin': ('古琴', '古琴：双手贴近琴面，缓慢抚弦与滑音，动作安静、内敛。'),
    'other': ('其他', ''),
}
BASE_PROMPT = ('固定机位，中景，全身或半身构图。人物保持首帧的外貌、服装、发型和乐器，正在演奏传统乐器。人物动作自然克制，手指与手臂随着演奏轻柔移动，'
               '头部和上半身有非常细微的节奏摆动，衣袖与发丝被微风轻轻带动。表情平静专注，偶尔轻微低头或抬眼。\n'
               '动作连续、优雅、缓慢，不夸张，不跳舞，不快速转身。乐器保持稳定，不变形，手部动作真实自然。适合无缝循环。\n'
               '人物完整，不出画，不出现其他人物，不出现额外物体，不出现文字或Logo。\n'
               + '{REALISM}')
# Photo-real look for both defaults. The model keeps the first frame's style, so this pulls motion, skin and fabric
# toward live-action footage; a painted/anime source image still limits how real the result can get.
REALISM = ('真实摄影质感，写实真人实拍：真实的亚洲年轻女性，自然的皮肤纹理与细微毛孔，真实的五官比例和眼神，一根根细小的发丝，'
           '真实的丝绸和纱质布料褶皱与光泽，金属发饰和首饰的真实反光，乐器有真实木纹和琴弦。电影级摄影，85mm 镜头，自然柔和的景深，真实的光影。'
           '不要动漫、插画、手绘、CG、卡通、3D 渲染、游戏建模或磨皮塑料感。'
           'Photorealistic live-action footage of a real woman: natural skin texture, real hair strands, real silk fabric, '
           'cinematic lighting, shot on a cinema camera. Not anime, not illustration, not CGI, not a 3D render.')
BASE_PROMPT = BASE_PROMPT.replace('{REALISM}', REALISM)
# Step 4: the figure placed in a scene, then the whole frame animated together so light and motion match.
# Two parts: the scene's own layered motion first (best written per background — the page remembers it per image and
# pre-fills it from an earlier background-only clip of that image), then a short performer part.
SCENE_MOTION = ('固定机位，镜头完全不动，不推不拉。\n'
                '场景保持首帧的构图、建筑和光线，整体氛围宁静、空灵、富有诗意。\n'
                '前景中，树叶、竹叶或花枝随着微风缓慢摇曳，在墙面与地面上投下流动的影子。\n'
                '中景中，灯火自然轻微闪烁，散发温暖柔和的光晕；水面或湿润地面的倒影轻轻波动。\n'
                '远景中，薄雾或云气缓缓飘过，轻柔流动，若隐若现。\n'
                '冷暖光交织，画面层次分明。只有树影、枝叶、灯火、水光和薄雾产生细微而持续的动态，建筑与庭院结构保持静止稳定。\n'
                '电影感，中式美学，细腻光影，氛围唯美，适合作为动态背景。')
SCENE_PERFORMER = ('画面中的演奏者是场景的一部分，被同样的月光与灯光照亮，色调与场景统一，脚下有自然的阴影。'
                   '她保持首帧的位置、面容、服装与乐器，动作自然克制、连续缓慢：手指与手臂随演奏轻柔移动，身体有细微的呼吸感，衣袖与发丝随风轻动；'
                   '不走动、不转身，乐器不变形。不出现其他人物、文字或Logo。')
# Put first in every step-4 prompt: scene text that names objects the performer covers (e.g. a stone table behind her)
# makes the model either remove her or invent those objects; stating her presence first holds her in place.
SCENE_PRESENCE = '首帧中的演奏者从第一帧到最后一帧始终在画面中原来的位置演奏，不消失、不淡出、不被场景中的物体取代。'
SCENE_PROMPT = SCENE_MOTION + '\n' + SCENE_PERFORMER
# Step 4b: re-render the pasted composite with the local Qwen image editor so the figure shares the scene's style,
# light and shadows before animating (the video model keeps whatever the first frame looks like).
# A film-still lighting brief rather than "unify with the scene" (which drags the figure toward the scene's dark average
# and looks grey). Phrased positively: naming "dull/grey" in an edit prompt tends to pull those in.
HARMONIZE_PROMPT = ('把图1重新渲染成一帧真实电影的夜景剧照，演奏者真实地坐在／站在这个场景里，是电影镜头中的主角。'
                    '冷蓝色的明亮月光从斜上方照下来，在她的头发、肩膀、衣袖和乐器上勾勒出清晰发亮的轮廓光；'
                    '附近灯笼的暖橙色光照亮她脸部和身体的一侧，冷暖光对比鲜明；她的脸和眼睛被照亮、清晰动人。'
                    '人物明亮通透、色彩饱满、对比鲜明，皮肤、发丝、丝绸布料和乐器木纹有真实的质感和高光；'
                    '她脚下与湿润的石板地面有真实的接触阴影和倒影，边缘与背景自然融合。'
                    '电影级布光、电影调色、浅景深、高动态范围。'
                    '保持人物的姿势、面容、发型、服装、乐器、大小和位置不变；保持背景的建筑和构图不变；不添加新的人物或物体，不出现文字。')
ACTIVE = {'queued', 'running', 'preparing', 'submitting', 'recovering', 'uncertain'}
LOCK = threading.Lock()


def match_gains(bg_rgb, fig_rgb, strength):
    """Per-channel gains that pull the figure's brightness and colour cast toward the scene's (square-rooted and
    clamped, so a dark night scene dims and cools the figure without flattening it)."""
    lum = lambda c: 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]
    lb, lf = max(1.0, lum(bg_rgb)), max(1.0, lum(fig_rgb))
    l_gain = min(1.15, max(0.55, (lb / lf) ** 0.5))
    return [1 + strength * (l_gain * min(1.25, max(0.8, ((b / lb) / max(1e-3, f / lf)) ** 0.5)) - 1) for b, f in zip(bg_rgb, fig_rgb)]


def over(canvas, img, pos):
    """Alpha-composite img at pos; pos may be partly off-canvas."""
    layer = Image.new('RGBA', canvas.size, (0, 0, 0, 0)); layer.paste(img, pos)
    return Image.alpha_composite(canvas, layer)


def compose_scene(bg_path, fig_path, out, cx, cy, height, flip=False, harmonize=0.5, shadow=True):
    """Background cover-cropped to the model's 1280:736 aspect (kept at its own resolution, ≤ 2560 wide); the figure,
    cropped to its alpha, scaled to `height` × frame height and centred at (cx, cy); optional colour match to the scene,
    a soft contact shadow under the feet and a slightly softened cut-out edge."""
    with Image.open(bg_path) as b0:
        bg = ImageOps.exif_transpose(b0).convert('RGB')
    cw = min(2560, bg.width); ch = round(cw * H / W)
    bg = ImageOps.fit(bg, (cw, ch), Image.Resampling.LANCZOS)
    with Image.open(fig_path) as f0:
        fig = ImageOps.exif_transpose(f0).convert('RGBA')
    box = fig.getchannel('A').point(lambda v: 255 if v > 8 else 0).getbbox()
    if not box: raise ValueError('人物图完全透明。')
    fig = fig.crop(box)
    if flip: fig = ImageOps.mirror(fig)
    fh = max(8, round(ch * height)); fw = max(8, round(fig.width * fh / fig.height))
    fig = fig.resize((fw, fh), Image.Resampling.LANCZOS)
    arr = np.asarray(fig).astype(np.float32); al = arr[..., 3:] / 255.0
    if harmonize > 0:
        fig_mean = (arr[..., :3] * al).sum(axis=(0, 1)) / max(1.0, float(al.sum()))
        bg_mean = np.asarray(bg.resize((64, 37))).reshape(-1, 3).mean(axis=0)
        arr[..., :3] = np.clip(arr[..., :3] * np.array(match_gains(bg_mean.tolist(), fig_mean.tolist(), harmonize), np.float32), 0, 255)
    fig = Image.fromarray(arr.round().astype(np.uint8), 'RGBA')
    fig.putalpha(fig.getchannel('A').filter(ImageFilter.GaussianBlur(max(0.6, fh / 900))))
    x0 = round(cx * cw - fw / 2); y0 = round(cy * ch - fh / 2); canvas = bg.convert('RGBA')
    if shadow:
        # Contact shadow: a soft dark ellipse where the lowest opaque pixels (feet / hem) meet the ground.
        rows = np.where(np.asarray(fig.getchannel('A')) > 128)[0]; foot = int(rows.max()) if len(rows) else fh - 1
        sw = round(fw * 0.55); sh = max(4, round(sw * 0.16))
        mask = Image.new('L', (sw * 2, sh * 4), 0); ImageDraw.Draw(mask).ellipse([sw // 2, sh * 3 // 2, sw * 3 // 2, sh * 5 // 2], fill=150)
        dark = Image.new('RGBA', mask.size, (0, 0, 0, 0)); dark.putalpha(mask.filter(ImageFilter.GaussianBlur(max(2, sw / 14))))
        canvas = over(canvas, dark, (x0 + fw // 2 - sw, y0 + foot - sh * 2))
    canvas = over(canvas, fig, (x0, y0))
    canvas.convert('RGB').save(out)
    return {'width': cw, 'height': ch}


def yuv(rgb):
    r, g, b = rgb
    return (-0.169 * r - 0.331 * g + 0.5 * b + 128, 0.5 * r - 0.419 * g - 0.081 * b + 128)


def key_distance(fg, key):
    """ffmpeg chromakey's distance: UV difference normalised to 0–1."""
    ku, kv = yuv(key)
    return sorted(math.sqrt(((u - ku) ** 2 + (v - kv) ** 2) / (255.0 ** 2 * 2)) for u, v in fg)


def choose_key(rgba):
    """The key colour furthest (in UV) from the character's own colours, and a similarity that keeps every
    foreground colour (2nd percentile distance) safely outside the key."""
    small = rgba.copy(); small.thumbnail((256, 256))
    fg = [yuv(px[:3]) for px in small.getdata() if px[3] > 200]
    if len(fg) < 50: raise ValueError('图片里几乎没有不透明的人物像素。请使用透明背景的人物图。')
    best = None
    for name, (_, rgb) in KEYS.items():
        d = key_distance(fg, rgb); p2 = d[max(0, len(d) // 50 - 1)]
        if not best or p2 > best[1]: best = (name, p2)
    name, p2 = best
    return name, round(min(0.24, max(0.08, p2 * 0.5)), 3), round(p2, 3)


def first_frame(src, key_rgb, out, W=W, H=H):
    """The character, aspect-fit to 94 % of the canvas height, standing on the bottom margin of a solid key-colour canvas."""
    with Image.open(src) as im:
        im = ImageOps.exif_transpose(im).convert('RGBA')
        box = im.getchannel('A').point(lambda v: 255 if v > 8 else 0).getbbox()
        if not box: raise ValueError('图片完全透明。')
        im = im.crop(box); s = min(H * 0.94 / im.height, W * 0.94 / im.width)
        im = im.resize((max(1, round(im.width * s)), max(1, round(im.height * s))), Image.Resampling.LANCZOS)
        canvas = Image.new('RGBA', (W, H), key_rgb + (255,))
        canvas.alpha_composite(im, ((W - im.width) // 2, H - im.height - round(H * 0.03)))
        canvas.convert('RGB').save(out)
        return [(W - im.width) // 2, H - im.height - round(H * 0.03), im.width, im.height]


class PerformerStudio:
    def __init__(self, a):
        self.a = a; self.root = a.ROOT; self.base = self.root / 'work' / 'performer-studio'
        self.library = self.root / 'character-library' / 'character-movies' / 'generated'

    def sdir(self, sid): return self.base / self.a.ident(sid)
    def load(self, sid): return self.a.read_json(self.sdir(sid) / 'state.json')
    def save(self, s): s['updated'] = time.time(); self.a.write_json(self.sdir(s['id']) / 'state.json', s)

    def options(self):
        return {'instruments': [{'id': k, 'label': v[0], 'line': v[1]} for k, v in INSTRUMENTS.items()], 'base_prompt': BASE_PROMPT, 'scene_prompt': SCENE_PROMPT, 'scene_motion': SCENE_MOTION, 'harmonize_prompt': HARMONIZE_PROMPT, 'scene_presence': SCENE_PRESENCE, 'scene_performer': SCENE_PERFORMER,
                'size': f'{W}x{H}', 'seconds': round(124 / 24, 2)}

    def full_prompt(self, prompt, instrument, key):
        label, rgb = KEYS[key]; line = INSTRUMENTS[instrument][1]
        if line[:3] in prompt: line = ''   # the page already sends its (editable) instrument line; don't repeat it
        backdrop = (f'背景始终是{label}色（#{rgb[0]:02X}{rgb[1]:02X}{rgb[2]:02X}）的平涂纯色背景，整段视频背景颜色完全不变，'
                    '没有场景、地面、阴影、光斑、雾气或纹理；人物边缘清晰，便于抠像。')
        # The model tends to push in on a small full-length figure; a looping performer must keep one size and place.
        camera = ('镜头完全静止：不推进、不拉远、不变焦、不平移，人物在画面中的大小和位置从头到尾保持不变，始终完整显示。'
                  'Locked-off static camera: no zoom, no push-in, no pan; the performer keeps exactly the same size and position in frame for the whole clip.')
        return '\n'.join(x for x in [prompt.strip(), line, camera, backdrop] if x)

    def start(self, d):
        instrument = d.get('instrument', 'guzheng'); prompt = str(d.get('prompt', '')).strip(); name = str(d.get('name', '')).strip()[:60]
        if instrument not in INSTRUMENTS: raise ValueError('请选择乐器。')
        if not 20 <= len(prompt) <= 5000: raise ValueError('提示词需 20–5000 个字符。')
        seed = d.get('seed', 42)
        if type(seed) != int or not 0 <= seed <= 2 ** 53 - 1: raise ValueError('Seed must be a nonnegative integer.')
        aid = self.a.ident(d.get('asset')); meta = self.a.read_json(self.a.asset_dir(aid) / 'asset.json')
        if meta.get('kind') != 'image': raise ValueError('请先上传人物图片。')
        src = self.a.asset_dir(aid) / meta['original']
        with Image.open(src) as im:
            if 'A' not in im.getbands() or im.getchannel('A').getextrema()[0] > 200:
                raise ValueError('这张图没有透明背景。请上传透明背景（PNG/WebP 带 Alpha）的人物图，才能放到抠像底色上。')
            key, sim, margin = choose_key(ImageOps.exif_transpose(im).convert('RGBA'))
        size = d.get('size', '1280x736')
        if size not in SIZES: raise ValueError('Size must be 1280x736 or 512x288.')
        w, h = SIZES[size]
        sid = uuid.uuid4().hex; folder = self.sdir(sid); folder.mkdir(parents=True)
        frame = folder / 'first-frame.png'; bbox = first_frame(src, KEYS[key][1], frame, w, h)
        first = self.a.register(frame, 'image', f'performer-first-frame-{sid[:8]}.png')
        body = {'pipeline': 'martial', 'image': first['id'], 'preset': 'none', 'people': 'single', 'prompt': self.full_prompt(prompt, instrument, key),
                'strength': 0.5, 'steps': 20, 'seed': seed, 'frames': 124, 'width': w, 'height': h, 'request_id': sid}
        j = self.a.create_job(body)
        if j.get('request_id') != sid:
            shutil.rmtree(folder, ignore_errors=True)
            raise ValueError('Studio 正在运行另一个渲染任务（' + str(j.get('message') or j.get('state')) + '），本次未提交；完成后再试。')
        s = {'id': sid, 'created': time.time(), 'name': name or f"{INSTRUMENTS[instrument][0]}演奏", 'instrument': instrument, 'prompt': prompt,
             'full_prompt': body['prompt'], 'seed': seed, 'key': key, 'similarity': sim, 'key_margin': margin, 'figure_box': bbox,
             'source_asset': aid, 'size': size, 'clip_job': j['id'], 'state': 'generating', 'message': '本地模型生成中', 'performer': None, 'qa': None, 'error': None}
        self.save(s); return self.public(s)

    def refresh(self, s):
        """Advance a generating job: when its clip is done, key it (once, in the background)."""
        if s['state'] == 'keying' and time.time() - s.get('updated', 0) > 900:
            s.update(state='generating', message='重新抠像（上次被中断）')   # e.g. the Studio restarted mid-keying
        if s['state'] != 'generating': return s
        try: j = self.a.job(s['clip_job'])
        except Exception: s.update(state='failed', error='找不到生成任务。'); self.save(s); return s
        if j['state'] in ACTIVE:
            pr = j.get('progress') or {}; s['message'] = f"本地模型生成中 · {j['state']}" + (f" {pr.get('value')}/{pr.get('max')}" if pr.get('max') else ''); return s
        if j['state'] != 'complete' or not j.get('output'):
            s.update(state='failed', error=j.get('error') or f"生成任务 {j['state']}"); self.save(s); return s
        with LOCK:
            s = self.load(s['id'])
            if s['state'] != 'generating': return s
            s.update(state='keying', message='抠像并保存为演奏者'); self.save(s)
        threading.Thread(target=self.key_worker, args=(s['id'], j['output']), daemon=True).start()
        return s

    def key_worker(self, sid, clip):
        s = self.load(sid)
        try: s.update(self.make_performer(s, Path(clip)), state='complete', message='已保存到演奏者库，可在“国风乐曲”第 2 步选用')
        except Exception as e: s.update(state='failed', error=f'抠像失败：{e}')
        self.save(s)

    def key_filter(self, s):
        rgb = KEYS[s['key']][1]; f = f"chromakey=0x{rgb[0]:02X}{rgb[1]:02X}{rgb[2]:02X}:{s['similarity']}:0.06"
        if s['key'] in ('green', 'blue'): return f + f",despill=type={s['key']}"
        # FFmpeg has no magenta despill: pull back the part of red+blue that exceeds green (the key's fringe on hair
        # and silk edges). Skin, white and dark colours have min(R,B) <= G and are untouched.
        spill = 'max(0,min(r(X,Y),b(X,Y))-g(X,Y))'
        return f + f",format=gbrap,geq=r='r(X,Y)-{spill}':g='g(X,Y)':b='b(X,Y)-{spill}':a='alpha(X,Y)'"

    def make_performer(self, s, clip):
        ffmpeg = str(find_executable('ffmpeg', self.root / 'tools')); run = lambda args: subprocess.run([ffmpeg, '-y', '-v', 'error', *args], check=True,
                                                                                                     capture_output=True, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        slug = re.sub(r'[^a-z0-9]+', '-', s['instrument']) + '-performance-' + time.strftime('%Y%m%d-%H%M%S')
        out = self.library / slug; out.mkdir(parents=True); kf = self.key_filter(s)
        try:
            shutil.copyfile(clip, out / 'source.mp4')
            cw, ch = SIZES[s.get('size', '1280x736')]
            backdrop = self.adaptive_key(clip, out / 'character-alpha-master.mov', ffmpeg, key_rgb=KEYS[s['key']][1], W=cw, H=ch)
            run(['-i', str(out / 'character-alpha-master.mov'), '-vf', 'format=yuva420p', '-an', '-c:v', 'libvpx-vp9', '-pix_fmt', 'yuva420p', '-b:v', '0', '-crf', '26', '-auto-alt-ref', '0', str(out / 'character-alpha.webm')])
            run(['-i', str(out / 'character-alpha-master.mov'), '-vf', 'format=rgba', '-frames:v', '1', str(out / 'poster.png')])
            qa = {**self.qa(out / 'character-alpha-master.mov', s['figure_box'], ffmpeg, cw, ch), 'backdrop_shift': backdrop}
            label = INSTRUMENTS[s['instrument']][0]
            meta = {'name': s['name'] + ('（草稿）' if s.get('size') == '512x288' else ''), 'action': f"instrument-{s['instrument']}-loop", 'instrument': label, 'created': time.strftime('%Y-%m-%d %H:%M:%S'),
                    'source': 'source.mp4', 'webm': 'character-alpha.webm', 'master': 'character-alpha-master.mov', 'poster': 'poster.png',
                    'key_color': s['key'], 'similarity': s['similarity'], 'size': s.get('size', '1280x736'), 'model': 'local MiniMax H3 FL2VA (no adapter)', 'seed': s['seed'],
                    'prompt': s['full_prompt'], 'studio_job': s['id'], 'qa': qa, 'motion_validation': 'review-required'}
            (out / 'asset.json').write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding='utf-8')
            return {'performer': slug, 'qa': qa}
        except Exception:
            shutil.rmtree(out, ignore_errors=True); raise

    def adaptive_key(self, clip, master, ffmpeg, lo=32.0, hi=80.0, key_rgb=None, W=W, H=H):
        """Per-frame key. The model keeps the backdrop flat but may drift its colour (magenta → orange → green within
        one clip), so each frame is keyed against its own backdrop: the median of the top/left/right borders. Alpha
        ramps from RGB distance lo..hi; edge pixels are un-mixed from that colour (fg = (px - (1-a)·bg)/a), which removes
        the backdrop tint from hair and silk for any key colour. Returns how far the backdrop colour moved (0–1)."""
        flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
        dec = subprocess.Popen([ffmpeg, '-v', 'error', '-i', str(clip), '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], stdout=subprocess.PIPE, creationflags=flags)
        enc = subprocess.Popen([ffmpeg, '-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgba', '-s', f'{W}x{H}', '-r', '24', '-i', '-', '-an', '-c:v', 'prores_ks',
                                '-profile:v', '4444', '-pix_fmt', 'yuva444p10le', str(master)], stdin=subprocess.PIPE, creationflags=flags)
        bgs = []; size = W * H * 3; bw = max(4, W // 25); bh = max(4, H // 25); key_hue = None
        try:
            while True:
                buf = dec.stdout.read(size)
                if len(buf) < size: break
                px = np.frombuffer(buf, np.uint8).reshape(H, W, 3).astype(np.float32)
                border = np.concatenate([px[:bh].reshape(-1, 3), px[:, :bw].reshape(-1, 3), px[:, -bw:].reshape(-1, 3)])
                bg = np.median(border, axis=0); bgs.append(bg)
                a = np.clip((np.sqrt(((px - bg) ** 2).sum(axis=2)) - lo) / (hi - lo), 0, 1)
                k = bg - bg.mean(); kl = float(np.sqrt((k ** 2).sum()))
                if key_hue is None:
                    kk = np.array(key_rgb if key_rgb else bg, np.float32); kk = kk - kk.mean(); key_hue = kk / max(1e-6, float(np.sqrt((kk ** 2).sum())))
                # Full hue keying/despill is only safe while the backdrop is still (roughly) the key hue we picked to be far
                # from the costume. When the model drifts it toward costume-like hues (yellow vs gold, green vs teal) that
                # would strip those colours, so such frames only get the thin edge despill below.
                safe = kl > 20 and float((k / kl * key_hue).sum()) > 0.85
                if safe:
                    # Hue keyer: the backdrop is often shaded (darker magenta behind hair), which plain RGB distance keeps.
                    # key = how far a pixel's chroma points along the backdrop's hue minus how far it points elsewhere;
                    # backdrop ≈ kl, shaded backdrop stays high, lips/skin/purple flowers go negative or low.
                    kn = k / kl; chroma = px - px.mean(axis=2, keepdims=True)
                    along = (chroma * kn).sum(axis=2); off = np.sqrt(np.maximum(0, (chroma ** 2).sum(axis=2) - along ** 2))
                    a = np.minimum(a, 1 - np.clip(((along - off) - 0.3 * kl) / (0.22 * kl), 0, 1))
                fg = np.where(a[..., None] > 0.02, (px - (1 - a[..., None]) * bg) / np.maximum(a[..., None], 0.02), px)
                if kl > 20 and not safe:
                    # Edge-only despill: within ~7 px of transparency (loose hair strands) drop the colour part pointing toward the backdrop hue.
                    kn = k / kl; near = np.array(Image.fromarray(((a < 0.5) * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(15))) > 0
                    chroma = fg - fg.mean(axis=2, keepdims=True)
                    fg = fg - (np.maximum(0, (chroma * kn).sum(axis=2)) * (near & (a > 0)))[..., None] * kn
                if safe:
                    # Despill everywhere the backdrop hue dominates a pixel's colour (specks inside hair, strand edges);
                    # colours that only partly share the hue (skin, red lips) have a large off-axis part and are untouched.
                    chroma = fg - fg.mean(axis=2, keepdims=True); along = (chroma * kn).sum(axis=2)
                    off = np.sqrt(np.maximum(0, (chroma ** 2).sum(axis=2) - along ** 2))
                    fg = fg - (np.maximum(0, along - off) * (a > 0))[..., None] * kn
                rgba = np.dstack([np.clip(fg, 0, 255), a * 255]).round().astype(np.uint8)
                enc.stdin.write(rgba.tobytes())
        finally:
            enc.stdin.close(); enc.wait(); dec.stdout.close(); dec.wait()
        if enc.returncode or not bgs: raise RuntimeError('FFmpeg could not write the alpha master.')
        b = np.array(bgs); return round(float(np.sqrt(((b - b[0]) ** 2).sum(axis=1)).max() / 441.7), 3)

    def qa(self, master, box, ffmpeg, W=W, H=H):
        """Is it usable as a loop? From 12 sampled alpha frames: how much the character's size changes (zoom), how far
        its centre moves (pan/drift), and whether it touches the frame edge (cut off)."""
        n = 12; step = 124 // n
        raw = subprocess.run([ffmpeg, '-v', 'error', '-i', str(master), '-vf', f"select='not(mod(n\\,{step}))',alphaextract,format=gray,scale=320:-2",
                              '-vsync', '0', '-frames:v', str(n), '-f', 'rawvideo', '-'], capture_output=True, check=True,
                             creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)).stdout
        w = 320; h = round(H * w / W / 2) * 2; size = w * h
        boxes = [Image.frombytes('L', (w, h), raw[i:i + size]).point(lambda v: 255 if v > 128 else 0).getbbox() for i in range(0, len(raw) - size + 1, size)]
        boxes = [b for b in boxes if b]
        if not boxes: return {'size_change': None, 'drift': None, 'leaves_frame': True, 'ok': False}
        heights = [b[3] - b[1] for b in boxes]; widths = [b[2] - b[0] for b in boxes]; cx = [(b[0] + b[2]) / 2 for b in boxes]; cy = [(b[1] + b[3]) / 2 for b in boxes]
        drift = max(max(cx) - min(cx), max(cy) - min(cy)) / w
        leaves = any(b[0] <= 1 or b[1] <= 1 or b[2] >= w - 1 or b[3] >= h - 1 for b in boxes)
        # Zoom shows in the height (a swinging bow or sleeve changes only the width). Once a push-in crops the figure at
        # the frame edge its visible height stops growing, so then the width counts too.
        size_change = max(heights) / max(1, min(heights)) - 1
        if leaves: size_change = max(size_change, max(widths) / max(1, min(widths)) - 1)
        return {'size_change': round(size_change, 3), 'drift': round(drift, 3), 'leaves_frame': leaves, 'ok': size_change <= 0.10 and drift <= 0.05 and not leaves}

    def public(self, s):
        return {k: s.get(k) for k in ['id', 'created', 'name', 'instrument', 'prompt', 'seed', 'key', 'similarity', 'state', 'message', 'error', 'performer', 'qa', 'clip_job', 'size', 'source_asset']}

    def listing(self):
        rows = []
        if self.base.exists():
            for p in self.base.glob('*/state.json'):
                try: rows.append(self.public(self.refresh(self.a.read_json(p))))
                except Exception: continue
        return sorted(rows, key=lambda r: r.get('created') or 0, reverse=True)

    def file(self, sid, kind):
        s = self.load(sid)
        if kind == 'first': return self.sdir(sid) / 'first-frame.png'
        if not s.get('performer'): raise ValueError('还没有生成结果。')
        d = self.library / s['performer']
        return {'webm': d / 'character-alpha.webm', 'poster': d / 'poster.png', 'source': d / 'source.mp4'}[kind]

    def compose(self, d):
        """Step 4: save figure-in-scene as a new image next to the background (so 国风乐曲 lists it and its generated
        clips), named 合成-<background>-<n>.png. The background file itself is not modified."""
        from image_mv import ImageMV, IMAGES
        g = ImageMV(self.a).g; folder = g.folder_id(d.get('folder', '')); bg = g.file(folder, d.get('name', ''))
        if bg.suffix.lower() not in IMAGES: raise ValueError('请选择一张背景图片。')
        fig = self.original(d.get('asset'))

        def num(k, lo, hi, dv):
            v = d.get(k, dv)
            if not isinstance(v, (int, float)) or isinstance(v, bool) or not lo <= v <= hi: raise ValueError(f'Invalid {k}.')
            return float(v)
        cx, cy, hgt, harm = num('x', -0.5, 1.5, 0.5), num('y', -0.5, 1.5, 0.55), num('height', 0.1, 1.5, 0.8), num('harmonize', 0, 1, 0.5)
        base = re.sub(r'[\\/:*?"<>|]+', '_', bg.stem)[:40]; n = 1
        while (bg.parent / f'合成-{base}-{n}.png').exists(): n += 1
        out = bg.parent / f'合成-{base}-{n}.png'
        info = compose_scene(bg, fig, out, cx, cy, hgt, bool(d.get('flip')), harm, bool(d.get('shadow', True)))
        return {'folder': folder, 'name': out.name, **info}

    def add_background(self, d):
        """Copy an uploaded image into a library folder (new name if taken) so it can be composed and animated like
        any background there; the step-4 clip pipeline only reads library folders."""
        from image_mv import ImageMV, IMAGES
        g = ImageMV(self.a).g; folder = g.folder_id(d.get('folder', '')); dest = g.folder(folder)
        src = self.original(d.get('asset')); meta = self.a.read_json(self.a.asset_dir(self.a.ident(d.get('asset'))) / 'asset.json')
        if src.suffix.lower() not in IMAGES: raise ValueError('请上传 PNG / JPG / WebP 图片。')
        stem = re.sub(r'[\\/:*?"<>|]+', '_', Path(str(meta.get('name') or 'background')).stem).strip(' .')[:60] or 'background'
        name = stem + src.suffix.lower(); n = 2
        while (dest / name).exists(): name = f'{stem}-{n}{src.suffix.lower()}'; n += 1
        shutil.copyfile(src, dest / name)
        return {'folder': folder, 'name': name}

    def original(self, aid):
        """An uploaded image with its transparency (Studio previews are flattened to RGB)."""
        aid = self.a.ident(aid); meta = self.a.read_json(self.a.asset_dir(aid) / 'asset.json')
        if meta.get('kind') != 'image': raise ValueError('Not an image.')
        return self.a.asset_dir(aid) / meta['original']

    def rekey(self, sid):
        """Key an already generated clip again with the current keying (e.g. after a keying fix), replacing its performer."""
        s = self.load(sid)
        if s['state'] != 'complete': raise ValueError('只能重新抠像已完成的结果。')
        j = self.a.job(s['clip_job']); old = s.get('performer')
        s.update(self.make_performer(s, Path(j['output'])))
        if old and (self.library / old).resolve().parent == self.library.resolve(): shutil.rmtree(self.library / old, ignore_errors=True)
        self.save(s); return self.public(s)

    def delete(self, sid):
        """Remove a studio entry and its performer from the library (the uploaded original stays in Studio assets)."""
        s = self.load(sid)
        if s['state'] in ('generating', 'keying'): raise ValueError('生成中的任务不能删除。')
        if s.get('performer'):
            d = (self.library / s['performer']).resolve()
            if d.parent == self.library.resolve(): shutil.rmtree(d, ignore_errors=True)
        shutil.rmtree(self.sdir(sid), ignore_errors=True); return {'deleted': sid}


# ---- queue: several seeds (performer loops or scene clips) run one after another whenever the Studio is idle ----
QLOCK = threading.Lock(); WORKER = {'thread': None}


class Queue:
    def __init__(self, a):
        self.a = a; self.path = a.ROOT / 'work' / 'performer-studio' / 'queue.json'

    def load(self):
        return self.a.read_json(self.path) if self.path.exists() else []

    def save(self, items):
        self.path.parent.mkdir(parents=True, exist_ok=True); self.a.write_json(self.path, items[-200:])

    def add(self, d):
        """kind 'performer' (payload = step-2 start body), 'scene' (payload = Image MV clip body for a composite) or
        'harmonize' (payload = {folder, name, prompt}: Qwen re-render of a composite); one item per seed."""
        kind = d.get('kind'); payload = d.get('payload') or {}; seeds = d.get('seeds') or []
        if kind not in ('performer', 'scene', 'harmonize'): raise ValueError('Unknown queue kind.')
        if not isinstance(seeds, list) or not 1 <= len(seeds) <= 8 or any(type(s) != int or not 0 <= s <= 2 ** 53 - 1 for s in seeds):
            raise ValueError('Choose 1–8 seeds.')
        size = '1280x736' if kind == 'harmonize' else payload.get('size') if kind == 'performer' else payload.get('resolution')
        if size not in SIZES: raise ValueError('Size must be 1280x736 or 512x288.')
        if kind == 'harmonize':
            if not 10 <= len(str(payload.get('prompt', '')).strip()) <= 6000: raise ValueError('融合重绘提示词需 10–6000 个字符。')
            from image_mv import ImageMV
            ImageMV(self.a).g.file(payload.get('folder', ''), payload.get('name', ''))   # must be an existing library image
        with QLOCK:
            items = self.load(); batch = uuid.uuid4().hex[:8]
            for s in seeds:
                items.append({'id': uuid.uuid4().hex, 'batch': batch, 'kind': kind, 'payload': {**payload, 'seed': s}, 'seed': s, 'size': size,
                              'state': 'queued', 'result': None, 'error': None, 'created': time.time(),
                              'label': payload.get('name') or payload.get('label') or ''})
            self.save(items)
        ensure_worker(self.a); return {'queued': len(seeds), 'batch': batch}

    def cancel(self, qid):
        with QLOCK:
            items = self.load(); it = next((x for x in items if x['id'] == qid), None)
            if not it: raise ValueError('Not in the queue.')
            if it['state'] != 'queued': raise ValueError('已提交的任务不能从队列取消。')
            self.save([x for x in items if x['id'] != qid]); return {'cancelled': qid}

    def tick(self):
        """Submit the oldest queued item if the Studio has no active job; advance performer keying."""
        try: PerformerStudio(self.a).listing()
        except Exception: pass
        try: self.finish_harmonized()
        except Exception: pass
        with QLOCK:
            items = self.load(); nxt = next((x for x in items if x['state'] == 'queued'), None)
            if not nxt or any(j['state'] in self.a.ACTIVE for j in self.a.jobs()): return
            try:
                if nxt['kind'] == 'performer':
                    r = PerformerStudio(self.a).start(nxt['payload']); nxt['result'] = r['id']
                elif nxt['kind'] == 'harmonize':
                    nxt['result'] = self.start_harmonize(nxt)
                else:
                    from image_mv import ImageMV
                    r = ImageMV(self.a).clip_start(nxt['payload']); nxt['result'] = r['id']
                nxt['state'] = 'submitted'
            except ValueError as e:
                if 'Studio 正在运行' in str(e): return   # another page started a job first; retry next tick
                nxt.update(state='failed', error=str(e))
            except Exception as e:
                nxt.update(state='failed', error=str(e))
            self.save(items)

    def start_harmonize(self, it):
        from image_mv import ImageMV
        pl = it['payload']; src = ImageMV(self.a).g.file(pl['folder'], pl['name'])
        ref = self.a.register(src, 'image', src.name)
        j = self.a.create_job({'pipeline': 'frame_edit', 'model': 'qwen', 'width': W, 'height': H, 'prompt': pl['prompt'], 'negative_prompt': '',
                               'seed': it['seed'], 'steps': 25, 'cfg': 1, 'stage': 'start', 'references': [{'kind': 'asset', 'id': ref['id']}],
                               'request_id': it['id']})
        if j.get('request_id') != it['id']: raise ValueError('Studio 正在运行另一个渲染任务')
        return j['id']

    def finish_harmonized(self):
        """Save each finished Qwen re-render next to its composite as <composite>-融合-N.png (once)."""
        from image_mv import ImageMV
        with QLOCK:
            items = self.load(); changed = False
            for it in items:
                if it['kind'] != 'harmonize' or it['state'] != 'submitted' or it.get('saved') or not it.get('result'): continue
                j = self.a.job(it['result'])
                if j['state'] != 'complete' or not j.get('output'): continue
                pl = it['payload']; src = ImageMV(self.a).g.file(pl['folder'], pl['name']); n = 1
                while (src.parent / f'{src.stem}-融合-{n}.png').exists(): n += 1
                shutil.copyfile(j['output'], src.parent / f'{src.stem}-融合-{n}.png'); it['saved'] = f'{src.stem}-融合-{n}.png'; changed = True
            if changed: self.save(items)

    def listing(self):
        items = self.load(); out = []
        for it in items[::-1][:60]:
            row = {k: it.get(k) for k in ['id', 'batch', 'kind', 'seed', 'size', 'state', 'result', 'error', 'created', 'label', 'saved']}
            if it['kind'] in ('scene', 'harmonize'): row.update(folder=it['payload'].get('folder'), name=it['payload'].get('name'))
            if it['state'] == 'submitted' and it['result']:
                try:
                    if it['kind'] in ('scene', 'harmonize'):
                        j = self.a.job(it['result']); row['job_state'] = j['state']; row['message'] = j.get('message'); row['error'] = j.get('error')
                    else:
                        s = PerformerStudio(self.a).load(it['result']); row['job_state'] = s['state']; row['message'] = s.get('message'); row['error'] = s.get('error')
                except Exception: row['job_state'] = 'unknown'
            out.append(row)
        return out


def ensure_worker(a):
    with QLOCK:
        if WORKER['thread'] and WORKER['thread'].is_alive(): return
        def loop():
            while True:
                try: Queue(a).tick()
                except Exception: pass
                time.sleep(8)
        WORKER['thread'] = threading.Thread(target=loop, daemon=True, name='performer-studio-queue'); WORKER['thread'].start()


def dispatch(h, a, path, query='', data=None):
    if not path.startswith('/api/performer-studio/'): return False
    ensure_worker(a)   # (re)starts the queue after a Studio restart as soon as any page asks
    m = PerformerStudio(a); route = path.removeprefix('/api/performer-studio/'); q = parse_qs(query); get = lambda k: q.get(k, [''])[0]
    if data is not None:
        if route == 'start': result = m.start(data)
        elif route == 'delete': result = m.delete(data.get('id'))
        elif route == 'rekey': result = m.rekey(data.get('id'))
        elif route == 'compose': result = m.compose(data)
        elif route == 'add-background': result = m.add_background(data)
        elif route == 'queue': result = Queue(a).add(data)
        elif route == 'queue-cancel': result = Queue(a).cancel(data.get('id'))
        else: raise ValueError('Unknown performer-studio action.')
    elif route == 'options': result = m.options()
    elif route == 'jobs': result = {'jobs': m.listing()}
    elif route == 'queue': result = {'items': Queue(a).listing()}
    elif route == 'file': h.file(m.file(get('id'), get('kind'))); return True
    elif route == 'original': h.file(m.original(get('asset'))); return True
    elif route == 'image':
        # Full-size library image (composites / re-renders) for side-by-side judging; images only.
        from image_mv import ImageMV, IMAGES
        f = ImageMV(a).g.file(get('folder'), get('name'))
        if f.suffix.lower() not in IMAGES: raise ValueError('Not an image.')
        h.file(f); return True
    else: return False
    h.send_json(result); return True
