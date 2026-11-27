"""Local Qwen frame editing and native Wan first/last conditioning."""
import copy,math,re,shutil
from pathlib import Path
from PIL import Image,ImageOps
ROOT=Path(__file__).resolve().parent
MODEL_ROOT=Path(r'D:\Comfy-Desktop\ComfyUI-Shared\models')
SIZES={(1280,736),(1920,1088),(1360,768),(512,288),(1024,576),(576,1024),(768,768),(1280,720),(720,1280)}
QWEN_MODELS=[('diffusion_models','qwen_image_2.1_int8_convrot.safetensors',7256783064),('text_encoders','qwen3vl_8b_int8_convrot.safetensors',9350798360),('vae','qwen_image_2.1_vae_bf16.safetensors',675509688)]
KLEIN_MODELS=[('diffusion_models','flux-2-klein-base-4b-fp8.safetensors',4089498488),('text_encoders','qwen_3_4b.safetensors',8044982048),('vae','full_encoder_small_decoder.safetensors',249519092)]
WAN_MODELS=[('diffusion_models','wan2.2_i2v_high_noise_14B_fp8_scaled.safetensors',14294742832),('diffusion_models','wan2.2_i2v_low_noise_14B_fp8_scaled.safetensors',14294742832),('text_encoders','umt5_xxl_fp8_e4m3fn_scaled.safetensors',6735906897),('vae','wan_2.1_vae.safetensors',253815318)]
def model_name(model):
 if model not in ['qwen','klein']:raise ValueError('Choose Qwen or Klein Base.')
 return model

def template(pipeline,model='qwen'):
 return ROOT/'action-transfer'/('first-last-api.json' if pipeline=='first_last' else 'frame-klein-api.json' if model_name(model)=='klein' else 'frame-edit-api.json')

def integer(d,k,default):
 v=d.get(k,default)
 if not re.fullmatch(r'[0-9]+',str(v)):raise ValueError('Invalid '+k)
 return int(v)
def source(a,s):
 if not isinstance(s,dict) or s.get('kind') not in ['asset','job']:raise ValueError('Choose an imported image or a completed Frame Edit image.')
 ident=a.ident(s.get('id'))
 if s['kind']=='asset':
  m=a.read_json(a.asset_dir(ident)/'asset.json')
  if m['kind']!='image':raise ValueError('Reference must be an image.')
  path=a.asset_dir(ident)/'preview.png'
 else:
  m=a.job(ident)
  if m['state']!='complete' or m['parameters'].get('pipeline')!='frame_edit':raise ValueError('Choose a completed Frame Edit output.')
  path=a.job_dir(ident)/'result.png'
  if a.digest(path)!=m['output_sha256']:raise ValueError('Saved output hash mismatch.')
 with Image.open(path) as im:im.verify()
 return path,m
def original_reference(a,parent,index):
 j=a.job(a.ident(parent))
 if j['state']!='complete' or j['parameters'].get('pipeline')!='frame_edit' or j['parameters'].get('stage')!='start':raise ValueError('Choose a completed start frame.')
 refs=j['parameters']['references']
 if not isinstance(index,int) or not 1<=index<=len(refs):raise ValueError('Invalid reference slot.')
 record=a.read_json(a.job_dir(parent)/'provenance.json')['references'][index-1]
 if record['source']!=refs[index-1]:raise ValueError('Original reference provenance mismatch.')
 path=a.job_dir(parent)/f'reference-{index}.png'
 if a.digest(path)!=record['prepared_sha256']:raise ValueError('Original prepared reference hash mismatch.')
 with Image.open(path) as im:
  im.verify()
 return path,record

