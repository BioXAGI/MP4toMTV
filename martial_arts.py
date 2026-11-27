"""FL2VA-only martial-arts adapter integration. No downloads or external code execution."""
import copy, math, re
from pathlib import Path
from PIL import Image, ImageOps

BASE = 'minimax_h3_fl2va_pruned_int8_convrot.safetensors'
LORA_ROOTS = [Path(r'D:\Comfy-Desktop\ComfyUI-Shared\models\loras'), Path(r'C:\Users\difen\Documents\ComfyUI\models\loras')]
REPO = 'https://huggingface.co/Jojocodex/minimax-h3-wushu-action-lora'
REVISION = '2fcd16cf77d1af1db41ea4e8b782a493a6ea87c8'
PRESETS = {
    'none': {'label':'MiniMax H3 · no adapter', 'file': None, 'trigger': '', 'size': None, 'sha256': None},
    'wushu_v5': {'label':'Wushu v5 · body mechanics', 'file':'wushu_action_h3_lora_v5_3000_fl2va_no-adaln.safetensors', 'trigger':'wushu_action', 'size':155109672, 'sha256':'136c16924f7413f0edb1c439f29c1e4c9da13d2cf07117c4e46556691193aa16'},
    'kungfu_4500': {'label':'KungFu 4500 · separate combat training', 'file':'KungFu_MiniMaxH3_LoRA_step4500_fl2va_no-adaln.safetensors', 'trigger':'kungfu combat', 'size':155109848, 'sha256':'301fe157279dbbe04915e3ec6b3f13ad9e14ede33a6c007c7dc1d33152c0064f'},
}
RESOLUTIONS = {(512,288), (1024,576), (1280,736)}
_verified = {}

def dimensions(d):
    values=[d.get('width',512),d.get('height',288)]
    if any(not re.fullmatch(r'[0-9]+',str(v)) for v in values): raise ValueError('Choose a supported native resolution.')
    size=tuple(int(v) for v in values)
    if size not in RESOLUTIONS: raise ValueError('Native resolution must be 512x288, 1024x576 or 1280x736 (32-pixel grid).')
    return size

def preset(key):
    if key not in PRESETS: raise ValueError('Choose a supported martial-arts preset.')
    return PRESETS[key]

def parameters(a, d):
    image=a.read_json(a.asset_dir(d.get('image'))/'asset.json')
    if image['kind']!='image': raise ValueError('Choose a first-frame image.')
    if d.get('video'): raise ValueError('Martial Arts uses FL2VA first-frame conditioning, not motion-video transfer.')
    width,height=dimensions(d)
    key=d.get('preset','wushu_v5'); spec=preset(key)
    people=d.get('people','single')
    if people not in ['single','two']: raise ValueError('Select one or two performers.')
    prompt=str(d.get('prompt','')).strip()
    if not 20<=len(prompt)<=7000: raise ValueError('Enter an action and appearance prompt between 20 and 7000 characters.')
    strength=float(d.get('strength',.5)); steps=int(d.get('steps',20)); seed=int(d.get('seed',42)); frames=int(d.get('frames',124))
    if not math.isfinite(strength) or not .1<=strength<=1: raise ValueError('LoRA strength must be 0.1–1.0.')
    if not 1<=steps<=30 or not 0<=seed<=2**53-1 or frames!=124: raise ValueError('Use 124 frames, 1–30 steps and a nonnegative safe integer seed.')
    # The trigger and performer contract are visible in the page preview and saved exactly.
    count='Exactly one performer; no opponent or background people.' if people=='single' else 'Exactly two performers; preserve the two distinct identities and outfits in the first-frame image. No additional people.'
    final = f"Preserve the composition and visible subjects of the first frame. {prompt} One continuous shot. Silent video." if key == 'none' else f"{spec['trigger']}, {count} Preserve the first-frame subjects, facial features, hair and clothing throughout. {prompt} Non-graphic cinematic martial-arts choreography; no blood, wounds or injury detail. One continuous shot. Silent video."
    return dict(pipeline='martial',image=image['id'],preset=key,people=people,prompt=prompt,full_prompt=final,strength=strength,steps=steps,seed=seed,frames=frames,width=width,height=height,fps=24)

