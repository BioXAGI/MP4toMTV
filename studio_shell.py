"""Shared local video-studio shell; page scripts and storage remain independent."""
from pathlib import Path
from html import escape
PAGES={'/rvc-training':('D:/SongCover/ui/rvc-training.html','RVC 训练','分离人声 → 训练 epoch 模型'),'/song-cover':('D:/SongCover/ui/song-cover.html','歌曲翻唱','歌曲 → 参考音色 → 翻唱'),'/lyric-timing':('song-timing.html','歌词时序编辑器','试听 · 调整 · 保存字幕'),'/mtv':('mtv.html','一键 MTV','歌曲 → 分镜 → 成片'),'/image-mv':('image-mv.html','图片 MV','已有图片 → 歌曲 → 高清成片'),'/chinese-music':('chinese-music.html','国风乐曲','演奏循环 → 变换背景 → 成片'),'/performer-studio':('performer-studio.html','演奏者动画','人物图 → 演奏循环 → 透明视频'),'/mv-stitch':('mv-stitch.html','长篇串联','多个 MV → 一个长篇 MV'),'/singer':('singer.html','歌手演唱','角色 → 歌曲 → 对口型演唱'),'/youtube':('youtube.html','YouTube 发布','成片 → 信息 → 上传'),'/candidates':('candidates.html','候选图','每镜多张 → 点选最佳'),'/director-r2v':('director-r2v.html','Director R2V','Image references + short segments'),'/':('index.html','Action Transfer','Reference video + appearance image'),'/martial':('martial.html','Martial Arts','First-frame martial arts'),'/walking':('walking.html','Walking','First-frame walking'),'/frame-edit':('frame-edit.html','Frame Edit','首尾帧编辑 · Qwen / Klein'),'/first-last':('first-last.html','First–Last Video','首尾帧视频 · Wan')}
def render(root,route):
 filename,title,_=PAGES[route]
 links=''.join('<a class="studio-link" href="'+url+'"'+(' aria-current="page"' if url==route else '')+'><span>'+escape(label)+'</span><small>'+escape(description)+'</small></a>' for url,(_,label,description) in PAGES.items())
 nav='<a class="studio-skip" href="#studio-main">Skip to generation controls</a><aside class="studio-sidebar"><a class="studio-brand" href="/">MP4MTV<span>Video Studio</span></a><div class="studio-label">GENERATE VIDEO</div><nav class="studio-nav" aria-label="Video generation tools">'+links+'</nav><p class="studio-note">Local workspace<br>One render at a time</p></aside>'
 source=(Path(root)/'action-transfer'/filename).read_text(encoding='utf-8')
 if route=='/lyric-timing':
  source=source.replace('<body>','<body class="timing-standalone">').replace('<title>一键 MTV · Video Studio</title>','<title>歌词时序编辑器 · Studio</title>')
 return source.replace('<!--STUDIO_NAV-->',nav).replace('<main>','<main id="studio-main" tabindex="-1">',1).replace('</head>','<link rel="stylesheet" href="/studio.css"></head>',1)
