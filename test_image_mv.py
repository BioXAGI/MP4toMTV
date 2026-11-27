import json, subprocess, tempfile, time, types, unittest
from pathlib import Path
from PIL import Image
import action_transfer as at
import image_mv as m


def adapter(root):
    return types.SimpleNamespace(ROOT=Path(root), ident=at.ident, read_json=at.read_json, write_json=at.write_json, probe=at.probe)


class Planning(unittest.TestCase):
    def test_even_boundaries_cover_song(self):
        self.assertEqual(m.boundaries(300, [1, 1, 1], 30), [0, 100, 200, 300])

    def test_weights_and_lyric_snap(self):
        b = m.boundaries(300, [1, 2], 30)
        self.assertEqual(b, [0, 100, 300])
        self.assertEqual(m.boundaries(300, [1, 1, 1], 30, [5, 92, 230]), [0, 92, 230, 300])

    def test_snap_respects_min_span_and_window(self):
        # 31 is too close to the start; 255 is outside the half-spacing window (50) of 200.
        self.assertEqual(m.boundaries(300, [1, 1, 1], 40, [31, 255]), [0, 100, 200, 300])

    def test_too_short(self):
        with self.assertRaisesRegex(ValueError, 'too short'): m.boundaries(50, [1, 1, 1], 20)

    def test_pieces_sum_to_total_and_stay_inside_spans(self):
        for tf in [0, 1, 24, 25]:
            b = m.boundaries(1000, [1, 3, 1, 2, 1], tf + 15)
            parts, spans = m.pieces(b, tf)
            self.assertEqual(sum(p['frames'] for p in parts), 1000)
            self.assertEqual(sum(p['kind'] == 'transition' for p in parts), 4 if tf else 0)
            for p in parts:
                self.assertGreaterEqual(p['offset'], 0)
                self.assertLessEqual(p['offset'] + p['frames'], spans[p['image']])

    def test_auto_effects_and_random_transitions(self):
        self.assertEqual(m.resolve_effects([{'effect': 'auto'}, {'effect': 'none'}, {'effect': 'auto'}]), ['zoom_in', 'none', 'pan_right'])
        self.assertEqual(m.resolve_transitions('random', 3), m.RANDOM_CYCLE[:3])

    def test_ass_escapes_and_scales(self):
        text = m.ass([[0, 1500, '{x}\n第二行']], 1920, 1080, 10, 56)
        self.assertIn('PlayResX: 1920', text); self.assertIn('Microsoft YaHei,84', text); self.assertIn('\\{x\\}\\N第二行', text)