def graph(a,p,image_name,jid):
    width,height=dimensions(p)
    spec=preset(p['preset']); g=copy.deepcopy(a.read_json(a.TEMPLATE))
    g['1']['inputs']['unet_name']=BASE
    del g['5']; del g['6']
    g['4']['inputs']['image']=image_name
    g['9']={'class_type':'MiniMaxH3ImageToVideo','inputs':{'clip':['2',0],'vae':['3',0],'prompt':p['full_prompt'],'width':width,'height':height,'length':p['frames'],'first_frame':['4',0]}}
    if spec['file']:
        g['18']={'class_type':'LoraLoaderModelOnly','inputs':{'model':['1',0],'lora_name':spec['file'],'strength_model':p['strength']}}
        for node in ['10','13']: g[node]['inputs']['model']=['18',0]
    else:
        for node in ['10','13']: g[node]['inputs']['model']=['1',0]
    g['11']['inputs']['noise_seed']=p['seed'];g['13']['inputs']['steps']=p['steps']
    g['17']['inputs']['filename_prefix']='video/action_transfer_'+a.ident(jid)
    return g

def preflight(a,key):
    spec=preset(key); issues=[]
    info=a.api('/object_info',timeout=30); stats=a.api('/system_stats');q=a.api('/queue')
    g=graph(a,dict(preset=key,full_prompt='schema check',frames=124,strength=.5,steps=20,seed=42),'first.png','0'*32)
    for node in g.values():
        if node['class_type'] not in info: issues.append('Missing ComfyUI node: '+node['class_type'])
    model_fields = [('1','unet_name'),('2','clip_name'),('3','vae_name')] + ([('18','lora_name')] if spec['file'] else [])
    for nid,field in model_fields:
        n=g[nid];opts=info.get(n['class_type'],{}).get('input',{}).get('required',{}).get(field,[[]])[0]
        if n['inputs'][field] not in opts: issues.append('Missing installed model: '+n['inputs'][field])
    # Pin bytes as well as filename: no renamed Ref2VA/Turbo substitute can pass.
    if spec['file']:
        files=[root/spec['file'] for root in LORA_ROOTS if (root/spec['file']).is_file()]
        if len(files)>1: issues.append('Duplicate adapter filenames in model roots; resolve before running.')
        elif files:
            f=files[0]; st=f.stat();cache=(str(f),st.st_size,st.st_mtime_ns)
            if cache not in _verified: _verified[cache]=a.digest(f)
            if st.st_size!=spec['size'] or _verified[cache]!=spec['sha256']: issues.append('Adapter bytes do not match the verified publisher revision.')
        elif not any(spec['file'] in x for x in issues): issues.append('Adapter file is not in the verified local model roots.')
    if not any(d.get('type')=='cuda' for d in stats.get('devices',[])): issues.append('ComfyUI is not using a CUDA GPU.')
    return dict(ready=not issues,issues=issues,error='\n'.join(issues),base=BASE,preset=key,adapter=spec,license='Apache-2.0 (publisher model-card declaration)',url=(REPO+'/resolve/'+REVISION+'/old/'+spec['file']) if spec['file'] else None,running=len(q['queue_running']),queued=len(q['queue_pending']))

def prepare(a,p,folder):
    width,height=dimensions(p)
    im=a.read_json(a.asset_dir(p['image'])/'asset.json')
    # Native first-frame node stretches to canvas; fit/pad here prevents distortion.
    with Image.open(a.asset_dir(im['id'])/'preview.png') as source:
        ImageOps.pad(source.convert('RGB'),(width,height),method=Image.Resampling.LANCZOS,color=(0,0,0)).save(folder/'appearance.png')
    a.write_json(folder/'provenance.json',{'image':im,'parameters':p,'appearance_sha256':a.digest(folder/'appearance.png'),'adapter':preset(p['preset']),'adapter_revision':REVISION,'processing':'First-frame aspect-fit with black padding, no crop or stretch; original preserved. FL2VA image-to-video, no motion reference.'})
    return graph(a,p,a.upload(folder/'appearance.png','action_'+folder.name+'_appearance.png'),folder.name)
