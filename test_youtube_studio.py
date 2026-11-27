import json, subprocess, tempfile, types, unittest
from pathlib import Path
from PIL import Image
import action_transfer as at
import youtube_studio as ys


class FakePublisher:
    def __init__(self): self.uploads = []; self.ok = True
    def credentials(self, secret, token):
        if not self.ok: raise RuntimeError('token revoked')
    def authorize(self, secret, token, url_cb): url_cb('https://accounts.google.com/o/oauth2/auth?x=1')
    def upload_video(self, video, thumb, title, desc, tags, playlist, privacy, secret, token, progress):
        for p in (10, 60, 99): progress(p)
        self.uploads.append(dict(video=video, thumb=thumb, title=title, desc=desc, tags=tags, playlist=playlist, privacy=privacy))
        return {'video_id': 'abc123', 'url': 'https://youtu.be/abc123', 'privacy': privacy, 'thumbnail_uploaded': bool(thumb)}


class YouTubeTab(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); r = self.root = Path(self.tmp.name)
        (r / '.env').write_text('YOUTUBE_CLIENT_SECRET=./client.json\nYOUTUBE_CHANNEL_HANDLE=@test_ch\nYOUTUBE_CHANNEL_URL=https://www.youtube.com/@test_ch\n', encoding='utf-8')
        (r / 'client.json').write_text('{}'); (r / 'work').mkdir(); (r / 'work/youtube-token.json').write_text('{}')
        song = r / 'input/长坂'; song.mkdir(parents=True); Image.new('RGB', (1000, 1000), (200, 50, 50)).save(song / 'cover.png')
        (song / 'l.srt').write_text('1\n00:00:01,000 --> 00:00:02,000\n長坂風急\n\n2\n00:00:03,000 --> 00:00:04,000\n萬騎如潮\n', encoding='utf-8')
        out = r / ('finished/长坂/image-mv-' + 'a' * 32); out.mkdir(parents=True)
        subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'testsrc2=s=640x360:r=25:d=4', '-pix_fmt', 'yuv420p', out / 'master.mp4'], check=True)
        (out / 'production.json').write_text(json.dumps({'spec': {'folder': '长坂', 'srt': {'name': 'l.srt'}}}), encoding='utf-8')
        self.rel = '长坂/image-mv-' + 'a' * 32 + '/master.mp4'
        a = types.SimpleNamespace(ROOT=r, ident=at.ident, read_json=at.read_json, write_json=at.write_json, probe=at.probe)
        self.pub = FakePublisher(); self.s = ys.YouTube(a, self.pub)

    def tearDown(self):
        for t in ys.THREADS.values(): t.join(30)
        self.tmp.cleanup()

    def body(self, **k):
        d = {'request_id': 'b' * 32, 'path': self.rel, 'title': '長坂孤骑｜MV', 'description': '測試', 'tags': ['MV'], 'playlist': '', 'privacy': 'private',
             'thumbnail': {'kind': 'image', 'name': 'cover.png'}, 'confirm': True}
        d.update(k); return d

    def test_status_and_connect(self):
        self.assertTrue(self.s.status()['connected'])
        self.pub.ok = False; st = self.s.status(); self.assertFalse(st['connected']); self.assertIn('revoked', st['error'])
        self.s.connect(); ys.AUTH['thread'].join(5); self.assertEqual(ys.AUTH['state'], 'connected'); self.assertIn('accounts.google.com', ys.AUTH['url'])

    def test_videos_and_suggestion_with_lyrics_and_footer(self):
        v = self.s.videos(); self.assertEqual((v[0]['path'], v[0]['kind'], v[0]['song']), (self.rel, '图片 MV', '长坂'))
        s = self.s.suggest(self.rel)
        self.assertIn('長坂風急', s['description']); self.assertIn('@test_ch', s['description']); self.assertEqual(s['images'], ['cover.png'])
        self.assertEqual(ys.footer(self.root, s['description']), s['description'])  # footer is not added twice

    def test_confirmation_and_validation(self):
        with self.assertRaisesRegex(ValueError, '确认'): self.s.validate(self.body(confirm=False))
        with self.assertRaisesRegex(ValueError, '标题'): self.s.validate(self.body(title=''))
        with self.assertRaises(ValueError): self.s.validate(self.body(privacy='everyone'))
        with self.assertRaises(ValueError): self.s.video('../.env')

    def test_upload_flow_thumbnail_and_duplicate_guard(self):
        j = self.s.start(self.body()); ys.THREADS[j['id']].join(30); j = self.s.load(j['id'])
        self.assertEqual((j['state'], j['progress'], j['url']), ('complete', 100, 'https://youtu.be/abc123'))
        up = self.pub.uploads[0]; self.assertEqual(up['privacy'], 'private'); self.assertIn('@test_ch', up['desc'])
        with Image.open(up['thumb']) as im: self.assertEqual(im.size, (1280, 720))      # square cover padded to 16:9
        self.assertLessEqual(Path(up['thumb']).stat().st_size, 2_000_000)
        with self.assertRaisesRegex(ValueError, '已经上传'): self.s.start(self.body(request_id='c' * 32))
        j2 = self.s.start(self.body(request_id='d' * 32, allow_duplicate=True, thumbnail={'kind': 'frame', 'time': 1})); ys.THREADS[j2['id']].join(30)
        self.assertEqual(self.s.load(j2['id'])['state'], 'complete'); self.assertEqual(len(self.pub.uploads), 2)
        self.assertEqual(self.s.start(self.body(request_id='d' * 32, allow_duplicate=True))['id'], j2['id'])  # same request never uploads twice

    def test_not_connected_refuses(self):
        self.pub.ok = False
        with self.assertRaisesRegex(ValueError, '未连接'): self.s.start(self.body())


if __name__ == '__main__': unittest.main()
