"""Versioned, project-scoped storyboard contract. No model or media execution."""
import copy, hashlib, json, re
from pathlib import Path

VERSION = 'mtv-shot-prompts-api-v2-martial'
TEXT_FIELDS = ('cast', 'setting', 'initial_state', 'camera', 'end_state', 'continuity')
RULES = [
    'Apply the adapted skill to actual supplied slots; never impose Jimeng 15-second timing, density quotas, HUD, fantasy effects or an optional profile.',
    'For every shot specify visible cast (explicitly no people for an environment shot), setting, geography, facing and eyelines, a static initial state, camera size/angle/height/axis and movement or hold, visible action progression, end state and continuity to the next shot.',
    'Describe reachable contact, physical cause and visible result when an action involves an object; otherwise describe the visible change or intentional hold. Do not invent extra actors or dialogue.',
    'image_prompt describes one frozen instant and explicitly binds Image 1/2/3 in selected reference order. prompt uses only <Picture 1> for the composed image and describes the action, camera and end state within the supplied duration. Both prompts must agree with storyboard fields.',
    'Use camera-composition language such as 镜头画面呈现 or 满画幅. A reference token is not a physical framed picture, paper border, matte or picture-in-picture.',
    'Keep soundtrack, subtitles, encoding and assembly instructions in production_notes, not image_prompt or prompt. Do not ask the generator to render instruction text. Avoid padding with generic adjective lists.',
    'Only selected approved KG references are usable image bindings. Project scene-directory candidates are contextual leads, not approved references or visually inspected evidence. Mark missing identities/scenes in unresolved instead of inventing approved assets.',
    'The project_context applies only to this project; do not propagate its style to other songs. Its specific historical setting overrides generic style examples in the skill. Respect current user direction within these constraints.',
]

def bundle(root):
    base=Path(root)/'.agents/skills/mtv-shot-prompts'
    sources=[]
    for name in ('SKILL.md','references/shot-schema.md','references/source-map.md'):
        p=base/name
        if not p.is_file():raise ValueError('Required storyboard skill missing: '+str(p))
        data=p.read_bytes();sources.append({'path':str(p),'sha256':hashlib.sha256(data).hexdigest(),'text':data.decode('utf-8-sig')})
    # Scoped combat instructions are included in the actual semantic prompt bundle.
    martial=base.parent/'mtv-martial-action'
    for name in (('SKILL.md','references/variants.md','references/tested-example.md') if martial.is_dir() else ()):
        p=martial/name
        if not p.is_file():raise ValueError('Required martial action skill missing: '+str(p))
        data=p.read_bytes();sources.append({'path':str(p),'sha256':hashlib.sha256(data).hexdigest(),'text':data.decode('utf-8-sig')})
    digest=hashlib.sha256(json.dumps(sources,ensure_ascii=False,sort_keys=True).encode()).hexdigest()
    return {'name':'mtv-shot-prompts','adapter_version':VERSION,'sha256':digest,'sources':sources,'applicable_rules':RULES,'excluded_profiles':['jimeng-profile','source-original archival instructions']}

def project_context(root,folder):
    if Path(folder).name!='成都门开':return {'scope':folder,'direction':'Use this project user direction and selected references; no inherited Chengdu style.'}
    directory=Path(root)/'scene-registry/三国蜀国'
    candidates=[]
    if directory.is_dir():
        for p in sorted(directory.iterdir()):
            if p.is_file() and p.suffix.lower() in {'.png','.jpg','.jpeg','.webp'}:
                candidates.append({'name':p.name,'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'approved_for_generation':False})
    return {'scope':'成都门开','direction':'三国蜀地真人电影实拍；自然克制，无默认雾气或奇幻特效。人物和场景按每镜叙事选择，不把刘备强加每镜。厨房为维护良好、整洁较新的普通人家，不表现为破败贫寒或宫殿。','scene_directory':str(directory),'scene_candidates':candidates,'candidate_policy':'Directory inventory only; use only selected approved KG IDs in reference bindings. No automatic import or approval.'}

def obj(fields):return {'type':'object','additionalProperties':False,'properties':fields,'required':list(fields)}
def string():return {'type':'string'}
def strings():return {'type':'array','items':string()}
def storyboard_schema():
    return obj({**{k:string() for k in TEXT_FIELDS},'action':{'type':'array','minItems':1,'items':string()},'reference_bindings':{'type':'array','minItems':1,'items':obj({'reference_id':string(),'role':string()})},'unresolved':strings()})

def validate_storyboard(shot):
    label=shot.get('id','unknown');s=shot.get('storyboard')
    if not isinstance(s,dict):raise ValueError(label+': missing storyboard (人物/场景/动作/机位/结束状态).')
    required=set(TEXT_FIELDS)|{'action','reference_bindings','unresolved'}
    if set(s)!=required:raise ValueError(label+': storyboard fields missing/unknown: '+', '.join(sorted(required.symmetric_difference(s))))
    for k in TEXT_FIELDS:
        if not isinstance(s[k],str) or not s[k].strip():raise ValueError(label+': storyboard.'+k+' must be nonempty.')
    for k in ('action','unresolved'):
        if not isinstance(s[k],list) or (k=='action' and not s[k]) or any(not isinstance(x,str) or not x.strip() for x in s[k]):raise ValueError(label+': storyboard.'+k+' requires concrete text entries.')
    bindings=s['reference_bindings']
    if not isinstance(bindings,list) or any(not isinstance(x,dict) or set(x)!={'reference_id','role'} or not isinstance(x['role'],str) or not x['role'].strip() for x in bindings):raise ValueError(label+': invalid reference bindings.')
    if [x['reference_id'] for x in bindings]!=shot['reference_ids']:raise ValueError(label+': storyboard reference bindings must match selected reference order exactly.')
    for i in range(len(bindings)):
        if shot.get('make_frame') and 'Image '+str(i+1) not in shot.get('image_prompt',''):raise ValueError(label+': image_prompt missing Image '+str(i+1)+' binding.')
    for field in ['image_prompt','prompt']:
        if re.search(r'音轨|字幕|配乐|soundtrack|subtitles|ffmpeg|encoding',shot.get(field,''),re.I):raise ValueError(label+': move soundtrack/subtitle/assembly instructions out of '+field+' into production_notes.')
    return copy.deepcopy(s)

def redact(value,key):
    if isinstance(value,str):return value.replace(key,'[redacted]') if key else value
    if isinstance(value,list):return [redact(x,key) for x in value]
    if isinstance(value,dict):return {k:redact(v,key) for k,v in value.items() if k.lower() not in {'authorization','api_key','access_token'}}
    return value
