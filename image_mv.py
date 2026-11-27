"""Image-based MV: existing images + song audio + SRT -> HD MV, composed locally with FFmpeg.

No ComfyUI, no generation model, no network. Source files are never modified.
Work lives in work/image-mv/<id>/, results in finished/<song>/image-mv-<id>/.
"""
import hashlib, json, math, re, subprocess, threading, time, uuid
from pathlib import Path
from urllib.parse import parse_qs
from PIL import Image, ImageFilter, ImageOps
from guided_flow import Guided, AUDIO, IMAGES
from mtv_timing import read_srt
from song_timing import display_cues
from lyric_sync import find_executable, cover_palette

LOCK = threading.RLock()
THREADS = {}
CANCEL = {}
PROCS = {}
LIVE = {'queued', 'running', 'cancelling'}
SIZES = {'1920x1080': (1920, 1080), '1280x720': (1280, 720), '1080x1920': (1080, 1920), '640x360': (640, 360)}
FPS = [24, 25, 30]
FITS = ['blur', 'contain', 'cover']
# Approved 九镜运镜, copied verbatim from web_bridge.NINE_SHOT_CAMERA_MOVES (do not edit one without the other).
NINE_SHOT_CAMERA_MOVES = [
    {"intent": "push toward the eye-line gap", "hold_seconds": 0.4, "move_seconds": 3.2, "zoom_start": 1.00, "zoom_end": 1.14, "x_start": 0.50, "x_end": 0.62, "y_start": 0.48, "y_end": 0.44},
    {"intent": "pull back to reveal the environment", "hold_seconds": 0.4, "move_seconds": 3.2, "zoom_start": 1.15, "zoom_end": 1.02, "x_start": 0.60, "x_end": 0.50, "y_start": 0.44, "y_end": 0.48},
    {"intent": "push toward hands or the emotional object", "hold_seconds": 0.4, "move_seconds": 3.2, "zoom_start": 1.00, "zoom_end": 1.14, "x_start": 0.42, "x_end": 0.58, "y_start": 0.38, "y_end": 0.62},
    {"intent": "pull into distance across the frame", "hold_seconds": 0.4, "move_seconds": 3.2, "zoom_start": 1.16, "zoom_end": 1.02, "x_start": 0.75, "x_end": 0.25, "y_start": 0.48, "y_end": 0.44},
    {"intent": "lateral tracking move", "hold_seconds": 0.4, "move_seconds": 3.2, "zoom_start": 1.10, "zoom_end": 1.10, "x_start": 0.15, "x_end": 0.85, "y_start": 0.48, "y_end": 0.48},
    {"intent": "vertical reframe toward the symbolic detail", "hold_seconds": 0.4, "move_seconds": 3.2, "zoom_start": 1.08, "zoom_end": 1.14, "x_start": 0.50, "x_end": 0.50, "y_start": 0.20, "y_end": 0.80},
    {"intent": "restrained intimate push", "hold_seconds": 0.4, "move_seconds": 3.2, "zoom_start": 1.03, "zoom_end": 1.12, "x_start": 0.45, "x_end": 0.55, "y_start": 0.50, "y_end": 0.50},
    {"intent": "diagonal pullback", "hold_seconds": 0.4, "move_seconds": 3.2, "zoom_start": 1.16, "zoom_end": 1.02, "x_start": 0.80, "x_end": 0.20, "y_start": 0.70, "y_end": 0.30},
    {"intent": "final slow pullback and release", "hold_seconds": 0.4, "move_seconds": 3.2, "zoom_start": 1.17, "zoom_end": 1.01, "x_start": 0.55, "x_end": 0.50, "y_start": 0.42, "y_end": 0.50},
]
NINE_IDS = [f'nine_{i}' for i in range(1, 10)]
EFFECTS = ['none', 'zoom_in', 'zoom_out', 'pan_left', 'pan_right', 'pan_up', 'pan_down'] + NINE_IDS
AUTO_CYCLE = ['zoom_in', 'pan_right', 'zoom_out', 'pan_left', 'zoom_in', 'pan_up', 'zoom_out', 'pan_down']
TRANSITIONS = ['none', 'fade', 'fadeblack', 'dissolve', 'smoothleft', 'smoothright', 'slideleft', 'wipeleft', 'circleopen', 'radial']
RANDOM_CYCLE = ['fade', 'smoothleft', 'dissolve', 'circleopen', 'fadeblack', 'smoothright', 'radial', 'wipeleft']
VISUALIZERS = ['none', 'neon-particles', 'neon-blocks', 'dots', 'mirror-bars']
OVERLAYS = ['sparkles', 'vignette', 'grain']
MAX_IMAGES = 400
# Optional AI action clips (Martial Arts FL2VA via ComfyUI). Opt-in per image; export stays local FFmpeg.
CLIP_PRESETS = ['none', 'wushu_v5', 'kungfu_4500']
UPSCALE_WIDTH = 1920  # SeedVR2 修复放大 target width (1280x736 -> x1.5, 1024x576 -> x1.875)
CLIP_SIZES = {'1024x576': (1024, 576), '1280x736': (1280, 736), '512x288': (512, 288)}
ZOOM = 0.12  # Ken Burns travel: 12 % zoom, or a 12 % crop window panned edge to edge.


def digest(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1024 * 1024), b''): h.update(b)
    return h.hexdigest()


def stamp(seconds):
    n = round(seconds * 100); return f'{n//360000}:{n//6000%60:02}:{n//100%60:02}.{n%100:02}'


def ass_text(text):
    return text.replace('\\', '\\\\').replace('{', '\\{').replace('}', '\\}').replace('\n', '\\N')


# ---------- pure planning helpers (unit tested) ----------

def boundaries(total, weights, min_span, cues=None):
    """Integer frame boundaries B_0=0 < ... < B_n=total. Weighted split; optionally snapped to lyric starts."""
    n = len(weights)
    if n < 1: raise ValueError('Choose at least one image.')
    if total < n * min_span: raise ValueError(f'Song is too short for {n} images with these transitions; use fewer images or shorter transitions.')
    s = sum(weights); acc = 0; targets = [0.0]
    for w in weights: acc += w; targets.append(total * acc / s)
    b = [0]
    for i in range(1, n):
        lo = b[-1] + min_span; hi = total - (n - i) * min_span
        t = targets[i]; pick = None
        if cues:
            window = 0.5 * min(targets[i] - targets[i - 1], targets[i + 1] - targets[i])
            near = [c for c in cues if lo <= c <= hi and abs(c - t) <= window]
            if near: pick = min(near, key=lambda c: (abs(c - t), c))
        if pick is None: pick = min(max(round(t), lo), hi)
        b.append(pick)
    b.append(total)
    return b


def boundaries_fixed(total, weights, min_span, cues, fixed):
    """Like boundaries(), but slots listed in `fixed` {index: frames} get exactly that length
    (AI clips: the slot shrinks to the clip). Remaining time is shared by the other images."""
    if not fixed: return boundaries(total, weights, min_span, cues)
    n = len(weights); flex = [i for i in range(n) if i not in fixed]
    if not flex: raise ValueError('至少保留一张静态运镜图片来填满整首歌（动态片段长度固定）。')
    if sum(fixed.values()) + len(flex) * min_span > total: raise ValueError('动态片段总长超过歌曲可用时长；请减少动态镜头或增加静态图片。')
    b = [0]
    for i in range(n):
        later_fixed = sum(fixed[k] for k in fixed if k > i); later_flex = [k for k in flex if k > i]
        if i in fixed: b.append(b[-1] + fixed[i]); continue
        if not later_flex: b.append(total - later_fixed); continue
        room = total - b[-1] - later_fixed; share = sum(weights[k] for k in later_flex) + weights[i]
        t = b[-1] + room * weights[i] / share; lo = b[-1] + min_span; hi = total - later_fixed - len(later_flex) * min_span
        pick = None
        if cues:
            window = 0.5 * room * weights[i] / share
            near = [c for c in cues if lo <= c <= hi and abs(c - t) <= window]
            if near: pick = min(near, key=lambda c: (abs(c - t), c))
        b.append(pick if pick is not None else min(max(round(t), lo), hi))
    return b


