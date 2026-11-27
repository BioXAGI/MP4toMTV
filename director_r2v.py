"""Bounded Studio adapter for the verified, unmodified H3 Director base graph."""
import copy, json, re, shutil
from pathlib import Path
import frame_tools

ROOT=Path(__file__).resolve().parent
TEMPLATE=ROOT/'action-transfer'/'director-r2v-api.json'
FRAMES=(39,56,73,90,107,124)
CANVASES=((512,288),(1280,736),(1920,1088))

def parameters(a,d):
    width,height=d.get('width',512),d.get('height',288)
    if type(width)!=int or type(height)!=int or (width,height) not in CANVASES:
        raise ValueError('Choose a native canvas: 512 x 288, 1280 x 736 or 1920 x 1088.')
    if d.get('fps',24)!=24 or d.get('steps',20)!=20 or d.get('cfg',1)!=1:
        raise ValueError('Base preset uses 24 fps, 20 steps and CFG 1.')
    if any(d.get(k) for k in ('refine','acceleration')):
        raise ValueError('Refine and acceleration are not supported.')
    continuity=d.get('continuity',False)
    if type(continuity)!=bool:raise ValueError('Continuity must be true or false.')
    refs=d.get('references');segments=d.get('segments')
    if not isinstance(refs,list) or not 1<=len(refs)<=3:
        raise ValueError('Choose 1-3 ordered image references, without empty slots.')
    clean=[];hashes=[]
    for ref in refs:
        if not isinstance(ref,dict) or ref.get('kind') not in ('asset','job'):raise ValueError('Choose an imported image or a completed Frame Edit image.')
        # source() validates completion, image pipeline, hash, PNG and confined ID-based path.
        ref={'kind':ref['kind'],'id':a.ident(ref.get('id'))}
        path,_=frame_tools.source(a,ref);clean.append(ref);hashes.append(a.digest(path))
    if len({r['id'] for r in clean})!=len(clean):raise ValueError('Choose distinct reference images.')
    if not isinstance(segments,list) or not 1<=len(segments)<=3:raise ValueError('Use 1-3 segments.')
    if continuity and len(segments)<2:raise ValueError('Motion continuation requires at least two segments.')
    checked=[]
    for i,seg in enumerate(segments,1):
        if not isinstance(seg,dict):raise ValueError('Invalid segment.')
        prompt=seg.get('prompt');frames=seg.get('frames')
        if type(frames)!=int or frames not in FRAMES:raise ValueError('Choose a supported H3 duration (39-124 frames).')
        if not isinstance(prompt,str) or not prompt.strip() or len(prompt.strip())>6000:raise ValueError(f'Segment {i}: enter a prompt of 1-6000 characters.')
        # Director itself strips boundaries. Normalize explicitly to match the UI preview.
        prompt=prompt.strip()
        tags=re.findall(r'<Picture (\d+)>',prompt)
        if not tags or any(n not in [str(x) for x in range(1,len(clean)+1)] for n in tags):raise ValueError(f'Segment {i}: use valid <Picture 1> through <Picture {len(clean)}> tags.')
        if re.search(r'<(?:Video|Audio)\b',prompt):raise ValueError('This page binds images only; remove Video/Audio tags.')
        checked.append({'prompt':prompt,'frames':frames})
    total=sum(x['frames'] for x in checked)
    if total>248:raise ValueError('Total limit is 248 frames (10.33 seconds); shorten or remove a segment.')
    seed=frame_tools.integer(d,'seed',42)
    if seed>2**53-1:raise ValueError('Seed must be a nonnegative safe integer.')
    p=dict(pipeline='director_r2v',references=clean,reference_hashes=hashes,segments=checked,width=width,height=height,fps=24,steps=20,cfg=1,seed=seed,frames=total)
    if continuity:
        p['continuity']=True
        # Installed Director phase-aligns the second handoff: with 22-frame
        # context and 17k+5 visible lengths, it trims five frames from segment 2.
        if len(checked)==3:p.update(requested_frames=total,frames=total-5)
    return p