def parameters(a,d):
 pipeline=d.get('pipeline')
 if pipeline not in ['frame_edit','first_last']:raise ValueError('Invalid frame pipeline')
 model=model_name(d.get('model','qwen')) if pipeline=='frame_edit' else 'qwen'
 width=integer(d,'width',(1360 if model=='klein' else 1024) if pipeline=='frame_edit' else 512);height=integer(d,'height',(768 if model=='klein' else 576) if pipeline=='frame_edit' else 288)
 if (width,height) not in SIZES or (pipeline=='frame_edit' and model=='qwen' and (width%32 or height%32)):raise ValueError('Choose a supported canvas; Qwen uses a 32-pixel grid, Wan a 16-pixel grid.')
 prompt=d.get('prompt','');negative=d.get('negative_prompt','')
 if not isinstance(prompt,str) or not prompt.strip() or len(prompt)>12000:raise ValueError('Enter positive text, up to 12000 characters.')
 if not isinstance(negative,str) or len(negative)>12000:raise ValueError('Negative text must be a string of at most 12000 characters; empty is allowed.')
 seed=integer(d,'seed',42);steps=integer(d,'steps',25 if pipeline=='frame_edit' and model=='qwen' else 20);cfg=float(d.get('cfg',(5 if model=='klein' else 1) if pipeline=='frame_edit' else 4))
 if seed>2**53-1 or not 1<=steps<=50 or not math.isfinite(cfg) or not 1<=cfg<=8:raise ValueError('Use a safe nonnegative seed, 1-50 steps and CFG 1-8.')
 if negative and cfg==1:raise ValueError('CFG 1 ignores negative conditioning. Clear the negative or explicitly raise CFG above 1.')
 p=dict(pipeline=pipeline,width=width,height=height,prompt=prompt,negative_prompt=negative,seed=seed,steps=steps,cfg=cfg)
 if pipeline=='frame_edit':
  p['model']=model
  stage=d.get('stage','start');refs=d.get('references',[])
  if model=='klein' and (not isinstance(refs,list) or len(refs)!=2):raise ValueError('Klein Base currently supports exactly two ordered references; clear Reference 3 and choose Reference 1 and 2.')
  if stage not in ['start','end'] or not isinstance(refs,list) or not 1<=len(refs)<=3:raise ValueError('Choose 1-3 references and a valid stage.')
  refs=[{'kind':x.get('kind'),'id':a.ident(x.get('id'))} if isinstance(x,dict) else {} for x in refs]
  for ref in refs:source(a,ref)
  parent=d.get('parent_job')
  if stage=='end':
   a.ident(parent)
   mode=d.get('end_input_mode','derived')
   if mode not in ['derived','originals','current']:raise ValueError('Invalid end input mode.')
   _,prior=source(a,{'kind':'job','id':parent})
   if prior['parameters'].get('stage')!='start':raise ValueError('Choose a saved start frame.')
   p['end_input_mode']=mode
   if mode=='derived':
    if refs[0]!={'kind':'job','id':parent}:raise ValueError('End frame must use the explicitly selected saved start output as image 1.')
   elif mode=='current':
    if any(ref['kind']!='asset' for ref in refs):raise ValueError('Current references must be imported images.')
    p['reference_hashes']=[a.digest(source(a,ref)[0]) for ref in refs]
   else:
    if refs!=prior['parameters']['references']:raise ValueError('End originals must match the selected start job ordered references.')
    p['reference_hashes']=[original_reference(a,parent,i)[1]['prepared_sha256'] for i in range(1,len(refs)+1)]
   if (width,height)!=(prior['parameters']['width'],prior['parameters']['height']):raise ValueError('End canvas must match the selected start output.')
  elif parent is not None:raise ValueError('Start stage cannot claim an end-stage parent.')
  p.update(stage=stage,references=refs,parent_job=parent)
 else:
  start=d.get('start_image');end=d.get('end_image')
  for ref in [start,end]:source(a,ref)
  frames=integer(d,'frames',49)
  if frames not in [49,61,65,77,81] or steps<2:raise ValueError('Use 49, 61, 65, 77 or 81 frames, and at least 2 steps.')
  p.update(start_image={k:start[k] for k in ['kind','id']},end_image={k:end[k] for k in ['kind','id']},frames=frames,fps=16,shift=8.0)
 return p
