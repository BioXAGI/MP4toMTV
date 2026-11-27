"""Native Wan2.2 A14B walking integration; no downloads or automatic reference."""
import copy,math,re,shutil
from pathlib import Path
from PIL import Image,ImageOps
ROOT=Path(__file__).resolve().parent
TEMPLATE=ROOT/'action-transfer'/'walking-api.json'
MODEL_ROOT=Path(r'D:\Comfy-Desktop\ComfyUI-Shared\models')
SIZES={(512,512),(512,288),(384,640),(1280,720),(720,1280)}
ADAPTERS={'P009-The-Walk-Wan2.2-i2v_Normal-H.safetensors':'b2f5b82ddf005927876b1fff90cf16c87c35ee50c8d34e1e90484a4554d5cb8f','P009-The-Walk-Wan2.2-i2v_Normal-L.safetensors':'4d44292a662a474a9ccc8cd136bef282e97bca7358314bd37681e08cc6373911'}
_verified={}
def integer(d,k,default):
 v=d.get(k,default)
 if not re.fullmatch(r'[0-9]+',str(v)):raise ValueError('Invalid '+k)
 return int(v)
def parameters(a,d):
 im=a.read_json(a.asset_dir(d.get('image'))/'asset.json')
 if im['kind']!='image':raise ValueError('Choose one starting image.')
 if d.get('video'):raise ValueError('Walking uses a starting image, not a motion video.')
 width=integer(d,'width',512);height=integer(d,'height',512);frames=integer(d,'frames',81);seed=integer(d,'seed',42)
 if (width,height) not in SIZES:raise ValueError('Choose 512x512, 512x288, 384x640, 1280x720 or 720x1280 (16-pixel grid).')
 if frames not in [49,81] or not 0<=seed<=2**53-1:raise ValueError('Use 49 or 81 frames and a nonnegative safe integer seed.')
 strength=float(d.get('strength',.7))
 if not math.isfinite(strength) or not 0<=strength<=1:raise ValueError('Walking adapter strength must be 0–1.')
 prompt=d.get('prompt','');negative=d.get('negative_prompt','')
 if not isinstance(prompt,str) or not prompt.strip() or len(prompt)>7000:raise ValueError('Enter a positive prompt of 1-7000 characters (not only whitespace).')
 if not isinstance(negative,str) or len(negative)>7000:raise ValueError('Negative prompt must be text of at most 7000 characters; empty is allowed.')
 return dict(pipeline='walking',image=im['id'],prompt=prompt,full_prompt=prompt,negative_prompt=negative,width=width,height=height,frames=frames,fps=16,seed=seed,strength=strength,steps=20,cfg=3.5,shift=5.0)

def graph(a,p,image_name,jid):
 g=copy.deepcopy(a.read_json(TEMPLATE));g['97']['inputs']['image']=image_name;g['93']['inputs']['text']=p['prompt'];g['89']['inputs']['text']=p['negative_prompt']
 g['98']['inputs'].update(width=p['width'],height=p['height'],length=p['frames'])
 for nid in ['101','102']:g[nid]['inputs']['strength_model']=p['strength']
 for nid in ['86','85']:g[nid]['inputs']['noise_seed']=p['seed']
 g['17']['inputs']['filename_prefix']='video/action_transfer_'+a.ident(jid)
 return g
def preflight(a):
 issues=[];info=a.api('/object_info',timeout=30);stats=a.api('/system_stats');q=a.api('/queue');g=a.read_json(TEMPLATE)
 if not shutil.which('ffmpeg') or not shutil.which('ffprobe'):issues.append('ffmpeg and ffprobe must be installed locally.')
 for n in g.values():
  if n['class_type'] not in info:issues.append('Missing node: '+n['class_type'])
 for nid,key,folder,expected in [('95','unet_name','diffusion_models',14294742832),('96','unet_name','diffusion_models',14294742832),('84','clip_name','text_encoders',6735906897),('90','vae_name','vae',253815318),('101','lora_name','loras',306847696),('102','lora_name','loras',306847696)]:
  n=g[nid];name=n['inputs'][key];options=info.get(n['class_type'],{}).get('input',{}).get('required',{}).get(key,[[]])[0]
  if name not in options:issues.append('Missing installed model: '+name)
  f=MODEL_ROOT/folder/name
  if not f.is_file() or f.stat().st_size!=expected:issues.append('Missing or incomplete verified model file: '+name);continue
  if name in ADAPTERS:
   st=f.stat();cache=(str(f),st.st_size,st.st_mtime_ns)
   if cache not in _verified:_verified[cache]=a.digest(f)
   if _verified[cache]!=ADAPTERS[name]:issues.append('Walking adapter hash differs from verified download: '+name)
 if not any(d.get('type')=='cuda' for d in stats.get('devices',[])):issues.append('ComfyUI is not using a CUDA GPU.')
 return dict(ready=not issues,error='\n'.join(issues),issues=issues,running=len(q['queue_running']),queued=len(q['queue_pending']))
def prepare(a,p,folder):
 im=a.read_json(a.asset_dir(p['image'])/'asset.json')
 with Image.open(a.asset_dir(p['image'])/'preview.png') as src:ImageOps.pad(src.convert('RGB'),(p['width'],p['height']),method=Image.Resampling.LANCZOS,color=(0,0,0)).save(folder/'appearance.png')
 a.write_json(folder/'provenance.json',{'image':im,'parameters':p,'template_sha256':a.digest(TEMPLATE),'appearance_sha256':a.digest(folder/'appearance.png'),'processing':'Aspect-fit and black padding before native Wan image conditioning; originals preserved. H adapter on high-noise branch, L on low-noise branch. No seamless loop guarantee.'})
 return graph(a,p,a.upload(folder/'appearance.png','action_'+folder.name+'_appearance.png'),folder.name)
