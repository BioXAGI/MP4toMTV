"""User-confirmed creation of a separate production draft; never queues work."""
import copy,time,uuid
from pathlib import Path
from mtv_planning import Planning
from mtv_studio import fingerprint
from mtv_render_settings import validate

def promote(a,request):
    if request.get('review_ack') is not True:raise ValueError('请先确认已审核全部镜头、角色、场景和提示词。')
    p=Planning(a);source=p.load(request['source_id'])
    if source.get('state')!='complete' or not source.get('result',{}).get('shots'):raise ValueError('Source storyboard is unavailable.')
    d=copy.deepcopy(request['draft'])
    # Browser edits are allowed, but source recording, subtitle and slot identity must remain pinned.
    original=source['result']
    if d.get('source_inputs')!=original.get('source_inputs'):raise ValueError('输入已改变，请先载入匹配音频和字幕的保存分镜。')
    if [(x['id'],x['start'],x['end'],x['frames']) for x in d['shots']]!=[(x['id'],x['start'],x['end'],x['frames']) for x in original['shots']]:raise ValueError('镜头时间已改变；请先创建并审核新的分镜版本。')
    p.m.validate(d)
    settings=validate(request.get('render_settings'),d['shots'])
    if (settings['video_size']!=[512,288] or settings['image_size']!=[512,288]) and request.get('hd_ack') is not True:raise ValueError('请确认原生高分辨率与多角色效果尚未经过本机生成验证，可能显存不足或耗时较长。')
    policy=request.get('translation_policy')
    if policy not in ['none','keep']:raise ValueError('请明确选择不添加英文，或保留当前翻译文件。')
    if policy=='keep' and d.get('translation') and request.get('translation_ack') is not True:raise ValueError('请确认保留所选翻译文件；中文 TXT 会被作为第二行字幕显示，并不会自动翻译。')
    if policy=='none':
        d['translation']='';d['source_inputs'].pop('translation',None)
    d['render_settings']=settings;d['review_only']=False
    origin_planning=copy.deepcopy(d.get('planning',{}));limitations=[x for x in origin_planning.get('limitations',[]) if not (policy=='none' and '翻译' in x)]
    d['planning']={'kind':'user_approved_production_draft','review_only':False,'source_plan_id':source['id'],'source_plan_sha256':fingerprint(original),'reviewed_draft_sha256':fingerprint(request['draft']),'source_inputs':d['source_inputs'],'review_ack':True,'hd_ack':request.get('hd_ack') is True,'translation_policy':policy,'translation_ack':request.get('translation_ack') is True,'approved_at':time.time(),'hd_gpu_tested':False,'visual_generation_tested':False,'limitations':limitations,'original_planning':origin_planning}
    d['notice']='独立生产草稿已保存；尚未开始生成。检查下方原生尺寸与最终画幅后，点击「一键生产此计划」。无自动降分辨率，无 AI 超分。'
    for key in ['contract_version','skill','project_context']:
        if key in origin_planning:d['planning'][key]=copy.deepcopy(origin_planning[key])
    spec=p.m.validate(d)
    id=uuid.uuid4().hex;d['saved_plan_id']=id
    j={'id':id,'kind':'production_ready','folder':d['folder'],'inputs':spec['inputs'],'duration':spec['duration'],'created':time.time(),'state':'complete','error':None,'result':d}
    p.save(j)
    return j