def graph(a,p,names,jid):
 g=copy.deepcopy(a.read_json(template(p['pipeline'],p.get('model','qwen'))))
 if p['pipeline']=='frame_edit' and p.get('model')=='klein':
  for node,name in zip(['201','202'],names):g[node]['inputs']['image']=name
  g['113']['inputs']['text']=p['prompt'];g['87']['inputs']['text']=p['negative_prompt']
  g['105']['inputs']['noise_seed']=p['seed'];g['114']['inputs']['cfg']=p['cfg']
  g['115']['inputs'].update(steps=p['steps'],width=p['width'],height=p['height'])
  g['109']['inputs'].update(width=p['width'],height=p['height'])
  # Prepared references already match the canvas without cropping. Preserve the
  # native scaler/conditioning graph while avoiding an implicit output resize.
  for node in ['110','85']:g[node]['inputs']['megapixels']=p['width']*p['height']/1048576
 elif p['pipeline']=='frame_edit':
  for i,name in enumerate(names,1):g[str(30+i)]={'class_type':'LoadImage','inputs':{'image':name}};g['7']['inputs']['images.image_'+str(i)]=[str(30+i),0]
  g['7']['inputs'].update(prompt=p['prompt'],negative_prompt=p['negative_prompt'],resolution=0)
  g['9']['inputs'].update(seed=p['seed'],steps=p['steps'],cfg=p['cfg'])
 else:
  g['80']['inputs']['image']=names[0];g['89']['inputs']['image']=names[1]
  g['90']['inputs']['text']=p['prompt'];g['78']['inputs']['text']=p['negative_prompt'];g['81']['inputs'].update(width=p['width'],height=p['height'],length=p['frames'])
  split=p['steps']//2
  for n in ['84','87']:g[n]['inputs'].update(steps=p['steps'],cfg=p['cfg'],noise_seed=p['seed'])
  g['84']['inputs']['end_at_step']=split;g['87']['inputs']['start_at_step']=split;g['87']['inputs']['end_at_step']=p['steps']
 g['17']['inputs']['filename_prefix']='frame_studio/action_transfer_'+a.ident(jid)
 return g
def preflight(a,pipeline,model='qwen'):
 model=model_name(model)
 if pipeline not in ['frame_edit','first_last']:raise ValueError('Invalid pipeline')
 info=a.api('/object_info',timeout=40);q=a.api('/queue');issues=[];warnings=[];stats=None
 # Statistics are telemetry, not the queue/model health contract. Only an explicit
 # server-side statistics failure may degrade; connection/timeout errors still fail.
 try:stats=a.api('/system_stats')
 except RuntimeError as e:
  if not str(e).startswith(('ComfyUI 500:', 'ComfyUI 502:', 'ComfyUI 503:', 'ComfyUI 504:')):raise
  warnings.append('ComfyUI statistics unavailable; CUDA/VRAM could not be verified. Models and queue are reachable. '+str(e))
  # A failed CUDA context can also break statistics. Never enable submissions
  # when the most recent execution confirms that the GPU context is unhealthy.
  recent=a.api('/history?max_items=1')
  for entry in recent.values():
   for event,detail in entry.get('status',{}).get('messages',[]):
    error=detail.get('exception_message','')
    if event=='execution_error' and ('CUDA' in error or 'Sticky error' in error):
     issues.append('ComfyUI GPU is unhealthy; generation is blocked. Latest execution error: '+error.strip())
 g=a.read_json(template(pipeline,model))
 if 'LoadImage' not in info:issues.append('Missing node: LoadImage')
 for node in g.values():
  if node['class_type'] not in info:issues.append('Missing node: '+node['class_type'])
 for folder,name,size in ((KLEIN_MODELS if model=='klein' else QWEN_MODELS) if pipeline=='frame_edit' else WAN_MODELS):
  cls,key={'diffusion_models':('UNETLoader','unet_name'),'text_encoders':('CLIPLoader','clip_name'),'vae':('VAELoader','vae_name')}[folder]
  if name not in info.get(cls,{}).get('input',{}).get('required',{}).get(key,[[]])[0]:issues.append('Missing model: '+name)
  f=MODEL_ROOT/folder/name
  if not f.is_file() or f.stat().st_size!=size:issues.append('Missing or incomplete model: '+name)
 if pipeline=='frame_edit' and model=='qwen':
  names=info.get('TextEncodeQwenImage21',{}).get('input',{}).get('required',{}).get('images',[None,{}])[1].get('template',{}).get('names',[])
  if not all('image_'+str(i) in names for i in [1,2,3]):issues.append('Installed Qwen node does not expose three reference slots.')
 if stats is not None and not any(d.get('type')=='cuda' for d in stats.get('devices',[])):issues.append('ComfyUI has no CUDA GPU.')
 return dict(ready=not issues,error='\n'.join(issues),issues=issues,warnings=warnings,running=len(q['queue_running']),queued=len(q['queue_pending']),pipeline=pipeline,model=model,reference_limit=3 if pipeline=='frame_edit' and model=='qwen' else 2)