def clip_filter(src, out, w, h, fps, fit, offset, frames):
    """AI clip -> MV canvas: fps-converted, fitted like the stills, exact frame window, last frame held if short."""
    if fit == 'cover': fitted = f'{src}scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}[{out}f]'
    elif fit == 'contain': fitted = f'{src}scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2[{out}f]'
    else: fitted = (f'{src}split[{out}a][{out}b];[{out}a]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},boxblur=20,eq=brightness=-0.18[{out}g];'
                    f'[{out}b]scale={w}:{h}:force_original_aspect_ratio=decrease[{out}c];[{out}g][{out}c]overlay=(W-w)/2:(H-h)/2[{out}f]')
    return (fitted.replace(src, f'{src}fps={fps},setsar=1,', 1) +
            f';[{out}f]trim=start_frame={offset}:end_frame={offset+frames},setpts=PTS-STARTPTS,tpad=stop_mode=clone:stop={frames},trim=end_frame={frames},setsar=1,format=yuv420p,settb=1/{fps}[{out}]')


def pieces(b, tf):
    """Split the timeline into body pieces and centered transition pieces (frame ranges)."""
    n = len(b) - 1; h1 = tf // 2; h2 = tf - h1; out = []
    span = [(b[i] - (h1 if i else 0), b[i + 1] + (h2 if i < n - 1 else 0)) for i in range(n)]
    for i in range(n):
        body0 = b[i] + (h2 if i else 0); body1 = b[i + 1] - (h1 if i < n - 1 else 0)
        if body1 > body0: out.append({'kind': 'body', 'image': i, 'offset': body0 - span[i][0], 'frames': body1 - body0})
        if i < n - 1 and tf:
            out.append({'kind': 'transition', 'image': i, 'next': i + 1, 'offset': (b[i + 1] - h1) - span[i][0], 'frames': tf})
    return out, [s1 - s0 for s0, s1 in span]


def nine_timing(total, fps, shot):
    """lyric_sync.py's duration-aware camera beat: start hold, eased move, <=1 s final hold."""
    hold = max(0, round(shot['hold_seconds'] * fps)); final_hold = min(round(fps), max(0, total - hold - 2))
    duration = max(0.1, total / fps); requested = shot['move_seconds']
    ratio = 0.72 if requested < duration * 0.5 else requested / duration
    seconds = max(requested, duration * max(0.25, min(0.88, ratio)))
    return hold, max(2, min(total - hold - final_hold, round(seconds * fps)))


def motion(effect, offset, total, w, h, fps, frames):
    """zoompan over a 2x canvas. p runs 0->1 across the image's whole on-screen span."""
    last = max(total - 1, 1); p = f'min(1,(on+{offset})/{last})'
    center = "x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2'"
    if effect in NINE_IDS:
        s = NINE_SHOT_CAMERA_MOVES[NINE_IDS.index(effect)]; hold, moving = nine_timing(total, fps, s)
        lin = f'min(max((on+{offset}-{hold})/{moving},0),1)'; e = f'(({lin})*({lin})*(3-2*({lin})))'
        z = f"z='{s['zoom_start']:.4f}+({s['zoom_end']-s['zoom_start']:.4f})*{e}'"
        xy = (f"x='(iw-iw/zoom)*({s['x_start']:.4f}+({s['x_end']-s['x_start']:.4f})*{e})':"
              f"y='(ih-ih/zoom)*({s['y_start']:.4f}+({s['y_end']-s['y_start']:.4f})*{e})'")
    elif effect == 'zoom_in': z, xy = f"z='1+{ZOOM}*{p}'", center
    elif effect == 'zoom_out': z, xy = f"z='{1+ZOOM}-{ZOOM}*{p}'", center
    elif effect in ['pan_left', 'pan_right', 'pan_up', 'pan_down']:
        z = f"z='{1+ZOOM}'"
        q = p if effect in ['pan_right', 'pan_down'] else f'(1-{p})'
        xy = f"x='(iw-iw/zoom)*{q}':y='ih/2-ih/zoom/2'" if effect in ['pan_left', 'pan_right'] else f"x='iw/2-iw/zoom/2':y='(ih-ih/zoom)*{q}'"
    else: z, xy = "z='1'", center
    return f"zoompan={z}:{xy}:d={frames}:s={w}x{h}:fps={fps},setsar=1,format=yuv420p"


def resolve_effects(items):
    auto = nine = 0; out = []
    for it in items:
        e = it['effect']
        if e == 'auto': e = AUTO_CYCLE[auto % len(AUTO_CYCLE)]; auto += 1
        elif e == 'nine': e = NINE_IDS[nine % 9]; nine += 1  # approved preset repeats after nine images
        out.append(e)
    return out


def resolve_transitions(name, count):
    if name == 'random': return [RANDOM_CYCLE[i % len(RANDOM_CYCLE)] for i in range(count)]
    return [name] * count


