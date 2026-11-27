"""Validated native canvases and explicit final framing. No rendering side effects."""
import copy

DEFAULT={'image_size':[512,288],'video_size':[512,288],'output_size':[1280,720],'fit':'contain'}
IMAGE=((512,288),(1024,576),(1280,736),(1920,1088),(1360,768))
VIDEO=((512,288),(1280,736),(1920,1088))
OUTPUT=((1280,720),(1920,1080))

def validate(value,shots=()):
    if not isinstance(value,dict) or set(value)!=set(DEFAULT):raise ValueError('Choose image, video, output dimensions and crop/contain policy explicitly.')
    for key,presets in [('image_size',IMAGE),('video_size',VIDEO),('output_size',OUTPUT)]:
        size=value[key]
        if not isinstance(size,list) or len(size)!=2 or any(type(n)!=int for n in size) or tuple(size) not in presets:raise ValueError('Unsupported '+key+'; no lower-resolution fallback is applied.')
    if value['fit'] not in ['crop','contain']:raise ValueError('Choose crop or contain for the final 16:9 frame.')
    if any(s.get('make_frame') and s.get('image_model','qwen')=='qwen' for s in shots) and any(n%32 for n in value['image_size']):raise ValueError('Qwen image dimensions must use its 32-pixel grid.')
    return copy.deepcopy(value)

def for_spec(spec):
    # Existing immutable jobs created before this feature retain their original low-res pipeline.
    return validate(spec['render_settings'],spec.get('shots',())) if 'render_settings' in spec else copy.deepcopy(DEFAULT)

def final_filter(settings):
    p=validate(settings);w,h=p['output_size']
    normalize='scale=trunc(iw*sar/2)*2:ih,setsar=1,'
    if p['fit']=='crop':frame=f'scale={w}:{h}:force_original_aspect_ratio=increase:force_divisible_by=2,crop={w}:{h}:(iw-ow)/2:(ih-oh)/2'
    else:frame=f'scale={w}:{h}:force_original_aspect_ratio=decrease:force_divisible_by=2,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2'
    return normalize+frame+',setsar=1,fps=24,tpad=stop_mode=clone:stop_duration=1'