def prepare(a,p,folder):
 refs=p['references'] if p['pipeline']=='frame_edit' else [p['start_image'],p['end_image']];provenance=[];names=[]
 for i,ref in enumerate(refs,1):
  out=folder/f'reference-{i}.png'
  if p.get('end_input_mode')=='originals':
   path,m=original_reference(a,p['parent_job'],i)
   if a.digest(path)!=p['reference_hashes'][i-1]:raise ValueError('Original reference changed after submission.')
   shutil.copyfile(path,out)
  else:
   path,m=source(a,ref)
   if p.get('end_input_mode')=='current' and a.digest(path)!=p['reference_hashes'][i-1]:raise ValueError('Current reference changed after submission.')
   with Image.open(path) as im:
    ImageOps.pad(im.convert('RGB'),(p['width'],p['height']),method=Image.Resampling.LANCZOS,color=(0,0,0)).save(out)
  provenance.append({'source':ref,'source_sha256':a.digest(path),'prepared_sha256':a.digest(out),'source_record':m})
  names.append(a.upload(out,'action_'+folder.name+f'_ref{i}.png'))
 a.write_json(folder/'provenance.json',dict(parameters=p,references=provenance,processing='RGB aspect-fit with black padding; exact canvas; no crop/stretch. End input mode and parent are recorded in parameters; originals mode copies verified prepared start references byte-for-byte.',template_sha256=a.digest(template(p['pipeline'],p.get('model','qwen')))))
 return graph(a,p,names,folder.name)
def finish_image(a,j,h):
 jid=j['id'];files=h.get('outputs',{}).get('17',{}).get('images',[])
 if len(files)!=1:raise ValueError('Expected exactly one saved image from this job.')
 f=files[0]
 if f.get('type')!='output' or not f.get('filename','').startswith('action_transfer_'+jid) or not f['filename'].lower().endswith('.png'):raise ValueError('Unexpected image output provenance.')
 r=a.SESSION.get(a.COMFY+'/view',params={k:f[k] for k in ['filename','subfolder','type'] if k in f},timeout=120);r.raise_for_status()
 out=a.job_dir(jid)/'result.png';tmp=out.with_suffix('.part');tmp.write_bytes(r.content)
 with Image.open(tmp) as im:
  im.load()
  if im.format!='PNG' or im.size!=(j['parameters']['width'],j['parameters']['height']):raise ValueError('Output image dimensions or format differ from request.')
 tmp.replace(out);a.write_json(a.job_dir(jid)/'output-check.json',{'format':'PNG','width':j['parameters']['width'],'height':j['parameters']['height'],'sha256':a.digest(out)})
 a.change(jid,state='complete',message='Image saved; inspect visual quality before continuing',error=None,output=str(out),output_sha256=a.digest(out))
