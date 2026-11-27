"""Song storage convention and hash-checked recovery of relocated legacy audio."""
from pathlib import Path
import hashlib
import json

ROOT = Path(__file__).resolve().parent
AUDIO_EXTENSIONS = {'.wav', '.flac', '.mp3', '.m4a', '.aac', '.ogg'}

def sha256(path):
    with open(path, 'rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()

def song_directory(title, root=ROOT):
    root = Path(root).resolve()
    if not title or title in ('.', '..') or any(c in title for c in '/\\:'):
        raise ValueError('Use the song title as one folder name.')
    directory = (root / 'input' / title).resolve()
    if not directory.is_relative_to(root / 'input'):
        raise ValueError('Song folder escapes input.')
    return directory

def resolve_audio(path, root=ROOT):
    """Resolve only a missing, explicitly mapped legacy path with identical bytes."""
    path = Path(path)
    if path.exists():
        return path
    root = Path(root).resolve()
    registry = root / 'audio-relocations.json'
    if not registry.exists():
        return path
    key = str(path.resolve()).replace('\\', '/').casefold()
    for entry in json.loads(registry.read_text(encoding='utf-8'))['moves']:
        if str(Path(entry['source']).resolve()).replace('\\', '/').casefold() != key:
            continue
        destination = Path(entry['destination']).resolve()
        if not destination.is_relative_to(root / 'input') or destination.suffix.lower() not in AUDIO_EXTENSIONS:
            raise ValueError('Invalid audio relocation destination.')
        if not destination.is_file() or sha256(destination) != entry['sha256']:
            raise ValueError('Relocated audio no longer matches its recorded hash.')
        return destination
    return path

def store_generated_audio(source, title, lyrics, root=ROOT):
    """Collect a completed standalone recording in input/<song>, never finished.

    Copies Comfy's original output; migration of existing assets is separate.
    Refuses overwrite and preserves recording variants in their filenames.
    """
    import shutil
    source, lyrics = Path(source), Path(lyrics)
    if source.suffix.lower() not in AUDIO_EXTENSIONS or not source.is_file() or not lyrics.is_file():
        raise ValueError('Supply existing standalone audio and its exact matching lyric file.')
    folder = song_directory(title, root)
    destination = folder / source.name
    lyric_destination = folder / (source.stem + '.lyrics.txt')
    if destination.exists() or lyric_destination.exists():
        raise FileExistsError('Recording or lyric destination exists; use a distinct recording filename.')
    folder.mkdir(parents=True, exist_ok=True)
    for src, dst in ((source, destination), (lyrics, lyric_destination)):
        with open(src, 'rb') as inp, open(dst, 'xb') as out:
            shutil.copyfileobj(inp, out)
        if sha256(src) != sha256(dst):
            raise ValueError('Collected file hash mismatch; originals preserved.')
    return destination

if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description='Resolve legacy audio, or print the canonical standalone-song output directory. Does not generate or move media.')
    parser.add_argument('--song', help='Exact song title; output goes beside its lyrics in input/<song>.')
    parser.add_argument('--resolve', help='Legacy audio path to resolve with hash verification.')
    parser.add_argument('--source', help='Collect completed standalone audio into input/<song>, preserving the original.')
    parser.add_argument('--lyrics', help='Exact lyric file for --source; copied beside the recording under a versioned name.')
    args = parser.parse_args()
    if args.source:
        if not args.song or not args.lyrics:
            parser.error('--source requires --song and --lyrics')
        print(store_generated_audio(args.source, args.song, args.lyrics))
    elif args.song:
        print(song_directory(args.song))
    elif args.resolve:
        print(resolve_audio(args.resolve))
    else:
        parser.error('Choose --song or --resolve')