def canvas(src, dest, w, h, fit):
    """Compose the still at 2x output size so zoompan's integer crop stays smooth."""
    W, H = w * 2, h * 2
    with Image.open(src) as im:
        im = ImageOps.exif_transpose(im).convert('RGB')
        if im.width * im.height > 80_000_000: raise ValueError(f'{Path(src).name} exceeds 80 megapixels.')
        if fit == 'cover': out = ImageOps.fit(im, (W, H), method=Image.Resampling.LANCZOS)
        elif fit == 'contain': out = ImageOps.pad(im, (W, H), method=Image.Resampling.LANCZOS, color=(0, 0, 0))
        else:
            bg = ImageOps.fit(im, (W // 8, H // 8), method=Image.Resampling.BILINEAR).filter(ImageFilter.GaussianBlur(6))
            out = bg.resize((W, H), Image.Resampling.BICUBIC).point(lambda v: int(v * 0.55))
            fg = ImageOps.contain(im, (W, H), method=Image.Resampling.LANCZOS)
            out.paste(fg, ((W - fg.width) // 2, (H - fg.height) // 2))
        out.save(dest, quality=95)


def ass(cues, w, h, duration, font_size):
    scale = min(w, h) / 720
    size = round(font_size * scale); outline = max(1, round(2 * scale)); margin = round((62 if h < w else 260) * scale)
    header = ('[Script Info]\nScriptType: v4.00+\n' f'PlayResX: {w}\nPlayResY: {h}\nWrapStyle: 0\n[V4+ Styles]\n'
              'Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding\n'
              f'Style: Chinese,Microsoft YaHei,{size},&H00FFFFFF,&H00FFFFFF,&H00101010,&H80000000,0,0,0,0,100,100,0,0,1,{outline},1,2,50,50,{margin},1\n'
              '[Events]\nFormat: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text\n')
    rows = [f'Dialogue: 0,{stamp(a/1000)},{stamp(min(b/1000,duration))},Chinese,,0,0,0,,{ass_text(t)}' for a, b, t in cues if a / 1000 < duration]
    return header + '\n'.join(rows) + '\n'


def even(x): return max(2, int(round(x / 2)) * 2)


def effects_graph(visualizer, overlays, w, h, fps, palette, captions=False, fade=None, source='[0:v]', prefix=(), front=()):
    """Final-pass filter_complex: [0:v] concatenated picture, [1:a] song -> [v] plus audio label.

    `prefix` filter chains run first and `source` names the picture they produce (layers behind the effects).
    `front` chains are layered after the effects and before grain/lyrics/fades: each may use {cur} for the
    current picture and must output [front] (e.g. a performer that should stay in front of the equalizer).
    Equalizer designs are ported from lyric_sync.py (neon-particles, neon-blocks, dots,
    mirror-bars) and scaled from its 1080p layout. No procedural haze, by project decision."""
    (r1, g1, b1), (r2, g2, b2) = palette
    k = min(w, h) / 1080; portrait = h > w; g = list(prefix); cur = source; n = 0
    def label():
        nonlocal n; n += 1; return f'[s{n}]'
    if 'vignette' in overlays:
        out = label(); g.append(f'{cur}vignette=angle=PI/5{out}'); cur = out
    if 'sparkles' in overlays:
        pr, pg, pb = (min(255, round((a + b) / 2 * 0.6 + 255 * 0.4)) for a, b in zip((r1, g1, b1), (r2, g2, b2)))
        a1, a2 = label(), label()
        g.append(f"nullsrc=s={even(w/4)}x{even(h/4)}:r={fps},format=rgba,geq=r='{pr}':g='{pg}':b='{pb}':"
                 "a='if(lt(abs(mod(sin(X*12.9898+floor(Y+N/6)*78.233)*43758.5453\\,1))\\,0.0011)\\,190\\,0)',"
                 f"scale={w}:{h}:flags=neighbor,split=2[spk_sharp][spk_src];[spk_src]gblur=sigma={max(2, round(5*k))},colorchannelmixer=aa=0.7[spk_glow];"
                 f"{cur}[spk_glow]overlay=0:0:shortest=1{a1};{a1}[spk_sharp]overlay=0:0:shortest=1{a2}")
        cur = a2
    audio = '[1:a]'
    if visualizer != 'none':
        g.append('[1:a]asplit=2[aout][eqin]'); audio = '[aout]'
        vw, vh = even(w * (0.78 if visualizer == 'dots' else 0.75)), even(252 * k); bottom = round((560 if portrait else 300) * k)
        if visualizer in ['neon-blocks', 'neon-particles']:
            cw, ch = max(6, round(24 * k)), max(4, round(14 * k))
            src = f's=60x18:r={fps}:mode=bar:ascale=log:fscale=log:averaging=2:colors=white'
            mask = f"if(lt(mod(X\\,{cw})\\,{round(cw*19/24)})*lt(mod(Y\\,{ch})\\,{round(ch*9/14)})\\,alpha(X\\,Y)*0.68\\,0)"
        elif visualizer == 'mirror-bars':
            cw = max(4, round(15 * k))
            src = f's=96x42:r={fps}:mode=bar:ascale=sqrt:fscale=log:averaging=3:colors=white'
            mask = f"if(lt(mod(X\\,{cw})\\,{round(cw*8/15)})\\,alpha(X\\,Y)*0.62\\,0)"
        else:
            dx, dy = max(4, round(10 * k)), max(3, round(7 * k))
            src = f's=150x36:r={fps}:mode=bar:ascale=log:fscale=log:averaging=2:colors=white'
            mask = f"if(lte(hypot(mod(X\\,{dx})-{dx/2}\\,mod(Y\\,{dy})-{dy/2})\\,{2.65*k:.2f})\\,alpha(X\\,Y)\\,0)"
        g.append(f"[eqin]showfreqs={src},scale={vw}:{vh}:flags=neighbor,format=rgba,colorkey=black:0.04:0.08,"
                 f"geq=r='{r1}+({r2-r1})*X/W':g='{g1}+({g2-g1})*X/W':b='{b1}+({b2-b1})*X/W':a='{mask}',"
                 f"split=3[eq_sharp][eq_glowsrc][eq_reflectsrc];[eq_glowsrc]gblur=sigma={max(2, round(5*k))},colorchannelmixer=aa=0.42[eq_glow];"
                 f"[eq_reflectsrc]vflip,crop=iw:{even(70*k)}:0:0,gblur=sigma=2,colorchannelmixer=aa=0.16[eq_reflect]")
        a1, a2, a3 = label(), label(), label()
        g.append(f'{cur}[eq_glow]overlay=(W-w)/2:H-h-{bottom}{a1};{a1}[eq_sharp]overlay=(W-w)/2:H-h-{bottom}{a2};{a2}[eq_reflect]overlay=(W-w)/2:H-{bottom}{a3}')
        cur = a3
        if visualizer == 'neon-particles':
            pr, pg, pb = (min(255, round((a + b) / 2 * 1.12)) for a, b in zip((r1, g1, b1), (r2, g2, b2)))
            a1, a2 = label(), label(); y = bottom + round(98 * k)
            g.append(f"nullsrc=s=375x32:r={fps},format=rgba,geq=r='{pr}':g='{pg}':b='{pb}':"
                     "a='if(lt(abs(mod(sin(X*12.9898+floor(Y+N/8)*78.233)*43758.5453\\,1))\\,0.0035)*lt(abs(Y-18)\\,11)\\,210\\,0)',"
                     f"scale={even(w*0.78)}:{even(128*k)}:flags=neighbor,split=2[pt_sharp][pt_src];[pt_src]gblur=sigma={max(2, round(4*k))},colorchannelmixer=aa=0.55[pt_glow];"
                     f"{cur}[pt_glow]overlay=(W-w)/2:H-{y}:shortest=1{a1};{a1}[pt_sharp]overlay=(W-w)/2:H-{y}:shortest=1{a2}")
            cur = a2
    for chain in front:
        g.append(chain.replace('{cur}', cur)); cur = '[front]'
    tail = []
    if 'grain' in overlays: tail.append('noise=alls=7:allf=t+u')
    if captions: tail.append('ass=captions.ass')
    if fade: tail += ['fade=t=in:st=0:d=1', f'fade=t=out:st={max(fade-1.5,0):.3f}:d=1.5']
    g.append(f"{cur}{','.join(tail + ['format=yuv420p'])}[v]")
    return ';'.join(g), audio


def palette_from(ffmpeg, images):
    """Same two-colour cover sampling lyric_sync uses, averaged over up to 8 chosen images."""
    picks = images if len(images) <= 8 else [images[round(i * (len(images) - 1) / 7)] for i in range(8)]
    pals = [cover_palette(ffmpeg, x) for x in picks]
    return tuple(tuple(round(sum(p[j][c] for p in pals) / len(pals)) for c in range(3)) for j in range(2))


# ---------- service ----------

class ImageMV:
    WORK = 'image-mv'            # work/<WORK>/<id>/
    OUT_PREFIX = 'image-mv-'     # finished/<song>/<OUT_PREFIX><id>/
    REQUIRE_SRT = True           # subclasses for instrumental music may make lyrics optional

    def __init__(self, a):
        self.a = a; self.root = a.ROOT; self.base = self.root / 'work' / self.WORK; self.g = Guided(self.root)

    def background_items(self, d, folder, song):
        """Hook: the files a request may use as backgrounds. Image MV: the song folder's images."""
        return song['images']

    def background_root(self, spec):
        """Hook: the folder background files are read from at export. Image MV: the song folder."""
        return self.g.folder(spec['folder'])

    def flexible_clip(self, item):
        """Hook: True if this clip should fill a normal weighted slot (looped/trimmed by clip_source) instead of
        fixing the slot to its own length. Image MV's AI clips are fixed-length."""
        return False

    def clip_source(self, item, i, k, span, w, h, fps, folder, ffmpeg):
        """Hook: the video file played for clip segment k (span = its frame count). Default: the verified clip itself."""
        c = Path(item['clip']['path'])
        if not c.is_file() or digest(c) != item['clip']['sha256']: raise ValueError(f'第 {i+1} 张的动态片段已改变或丢失，请重新生成。')
        return c

    def composite(self, spec, folder, w, h, fps, ffmpeg):
        """Hook: extra FFmpeg inputs (indexed from 2) and filter chains layered over [0:v] before the effects.
        Returns (input_args, prefix_chains, source_label, front_chains)."""
        return [], [], '[0:v]', []

    def jdir(self, jid): return self.base / self.a.ident(jid)
    def load(self, jid): return self.a.read_json(self.jdir(jid) / 'job.json')
    def save(self, j): j['updated'] = time.time(); self.a.write_json(self.jdir(j['id']) / 'job.json', j)
    def patch(self, jid, **values):
        with LOCK: j = self.load(jid); j.update(values); self.save(j); return j

    def status(self, jid):
        j = self.load(jid)
        if j['state'] in LIVE and not (THREADS.get(jid) and THREADS[jid].is_alive()):
            j = self.patch(jid, state='interrupted', message='Studio restarted during export. Start the export again; nothing resumes automatically.')
        return j

    def listing(self):
        if not self.base.exists(): return []
        return sorted([self.status(p.parent.name) for p in self.base.glob('*/job.json')], key=lambda j: j['created'], reverse=True)

    def folders(self):
        base = (self.root / 'input').resolve(); rows = []
        for name in self.g.projects()['projects']:
            p = base / name
            try: files = [x for x in p.iterdir() if x.is_file()]
            except OSError: continue
            imgs = sum(x.suffix.lower() in IMAGES for x in files); audio = sum(x.suffix.lower() in AUDIO for x in files); srt = sum(x.suffix.lower() == '.srt' for x in files)
            rows.append({'folder': name, 'images': imgs, 'audio': audio, 'srt': srt, 'ready': bool(imgs and audio and srt)})
        return rows

    def song(self, folder):
        p = self.g.folder(folder); files = sorted([x for x in p.iterdir() if x.is_file() and not x.is_symlink()], key=lambda x: x.name)
        lock = p / 'render-audio.txt'; preferred = lock.read_text(encoding='utf-8-sig').strip() if lock.exists() else ''
        audio = [x.name for x in files if x.suffix.lower() in AUDIO]
        srts = sorted([x for x in files if x.suffix.lower() == '.srt'], key=lambda x: x.stat().st_mtime, reverse=True)
        images = [{'name': x.name, 'size': x.stat().st_size} for x in files if x.suffix.lower() in IMAGES]
        missing = [label for label, v in [('图片', images), ('音频', audio)] + ([('SRT 字幕', srts)] if self.REQUIRE_SRT else []) if not v]
        return {'folder': self.g.folder_id(folder), 'audio': audio, 'default_audio': preferred if preferred in audio else (audio[0] if audio else ''),
                'srt': [x.name for x in srts], 'images': images, 'ready': not missing, 'missing': missing}

    def thumb(self, folder, name):
        src = self.g.file(folder, name)
        if src.suffix.lower() not in IMAGES: raise ValueError('Not an image.')
        st = src.stat(); key = hashlib.sha1(f'{src}|{st.st_mtime_ns}|{st.st_size}'.encode()).hexdigest()
        out = self.base / 'thumbs' / (key + '.jpg')
        if not out.exists():
            out.parent.mkdir(parents=True, exist_ok=True); tmp = out.with_suffix('.part.jpg')
            with Image.open(src) as im:
                im = ImageOps.exif_transpose(im).convert('RGB'); im.thumbnail((360, 360)); im.save(tmp, quality=85)
            tmp.replace(out)
        return out

    def media(self, folder, name):
        p = self.g.file(folder, name)
        if p.suffix.lower() not in AUDIO | {'.srt'}: raise ValueError('Unsupported preview.')
        return p

    def validate(self, d):
        folder = self.g.folder_id(d.get('folder', '')); song = self.song(folder)
        if not song['ready']: raise ValueError('该文件夹缺少：' + '、'.join(song['missing']) + '。图片 MV 需要图片、音频和 SRT 都已准备好。')
        if d.get('audio') not in song['audio']: raise ValueError('Choose a listed audio file.')
        no_lyrics = not self.REQUIRE_SRT and not d.get('srt')
        if not no_lyrics and d.get('srt') not in song['srt']: raise ValueError('Choose a listed SRT file.')
        names = {x['name'] for x in self.background_items(d, folder, song)}; items = d.get('images')
        if not isinstance(items, list) or not 1 <= len(items) <= MAX_IMAGES: raise ValueError(f'Choose 1–{MAX_IMAGES} images.')
        clean = []
        for i, it in enumerate(items, 1):
            if not isinstance(it, dict) or it.get('name') not in names: raise ValueError(f'Image {i} is not in this folder; refresh the list.')
            effect = it.get('effect', 'auto'); weight = it.get('weight', 1)
            if effect not in EFFECTS + ['auto', 'nine']: raise ValueError(f'Image {i}: unknown effect.')
            if not isinstance(weight, (int, float)) or isinstance(weight, bool) or not math.isfinite(weight) or not 0.25 <= weight <= 8: raise ValueError(f'Image {i}: duration weight must be 0.25–8.')
            entry = {'name': it['name'], 'effect': effect, 'weight': float(weight)}
            if it.get('clip'): entry['clip'] = self.clip_ref(it['clip'], i, bool(d.get('upscale_clips')))
            clean.append(entry)
        size = d.get('size', '1920x1080'); fps = d.get('fps', 30); fit = d.get('fit', 'blur'); tr = d.get('transition', 'fade')
        tsec = d.get('transition_seconds', 0.8); timing = d.get('timing', 'lyrics'); font = d.get('font_size', 56)
        if size not in SIZES: raise ValueError('Invalid output size.')
        if fps not in FPS: raise ValueError('Invalid frame rate.')
        if fit not in FITS: raise ValueError('Invalid fit mode.')
        if tr not in TRANSITIONS + ['random']: raise ValueError('Invalid transition.')
        if not isinstance(tsec, (int, float)) or isinstance(tsec, bool) or not 0 <= tsec <= 3: raise ValueError('Transition length must be 0–3 seconds.')
        if timing not in ['lyrics', 'even']: raise ValueError('Invalid timing mode.')
        if type(font) != int or not 24 <= font <= 96: raise ValueError('Font size must be 24–96.')
        viz = d.get('visualizer', 'none'); overlays = d.get('overlays', [])
        if viz not in VISUALIZERS: raise ValueError('Invalid visualizer effect.')
        if not isinstance(overlays, list) or any(x not in OVERLAYS for x in overlays): raise ValueError('Invalid overlay effect.')
        folder_path = self.g.folder(folder); audio = folder_path / d['audio']
        meta = self.a.probe(audio); duration = float(meta['format']['duration'])
        if not any(s.get('codec_type') == 'audio' for s in meta['streams']) or not math.isfinite(duration) or not 1 <= duration <= 3600: raise ValueError('Audio must be playable and at most one hour.')
        if no_lyrics:
            cues, srt = [], None; timing = 'even'
        else:
            srt_path = folder_path / d['srt']
            if srt_path.stat().st_size > 1_000_000: raise ValueError('SRT must be at most 1 MB.')
            cues = [c for c in display_cues(read_srt(srt_path.read_text(encoding='utf-8-sig'))) if c[2]]
            if not cues: raise ValueError('SRT has no lyric text.')
            srt = {'name': d['srt'], 'sha256': digest(srt_path)}
        return {'folder': folder, 'audio': {'name': d['audio'], 'sha256': digest(audio)}, 'srt': srt,
                'images': clean, 'size': size, 'fps': fps, 'fit': fit, 'transition': 'none' if tsec == 0 else tr, 'transition_seconds': 0 if tr == 'none' else float(tsec),
                'timing': timing, 'font_size': font, 'visualizer': viz, 'overlays': [x for x in OVERLAYS if x in overlays], 'burn_captions': bool(d.get('burn_captions', True)) and bool(cues), 'fade_edges': bool(d.get('fade_edges', True)),
                'duration': duration, 'cues': cues, 'upscale_clips': bool(d.get('upscale_clips'))}

    def plan(self, spec):
        w, h = SIZES[spec['size']]; fps = spec['fps']; total = round(spec['duration'] * fps)
        tf = round(spec['transition_seconds'] * fps); min_span = tf + max(fps // 2, 1)
        starts = sorted({round(c[0] * fps / 1000) for c in spec['cues']}) if spec['timing'] == 'lyrics' else None
        items = spec['images']; fixed_clip = lambda x: bool(x.get('clip')) and not self.flexible_clip(x)
        all_clips = all(fixed_clip(x) for x in items)
        # Mixed MV: a clip image's slot shrinks to its clip. Every image animated: each image first shows its
        # still with the camera move (九镜), then plays its clip, so the song is still filled.
        # Flexible clips (see flexible_clip) take a normal weighted slot like a still and fill it themselves.
        segs = [s for i, x in enumerate(items) for s in ([{'image': i, 'clip': False}, {'image': i, 'clip': True}] if all_clips else [{'image': i, 'clip': bool(x.get('clip'))}])]
        n = len(segs); h1 = tf // 2; h2 = tf - h1; fixed = {}
        for k, sg in enumerate(segs):
            if sg['clip'] and fixed_clip(items[sg['image']]):
                slot = math.floor(items[sg['image']]['clip']['duration'] * fps) - (h1 if k else 0) - (h2 if k < n - 1 else 0)
                if slot < min_span: raise ValueError(f"第 {sg['image']+1} 张：动态片段太短，无法容纳转场。")
                fixed[k] = slot
        b = boundaries_fixed(total, [items[sg['image']]['weight'] for sg in segs], min_span, starts, fixed)
        parts, spans = pieces(b, tf)
        still = iter(resolve_effects([items[sg['image']] for sg in segs if not sg['clip']]))
        effects = ['clip' if sg['clip'] else next(still) for sg in segs]
        return {'width': w, 'height': h, 'frames': total, 'transition_frames': tf, 'boundaries': b, 'spans': spans, 'pieces': parts, 'segments': segs,
                'all_clips': all_clips, 'effects': effects, 'transitions': resolve_transitions(spec['transition'], len(b) - 2)}

    def preview(self, d):
        spec = self.validate(d); p = self.plan(spec); fps = spec['fps']
        return {'duration': spec['duration'], 'cues': len(spec['cues']), 'width': p['width'], 'height': p['height'],
                'segments': [{'name': spec['images'][sg['image']]['name'], 'start': p['boundaries'][k] / fps, 'end': p['boundaries'][k + 1] / fps, 'effect': p['effects'][k]} for k, sg in enumerate(p['segments'])],
                'transitions': p['transitions'], 'all_clips': p['all_clips']}

    def start(self, d):
        key = d.get('request_id')
        if not isinstance(key, str) or not re.fullmatch(r'[a-f0-9]{32}', key): raise ValueError('Invalid request ID; refresh the page.')
        with LOCK:
            jobs = self.listing()
            for j in jobs:
                if j.get('request_id') == key: return j
            active = next((j for j in jobs if j['state'] in LIVE), None)
            if active: raise ValueError('另一个图片 MV 正在导出，请等待完成或取消后再开始。')
            spec = self.validate(d); plan = self.plan(spec); jid = uuid.uuid4().hex
            j = {'id': jid, 'request_id': key, 'created': time.time(), 'state': 'queued', 'message': '准备导出', 'spec': spec,
                 'progress': {'done': 0, 'total': len(plan['pieces']) + len(plan['segments']) + 1}, 'output': None, 'error': None}
            self.jdir(jid).mkdir(parents=True); self.save(j); CANCEL[jid] = False
            t = threading.Thread(target=self.worker, args=(jid,), daemon=True); THREADS[jid] = t; t.start()
            return j

    def cancel(self, jid):
        with LOCK:
            j = self.load(jid)
            if j['state'] not in LIVE: return j
            CANCEL[jid] = True; proc = PROCS.get(jid)
            if proc and proc.poll() is None: proc.kill()
            return self.patch(jid, state='cancelling', message='正在取消…')

    def run(self, jid, args, cwd=None):
        if CANCEL.get(jid): raise InterruptedError()
        proc = subprocess.Popen([str(x) for x in args], cwd=cwd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        PROCS[jid] = proc
        try: _, err = proc.communicate()
        finally: PROCS.pop(jid, None)
        if CANCEL.get(jid): raise InterruptedError()
        if proc.returncode: raise RuntimeError(err.decode('utf-8', 'replace')[-4000:])

    def prepare_canvas(self, src, out, w, h, fit):
        canvas(src, out, w, h, fit)

    def worker(self, jid):
        try:
            j = self.load(jid); spec = j['spec']; folder = self.jdir(jid); src = self.g.folder(spec['folder']); bg = self.background_root(spec)
            ffmpeg = find_executable('ffmpeg', self.root / 'tools'); p = self.plan(spec); w, h, fps = p['width'], p['height'], spec['fps']
            self.write_json(folder / 'plan.json', p); done = 0
            def step(msg):
                nonlocal done; done += 1; self.patch(jid, state='cancelling' if CANCEL.get(jid) else 'running', message=msg, progress={'done': done, 'total': j['progress']['total']})
            for kind in ['audio', 'srt']:
                if spec.get(kind) and digest(src / spec[kind]['name']) != spec[kind]['sha256']: raise ValueError(f'{spec[kind]["name"]} changed after the export was requested.')
            canvases = []; segs = p['segments']
            for k, sg in enumerate(segs):
                if CANCEL.get(jid): raise InterruptedError()
                i = sg['image']; it = spec['images'][i]
                if sg['clip']:
                    canvases.append(self.clip_source(it, i, k, p['spans'][k], w, h, fps, folder, ffmpeg)); step(f'准备动态片段 {k+1}/{len(segs)}'); continue
                out = folder / f'canvas-{i:04}.jpg'
                if not out.exists(): self.prepare_canvas(bg / it['name'], out, w, h, spec['fit'])
                canvases.append(out); step(f'准备图片 {k+1}/{len(segs)}')
            names = []
            for k, piece in enumerate(p['pieces']):
                out = folder / f'piece-{k:04}.mp4'; i = piece['image']; enc = ['-c:v', 'libx264', '-preset', 'veryfast' if w <= 640 else 'medium', '-crf', '14', '-pix_fmt', 'yuv420p', '-r', fps, '-an']
                def source(k, idx, offset, frames, label):
                    if segs[idx]['clip']: return clip_filter(f'[{k}:v]', label, w, h, fps, spec['fit'], offset, frames)
                    return f"[{k}:v]{motion(p['effects'][idx], offset, p['spans'][idx], w, h, fps, frames)},settb=1/{fps}[{label}]"
                if piece['kind'] == 'body':
                    graph = source(0, i, piece['offset'], piece['frames'], 'v')
                    self.run(jid, [ffmpeg, '-y', '-v', 'error', '-i', canvases[i], '-filter_complex', graph, '-map', '[v]', '-frames:v', piece['frames'], *enc, out])
                else:
                    n = piece['next']; tf = piece['frames']; trans = p['transitions'][i]
                    graph = f"{source(0, i, piece['offset'], tf, 'a')};{source(1, n, 0, tf, 'b')};[a][b]xfade=transition={trans}:duration={tf/fps}:offset=0[v]"
                    self.run(jid, [ffmpeg, '-y', '-v', 'error', '-i', canvases[i], '-i', canvases[n], '-filter_complex', graph, '-map', '[v]', '-frames:v', tf, *enc, out])
                names.append(out.name); step(f'合成画面 {k+1}/{len(p["pieces"])}')
            (folder / 'concat.txt').write_text(''.join(f"file '{x}'\n" for x in names), encoding='utf-8')
            if spec['burn_captions']:
                (folder / 'captions.ass').write_text(ass(spec['cues'], w, h, spec['duration'], spec['font_size']), encoding='utf-8-sig')
            viz = spec.get('visualizer', 'none'); overlays = spec.get('overlays', [])
            palette = palette_from(ffmpeg, [bg / x['name'] for x in spec['images']]) if viz != 'none' or 'sparkles' in overlays else ((0, 0, 0), (0, 0, 0))
            extra_inputs, prefix, source, front = self.composite(spec, folder, w, h, fps, ffmpeg)
            graph, audio = effects_graph(viz, overlays, w, h, fps, palette, spec['burn_captions'], spec['duration'] if spec['fade_edges'] else None, source, prefix, front)
            (folder / 'final-filter.txt').write_text(graph, encoding='utf-8')
            self.patch(jid, message='叠加特效、混入歌曲音轨与字幕，编码成片…')
            temp = folder / 'master.partial.mp4'
            self.run(jid, [ffmpeg, '-y', '-v', 'error', '-f', 'concat', '-safe', '0', '-i', 'concat.txt', '-i', src / spec['audio']['name'], *extra_inputs,
                           '-filter_complex_script', 'final-filter.txt', '-map', '[v]', '-map', '[aout]' if audio == '[aout]' else '1:a:0', '-t', f'{spec["duration"]:.3f}', '-c:v', 'libx264', '-preset', 'veryfast' if w <= 640 else 'medium', '-crf', '18',
                           '-pix_fmt', 'yuv420p', '-r', fps, '-c:a', 'aac', '-b:a', '320k', '-movflags', '+faststart', temp.name], cwd=folder)
            meta = self.a.probe(temp); v = next(s for s in meta['streams'] if s['codec_type'] == 'video'); au = next(s for s in meta['streams'] if s['codec_type'] == 'audio')
            vdur = float(v.get('duration') or meta['format']['duration'])
            if (v['width'], v['height']) != (w, h) or abs(vdur - spec['duration']) > 2 / fps + .02: raise ValueError(f'Output check failed: {v["width"]}x{v["height"]}, {vdur:.3f}s vs song {spec["duration"]:.3f}s.')
            dest = (self.root / 'finished' / Path(spec['folder']).name / (self.OUT_PREFIX + jid)).resolve()
            if not dest.is_relative_to((self.root / 'finished').resolve()): raise ValueError('Invalid output folder.')
            dest.mkdir(parents=True, exist_ok=True); final = dest / 'master.mp4'; temp.replace(final)
            if spec['burn_captions']: (dest / 'captions.ass').write_bytes((folder / 'captions.ass').read_bytes())
            qa = {'video': {k: v.get(k) for k in ['codec_name', 'width', 'height', 'r_frame_rate', 'duration']}, 'audio': {k: au.get(k) for k in ['codec_name', 'sample_rate', 'channels', 'duration']},
                  'song_duration': spec['duration'], 'generation_models_used': any(x.get('clip') and x['clip'].get('job') != 'folder-video' for x in spec['images']),
                  'ai_clips': [{'image': x['name'], 'job': x['clip']['job'], 'preset': x['clip'].get('preset')} for x in spec['images'] if x.get('clip') and x['clip'].get('job') != 'folder-video'], 'composition': 'local FFmpeg zoompan/xfade/ass', 'visualizer': viz, 'overlays': overlays, 'palette': palette}
            self.write_json(dest / 'production.json', {'id': jid, 'spec': {k: v2 for k, v2 in spec.items() if k != 'cues'}, 'plan': {k: p[k] for k in ['boundaries', 'segments', 'effects', 'transitions']}, 'qa': qa})
            for x in folder.glob('piece-*.mp4'): x.unlink()
            for x in folder.glob('canvas-*.jpg'): x.unlink()
            self.patch(jid, state='complete', message='导出完成', output=str(final), output_sha256=digest(final), qa=qa, progress={'done': j['progress']['total'], 'total': j['progress']['total']})
        except InterruptedError:
            self.patch(jid, state='cancelled', message='已取消；未生成成片。')
        except Exception as e:
            self.patch(jid, state='failed', error=str(e)[-4000:], message='导出失败')
        finally:
            CANCEL.pop(jid, None)

    def write_json(self, path, data): self.a.write_json(path, data)

    # ---- optional AI action clips (existing Studio martial pipeline; one GPU job at a time) ----
    def asset_for(self, path, sha):
        index_path = self.base / 'asset-index.json'
        index = self.a.read_json(index_path) if index_path.exists() else {}
        aid = index.get(sha)
        if aid and (self.a.asset_dir(aid) / 'asset.json').exists(): return aid
        m = self.a.register(path, 'image', path.name)  # copies into Studio assets; source untouched
        index[sha] = m['id']; self.a.write_json(index_path, index); return m['id']

    def clip_body(self, d):
        src = self.g.file(d.get('folder', ''), d.get('name', ''))
        if src.suffix.lower() not in IMAGES: raise ValueError('Choose an image in this folder.')
        size = d.get('resolution', '1280x736'); preset = d.get('preset', 'wushu_v5'); people = d.get('people', 'single')
        if size not in CLIP_SIZES: raise ValueError('Clip resolution must be 1024x576, 1280x736 or 512x288.')
        if preset not in CLIP_PRESETS: raise ValueError('Choose MiniMax H3 without adapter, Wushu v5 or KungFu 4500.')
        if people not in ['single', 'two']: raise ValueError('Choose one or two performers.')
        prompt = str(d.get('prompt', '')).strip()
        if not 20 <= len(prompt) <= 7000: raise ValueError('动作提示词需 20–7000 个字符。')
        strength = d.get('strength', 0.5); seed = d.get('seed', 42)
        if not isinstance(strength, (int, float)) or not 0.1 <= strength <= 1: raise ValueError('Strength must be 0.1–1.')
        if type(seed) != int or not 0 <= seed <= 2**53 - 1: raise ValueError('Seed must be a nonnegative integer.')
        w, h = CLIP_SIZES[size]
        sha = digest(src)
        body = {'pipeline': 'martial', 'image': self.asset_for(src, sha), 'preset': preset, 'people': people, 'prompt': prompt,
                'strength': float(strength), 'steps': 20, 'seed': seed, 'frames': 124, 'width': w, 'height': h}
        # Deterministic request ID: asking again for the same clip returns the existing job, never a duplicate render.
        # A failed/cancelled attempt gets the next attempt number so it can be retried with the same settings.
        known = {j.get('request_id'): j['state'] for j in self.a.jobs()}
        for attempt in range(100):
            rid = hashlib.sha256(json.dumps({**body, **({'attempt': attempt} if attempt else {})}, sort_keys=True).encode()).hexdigest()[:32]
            if known.get(rid) not in ['failed', 'cancelled']: break
        body['request_id'] = rid; body['_source_sha256'] = sha
        return body

    SETTINGS = ['preset', 'people', 'prompt', 'strength', 'steps', 'seed', 'width', 'height']

    def asset_sha(self, aid, cache={}):
        if aid not in cache:
            try: cache[aid] = self.a.read_json(self.a.asset_dir(aid) / 'asset.json').get('sha256')
            except Exception: cache[aid] = None
        return cache[aid]

    def existing_clip(self, body, any_settings):
        """A finished martial clip made from the same image bytes (any page). Same settings first, else that image's newest
        clip at the requested resolution or larger."""
        same_image = [j for j in self.a.jobs() if j.get('parameters', {}).get('pipeline') == 'martial' and j['state'] == 'complete'
                      and j.get('output') and Path(j['output']).is_file() and self.asset_sha(j['parameters'].get('image')) == body['_source_sha256']]
        exact = [j for j in same_image if all(j['parameters'].get(k) == body[k] for k in self.SETTINGS)]
        # Other prompts/adapters are fine to reuse, but never a smaller clip than the size requested.
        big_enough = [j for j in same_image if (j['parameters'].get('width') or 0) * (j['parameters'].get('height') or 0) >= body['width'] * body['height']]
        pool = exact or (big_enough if any_settings else [])
        return max(pool, key=lambda j: j.get('created', 0)) if pool else None

    def clip_start(self, d):
        body = self.clip_body(d)
        found = self.existing_clip(body, any_settings=False)  # identical settings already rendered anywhere -> reuse
        if found: return {**self.clip_public(found), 'reused': True}
        j = self.a.create_job(body)
        if j.get('request_id') != body['request_id']:
            raise ValueError('Studio 正在运行另一个渲染任务（' + str(j.get('message') or j.get('state')) + '），本动态镜头未提交；完成后再试。')
        return self.clip_public(j)

    def clip_public(self, j):
        p = j.get('parameters', {})
        return {'id': j['id'], 'state': j['state'], 'message': j.get('message'), 'error': j.get('error'), 'progress': j.get('progress'),
                'created': j.get('created'), 'preset': p.get('preset'), 'prompt': p.get('prompt'), 'image': p.get('image'),
                'size': f"{p.get('width')}x{p.get('height')}", 'complete': j['state'] == 'complete',
                'upscaled': (lambda u: f"{u['width']}x{u['height']}" if u else None)(self.upscaled(j) if j['state'] == 'complete' else None)}

    def clip_status(self, jid):
        j = self.a.job(jid)
        if j.get('parameters', {}).get('pipeline') != 'martial': raise ValueError('Not a martial-arts clip.')
        return self.clip_public(j)

    def bdir(self): return self.base / 'clip-batches'
    def bload(self, bid): return self.a.read_json(self.bdir() / (self.a.ident(bid) + '.json'))
    def bsave(self, b): b['updated'] = time.time(); self.a.write_json(self.bdir() / (b['id'] + '.json'), b)
    def bpatch(self, bid, **values):
        with LOCK: b = self.bload(bid); b.update(values); self.bsave(b); return b

    def batch_status(self, bid):
        b = self.bload(bid)
        if b['state'] in ['running', 'stopping'] and not (THREADS.get('batch-' + bid) and THREADS['batch-' + bid].is_alive()):
            b = self.bpatch(bid, state='interrupted', message='Studio 重启，批量生成已停止。再次点击“一键逐个生成”会复用已完成片段并继续。')
        return b

    def batch_latest(self):
        files = sorted(self.bdir().glob('*.json'), key=lambda x: x.stat().st_mtime, reverse=True) if self.bdir().exists() else []
        return self.batch_status(files[0].stem) if files else None

    def batch_start(self, d):
        items = d.get('items')
        if not isinstance(items, list) or not 1 <= len(items) <= MAX_IMAGES: raise ValueError('没有需要生成的动态镜头。')
        with LOCK:
            live = self.batch_latest()
            if live and live['state'] in ['running', 'stopping']: return live
            only = bool(d.get('upscale_only'))  # 一键修复放大: upscale attached clips, never generate
            bodies = [None] * len(items) if only else [self.clip_body({**it, 'folder': d.get('folder')}) for it in items]
            bid = uuid.uuid4().hex
            b = {'id': bid, 'folder': d.get('folder'), 'created': time.time(), 'state': 'running', 'message': '排队中', 'upscale': only or bool(d.get('upscale')), 'upscale_only': only,
                 'items': [{'name': it['name'], 'request_id': body['request_id'] if body else None, 'job': None, 'state': 'pending', 'error': None, 'pinned': it.get('clip') or None} for it, body in zip(items, bodies)]}
            self.bdir().mkdir(parents=True, exist_ok=True); self.bsave(b); CANCEL['batch-' + bid] = False
            t = threading.Thread(target=self.batch_worker, args=(bid, bodies), daemon=True); THREADS['batch-' + bid] = t; t.start()
            return b

    def batch_upscale(self, bid, n, total, name, j):
        b = self.bload(bid)
        if not b.get('upscale'): return
        j = self.a.job(j['id'])
        if self.upscaled(j):
            with LOCK: b = self.bload(bid); b['items'][n].update(upscale='complete', upscale_reused=True); self.bsave(b)
            return
        with LOCK:
            b = self.bload(bid); b['items'][n].update(upscale='running'); b['message'] = f'{n+1}/{total} · {name} · 等待 GPU 空闲，随后 SeedVR2 修复放大'; self.bsave(b)
        def log(m):
            if m.startswith('submitted'): self.bpatch(bid, message=f'{n+1}/{total} · {name} · SeedVR2 修复放大中（约 10–15 分钟）')
        try:
            self.upscale_clip(j, log); state, err = 'complete', None
        except Exception as e: state, err = 'failed', str(e)[-800:]
        with LOCK: b = self.bload(bid); b['items'][n].update(upscale=state, upscale_error=err); self.bsave(b)

    def batch_stop(self, bid):
        with LOCK:
            b = self.bload(bid)
            if b['state'] != 'running': return b
            CANCEL['batch-' + bid] = True
            return self.bpatch(bid, state='stopping', message='当前片段完成后停止（不会打断正在生成的片段）。')

    def upscale_only_worker(self, bid, key):
        b = self.bload(bid); total = len(b['items'])
        for n, item in enumerate(b['items']):
            if CANCEL.get(key): break
            try: j = self.a.job(item['pinned']) if item.get('pinned') else None
            except Exception: j = None
            if not j or j.get('parameters', {}).get('pipeline') != 'martial' or j['state'] != 'complete':
                with LOCK: b = self.bload(bid); b['items'][n].update(state='skipped', error='没有已完成的动态片段'); self.bsave(b)
                continue
            with LOCK: b = self.bload(bid); b['items'][n].update(job=j['id'], state='complete'); self.bsave(b)
            self.batch_upscale(bid, n, total, item['name'], j)
        b = self.bload(bid); up = sum(x.get('upscale') == 'complete' for x in b['items']); reused = sum(bool(x.get('upscale_reused')) for x in b['items'])
        failed = sum(x.get('upscale') == 'failed' for x in b['items']); skipped = sum(x['state'] == 'skipped' for x in b['items'])
        self.bpatch(bid, state='stopped' if CANCEL.get(key) else 'complete', message=('已停止' if CANCEL.get(key) else '修复放大完成') + f'：{up} 个已修复' + (f'（其中 {reused} 个之前已修复，直接复用）' if reused else '')
                    + (f'，失败 {failed} 个（再点一键修复放大重试）' if failed else '') + (f'，跳过 {skipped} 个（还没有片段）' if skipped else ''))

    def batch_worker(self, bid, bodies, poll=5):
        key = 'batch-' + bid
        try:
            if self.bload(bid).get('upscale_only'): return self.upscale_only_worker(bid, key)
            for n, body in enumerate(bodies):
                if CANCEL.get(key): break
                b = self.bload(bid); name = b['items'][n]['name']
                pinned = b['items'][n].get('pinned'); found = None
                if pinned:  # the card's own attached clip wins over any other clip of the image
                    try:
                        pj = self.a.job(pinned)
                        if pj.get('parameters', {}).get('pipeline') == 'martial' and pj['state'] == 'complete': found = pj
                    except Exception: pass
                found = found or self.existing_clip(body, any_settings=True)  # already generated for this image -> never regenerate
                if found:
                    with LOCK:
                        b = self.bload(bid); b['items'][n].update(job=found['id'], state='complete', error=None, reused=True)
                        b['message'] = f'{n+1}/{len(bodies)} · {name} · 已有片段，直接复用'; self.bsave(b)
                    if not CANCEL.get(key): self.batch_upscale(bid, n, len(bodies), name, found)
                    continue
                while True:  # Studio runs one job at a time: wait instead of failing when it is busy.
                    if CANCEL.get(key): break
                    j = self.a.create_job(body)
                    if j.get('request_id') == body['request_id']: break
                    self.bpatch(bid, message=f'等待 Studio 空闲（另一个任务：{j.get("message") or j.get("state")}）…'); time.sleep(poll * 2)
                if CANCEL.get(key) and j.get('request_id') != body['request_id']: break
                while True:
                    j = self.a.job(j['id'])
                    with LOCK:
                        b = self.bload(bid); b['items'][n].update(job=j['id'], state=j['state'], error=j.get('error'))
                        b['message'] = f'{n+1}/{len(bodies)} · {name} · {j.get("message") or j["state"]}'; self.bsave(b)
                    if j['state'] not in self.a.ACTIVE: break
                    time.sleep(poll)
                if j['state'] == 'complete' and not CANCEL.get(key): self.batch_upscale(bid, n, len(bodies), name, j)
            b = self.bload(bid); done = sum(x['state'] == 'complete' for x in b['items']); failed = sum(x['state'] in ['failed', 'cancelled'] for x in b['items'])
            reused = sum(bool(x.get('reused')) for x in b['items']); stopped = CANCEL.get(key)
            up_fail = sum(x.get('upscale') == 'failed' for x in b['items']); up_done = sum(x.get('upscale') == 'complete' for x in b['items'])
            self.bpatch(bid, state='stopped' if stopped else 'complete', message=('已停止' if stopped else '全部处理完') + f'：完成 {done} 个' + (f'（其中 {reused} 个复用已有片段，未重新生成）' if reused else '') + (f'，失败 {failed} 个（再点一键生成会重试失败的）' if failed else '') + (f'；修复放大 {up_done} 个' if b.get('upscale') else '') + (f'，修复放大失败 {up_fail} 个' if up_fail else ''))
        except Exception as e:
            self.bpatch(bid, state='failed', message='批量生成出错：' + str(e)[-500:])
        finally:
            CANCEL.pop(key, None)

    # ---- SeedVR2 修复放大 (ComfyUI's official SeedVR2 3B blueprint; one result per clip, reused) ----
    def upscaled(self, j):
        meta_path = self.base / 'upscaled' / (j['id'] + '.json')
        if not meta_path.exists(): return None
        m = self.a.read_json(meta_path)
        if m.get('source_sha256') != j.get('output_sha256') or not Path(m['path']).is_file(): return None
        return m

    def gpu_idle(self):
        q = self.a.api('/queue')
        return not q['queue_running'] and not q['queue_pending'] and not any(x['state'] in self.a.ACTIVE for x in self.a.jobs())

    def upscale_clip(self, j, log=lambda m: None):
        found = self.upscaled(j)
        if found: return found
        import seedvr2_upscale
        w, h = j['parameters']['width'], j['parameters']['height']; mult = round(UPSCALE_WIDTH / w, 4)
        out = self.base / 'upscaled' / f"{j['id']}-seedvr2-{UPSCALE_WIDTH}.mp4"; out.parent.mkdir(parents=True, exist_ok=True)
        seedvr2_upscale.upscale(j['output'], out, mult, idle_fn=self.gpu_idle, log=log)
        meta = self.a.probe(out); v = next(x for x in meta['streams'] if x['codec_type'] == 'video')
        m = {'job': j['id'], 'source_sha256': j.get('output_sha256'), 'path': str(out), 'sha256': digest(out), 'width': v['width'], 'height': v['height'],
             'multiplier': mult, 'engine': 'SeedVR2 3B int8 (ComfyUI blueprint)', 'created': time.time()}
        self.a.write_json(self.base / 'upscaled' / (j['id'] + '.json'), m); return m

    def clips(self):
        return [self.clip_public(j) for j in self.a.jobs() if j.get('parameters', {}).get('pipeline') == 'martial' and j['state'] == 'complete']

    def clip_ref(self, jid, i, upscale=False):
        try: j = self.a.job(jid)
        except Exception: raise ValueError(f'第 {i} 张：找不到动态片段，请重新生成。')
        if j.get('parameters', {}).get('pipeline') != 'martial' or j['state'] != 'complete' or not j.get('output'):
            raise ValueError(f'第 {i} 张：动态片段尚未完成（{j["state"]}）。请等待完成或改回静态运镜。')
        up = self.upscaled(j) if upscale else None
        if upscale and not up: raise ValueError(f'第 {i} 张：动态片段还没有 SeedVR2 修复放大。点“一键逐个生成”补上，或取消勾选“修复放大”。')
        path = Path(up['path'] if up else j['output']); meta = self.a.probe(path)
        v = next(s for s in meta['streams'] if s['codec_type'] == 'video'); duration = float(v.get('duration') or meta['format']['duration'])
        return {'job': j['id'], 'path': str(path), 'sha256': up['sha256'] if up else (j.get('output_sha256') or digest(path)), 'duration': duration,
                'preset': j['parameters'].get('preset'), 'upscaled': bool(up)}

    def output(self, jid):
        j = self.load(jid)
        if j['state'] != 'complete': raise ValueError('MV is not ready.')
        p = Path(j['output']).resolve()
        if not p.is_relative_to((self.root / 'finished').resolve()): raise ValueError('Output path escaped managed folder.')
        return p


def dispatch(h, a, path, query='', data=None):
    if not path.startswith('/api/image-mv/'): return False
    m = ImageMV(a); route = path.removeprefix('/api/image-mv/'); q = parse_qs(query); get = lambda k: q.get(k, [''])[0]
    if data is not None:
        if route == 'preview': result = m.preview(data)
        elif route == 'start': result = m.start(data)
        elif route == 'cancel': result = m.cancel(data.get('id'))
        elif route == 'clip': result = m.clip_start(data)
        elif route == 'clip-batch': result = m.batch_start(data)
        elif route == 'clip-batch-stop': result = m.batch_stop(data.get('id'))
        else: raise ValueError('Unknown image MV action.')
    elif route == 'folders': result = {'folders': m.folders()}
    elif route == 'song': result = m.song(get('folder'))
    elif route == 'jobs': result = {'jobs': [{k: v for k, v in j.items() if k != 'spec'} | {'folder': j['spec']['folder'], 'size': j['spec']['size']} for j in m.listing()]}
    elif route == 'job': result = m.status(get('id'))
    elif route == 'clip': result = m.clip_status(get('id'))
    elif route == 'clips': result = {'clips': m.clips()}
    elif route == 'clip-batch': result = {'batch': m.batch_status(get('id')) if get('id') else m.batch_latest()}
    elif route == 'thumb': h.file(m.thumb(get('folder'), get('name'))); return True
    elif route == 'media': h.file(m.media(get('folder'), get('name'))); return True
    elif route == 'output': h.file(m.output(get('id'))); return True
    else: raise ValueError('Unknown image MV resource.')
    h.send_json(result); return True
