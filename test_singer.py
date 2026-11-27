import subprocess, tempfile, time, types, unittest
from pathlib import Path
from PIL import Image
import action_transfer as at
import infinitetalk, singer


class Singer(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = Path(self.tmp.name)
        zy = self.root / 'character-registry/three-kingdoms/zhao-yun'; (zy / 'accepted/v1').mkdir(parents=True); (zy / 'pending-derivatives').mkdir()
        Image.new('RGB', (832, 480), (90, 90, 90)).save(zy / 'accepted/v1/source.png'); Image.new('RGB', (832, 480)).save(zy / 'pending-derivatives/p.png')
        song = self.root / 'input/长坂'; song.mkdir(parents=True)
        subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'sine=duration=20', song / 'song.wav'], check=True)
        (song / 'l.srt').write_text('1\n00:00:02,000 --> 00:00:04,000\n長坂風急\n\n2\n00:00:05,000 --> 00:00:07,500\n[chorus]萬騎如潮\n', encoding='utf-8')
        self.a = types.SimpleNamespace(ROOT=self.root, ident=at.ident, read_json=at.read_json, write_json=at.write_json, probe=at.probe,
                                       asset_dir=lambda i: self.root / 'assets' / i, api=lambda p, *x, **k: {'queue_running': [], 'queue_pending': []},
                                       jobs=lambda: [], ACTIVE={'running'})
        self.s = singer.Singer(self.a); self.calls = []
        def fake(image, audio, start, duration, out, prompt, **k):
            self.calls.append((Path(image).name, start, duration, k['w'], k['h'])); Path(out).parent.mkdir(parents=True, exist_ok=True)
            subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i', f'color=s={k["w"]}x{k["h"]}:r=25:d={duration}', '-ss', str(start), '-t', str(duration), '-i', audio,
                            '-shortest', '-pix_fmt', 'yuv420p', str(out)], check=True); return Path(out)
        orig = infinitetalk.lipsync; infinitetalk.lipsync = fake; self.addCleanup(setattr, infinitetalk, 'lipsync', orig)

    def tearDown(self):
        for t in singer.THREADS.values(): t.join(60)
        self.tmp.cleanup()

    def body(self, **k):
        d = {'image': {'kind': 'registry', 'id': 'zhao-yun/accepted/v1/source.png'}, 'folder': '长坂', 'audio': 'song.wav', 'start': 1.6, 'duration': 6.3,
             'size': '832x480', 'steps': 20, 'seed': 42, 'prompt': singer.PROMPTS['male']}
        d.update(k); return d

    def test_characters_list_accepted_and_candidates(self):
        c = self.s.characters(); self.assertEqual(c[0]['character'], 'zhao-yun')
        self.assertEqual([x['kind'] for x in c[0]['images']], ['accepted', 'pending-derivatives'])
        with self.assertRaises(ValueError): self.s.char_path('../../etc/x.png')

    def test_cues_strip_tags(self):
        self.assertEqual([c['text'] for c in self.s.cues('长坂', 'l.srt')], ['長坂風急', '萬騎如潮'])

    def test_validation(self):
        with self.assertRaisesRegex(ValueError, '范围'): self.s.validate(self.body(start=18, duration=5))
        with self.assertRaisesRegex(ValueError, '角色'): self.s.validate(self.body(image={}))
        with self.assertRaisesRegex(ValueError, 'size'): self.s.validate(self.body(size='1920x1080'))

    def test_window_count(self):
        self.assertEqual(self.s.windows(3.2), 1); self.assertEqual(self.s.windows(6.0), 2); self.assertEqual(self.s.windows(60), 21)

    def test_job_runs_once_and_saves_to_finished(self):
        rid = 'a' * 32; j = self.s.start(self.body(request_id=rid)); self.assertEqual(self.s.start(self.body(request_id=rid))['id'], j['id'])
        singer.THREADS[j['id']].join(60); j = self.s.status(j['id'])
        self.assertEqual(j['state'], 'complete', j.get('error')); self.assertTrue(Path(j['output']).is_relative_to(self.root / 'finished' / '长坂'))
        self.assertEqual(self.calls, [('source.png', 1.6, 6.3, 832, 480)])
        self.assertAlmostEqual(float(at.probe(j['output'])['format']['duration']), 6.3, delta=0.15)


class Graph(unittest.TestCase):
    def test_first_and_extend_windows(self):
        g0 = infinitetalk.graph('i.png', 'a.wav', None, 'sing', 832, 480, 81, 9, 20, 5, 8, 42, 'p')
        self.assertNotIn('previous_frames', g0['14']['inputs']); self.assertEqual(g0['18']['inputs']['batch_index'], ['14', 4])
        g1 = infinitetalk.graph('i.png', 'a.wav', 'prev.mp4', 'sing', 832, 480, 81, 9, 20, 5, 8, 43, 'p')
        self.assertEqual(g1['14']['inputs']['previous_frames'], ['13b', 0]); self.assertEqual(g1['14']['inputs']['mode'], 'single_speaker')


if __name__ == '__main__': unittest.main()
