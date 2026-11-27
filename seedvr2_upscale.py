"""Restore/upscale one video clip with SeedVR2 3B (ComfyUI's official "Upscale Video (SeedVR2 3B Int8)" blueprint).

Usage: python seedvr2_upscale.py <clip.mp4> <out.mp4> [multiplier=1.5]
Waits until ComfyUI's queue and the Studio are idle, submits once, never interrupts other work.
"""
import json, sys, time, uuid
from pathlib import Path
import requests

COMFY = 'http://127.0.0.1:8000'; STUDIO = 'http://127.0.0.1:8795'
S = requests.Session(); S.trust_env = False
STUDIO_ACTIVE = {'preparing', 'submitting', 'uncertain', 'queued', 'running', 'cancelling', 'recovering'}
UNET = 'seedvr2_3b_int8_convrot.safetensors'; VAE = 'seedvr2_ema_vae_fp16.safetensors'


def graph(video_name, multiplier, prefix, seed=959948902156062):
    """Blueprint nodes and defaults (1 step, cfg 1, euler/simple, denoise 1, tiled VAE 512/128/64/8, lanczos resize),
    with the blueprint's own temporal-chunk option enabled so 124 HD frames fit a 16 GB GPU."""
    tiles = {'tile_size': 512, 'overlap': 128, 'temporal_size': 64, 'temporal_overlap': 8}
    return {
        '1': {'class_type': 'LoadVideo', 'inputs': {'file': video_name}},
        '2': {'class_type': 'GetVideoComponents', 'inputs': {'video': ['1', 0]}},
        '3': {'class_type': 'ResizeImageMaskNode', 'inputs': {'input': ['2', 0], 'resize_type': 'scale by multiplier', 'resize_type.multiplier': multiplier, 'scale_method': 'lanczos'}},
        '4': {'class_type': 'SeedVR2Preprocess', 'inputs': {'resized_images': ['3', 0]}},
        '5': {'class_type': 'VAELoader', 'inputs': {'vae_name': VAE}},
        '6': {'class_type': 'UNETLoader', 'inputs': {'unet_name': UNET, 'weight_dtype': 'default'}},
        '7': {'class_type': 'VAEEncodeTiled', 'inputs': {'pixels': ['4', 0], 'vae': ['5', 0], **tiles}},
        '8': {'class_type': 'SeedVR2TemporalChunk', 'inputs': {'latent': ['7', 0], 'temporal_overlap': 1, 'chunking_mode': 'auto'}},
        '9': {'class_type': 'SeedVR2Conditioning', 'inputs': {'model': ['6', 0], 'vae_conditioning': ['8', 0]}},
        '10': {'class_type': 'KSampler', 'inputs': {'model': ['6', 0], 'positive': ['9', 0], 'negative': ['9', 1], 'latent_image': ['8', 0], 'seed': seed,
                                                     'steps': 1, 'cfg': 1, 'sampler_name': 'euler', 'scheduler': 'simple', 'denoise': 1}},
        '11': {'class_type': 'SeedVR2TemporalMerge', 'inputs': {'latents': ['10', 0], 'temporal_overlap': ['8', 1]}},
        '12': {'class_type': 'VAEDecodeTiled', 'inputs': {'samples': ['11', 0], 'vae': ['5', 0], **tiles}},
        '13': {'class_type': 'SeedVR2PostProcessing', 'inputs': {'images': ['12', 0], 'original_resized_images': ['3', 0], 'color_correction_method': 'none'}},
        '14': {'class_type': 'CreateVideo', 'inputs': {'images': ['13', 0], 'fps': ['2', 2]}},
        '15': {'class_type': 'SaveVideo', 'inputs': {'video': ['14', 0], 'filename_prefix': prefix, 'format': 'mp4', 'format.codec': 'h264',
                                                     'format.codec.encoding': 're-encode', 'format.codec.encoding.crf': 14}},
    }


def idle():
    q = S.get(COMFY + '/queue', timeout=15).json()
    st = S.get(STUDIO + '/api/state', timeout=15).json()
    b = S.get(STUDIO + '/api/image-mv/clip-batch', timeout=15).json()['batch']
    return not q['queue_running'] and not q['queue_pending'] and not any(j['state'] in STUDIO_ACTIVE for j in st['jobs']) and not (b and b['state'] in ['running', 'stopping'])


def upscale(clip, out, multiplier=1.5, wait_hours=4, idle_fn=None, log=print, poll=10):
    """Raises RuntimeError on failure (callers in Studio threads must see it)."""
    clip = Path(clip); out = Path(out); tag = uuid.uuid4().hex; idle_fn = idle_fn or idle
    deadline = time.time() + wait_hours * 3600
    while not idle_fn():
        if time.time() > deadline: raise RuntimeError('GPU stayed busy; nothing submitted.')
        time.sleep(20)
    with open(clip, 'rb') as f:
        r = S.post(COMFY + '/upload/image', files={'image': (f'seedvr2_{tag}.mp4', f)}, data={'type': 'input', 'overwrite': 'false'}, timeout=300)
    r.raise_for_status(); up = r.json(); name = (up.get('subfolder', '') + '/' if up.get('subfolder') else '') + up['name']
    r = S.post(COMFY + '/prompt', json={'prompt': graph(name, multiplier, f'video/seedvr2_{tag}'), 'client_id': tag}, timeout=60)
    if not r.ok: raise RuntimeError('ComfyUI rejected the workflow: ' + r.text[:3000])
    pid = r.json()['prompt_id']; t0 = time.time(); log(f"submitted {pid} {time.strftime('%H:%M:%S')}")
    while True:
        time.sleep(poll); h = S.get(COMFY + '/history/' + pid, timeout=30).json().get(pid)
        if not h: continue
        status = h.get('status', {})
        if status.get('status_str') == 'error':
            raise RuntimeError('SeedVR2 failed: ' + json.dumps([m for m in status.get('messages', []) if m[0] == 'execution_error'], ensure_ascii=False)[:4000])
        if status.get('completed') or status.get('status_str') == 'success':
            # Only the SaveVideo node's output; LoadVideo also reports its input file as a preview.
            files = [f for v in h['outputs'].get('15', {}).values() if isinstance(v, list) for f in v
                     if isinstance(f, dict) and f.get('type') == 'output' and f.get('filename', '').endswith('.mp4')]
            if not files: raise RuntimeError('SeedVR2 finished but SaveVideo returned no MP4.')
            f = files[0]; data = S.get(COMFY + '/view', params={k: f[k] for k in ['filename', 'subfolder', 'type'] if k in f}, timeout=600)
            data.raise_for_status(); out.parent.mkdir(parents=True, exist_ok=True)
            tmp = out.with_suffix('.part.mp4'); tmp.write_bytes(data.content); tmp.replace(out)
            log(f'done {out} {time.time()-t0:.0f}s'); return out


if __name__ == '__main__':
    try: upscale(sys.argv[1], sys.argv[2], float(sys.argv[3]) if len(sys.argv) > 3 else 1.5, log=lambda m: print(m, flush=True))
    except RuntimeError as e: sys.exit(str(e))
