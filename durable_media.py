"""CPU-only technical checks and approved timeline assembly. Originals are read-only."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import uuid
from lyric_sync import find_executable


def command(args,cwd=None):
    return subprocess.run([str(a) for a in args],cwd=cwd,check=True,capture_output=True,text=True,encoding='utf-8',errors='replace')


def probe(path,root):
    ffprobe=find_executable('ffprobe',Path(root)/'tools')
    return json.loads(command([ffprobe,'-v','error','-show_streams','-show_format','-of','json',path]).stdout)


def check_media(path,expected,root,require_audio=False):
    result={'pass':False,'expected_duration':expected,'issues':[]}
    try:
        data=probe(path,root)
        video=[s for s in data['streams'] if s['codec_type']=='video']
        audio=[s for s in data['streams'] if s['codec_type']=='audio']
        if not video: raise ValueError('No video stream')
        duration=float(video[0].get('duration') or data['format']['duration'])
        result.update(duration=duration,width=video[0]['width'],height=video[0]['height'],audio=bool(audio))
        if abs(duration-expected)>max(.15,expected*.01): result['issues'].append('duration_mismatch')
        if require_audio and not audio: result['issues'].append('missing_audio')
        ffmpeg=find_executable('ffmpeg',Path(root)/'tools')
        checked=command([ffmpeg,'-hide_banner','-nostats','-v','info','-xerror','-i',path,
            '-vf','blackdetect=d=0.15:pix_th=0.10:pic_th=0.98,freezedetect=n=-50dB:d=0.5',
            '-f','null','-'])
        result['black_intervals']=re.findall(r'black_start:([\d.]+) black_end:([\d.]+) black_duration:([\d.]+)',checked.stderr)
        result['frozen_starts']=re.findall(r'freeze_start: ([\d.]+)',checked.stderr)
        if result['black_intervals']: result['issues'].append('black_output')
        if result['frozen_starts']: result['issues'].append('frozen_output')
        result['pass']=not result['issues']
    except (ValueError,KeyError,subprocess.CalledProcessError) as e:
        result['issues'].append('decode_or_probe_error: '+str(e))
    return result


def assemble_ready(store,root):
    from durable_jobs import canonical,digest,verify_spec,record_spec,approved_spec,require_visual_approval,contained,safe_id
    root=Path(root)
    for song in store.db.execute("SELECT * FROM songs WHERE state IN ('approved','assembling')").fetchall():
        spec=json.loads(song['spec'])
        rows={r['id']:r for r in store.shots(song['id'])}
        if not all(rows[s['id']]['state']=='media_approved' for s in spec['shots']): continue
        folder=None
        stage=None
        try:
            spec=record_spec(song)
            folder=contained(root,'finished',safe_id(song['id']))
            verify_spec(spec)
            for shot in spec['shots']:
                verify_spec(shot)
                row=rows[shot['id']]
                approved_spec(store,row)
                if digest(row['output'])!=row['output_hash']: raise ValueError('Approved clip changed: '+shot['id'])
                require_visual_approval(store,row)
            # A completed directory is an atomic receipt: recover a crash after rename before DB commit.
            receipt=folder/'durable-receipt.json'
            if folder.exists():
                if not receipt.exists(): raise ValueError('Destination exists without durable receipt; preserved')
                saved=json.loads(receipt.read_text(encoding='utf-8'))
                if saved['manifest_hash']!=song['hash'] or digest(folder/'master.mp4')!=saved['master_sha256']:
                    raise ValueError('Existing destination differs; preserved')
                qa=check_media(folder/'master.mp4',saved['duration'],root,True)
                if not qa['pass']: raise ValueError('Recovered master failed technical QA')
            else:
                with store.tx():
                    store.db.execute("UPDATE songs SET state='assembling',error=NULL WHERE id=?",(song['id'],))
                base=contained(root,'work','durable-assembly'); base.mkdir(parents=True,exist_ok=True)
                stage=base/(song['id']+'-'+uuid.uuid4().hex); stage.mkdir()
                ffmpeg=find_executable('ffmpeg',root/'tools')
                audio_info=probe(spec['audio']['path'],root)
                tracks=[s for s in audio_info['streams'] if s['codec_type']=='audio']
                if not tracks: raise ValueError('Chosen song has no audio stream')
                duration=float(tracks[0].get('duration') or audio_info['format']['duration'])
                planned=sum(s['duration'] for s in spec['shots'])
                if abs(planned-duration)>.15: raise ValueError('Approved shot durations must cover the complete chosen song (no loop/freeze/pad)')
                width,height=spec.get('width',1920),spec.get('height',1080)
                fps=spec.get('fps',24)
                if not isinstance(width,int) or not isinstance(height,int) or min(width,height)<2 or width%2 or height%2 or not isinstance(fps,(float,int)) or not 1<=fps<=120:
                    raise ValueError('Invalid output geometry/FPS')
                parts=[]
                for i,shot in enumerate(spec['shots']):
                    source=Path(rows[shot['id']]['output'])
                    available=float(probe(source,root)['format']['duration'])
                    if available+.02<shot.get('trim_start',0)+shot['duration']: raise ValueError('Insufficient approved footage')
                    name=f'part-{i:04d}.mp4'; parts.append(name)
                    vf=f'scale={width}:{height}:force_original_aspect_ratio=decrease,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={fps}'
                    command([ffmpeg,'-v','error','-nostdin','-i',source,'-ss',str(shot.get('trim_start',0)),'-t',str(shot['duration']),'-vf',vf,'-an','-c:v','libx264','-preset','fast','-crf','18','-pix_fmt','yuv420p',name],stage)
                (stage/'concat.txt').write_text('\n'.join("file '"+n+"'" for n in parts),encoding='utf-8')
                suffix=Path(spec['captions']['path']).suffix.lower()
                captions='captions'+suffix
                shutil.copyfile(spec['captions']['path'],stage/captions)
                # Relative fixed caption filename avoids FFmpeg filter escaping problems on Windows.
                command([ffmpeg,'-v','error','-nostdin','-f','concat','-safe','1','-i','concat.txt',
                    '-i',spec['audio']['path'],'-vf',('ass=' if suffix=='.ass' else 'subtitles=')+captions,
                    '-map','0:v:0','-map','1:a:0','-c:v','libx264','-preset','fast','-crf','18',
                    '-c:a','aac','-b:a','320k','-movflags','+faststart','master.mp4'],stage)
                qa=check_media(stage/'master.mp4',duration,root,True)
                if not qa['pass']: raise ValueError('Assembled output failed technical QA: '+canonical(qa))
                final_info=probe(stage/'master.mp4',root)
                audio=[s for s in final_info['streams'] if s['codec_type']=='audio'][0]
                if abs(float(audio['duration'])-duration)>.15: raise ValueError('Final soundtrack duration mismatch')
                verify_spec(spec)
                for shot in spec['shots']:
                    approved_spec(store,rows[shot['id']])
                    require_visual_approval(store,rows[shot['id']])
                    if digest(rows[shot['id']]['output'])!=rows[shot['id']]['output_hash']: raise ValueError('Approved input changed during assembly')
                saved={'review_events':[dict(e) for e in store.db.execute('SELECT * FROM events WHERE song=?',(song['id'],))],'manifest_hash':song['hash'],'master_sha256':digest(stage/'master.mp4'),'duration':duration,'qa':qa,
                       'approved_manifest':spec,'shots':[{k:r[k] for k in ('id','output','output_hash','prompt_id','qa')} for r in rows.values()]}
                publish=stage/'publish'; publish.mkdir()
                shutil.move(stage/'master.mp4',publish/'master.mp4')
                shutil.copyfile(stage/captions,publish/captions)
                (publish/'durable-receipt.json').write_text(json.dumps(saved,indent=2,ensure_ascii=False),encoding='utf-8')
                folder.parent.mkdir(parents=True,exist_ok=True)
                os.rename(publish,folder)
            with store.tx():
                store.db.execute("UPDATE songs SET state='finished',output=?,error=NULL WHERE id=?",(str(folder/'master.mp4'),song['id']))
                store.event(song['id'],None,'assembled',saved)
        except Exception as e:
            with store.tx():
                store.db.execute("UPDATE songs SET state='assembly_hold',error=? WHERE id=?",(str(e),song['id']))
                store.event(song['id'],None,'assembly_hold',{'error':str(e),'scratch':str(stage)})