class Service(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = Path(self.tmp.name); self.song = self.root / 'input' / '测试歌'; self.song.mkdir(parents=True)
        for i, color in enumerate([(200, 40, 40), (40, 200, 40), (40, 40, 200)]):
            Image.new('RGB', (800 + i * 300, 600), color).save(self.song / f'{i+1:02}.png')
        subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'sine=frequency=440:duration=6', self.song / 'song.wav'], check=True)
        (self.song / 'lyrics.srt').write_text('1\n00:00:00,500 --> 00:00:02,000\n[verse]第一句\n\n2\n00:00:02,100 --> 00:00:04,000\n第二句\n', encoding='utf-8')
        self.s = m.ImageMV(adapter(self.root))

    def tearDown(self):
        for _ in range(50):
            if not any(t.is_alive() for t in m.THREADS.values()): break
            time.sleep(.1)
        self.tmp.cleanup()

    def body(self, **kw):
        d = {'folder': '测试歌', 'audio': 'song.wav', 'srt': 'lyrics.srt', 'images': [{'name': '03.png', 'effect': 'zoom_in'}, {'name': '01.png', 'effect': 'pan_left', 'weight': 2}, {'name': '02.png', 'effect': 'auto'}],
             'size': '640x360', 'fps': 24, 'transition': 'fade', 'transition_seconds': 0.5}
        d.update(kw); return d

    def test_folder_readiness(self):
        rows = {r['folder']: r for r in self.s.folders()}
        self.assertTrue(rows['测试歌']['ready'])
        (self.song / 'lyrics.srt').unlink()
        song = self.s.song('测试歌'); self.assertFalse(song['ready']); self.assertEqual(song['missing'], ['SRT 字幕'])
        with self.assertRaisesRegex(ValueError, '缺少'): self.s.validate(self.body())

    def test_rejects_foreign_or_bad_input(self):
        with self.assertRaisesRegex(ValueError, 'not in this folder'): self.s.validate(self.body(images=[{'name': '../x.png'}]))
        with self.assertRaisesRegex(ValueError, 'effect'): self.s.validate(self.body(images=[{'name': '01.png', 'effect': 'explode'}]))
        with self.assertRaises(ValueError): self.s.song('../..')
        with self.assertRaisesRegex(ValueError, 'request'): self.s.start(self.body(request_id='x'))

    def test_preview_order_and_lyric_tags_removed(self):
        spec = self.s.validate(self.body())
        self.assertEqual([c[2] for c in spec['cues']], ['第一句', '第二句'])
        p = self.s.preview(self.body())
        self.assertEqual([x['name'] for x in p['segments']], ['03.png', '01.png', '02.png'])
        self.assertAlmostEqual(p['segments'][-1]['end'], 6, places=1)

    def test_end_to_end_render(self):
        rid = 'a' * 32; j = self.s.start(self.body(request_id=rid))
        self.assertEqual(self.s.start(self.body(request_id=rid))['id'], j['id'])
        m.THREADS[j['id']].join(300); j = self.s.status(j['id'])
        self.assertEqual(j['state'], 'complete', j.get('error'))
        out = Path(j['output']); self.assertTrue(out.is_relative_to(self.root / 'finished' / '测试歌'))
        meta = at.probe(out); v = next(s for s in meta['streams'] if s['codec_type'] == 'video')
        self.assertEqual((v['width'], v['height']), (640, 360)); self.assertAlmostEqual(float(meta['format']['duration']), 6, delta=.15)
        self.assertTrue((out.parent / 'captions.ass').exists()); self.assertFalse(json.loads((out.parent / 'production.json').read_text(encoding='utf-8'))['qa']['generation_models_used'])
        self.assertEqual(list(self.s.jdir(j['id']).glob('piece-*')), [])

    def test_nine_shot_render(self):
        imgs = [{'name': n, 'effect': 'nine'} for n in ['01.png', '02.png', '03.png']]
        j = self.s.start(self.body(request_id='9' * 32, images=imgs, transition_seconds=0.4))
        m.THREADS[j['id']].join(300); j = self.s.status(j['id'])
        self.assertEqual(j['state'], 'complete', j.get('error'))
        plan = json.loads((Path(j['output']).parent / 'production.json').read_text(encoding='utf-8'))['plan']
        self.assertEqual(plan['effects'], ['nine_1', 'nine_2', 'nine_3'])

    def test_rejects_unknown_effects(self):
        with self.assertRaisesRegex(ValueError, 'visualizer'): self.s.validate(self.body(visualizer='fog'))
        with self.assertRaisesRegex(ValueError, 'overlay'): self.s.validate(self.body(overlays=['haze']))

    def test_every_effect_renders_with_song_audio(self):
        for i, (viz, overlays, size) in enumerate([('neon-particles', ['sparkles', 'vignette', 'grain'], '640x360'), ('neon-blocks', [], '640x360'),
                                                   ('dots', ['sparkles'], '1080x1920'), ('mirror-bars', ['vignette'], '640x360')]):
            with self.subTest(viz=viz, size=size):
                j = self.s.start(self.body(request_id=f'{i+1:x}' * 32, visualizer=viz, overlays=overlays, size=size))
                m.THREADS[j['id']].join(300); j = self.s.status(j['id'])
                self.assertEqual(j['state'], 'complete', j.get('error'))
                meta = at.probe(j['output']); v = next(s for s in meta['streams'] if s['codec_type'] == 'video'); au = next(s for s in meta['streams'] if s['codec_type'] == 'audio')
                self.assertEqual(f"{v['width']}x{v['height']}", size); self.assertAlmostEqual(float(au['duration']), 6, delta=.1)
                self.assertEqual(j['qa']['visualizer'], viz)


