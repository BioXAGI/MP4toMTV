"""Lip-sync a still portrait to a song section with ComfyUI's native InfiniteTalk (Wan 2.1 I2V 14B fp8 + InfiniteTalk single).

The section is rendered in windows of `length` frames at 25 fps; each window after the first continues from the
previous window's last `motion` frames with the matching slice of audio (one ComfyUI job per window, so memory
stays bounded). Windows are joined and the original song slice is muxed back in.

CLI: python infinitetalk.py <image> <audio> <start_s> <duration_s> <out.mp4> [prompt]
"""
import json, math, shutil, subprocess, sys, time, uuid
from pathlib import Path
import requests

COMFY = 'http://127.0.0.1:8000'; STUDIO = 'http://127.0.0.1:8795'
S = requests.Session(); S.trust_env = False
STUDIO_ACTIVE = {'preparing', 'submitting', 'uncertain', 'queued', 'running', 'cancelling', 'recovering'}
FPS = 25
MODELS = {'unet': 'wan2.1_i2v_480p_14B_fp8_scaled.safetensors', 'patch': 'wan2.1_infiniteTalk_single_fp16.safetensors',
          'audio': 'wav2vec2-chinese-base_fp16.safetensors', 'clip_vision': 'clip_vision_h.safetensors',
          'text': 'umt5_xxl_fp8_e4m3fn_scaled.safetensors', 'vae': 'wan_2.1_vae.safetensors'}
FAST_LORA = 'lightx2v_I2V_14B_480p_cfg_step_distill_rank64_bf16.safetensors'  # LightX2V step/CFG distillation
MODES = {'fast': {'steps': 4, 'cfg': 1.0, 'sampler': 'euler', 'lora': FAST_LORA}, 'quality': {'steps': 20, 'cfg': 5.0, 'sampler': 'uni_pc', 'lora': None}}
NEGATIVE = ('色调艳丽，过曝，静态，细节模糊不清，字幕，风格，作品，画作，画面，静止，整体发灰，最差质量，低质量，JPEG压缩残留，丑陋的，残缺的，多余的手指，'
            '画得不好的手部，画得不好的脸部，畸形的，毁容的，形态畸形的肢体，手指融合，静止不动的画面，杂乱的背景，三条腿，背景人很多，倒着走')


def idle():
    q = S.get(COMFY + '/queue', timeout=15).json()
    st = S.get(STUDIO + '/api/state', timeout=15).json()
    b = S.get(STUDIO + '/api/image-mv/clip-batch', timeout=15).json()['batch']
    return not q['queue_running'] and not q['queue_pending'] and not any(j['state'] in STUDIO_ACTIVE for j in st['jobs']) and not (b and b['state'] in ['running', 'stopping'])


def upload(path, name):
    with open(path, 'rb') as f:
        r = S.post(COMFY + '/upload/image', files={'image': (name, f)}, data={'type': 'input', 'overwrite': 'true'}, timeout=300)
    r.raise_for_status(); d = r.json(); return (d.get('subfolder', '') + '/' if d.get('subfolder') else '') + d['name']


