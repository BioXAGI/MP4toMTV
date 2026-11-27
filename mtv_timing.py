"""Versioned manual subtitle edits. Saving never launches production."""
import copy, re, time, uuid
from pathlib import Path
import mtv_studio as m

def timestamp(ms):
    return f'{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02},{ms%1000:03}'
def parse_time(text):
    match=re.fullmatch(r'(\d{1,2}):(\d{2}):(\d{2})[,.](\d{3})',text.strip())
    if not match:raise ValueError('Use HH:MM:SS.mmm timestamps.')
    h,minute,second,ms=map(int,match.groups())
    if minute>59 or second>59:raise ValueError('Minutes/seconds must be below 60.')
    return ((h*60+minute)*60+second)*1000+ms

def validate(cues,duration):
    if not isinstance(cues,list) or not 1<=len(cues)<=2000:raise ValueError('Use 1–2000 lyric cues.')
    result=[];warnings=[];previous=-1;max_end=0
    for i,c in enumerate(cues,1):
        if not isinstance(c,(list,tuple)) or len(c)!=3:raise ValueError(f'Line {i}: expected start, end, text.')
        start,end,text=c
        if type(start)!=int or type(end)!=int or start<0 or end<=start or end>round(duration*1000):raise ValueError(f'Line {i}: require 0 <= start < end <= audio duration (integer milliseconds).')
        if start<previous:raise ValueError(f'Line {i}: start times must stay in order; no automatic reordering.')
        if not isinstance(text,str) or not text.strip() or len(text)>2000 or any(ord(x)<32 and x not in '\n\t' for x in text):raise ValueError(f'Line {i}: enter valid lyric text up to 2000 characters.')
        if start<max_end:warnings.append(f'Line {i} overlaps an earlier cue; timings retained unchanged.')
        result.append([start,end,text]);previous=start;max_end=max(max_end,end)
    return result,warnings

def read_srt(text):
    if not isinstance(text,str) or len(text)>1000000:raise ValueError('SRT must be UTF-8 text up to 1 MB.')
    cues=[]
    for block in re.split(r'\n[ \t]*\n',text.lstrip('\ufeff').replace('\r\n','\n').strip()):
        lines=block.splitlines()
        if lines and lines[0].strip().isdigit():lines.pop(0)
        if len(lines)<2 or ' --> ' not in lines[0]:raise ValueError('Invalid SRT block: expected timestamps and lyric text.')
        parts=lines[0].split(' --> ')
        if len(parts)!=2:raise ValueError('Invalid SRT time range.')
        cues.append([parse_time(parts[0]),parse_time(parts[1]),'\n'.join(lines[1:])])
    return cues

def srt(cues):return '\n\n'.join(f'{i}\n{timestamp(a)} --> {timestamp(b)}\n{text}' for i,(a,b,text) in enumerate(cues,1))+'\n'

def snapshot(j):
    c=j.get('captions')
    if not c:raise ValueError('No captions available for editing yet.')
    cues,warnings=validate(c['cue_rows'],j['spec']['duration'])
    return {'id':j['id'],'revision':j.get('timing_revision',0),'caption_sha256':c['sha256'],'state':j['state'],'duration':j['spec']['duration'],'cues':cues,'warnings':warnings,'srt':srt(cues),'history':j.get('timing_history',[]),'editable':j['state'] in {'timing_review','paused','failed','cancelled','complete'}}

def get(mtv,jid):return snapshot(mtv.status(jid))

def save(mtv,d):
    with m.LOCK:
        j=mtv.load(d['id']);jid=j['id']
        if j['state'] not in {'timing_review','paused','failed','cancelled','complete'} or (m.THREADS.get(jid) and m.THREADS[jid].is_alive()):raise ValueError('Timing is locked while this job is running. Pause and wait for its current operation first.')
        for shot in j['shots']:
            for stage in ['image','video']:
                child=shot[stage].get('job_id')
                if child and mtv.a.job(child)['state'] in mtv.a.ACTIVE:raise ValueError('An owned image/video is still active; wait before editing timing.')
        if type(d.get('revision'))!=int or d['revision']!=j.get('timing_revision',0) or d.get('caption_sha256')!=j['captions']['sha256']:raise ValueError('Version conflict: another tab saved newer timing. Export your unsaved edits, then reload timing.')
        mtv.check(j)
        cues,warnings=validate(d.get('cues'),j['spec']['duration'])
        if cues==j['captions']['cue_rows']:return snapshot(j)
        version=j.get('timing_revision',0)+1;folder=mtv.folder(jid)/'timing-versions'/f'{version:04}-{uuid.uuid4().hex[:8]}'
        folder.mkdir(parents=True)
        (folder/'cues.srt').write_text(srt(cues),encoding='utf-8-sig')
        captions=mtv.captions(j,folder=folder,cues_override=cues)
        captions.update(basis=f'manual timing override v{version}; explicit approval required',review_required=True,alignment_report={'source':'manual edit','review_required':True,'warnings':warnings,'original_report':j['captions'].get('alignment_report')})
        provenance={'version':version,'at':time.time(),'source_inputs':j['spec']['inputs'],'previous_caption_sha256':j['captions']['sha256'],'previous_captions':copy.deepcopy(j['captions']),'caption_sha256':captions['sha256'],'srt_path':str(folder/'cues.srt'),'warnings':warnings,'author':'local UI manual edit','approved':False}
        mtv.a.write_json(folder/'provenance.json',provenance)
        j.setdefault('timing_history',[]).append(provenance)
        if j.get('output'):j.setdefault('superseded_outputs',[]).append({k:copy.deepcopy(j.get(k)) for k in ['output','output_sha256','qa']})
        j.update(captions=captions,timing_revision=version,timing_approved=None,output=None,output_sha256=None,qa=None,state='timing_review',stage='captions',control=None,error=None,message='Corrected lyrics saved. Still paused for explicit timing approval; all image/video work retained.')
        j['events'].append({'at':time.time(),'event':'save_timing','version':version,'warnings':warnings});mtv.save(j)
        return snapshot(j)


def create(mtv,d):
    folder,inputs,duration=mtv.inputs(d)
    if Path(inputs['lyrics']['path']).suffix.lower()!='.srt':raise ValueError('Independent editing requires an existing UTF-8 SRT beside the audio. TXT alignment is available in MTV planning.')
    cues,warnings=validate(read_srt(Path(inputs['lyrics']['path']).read_text(encoding='utf-8-sig')),duration)
    spec={'folder':folder,'inputs':inputs,'duration':duration,'shots':[],'references':[],'planning':{'kind':'independent_subtitle_editor'}}
    with m.LOCK:
        j={'id':uuid.uuid4().hex,'timing_only':True,'spec':spec,'spec_hash':m.fingerprint(spec),'created':time.time(),'state':'timing_review','stage':'captions','message':'Independent subtitle edit session; cannot render video.','error':None,'control':None,'shots':[],'output':None,'events':[{'at':time.time(),'event':'create_subtitle_session'}]}
        j['captions']=mtv.captions(j,cues_override=cues);j['captions'].update(review_required=True,basis='Imported source SRT; independent versioned copy')
        mtv.save(j);return j