class NineShot(unittest.TestCase):
    def test_moves_match_approved_web_bridge_preset(self):
        import ast
        tree = ast.parse((Path(__file__).parent / 'web_bridge.py').read_text(encoding='utf-8'))
        node = next(n for n in tree.body if isinstance(n, ast.Assign) and getattr(n.targets[0], 'id', '') == 'NINE_SHOT_CAMERA_MOVES')
        self.assertEqual(ast.literal_eval(node.value), m.NINE_SHOT_CAMERA_MOVES)

    def test_sequence_repeats_after_nine_and_mixes_with_manual(self):
        items = [{'effect': 'nine'}] * 10 + [{'effect': 'nine_5'}, {'effect': 'nine'}]
        self.assertEqual(m.resolve_effects(items), m.NINE_IDS + ['nine_1', 'nine_5', 'nine_2'])

    def test_duration_aware_timing_like_lyric_sync(self):
        s = m.NINE_SHOT_CAMERA_MOVES[0]
        self.assertEqual(m.nine_timing(300, 30, s), (12, 216))   # 10 s shot: 0.4 s hold, 72 % move
        self.assertEqual(m.nine_timing(90, 30, s), (12, 48))     # 3 s shot: move fits before the <=1 s final hold
        hold, moving = m.nine_timing(30, 30, s); self.assertGreaterEqual(moving, 2)

    def test_motion_uses_preset_geometry(self):
        f = m.motion('nine_5', 0, 300, 1920, 1080, 30, 300)
        self.assertIn("z='1.1000+(0.0000)", f); self.assertIn('0.1500+(0.7000)', f)  # lateral track 0.15 -> 0.85


class FixedSlots(unittest.TestCase):
    def test_clip_slot_is_exact_and_others_share_rest(self):
        b = m.boundaries_fixed(1000, [1, 1, 1, 1], 20, None, {1: 155})
        self.assertEqual(b[2] - b[1], 155); self.assertEqual((b[0], b[-1]), (0, 1000))
        self.assertEqual(m.boundaries_fixed(1000, [1, 1, 1], 20, None, {}), m.boundaries(1000, [1, 1, 1], 20))

    def test_last_and_all_fixed(self):
        b = m.boundaries_fixed(1000, [1, 1, 1], 20, [400], {2: 155}); self.assertEqual(b[-1] - b[-2], 155); self.assertEqual(b[1], 400)
        with self.assertRaisesRegex(ValueError, '静态'): m.boundaries_fixed(310, [1, 1], 20, None, {0: 155, 1: 155})
        with self.assertRaisesRegex(ValueError, '超过'): m.boundaries_fixed(300, [1, 1], 20, None, {0: 290})