def graph(image, audio, prev, prompt, w, h, length, motion, steps, cfg, shift, seed, prefix, sampler='uni_pc', lora=None):
    g = {
        '1': {'class_type': 'UNETLoader', 'inputs': {'unet_name': MODELS['unet'], 'weight_dtype': 'default'}},
        '2': {'class_type': 'CLIPLoader', 'inputs': {'clip_name': MODELS['text'], 'type': 'wan', 'device': 'default'}},
        '3': {'class_type': 'VAELoader', 'inputs': {'vae_name': MODELS['vae']}},
        '4': {'class_type': 'ModelPatchLoader', 'inputs': {'name': MODELS['patch']}},
        '5': {'class_type': 'AudioEncoderLoader', 'inputs': {'audio_encoder_name': MODELS['audio']}},
        '6': {'class_type': 'LoadAudio', 'inputs': {'audio': audio}},
        '7': {'class_type': 'AudioEncoderEncode', 'inputs': {'audio_encoder': ['5', 0], 'audio': ['6', 0]}},
        '8': {'class_type': 'LoadImage', 'inputs': {'image': image}},
        '9': {'class_type': 'CLIPVisionLoader', 'inputs': {'clip_name': MODELS['clip_vision']}},
        '10': {'class_type': 'CLIPVisionEncode', 'inputs': {'clip_vision': ['9', 0], 'image': ['8', 0], 'crop': 'none'}},
        '11': {'class_type': 'CLIPTextEncode', 'inputs': {'clip': ['2', 0], 'text': prompt}},
        '12': {'class_type': 'CLIPTextEncode', 'inputs': {'clip': ['2', 0], 'text': NEGATIVE}},
        '14': {'class_type': 'WanInfiniteTalkToVideo', 'inputs': {'mode': 'single_speaker', 'model': ['1b', 0] if lora else ['1', 0], 'model_patch': ['4', 0], 'positive': ['11', 0], 'negative': ['12', 0],
                                                                'vae': ['3', 0], 'width': w, 'height': h, 'length': length, 'audio_encoder_output_1': ['7', 0], 'motion_frame_count': motion,
                                                                'audio_scale': 1.0, 'clip_vision_output': ['10', 0], 'start_image': ['8', 0]}},
        '15': {'class_type': 'ModelSamplingSD3', 'inputs': {'model': ['14', 0], 'shift': shift}},
        '16': {'class_type': 'KSampler', 'inputs': {'model': ['15', 0], 'positive': ['14', 1], 'negative': ['14', 2], 'latent_image': ['14', 3], 'seed': seed,
                                                     'steps': steps, 'cfg': cfg, 'sampler_name': sampler, 'scheduler': 'simple', 'denoise': 1}},
        '17': {'class_type': 'VAEDecode', 'inputs': {'samples': ['16', 0], 'vae': ['3', 0]}},
        '18': {'class_type': 'ImageFromBatch', 'inputs': {'image': ['17', 0], 'batch_index': ['14', 4], 'length': 4096}},
        '19': {'class_type': 'CreateVideo', 'inputs': {'images': ['18', 0], 'fps': FPS}},
        '20': {'class_type': 'SaveVideo', 'inputs': {'video': ['19', 0], 'filename_prefix': prefix, 'format': 'mp4', 'format.codec': 'h264',
                                                     'format.codec.encoding': 're-encode', 'format.codec.encoding.crf': 12}},
    }
    if lora: g['1b'] = {'class_type': 'LoraLoaderModelOnly', 'inputs': {'model': ['1', 0], 'lora_name': lora, 'strength_model': 1.0}}
    if prev:
        g['13'] = {'class_type': 'LoadVideo', 'inputs': {'file': prev}}
        g['13b'] = {'class_type': 'GetVideoComponents', 'inputs': {'video': ['13', 0]}}
        g['14']['inputs']['previous_frames'] = ['13b', 0]
    return g


def run_prompt(g, tag, log, poll=10):
    r = S.post(COMFY + '/prompt', json={'prompt': g, 'client_id': tag}, timeout=120)
    if not r.ok: raise RuntimeError('ComfyUI rejected the InfiniteTalk workflow: ' + r.text[:3000])
    pid = r.json()['prompt_id']
    while True:
        time.sleep(poll); h = S.get(COMFY + '/history/' + pid, timeout=30).json().get(pid)
        if not h: continue
        st = h.get('status', {})
        if st.get('status_str') == 'error':
            raise RuntimeError('InfiniteTalk failed: ' + json.dumps([m for m in st.get('messages', []) if m[0] == 'execution_error'], ensure_ascii=False)[:4000])
        if st.get('completed') or st.get('status_str') == 'success':
            files = [f for v in h['outputs'].get('20', {}).values() if isinstance(v, list) for f in v if isinstance(f, dict) and f.get('type') == 'output']
            if not files: raise RuntimeError('InfiniteTalk finished without a saved video.')
            d = S.get(COMFY + '/view', params={k: files[0][k] for k in ['filename', 'subfolder', 'type'] if k in files[0]}, timeout=600); d.raise_for_status()
            return d.content


def ff(*a): subprocess.run(['ffmpeg', '-v', 'error', '-y', *[str(x) for x in a]], check=True)
def frames(p): return int(subprocess.run(['ffprobe', '-v', 'error', '-count_frames', '-select_streams', 'v:0', '-show_entries', 'stream=nb_read_frames', '-of', 'csv=p=0', str(p)], capture_output=True, text=True, check=True).stdout.strip())


