"""Folder-first lyric timing; selected audio only, versioned SRT writes only."""
import math,re,time,uuid
from pathlib import Path
from mtv_timing import read_srt,validate,srt
from mtv_studio import LOCK
from guided_flow import AUDIO

def lyric_text(text):
 # Bracketed directions are metadata, including inline directions beside sung text.
 return re.sub(r'\[[^\[\]]*\]', '', text).strip()

def display_cues(rows):
 result=[]
 for c in rows:
  text=lyric_text(c[2])
  if not text and re.search(r'\[[^\[\]]*\]',c[2]):continue
  result.append([c[0],c[1],text])
 return result

def export_cues(rows):
 if not isinstance(rows,list):raise ValueError('Lyric rows must be a list.')
 result=[]
 for i,c in enumerate(rows,1):
  if not isinstance(c,list) or len(c)!=3 or not isinstance(c[2],str):
   raise ValueError(f'Invalid lyric row {i}.')
  text=lyric_text(c[2])
  if not text and re.search(r'\[[^\[\]]*\]',c[2]):continue
  if c[0] is None or c[1] is None:
   raise ValueError(f'第 {i} 行缺少开始或结束时间，请播放后点击该行的开始 / 结束。')
  result.append([c[0],c[1],text])
 return result

class Editor:
 def __init__(self,a):self.a=a;self.base=a.ROOT/'work/song-timing'
 def load(self,id):
  j=self.a.read_json(self.base/self.a.ident(id)/'session.json')
  if j.get('kind')=='editor':j['cues']=display_cues(j['cues'])
  return j
 def store(self,j):self.a.write_json(self.base/j['id']/'session.json',j)
 def file(self,folder,name,extensions):
  if not isinstance(name,str) or Path(name).name!=name or '/' in name or '\\' in name:raise ValueError('Select a listed filename.')
  path=Path(folder)/name
  if path.is_symlink() or not path.is_file() or path.resolve().parent!=Path(folder).resolve() or path.suffix.lower() not in extensions:raise ValueError('File is unavailable or outside the selected folder.')
  return path
 def default_folder(self):
  fallback=(self.a.ROOT/'input').resolve();record=self.base/'mtv-selection.json'
  try:
   selection=self.a.read_json(record);path=Path(selection['path'])
   if path.is_dir() and not path.is_symlink() and path.resolve().is_relative_to(fallback):return {'path':str(path.resolve()),'source':'mtv','selected_at':selection.get('selected_at'),'song_snapshot':selection.get('song_snapshot')}
  except (OSError,ValueError,KeyError):pass
  return {'path':str(fallback),'source':'fallback'}
 def remember_mtv(self,d):
  from guided_flow import Guided
  g=Guided(self.a.ROOT);folder=g.folder_id(d['folder']);path=g.folder(folder).resolve()
  if not path.is_dir() or path.is_symlink() or not path.is_relative_to((self.a.ROOT/'input').resolve()):raise ValueError('Select an existing MTV song folder.')
  with LOCK:
   if d.get('only_if_empty') and self.default_folder()['source']=='mtv':return self.default_folder()
   record={'path':str(path),'folder':folder,'selected_at':time.time()}
   if d.get('source_id'):
    from version_song_context import resolve
    snapshot=resolve(self.a,d['source_kind'],d['source_id'])
    if snapshot['folder']!=folder:raise ValueError('Version and song folder differ')
    record['song_snapshot']=snapshot
   self.a.write_json(self.base/'mtv-selection.json',record)
  return self.default_folder()
 def picker_initial(self,d):
  raw=d.get('initial_path')
  if raw:
   path=Path(str(raw))
   if path.is_absolute() and not str(path).startswith(('\\\\','//')) and path.is_dir() and not path.is_symlink():return str(path.resolve())
  return self.default_folder()['path']

 def open(self,d):
  raw=str(d.get('path','')).strip().strip('"')
  if not raw or raw.startswith(('\\\\','//')):raise ValueError('Enter an absolute local song folder path; network paths are not supported.')
  p=Path(raw)
  if not p.is_absolute() or not p.is_dir() or p.is_symlink():raise ValueError('Choose an existing local folder.')
  p=p.resolve()
  if p==Path(p.anchor):raise ValueError('Choose a song folder, not a drive root.')
  files=[x for x in p.iterdir() if x.is_file() and not x.is_symlink() and x.resolve().parent==p]
  audio=sorted(x.name for x in files if x.suffix.lower() in AUDIO);lyrics=sorted(x.name for x in files if x.suffix.lower() in {'.txt','.srt'})
  if not audio or not lyrics:raise ValueError('This folder needs audio and a UTF-8 TXT or SRT lyric file.')
  lock=p/'render-audio.txt';preferred=lock.read_text(encoding='utf-8-sig').strip() if lock.exists() else ''
  if preferred and preferred not in audio:raise ValueError('Official audio in render-audio.txt is missing or invalid; refusing fallback.')
  audio_info=[]
  for name in audio:
   try:
    meta=self.a.probe(p/name);duration=float(meta['format']['duration'])
    if not math.isfinite(duration) or duration<=0:raise ValueError('Invalid duration')
    audio_info.append({'name':name,'duration':duration})
   except Exception:audio_info.append({'name':name,'duration':None,'error':'无法读取时长'})
  j={'id':uuid.uuid4().hex,'folder':str(p),'audio_files':audio,'audio_info':audio_info,'default_audio':preferred or audio[0],'audio_locked':bool(preferred),'lyric_files':lyrics,'kind':'folder'};self.store(j);return j
 def select(self,d):
  parent=self.load(d['id']);audio=self.file(parent['folder'],d['audio'],AUDIO);lyrics=self.file(parent['folder'],d['lyrics'],{'.txt','.srt'})
  if audio.name not in parent['audio_files'] or lyrics.name not in parent['lyric_files']:raise ValueError('Reopen the folder to refresh its file list.')
  if lyrics.stat().st_size>1000000:raise ValueError('Lyric text must be at most 1 MB.')
  meta=self.a.probe(audio);duration=float(meta['format']['duration'])
  if not math.isfinite(duration) or not 0<duration<=7200 or not any(x['codec_type']=='audio' for x in meta['streams']):raise ValueError('Choose playable audio up to two hours.')
  text=lyrics.read_text(encoding='utf-8-sig');ignored=[]
  ignored=re.findall(r'\[[^\[\]]*\]',text)
  if lyrics.suffix.lower()=='.srt':cues=display_cues(read_srt(text))
  else:cues=[[None,None,line.strip()] for line in lyric_text(text).splitlines() if line.strip()]
  if not 1<=len(cues)<=2000:raise ValueError('Use 1–2000 lyric lines.')
  j={'id':uuid.uuid4().hex,'kind':'editor','folder':parent['folder'],'audio':audio.name,'lyrics':lyrics.name,'inputs':{'audio':self.a.digest(audio),'lyrics':self.a.digest(lyrics)},'duration':duration,'cues':cues,'ignored_tags':ignored,'revision':0,'outputs':[]};self.store(j);return j
 def save(self,d):
  with LOCK:
   j=self.load(d['id'])
   if j.get('kind')!='editor':raise ValueError('Select audio and lyrics first.')
   if type(d.get('revision'))!=int or d['revision']!=j['revision']:raise ValueError('Another tab saved a newer revision. Reload before saving; your current file is unchanged.')
   for kind,extensions in [('audio',AUDIO),('lyrics',{'.srt','.txt'})]:
    if self.a.digest(self.file(j['folder'],j[kind],extensions))!=j['inputs'][kind]:raise ValueError('Source file changed. Reopen the folder before saving.')
   cues,warnings=validate(export_cues(d.get('cues')),j['duration'])
   version=j['revision']+1;name=Path(j['lyrics']).stem+f'.timed-{time.strftime("%Y%m%d-%H%M%S")}-v{version:03}-'+uuid.uuid4().hex[:6]+'.srt';path=Path(j['folder'])/name
   with path.open('x',encoding='utf-8-sig',newline='\n') as f:f.write(srt(cues))
   output={'name':name,'path':str(path),'sha256':self.a.digest(path),'revision':version,'created':time.time()};j.update(cues=cues,revision=version,warnings=warnings);j['outputs'].append(output);self.store(j);return j
 def media(self,id,output=False):
  j=self.load(id)
  if j.get('kind')!='editor':raise ValueError('No selected audio.')
  if output:
   if not j['outputs']:raise ValueError('No saved SRT yet.')
   item=j['outputs'][-1];p=self.file(j['folder'],item['name'],{'.srt'})
   if self.a.digest(p)!=item['sha256']:raise ValueError('Saved SRT was changed outside the editor.')
  else:p=self.file(j['folder'],j['audio'],AUDIO)
  return p

def dispatch(h,a,route,get,data):
 e=Editor(a)
 if data is not None:
  if route=='pick':
   from song_folder_picker import start
   result=start(e.picker_initial(data))
  elif route=='pick-cancel':
   from song_folder_picker import cancel
   result=cancel(data['id'])
  elif route=='mtv-selection':result=e.remember_mtv(data)
  elif route=='open':result=e.open(data)
  elif route=='select':result=e.select(data)
  elif route=='save':result=e.save(data)
  else:raise ValueError('Unknown song timing action.')
 elif route=='default':result=e.default_folder()
 elif route=='folders':result={'folders':[str(p.resolve()) for p in sorted((a.ROOT/'input').iterdir()) if p.is_dir() and not p.is_symlink()]}
 elif route=='picker':
  from song_folder_picker import status
  result=status(get('id'))
 elif route=='session':result=e.load(get('id'))
 elif route in ['audio','download']:h.file(e.media(get('id'),route=='download'));return True
 else:raise ValueError('Unknown song timing resource.')
 h.send_json(result);return True