class Clips(unittest.TestCase):
    """AI action clips via the existing Studio martial job; Studio calls are faked, FFmpeg is real."""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = Path(self.tmp.name); song = self.root / 'input' / 'S'; song.mkdir(parents=True)
        for i, c in enumerate([(200, 40, 40), (40, 200, 40)]): Image.new('RGB', (1024, 576), c).save(song / f'{i+1:02}.png')
        subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'sine=duration=12', song / 'song.wav'], check=True)
        (song / 'l.srt').write_text('1\n00:00:01,000 --> 00:00:03,000\n第一句\n', encoding='utf-8')
        clip = self.root / 'clip.mp4'
        subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'testsrc2=s=1024x576:r=24', '-frames:v', '124', '-pix_fmt', 'yuv420p', clip], check=True)
        self.jobs = {'c' * 32: {'id': 'c' * 32, 'request_id': 'x', 'state': 'complete', 'output': str(clip), 'output_sha256': m.digest(clip), 'parameters': {'pipeline': 'martial', 'preset': 'wushu_v5'}}}
        self.created = []; self.busy = None
        a = adapter(self.root); a.job = lambda i: self.jobs[i]; a.jobs = lambda: list(self.jobs.values())
        a.asset_dir = lambda i: self.root / 'assets' / i
        def register(path, kind, label):
            aid = m.digest(path)[:32]; a.write_json(self.root / 'assets' / aid / 'asset.json', {'id': aid, 'sha256': m.digest(path)}); return {'id': aid}
        def create_job(d):
            self.created.append(d)
            return self.busy or {'id': 'd' * 32, 'request_id': d['request_id'], 'state': 'queued', 'parameters': d}
        a.register = register; a.create_job = create_job; self.s = m.ImageMV(a)

    def tearDown(self):
        for t in m.THREADS.values(): t.join(60)
        self.tmp.cleanup()

    def test_same_clip_request_is_deterministic_and_busy_is_refused(self):
        d = {'folder': 'S', 'name': '01.png', 'prompt': 'two riders duel on horseback with long spears, clear motion'}
        one = self.s.clip_body(d); two = self.s.clip_body(d)
        self.assertEqual(one['request_id'], two['request_id']); self.assertNotEqual(one['request_id'], self.s.clip_body({**d, 'seed': 7})['request_id'])
        self.assertEqual(self.s.clip_start(d)['state'], 'queued')
        self.busy = {'id': 'e' * 32, 'request_id': 'other', 'state': 'running', 'message': 'Sampling 3 / 20'}
        with self.assertRaisesRegex(ValueError, '未提交'): self.s.clip_start(d)
        with self.assertRaisesRegex(ValueError, '20'): self.s.clip_body({**d, 'prompt': 'short'})

    def test_export_with_clip_slot(self):
        body = {'folder': 'S', 'audio': 'song.wav', 'srt': 'l.srt', 'size': '640x360', 'fps': 30, 'transition_seconds': 0.4,
                'images': [{'name': '01.png', 'effect': 'nine'}, {'name': '02.png', 'clip': 'c' * 32}], 'request_id': 'f' * 32}
        p = self.s.preview(body); seg = p['segments'][1]
        self.assertEqual(seg['effect'], 'clip'); self.assertAlmostEqual(seg['end'] - seg['start'], 149 / 30, places=3)  # 155-frame clip = 149-frame slot + 6 frames of crossfade
        j = self.s.start(body); m.THREADS[j['id']].join(300); j = self.s.status(j['id'])
        self.assertEqual(j['state'], 'complete', j.get('error'))
        meta = at.probe(j['output']); v = next(s for s in meta['streams'] if s['codec_type'] == 'video')
        self.assertEqual((v['width'], v['height']), (640, 360)); self.assertAlmostEqual(float(meta['format']['duration']), 12, delta=.15)
        self.assertTrue(j['qa']['generation_models_used']); self.assertEqual(j['qa']['ai_clips'][0]['job'], 'c' * 32)

    def test_every_image_animated_fills_song_with_clip_then_still(self):
        self.jobs['b' * 32] = {**self.jobs['c' * 32], 'id': 'b' * 32}
        body = {'folder': 'S', 'audio': 'song.wav', 'srt': 'l.srt', 'size': '640x360', 'fps': 30, 'transition_seconds': 0.4,
                'images': [{'name': '01.png', 'clip': 'b' * 32}, {'name': '02.png', 'clip': 'c' * 32}], 'request_id': 'a1' * 16}
        p = self.s.preview(body)
        self.assertTrue(p['all_clips']); self.assertEqual([x['effect'] == 'clip' for x in p['segments']], [False, True, False, True])
        self.assertEqual([x['name'] for x in p['segments']], ['01.png', '01.png', '02.png', '02.png']); self.assertAlmostEqual(p['segments'][-1]['end'], 12, places=1)
        j = self.s.start(body); m.THREADS[j['id']].join(300); j = self.s.status(j['id'])
        self.assertEqual(j['state'], 'complete', j.get('error')); self.assertAlmostEqual(float(at.probe(j['output'])['format']['duration']), 12, delta=.15)

    def test_batch_runs_one_by_one_waits_when_busy_and_reuses(self):
        a = self.s.a; a.ACTIVE = {'queued', 'running'}; states = {}; calls = []
        def create_job(d):
            calls.append(d['request_id'])
            if len(calls) == 1: return {'id': 'e' * 32, 'request_id': 'someone-else', 'state': 'running', 'message': 'busy'}  # Studio busy once
            jid = d['request_id']; states.setdefault(jid, ['running', 'complete']); self.jobs[jid] = {'id': jid, 'state': 'queued', 'parameters': {'pipeline': 'martial'}}
            return {'id': jid, 'request_id': d['request_id'], 'state': 'queued'}
        def job(i):
            if i in states and states[i]: self.jobs[i]['state'] = states[i].pop(0)
            return self.jobs[i]
        a.create_job = create_job; a.job = job
        orig = self.s.batch_worker; self.s.batch_worker = lambda bid, bodies: orig(bid, bodies, poll=0)
        cs = {'prompt': 'two riders duel on horseback with long spears, clear motion', 'preset': 'kungfu_4500', 'people': 'two'}
        b = self.s.batch_start({'folder': 'S', 'items': [{'name': '01.png', **cs}, {'name': '02.png', **cs}]})
        m.THREADS['batch-' + b['id']].join(30); b = self.s.batch_status(b['id'])
        self.assertEqual(b['state'], 'complete'); self.assertEqual([x['state'] for x in b['items']], ['complete', 'complete'])
        self.assertEqual(len(calls), 3)  # one busy retry, then exactly one submission per image
        self.assertEqual(self.s.batch_latest()['id'], b['id'])

    def test_batch_stop_after_current(self):
        m.CANCEL.clear(); bid = 'ab' * 16
        self.s.bdir().mkdir(parents=True, exist_ok=True)
        self.s.bsave({'id': bid, 'folder': 'S', 'state': 'running', 'items': [{'name': '01.png', 'state': 'pending'}]})
        m.THREADS['batch-' + bid] = types.SimpleNamespace(is_alive=lambda: True)
        self.assertEqual(self.s.batch_stop(bid)['state'], 'stopping'); self.assertTrue(m.CANCEL['batch-' + bid])
        m.THREADS.pop('batch-' + bid); m.CANCEL.clear()
        self.assertEqual(self.s.batch_status(bid)['state'], 'interrupted')  # no live thread -> honest state

    def martial_page_clip(self, image, **settings):
        """A finished clip made on the Martial page: random request ID, its own uploaded asset of the same image bytes."""
        aid = 'f' * 31 + str(len(self.jobs)); src = self.root / 'input' / 'S' / image
        self.s.a.write_json(self.root / 'assets' / aid / 'asset.json', {'id': aid, 'sha256': m.digest(src)})
        params = {'pipeline': 'martial', 'image': aid, 'preset': 'wushu_v5', 'people': 'single', 'prompt': 'old prompt from the martial page',
                  'strength': 0.5, 'steps': 20, 'seed': 42, 'width': 1024, 'height': 576, **settings}
        jid = f'{len(self.jobs):032x}'; self.jobs[jid] = {'id': jid, 'request_id': 'random', 'state': 'complete', 'created': 5, 'output': self.jobs['c' * 32]['output'], 'parameters': params}
        return jid

    def test_batch_reuses_existing_clip_of_same_image_from_any_page(self):
        old = self.martial_page_clip('01.png'); self.s.a.ACTIVE = {'running'}
        orig = self.s.batch_worker; self.s.batch_worker = lambda bid, bodies: orig(bid, bodies, poll=0)
        cs = {'prompt': 'two riders duel on horseback with long spears, clear motion', 'preset': 'kungfu_4500', 'people': 'two', 'resolution': '1024x576'}
        b = self.s.batch_start({'folder': 'S', 'items': [{'name': '01.png', **cs}]}); m.THREADS['batch-' + b['id']].join(30); b = self.s.batch_status(b['id'])
        self.assertEqual(self.created, []); self.assertEqual(b['items'][0]['job'], old); self.assertTrue(b['items'][0]['reused']); self.assertIn('复用', b['message'])

    def test_batch_never_reuses_a_smaller_clip(self):
        small = self.martial_page_clip('01.png'); big = self.martial_page_clip('02.png', width=1280, height=736)
        cs = {'prompt': 'two riders duel on horseback with long spears, clear motion', 'preset': 'kungfu_4500', 'people': 'two'}
        hi = self.s.clip_body({'folder': 'S', 'name': '01.png', 'resolution': '1280x736', **cs})
        self.assertIsNone(self.s.existing_clip(hi, any_settings=True))                       # 1024x576 is not enough
        lo = self.s.clip_body({'folder': 'S', 'name': '01.png', 'resolution': '1024x576', **cs})
        self.assertEqual(self.s.existing_clip(lo, any_settings=True)['id'], small)
        hi2 = self.s.clip_body({'folder': 'S', 'name': '02.png', 'resolution': '1024x576', **cs})
        self.assertEqual(self.s.existing_clip(hi2, any_settings=True)['id'], big)            # larger is fine

    def test_single_card_reuses_only_identical_settings(self):
        d = {'folder': 'S', 'name': '01.png', 'prompt': 'old prompt from the martial page', 'preset': 'wushu_v5', 'people': 'single', 'resolution': '1024x576'}
        self.assertEqual(self.s.clip_body({k: v for k, v in d.items() if k != 'resolution'})['width'], 1280)  # default size is 1280x736
        old = self.martial_page_clip('01.png')
        r = self.s.clip_start(d); self.assertEqual((r['id'], r['reused']), (old, True)); self.assertEqual(self.created, [])
        self.s.clip_start({**d, 'prompt': 'a brand new prompt for a different motion'}); self.assertEqual(len(self.created), 1)  # new prompt = new clip

    def test_failed_clip_can_be_retried(self):
        d = {'folder': 'S', 'name': '02.png', 'prompt': 'two riders duel on horseback with long spears, clear motion'}
        first = self.s.clip_body(d)['request_id']
        self.jobs['9' * 32] = {'id': '9' * 32, 'request_id': first, 'state': 'failed', 'parameters': {'pipeline': 'martial'}}
        self.assertNotEqual(self.s.clip_body(d)['request_id'], first)

    def fake_seedvr2(self):
        import seedvr2_upscale
        calls = []
        def up(clip, out, mult, idle_fn=None, log=None, **k):
            calls.append(mult); Path(out).parent.mkdir(parents=True, exist_ok=True)
            subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', str(clip), '-vf', f'scale=iw*{mult}:-2', '-pix_fmt', 'yuv420p', str(out)], check=True); return out
        orig = seedvr2_upscale.upscale; seedvr2_upscale.upscale = up; self.addCleanup(setattr, seedvr2_upscale, 'upscale', orig)
        self.s.a.api = lambda path, *a, **k: {'queue_running': [], 'queue_pending': []}; self.s.a.ACTIVE = {'running'}
        return calls

    def test_batch_upscales_once_then_reuses_and_export_uses_it(self):
        calls = self.fake_seedvr2(); clip = 'c' * 32
        self.jobs[clip]['parameters'].update(width=1024, height=576)
        orig = self.s.batch_worker; self.s.batch_worker = lambda bid, bodies: orig(bid, bodies, poll=0)
        cs = {'prompt': 'two riders duel on horseback with long spears, clear motion', 'resolution': '1024x576'}
        for _ in range(2):
            b = self.s.batch_start({'folder': 'S', 'upscale': True, 'items': [{'name': '02.png', 'clip': clip, **cs}]})
            m.THREADS['batch-' + b['id']].join(120); b = self.s.batch_status(b['id'])
            self.assertEqual((b['items'][0]['job'], b['items'][0]['upscale']), (clip, 'complete'))  # pinned clip used
        self.assertEqual(calls, [1.875]); self.assertTrue(b['items'][0].get('upscale_reused'))       # 1024 -> 1920 wide, only once
        self.assertEqual(self.s.clips()[0]['upscaled'], '1920x1080')
        body = {'folder': 'S', 'audio': 'song.wav', 'srt': 'l.srt', 'size': '640x360', 'upscale_clips': True,
                'images': [{'name': '01.png'}, {'name': '02.png', 'clip': clip}]}
        spec = self.s.validate(body); self.assertTrue(spec['images'][1]['clip']['upscaled']); self.assertIn('seedvr2', spec['images'][1]['clip']['path'])
        self.assertFalse(self.s.validate({**body, 'upscale_clips': False})['images'][1]['clip']['upscaled'])

    def test_upscale_only_never_generates_and_skips_missing(self):
        calls = self.fake_seedvr2(); clip = 'c' * 32; self.jobs[clip]['parameters'].update(width=1280, height=736)
        for _ in range(2):
            b = self.s.batch_start({'folder': 'S', 'upscale_only': True, 'items': [{'name': '01.png'}, {'name': '02.png', 'clip': clip}]})
            m.THREADS['batch-' + b['id']].join(120); b = self.s.batch_status(b['id'])
            self.assertEqual([x['state'] for x in b['items']], ['skipped', 'complete']); self.assertEqual(b['items'][1]['upscale'], 'complete')
        self.assertEqual(self.created, []); self.assertEqual(calls, [1.5])   # no generation; second run reuses the upscale
        self.assertIn('跳过 1', b['message']); self.assertIn('直接复用', b['message'])

    def test_missing_upscale_blocks_export_when_enabled(self):
        with self.assertRaisesRegex(ValueError, '修复放大'):
            self.s.validate({'folder': 'S', 'audio': 'song.wav', 'srt': 'l.srt', 'upscale_clips': True, 'images': [{'name': '01.png'}, {'name': '02.png', 'clip': 'c' * 32}]})

    def test_unfinished_clip_blocks_export(self):
        self.jobs['c' * 32]['state'] = 'running'
        with self.assertRaisesRegex(ValueError, '尚未完成'):
            self.s.validate({'folder': 'S', 'audio': 'song.wav', 'srt': 'l.srt', 'images': [{'name': '01.png'}, {'name': '02.png', 'clip': 'c' * 32}]})


class Effects(unittest.TestCase):
    def test_graph_labels_and_audio(self):
        pal = ((200, 100, 50), (50, 120, 220))
        g, a = m.effects_graph('none', [], 1920, 1080, 30, pal)
        self.assertEqual((g, a), ('[0:v]format=yuv420p[v]', '[1:a]'))
        g, a = m.effects_graph('neon-particles', m.OVERLAYS, 1920, 1080, 30, pal, True, 100)
        self.assertEqual(a, '[aout]'); self.assertIn('showfreqs', g); self.assertIn('ass=captions.ass', g); self.assertTrue(g.endswith('format=yuv420p[v]'))
        self.assertLess(g.index('noise='), g.index('ass=captions.ass'))  # grain never dirties the lyrics
        self.assertNotIn('haze', g); self.assertNotIn('fog', g)


if __name__ == '__main__': unittest.main()