def lipsync(image, audio, start, duration, out, prompt, w=832, h=480, length=81, motion=9, steps=None, cfg=None, shift=8.0, seed=42, mode='fast',
            work=None, idle_fn=None, log=print, cancelled=lambda: False, wait_hours=4):
    """Returns the finished MP4 path. Raises RuntimeError on failure, InterruptedError when cancelled between windows."""
    m = MODES[mode]; steps = steps or m['steps']; cfg = cfg if cfg is not None else m['cfg']
    out = Path(out); tag = uuid.uuid4().hex; work = Path(work or out.parent / ('it-' + tag)); work.mkdir(parents=True, exist_ok=True)
    total = math.ceil(duration * FPS); idle_fn = idle_fn or idle
    deadline = time.time() + wait_hours * 3600
    while not idle_fn():
        if cancelled(): raise InterruptedError()
        if time.time() > deadline: raise RuntimeError('GPU stayed busy; nothing submitted.')
        time.sleep(20)
    img = upload(image, f'it_{tag}{Path(image).suffix.lower()}')
    parts, done, k, prev = [], 0, 0, None
    while done < total:
        if cancelled(): raise InterruptedError()
        a0 = start + max(0, done - (motion if k else 0)) / FPS  # window audio starts at its first frame (incl. motion context)
        seg = work / f'audio-{k:03}.wav'; ff('-ss', f'{a0:.3f}', '-t', f'{length / FPS + 0.5:.3f}', '-i', audio, '-af', 'apad', '-t', f'{length / FPS + 0.5:.3f}', '-ac', '1', '-ar', '16000', seg)
        a_name = upload(seg, f'it_{tag}_{k:03}.wav')
        log(f'window {k+1}/{math.ceil(max(0, total - length) / (length - motion)) + 1} · frames {done}–{min(total, done + length - (motion if k else 0))} of {total}')
        data = run_prompt(graph(img, a_name, prev, prompt, w, h, length, motion, steps, cfg, shift, seed + k, f'video/infinitetalk_{tag}_{k:03}', m['sampler'], m['lora']), tag, log)
        part = work / f'part-{k:03}.mp4'; part.write_bytes(data); n = frames(part); parts.append(part); done += n
        if done < total:
            tail = work / f'prev-{k:03}.mp4'; ff('-i', part, '-vf', f"select='gte(n\\,{n - motion})',setpts=N/{FPS}/TB", '-c:v', 'libx264', '-crf', '8', '-pix_fmt', 'yuv420p', tail)
            prev = upload(tail, f'it_{tag}_prev_{k:03}.mp4')
        k += 1
    (work / 'parts.txt').write_text(''.join(f"file '{p.name}'\n" for p in parts), encoding='utf-8')
    silent = work / 'video.mp4'; ff('-f', 'concat', '-safe', '0', '-i', work / 'parts.txt', '-frames:v', total, '-c:v', 'libx264', '-crf', '14', '-pix_fmt', 'yuv420p', silent)
    out.parent.mkdir(parents=True, exist_ok=True); tmp = out.with_suffix('.part.mp4')
    ff('-i', silent, '-ss', f'{start:.3f}', '-t', f'{duration:.3f}', '-i', audio, '-map', '0:v:0', '-map', '1:a:0', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '256k', '-shortest', '-movflags', '+faststart', tmp)
    tmp.replace(out); shutil.rmtree(work, ignore_errors=True); log(f'done {out}'); return out


if __name__ == '__main__':
    try: lipsync(sys.argv[1], sys.argv[2], float(sys.argv[3]), float(sys.argv[4]), sys.argv[5], sys.argv[6] if len(sys.argv) > 6 else
                 'A man sings with clear, expressive mouth movements matching the song, natural head motion and blinking, steady camera, upper-body portrait.',
                 mode=sys.argv[7] if len(sys.argv) > 7 else 'fast', log=lambda m: print(time.strftime('%H:%M:%S'), m, flush=True))
    except RuntimeError as e: sys.exit(str(e))
