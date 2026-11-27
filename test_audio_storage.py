from pathlib import Path
import json
import pytest
from audio_storage import song_directory,resolve_audio,sha256
from guided_flow import Guided

def test_canonical_song_output_has_no_version_wrapper(tmp_path):
 assert song_directory('锦马超',tmp_path)==tmp_path/'input'/'锦马超'
 for name in ('../bad','a/b','a\\b',''):
  with pytest.raises(ValueError):song_directory(name,tmp_path)

def test_legacy_resolution_is_hash_bound_and_preserves_record(tmp_path):
 new=tmp_path/'input'/'Song'/'versionB.flac';new.parent.mkdir(parents=True);new.write_bytes(b'audio')
 old=tmp_path/'finished'/'Song'/'versionB.flac'
 record={'moves':[{'source':str(old),'destination':str(new),'sha256':sha256(new)}]}
 manifest=tmp_path/'audio-relocations.json';manifest.write_text(json.dumps(record))
 before=manifest.read_bytes();assert resolve_audio(old,tmp_path)==new and manifest.read_bytes()==before
 new.write_bytes(b'changed')
 with pytest.raises(ValueError,match='hash'):resolve_audio(old,tmp_path)

def test_relocation_cannot_escape_input(tmp_path):
 out=tmp_path/'elsewhere.flac';out.write_bytes(b'x');old=tmp_path/'missing.flac'
 (tmp_path/'audio-relocations.json').write_text(json.dumps({'moves':[{'source':str(old),'destination':str(out),'sha256':sha256(out)}]}))
 with pytest.raises(ValueError,match='destination'):resolve_audio(old,tmp_path)

def test_flat_song_preserves_variants_and_explicit_audio_choice(tmp_path):
 folder=song_directory('Song',tmp_path);folder.mkdir(parents=True)
 for name in ('Song-test-v1.mp3','Song-versionB.flac','Song-English.mp3'):(folder/name).write_bytes(b'audio')
 for name in ('Song-test-v1.lyrics.txt','Song-versionB.lyrics.txt','Song-English.lyrics.txt'):(folder/name).write_text(name)
 info=Guided(tmp_path).inspect('Song')
 assert len(info['audio'])==3 and len(info['lyrics'])==3
 assert any('Several audio' in s for s in info['notices'])


def test_completed_song_collector_defaults_to_input_and_never_overwrites(tmp_path):
 from audio_storage import store_generated_audio
 source=tmp_path/'test-v1.flac';source.write_bytes(b'generated fixture')
 lyrics=tmp_path/'lyrics.txt';lyrics.write_text('exact lyrics')
 out=store_generated_audio(source,'Song',lyrics,tmp_path)
 assert out==tmp_path/'input'/'Song'/'test-v1.flac' and out.read_bytes()==source.read_bytes()
 assert out.with_suffix('.lyrics.txt').read_bytes()==lyrics.read_bytes()
 assert not (tmp_path/'finished').exists()
 with pytest.raises(FileExistsError):store_generated_audio(source,'Song',lyrics,tmp_path)
