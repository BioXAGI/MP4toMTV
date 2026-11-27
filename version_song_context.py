"""Read-only resolution of a saved version's pinned song inputs."""
import copy
from pathlib import Path
def resolve(a,kind,id,seen=None):
 seen=set() if seen is None else seen
 if (kind,id) in seen:raise ValueError('Version source cycle')
 seen.add((kind,id));id=a.ident(id)
 if kind=='plan':
  j=a.read_json(a.ROOT/'work/mtv-planning'/id/'planning.json');spec=j.get('result') or {};inputs=spec.get('source_inputs');caps={}
 elif kind in ('revision','production'):
  j=a.read_json(a.ROOT/'work'/('mtv-revisions' if kind=='revision' else 'mtv-studio')/id/'manifest.json');spec=j['spec'];inputs=spec.get('inputs');caps=j.get('captions') or {}
  from mtv_studio import fingerprint
  if fingerprint(spec)!=j['spec_hash']:raise ValueError('Version specification hash changed')
 else:raise ValueError('Invalid source kind')
 if not inputs:
  parent=spec.get('revision') or {}
  if parent.get('source_id'):return resolve(a,parent['source_kind'],parent['source_id'],seen)
  pid=spec.get('planning',{}).get('source_plan_id')
  if pid:return resolve(a,'plan',pid,seen)
  raise ValueError('Saved version has no verifiable song input snapshot; no file was guessed')
 folder=spec.get('folder');root=(a.ROOT/'input').resolve();directory=(root/str(folder)).resolve()
 if not folder or not directory.is_relative_to(root) or directory==root or not directory.is_dir():raise ValueError('Saved song folder is unavailable')
 result={'source_kind':kind,'source_id':id,'folder':folder,'directory':str(directory),'inputs':copy.deepcopy(inputs),'captions':copy.deepcopy(caps),'timing_approved':j.get('timing_approved'),'planning_approval':copy.deepcopy(spec.get('planning',{}))}
 for field in ['audio','lyrics','translation']:
  item=inputs.get(field)
  if not item:
   if field!='translation':raise ValueError('Saved version is missing '+field+'; no fallback file selected')
   result[field]='';continue
  path=Path(item['path'])
  if path.is_symlink() or not path.is_file() or path.resolve().parent!=directory:raise ValueError('Pinned '+field+' is missing or outside the song folder')
  if a.digest(path)!=item.get('sha256'):raise ValueError('Pinned '+field+' hash changed; reload was stopped')
  result[field]=path.name
 if caps.get('path') and a.digest(caps['path'])!=caps.get('sha256'):raise ValueError('Saved captions hash changed')
 result['translation_policy']=spec.get('planning',{}).get('translation_policy','keep' if result['translation'] else 'none')
 return result
