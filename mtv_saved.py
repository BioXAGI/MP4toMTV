"""Explicit saved storyboard copies. No provider, alignment worker or renderer."""
import copy
import time
import uuid
from pathlib import Path
from mtv_planning import Planning
from mtv_studio import parse_srt, fingerprint
from mtv_timing import validate as validate_cues

def listing(a):
    p=Planning(a);rows=[]
    for f in p.base.glob('*/planning.json'):
        try:
            j=a.read_json(f);d=j.get('result') or {}
            if j.get('state')!='complete' or not d.get('shots'):continue
            rows.append({'id':a.ident(j['id']),'folder':d['folder'],'created':j.get('created',0),'shots':len(d['shots']),'kind':j['kind']})
        except (ValueError,KeyError,TypeError):continue
    return sorted(rows,key=lambda x:x['created'],reverse=True)

def reuse(a,data):
    p=Planning(a);source=p.load(data['id']);old=source.get('result')
    if source.get('state')!='complete' or not isinstance(old,dict) or not old.get('shots'):raise ValueError('所选记录没有完整分镜。')
    d=copy.deepcopy(old)
    mode=data.get('mode')
    if mode not in ['original','current']:raise ValueError('请选择原输入或当前音频与字幕。')
    target=data if mode=='current' else old
    folder,inputs,duration=p.m.inputs(target)
    if abs(duration-float(old['duration']))>0.001:raise ValueError(f'录音时长不兼容：原分镜 {old["duration"]:.3f} 秒，所选音频 {duration:.3f} 秒。请选择同长度录音；不会拉伸或删除镜头。')
    # Require the original slot sequence, not the 34-slot rough-plan scaffold.
    for i,s in enumerate(d['shots']):
        if s.get('id')!=f'shot-{i+1:03}':raise ValueError('原分镜镜头 ID 或顺序无效。')
    if mode=='original' and old.get('source_inputs')!=inputs:raise ValueError('原输入已改变，请明确选择使用当前音频与字幕。')
    d.update(folder=folder,audio=target['audio'],lyrics=target['lyrics'],translation=target.get('translation',''),duration=duration,source_inputs=inputs)
    lyric=Path(inputs['lyrics']['path']);association='原歌词依据保留，需人工核对'
    if lyric.suffix.lower()=='.srt':
        cues,warnings=validate_cues(parse_srt(lyric),duration)
        if warnings:raise ValueError('修正 SRT 仍有重叠，请先处理：'+'；'.join(warnings))
        for shot in d['shots']:
            shot['lyric_basis']=' / '.join(c[2] for c in cues if c[0]<shot['end']*1000 and c[1]>shot['start']*1000) or '器乐段（当前 SRT 无重叠歌词）'
        association='已按当前 SRT 重算镜头对应歌词；提示词未改写'
    elif mode=='current':raise ValueError('换绑输入请选修正后的 SRT；无需重新运行语音对齐。')
    provenance={'kind':'saved_plan_copy','source_plan_id':source['id'],'source_plan_sha256':fingerprint(old),'original_inputs':old.get('source_inputs'),'source_inputs':inputs,'timing_story_review_required':True,'association':association}
    for key in ['contract_version','skill','project_context']:
        if key in old.get('planning',{}):provenance[key]=copy.deepcopy(old['planning'][key])
    d['planning']=provenance
    d['notice']='已载入 '+str(len(d['shots']))+' 镜；原时间、提示词及参考绑定保留。'+association+'。请审核歌词与剧情对应关系；未批准时序，未启动生产。'
    p.m.validate(d)  # Validates all slots, frames, input hashes and pinned reference versions.
    # Recheck inputs after processing, before persisting the new version.
    if p.m.inputs(d)[1]!=inputs:raise ValueError('载入期间输入发生变化，请重新选择。')
    id=uuid.uuid4().hex
    j={'id':id,'kind':'saved_plan_copy','folder':folder,'inputs':inputs,'duration':duration,'created':time.time(),'state':'complete','error':None,'result':d}
    p.save(j)
    return j