def graph(a,p,names,jid):
    g=copy.deepcopy(a.read_json(TEMPLATE));node=g['12']['inputs']
    timeline=json.loads(node['timeline_data']);prototype=timeline['segments'][0]
    refs=[{'index':i,'imageFile':name,'imageB64':''} for i,name in enumerate(names)]
    segments=[];start=0
    for i,item in enumerate(p['segments']):
        seg=copy.deepcopy(prototype)
        seg.update(id='studio_'+jid+'_'+str(i),start=start,length=item['frames'],frameCount=item['frames'],durationSec=item['frames']/24,prompt=item['prompt'],refs=copy.deepcopy(refs),continuityFromPrev=bool(p.get('continuity') and i>0))
        segments.append(seg);start+=item['frames']
    timeline.update(totalFrames=start,segments=segments,runSelectEnabled=True,runSelection=list(range(len(segments))))
    timeline['gen']['defaultFrameCount']=segments[0]['frameCount']
    timeline.update(width=p['width'],height=p['height'])
    timeline['global'].update(sourceWidth=p['width'],sourceHeight=p['height'])
    timeline['output'].update(mode='fixed',width=p['width'],height=p['height'],multiple=32,longEdge=max(p['width'],p['height']),megapixels=p['width']*p['height']/1e6,continuityEnabled=bool(p.get('continuity')),continuityOverlapFrames=22,continuityMode='guide',continuityKeepTail=False)
    node.update(width=p['width'],height=p['height'],seed=p['seed'],total_frames=start,timeline_data=json.dumps(timeline,ensure_ascii=False))
    g['7']['inputs']['filename_prefix']='director_studio/action_transfer_'+a.ident(jid)
    return g

def preflight(a):
    info=a.api('/object_info',timeout=40);queue=a.api('/queue');stats=a.api('/system_stats');issues=[]
    g=a.read_json(TEMPLATE)
    for n in g.values():
        if n['class_type'] not in info:issues.append('Missing node: '+n['class_type'])
    for nid,key in [('1','unet_name'),('2','clip_name'),('3','vae_name'),('4','vae_name')]:
        n=g[nid];name=n['inputs'][key]
        if name not in info.get(n['class_type'],{}).get('input',{}).get('required',{}).get(key,[[]])[0]:issues.append('Missing model: '+name)
    if not shutil.which('ffmpeg') or not shutil.which('ffprobe'):issues.append('FFmpeg/ffprobe unavailable.')
    if not any(x.get('type')=='cuda' for x in stats.get('devices',[])):issues.append('ComfyUI has no CUDA device.')
    return dict(ready=not issues,error='\n'.join(issues),running=len(queue['queue_running']),queued=len(queue['queue_pending']),template_sha256=a.digest(TEMPLATE))

def prepare(a,p,folder):
    names=[];records=[]
    for i,ref in enumerate(p['references'],1):
        path,m=frame_tools.source(a,ref)
        if a.digest(path)!=p['reference_hashes'][i-1]:raise ValueError('Reference changed after submission; import it again.')
        dest=folder/f'reference-{i}.png';shutil.copyfile(path,dest)
        if a.digest(dest)!=p['reference_hashes'][i-1]:raise ValueError('Reference copy hash mismatch.')
        name=a.upload(dest,'action_'+folder.name+f'_director_ref{i}.png');names.append(name)
        records.append(dict(slot=i,tag=f'<Picture {i}>',source=ref,name=m.get('name',ref['id']),sha256=a.digest(dest),comfy_name=name))
    a.write_json(folder/'provenance.json',dict(parameters=p,references=records,template_sha256=a.digest(TEMPLATE),processing='Exact saved preview PNG bytes; no Studio crop/stretch. Official H3 match-size reference conditioning; shared ordered references for every segment. Prompt boundary whitespace removed as shown in preview; wording and internal whitespace preserved; native generated audio. Native output canvas, no upscale. '+('Director motion guide: previous AV context 22 frames, prefix trimmed, keep-tail off; three-shot phase alignment trims five frames from shot 2; quality unverified.' if p.get('continuity') else 'Independent segments joined with hard cuts.')))
    return graph(a,p,names,folder.name)

def assets(a):
    result=[]
    for f in sorted((a.DATA/'assets').glob('*/asset.json'),key=lambda p:p.stat().st_mtime,reverse=True):
        m=a.read_json(f)
        if m.get('kind')=='image':result.append({k:m.get(k) for k in ['id','name','width','height']})
        if len(result)>=200:break
    return result

def audit(a,jid):
    j=a.job(jid)
    if j['parameters'].get('pipeline')!='director_r2v':raise ValueError('Not a Director job.')
    folder=a.job_dir(jid);provenance=folder/'provenance.json';history=folder/'history.json'
    return dict(job_id=jid,prompt_id=j.get('prompt_id'),parameters=j['parameters'],provenance=a.read_json(provenance) if provenance.exists() else None,report=a.read_json(history).get('outputs',{}).get('8',{}).get('text',[]) if history.exists() else [])
