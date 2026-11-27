#!/usr/bin/env python3
"""Process every song subfolder inside input/."""

from __future__ import annotations

import subprocess
import sys
import argparse
import json
import re
from pathlib import Path


if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")


MEDIA_EXTENSIONS = {".mp4", ".mov", ".mkv", ".webm", ".mp3", ".wav", ".m4a", ".flac"}
VIDEO_EXTENSIONS = {".mp4", ".mov", ".mkv", ".webm"}
AUDIO_EXTENSIONS = {".mp3", ".wav", ".m4a", ".flac"}
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}


def choose_lyrics(files: list[Path]) -> Path | None:
    text_files = [p for p in files if p.suffix.casefold() == ".txt"]
    exact = next((p for p in text_files if p.name.casefold() == "lyrics.txt"), None)
    if exact:
        return exact
    # Translation, title, style, and render-manifest files must never become
    # the primary lyric source merely because their names contain "lyric".
    named = sorted(
        (
            p for p in text_files
            if "lyric" in p.stem.casefold()
            and not re.search(r"(?:^|[-_])(en|english|translation)(?:$|[-_])", p.stem.casefold())
        ),
        key=lambda p: p.name.casefold(),
    )
    return named[0] if named else None


def choose_audio(files: list[Path], project_title: str) -> Path | None:
    """Choose one audio deterministically, including Quick MV duplicate copies."""
    audio = [p for p in files if p.suffix.casefold() in AUDIO_EXTENSIONS]
    if not audio:
        return None
    preferred = [p for p in audio if p.stem.casefold() == project_title.casefold()]
    if preferred:
        return sorted(preferred, key=lambda p: p.name.casefold())[0]
    quick = [p for p in audio if p.stem.casefold() == "quick-song"]
    if quick:
        return sorted(quick, key=lambda p: p.name.casefold())[0]
    return sorted(audio, key=lambda p: (-p.stat().st_mtime_ns, p.name.casefold()))[0]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--title", help="Process only this input folder")
    parser.add_argument("--reuse-subtitles", action="store_true", help="Render from the reviewed finished SRT without running Whisper again")
    parser.add_argument("--preserve-audio", action="store_true", help="Preserve source loudness and dynamics; skip loudness normalization")
    parser.add_argument("--no-subtitles", action="store_true", help="Render without lyric captions or Whisper alignment")
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    input_root = root / "input"
    finished = root / "finished"
    finished.mkdir(exist_ok=True)
    # Legacy uploads created before the UTF-8 bridge fix may contain Unicode
    # replacement characters. They can never map to a valid project title and
    # must not be picked up again by later batch runs.
    song_folders = sorted(
        p for p in input_root.iterdir()
        if p.is_dir() and "\ufffd" not in p.name and (not args.title or p.name == args.title)
    )
    if not song_folders:
        print(f"No song folders found in {input_root}")
        return 1

    failures = []
    processed = 0
    for folder in song_folders:
        files = [p for p in folder.iterdir() if p.is_file()]
        candidates = [p for p in files if p.suffix.casefold() in MEDIA_EXTENSIONS and "with-lyrics" not in p.stem.casefold()]
        videos = [p for p in candidates if p.suffix.casefold() in VIDEO_EXTENSIONS]
        audio_files = [p for p in candidates if p.suffix.casefold() in AUDIO_EXTENSIONS]
        audio_lock_file = folder / "render-audio.txt"
        locked_audio_name = audio_lock_file.read_text(encoding="utf-8-sig").strip() if audio_lock_file.exists() else ""
        if locked_audio_name:
            selected_audio = next((p for p in audio_files if p.name == locked_audio_name), None)
            if selected_audio is None:
                print(f"ERROR {folder.name}: locked render audio is missing: {locked_audio_name}")
                failures.append(folder.name)
                continue
            print(f"Audio preflight: locked source={selected_audio.name}")
        else:
            selected_audio = choose_audio(audio_files, folder.name)
        images = [p for p in files if p.suffix.casefold() in IMAGE_EXTENSIONS]
        scenes_file = folder / "scenes.txt"
        effects_file = folder / "render-effects.json"
        try:
            render_effects = json.loads(effects_file.read_text(encoding="utf-8-sig")) if effects_file.exists() else {}
        except (OSError, json.JSONDecodeError):
            render_effects = {}
        image_program = bool(images and scenes_file.exists() and selected_audio)
        # A scene manifest is an explicit edit decision. Prefer its ordered stills
        # over incidental/reference MP4 files that may also live in the project.
        if image_program:
            media = [images[0]]
            replacement_audio = selected_audio
        elif videos:
            media = videos
            replacement_audio = selected_audio
        elif images:
            media = [images[0]] if scenes_file.exists() else images
            replacement_audio = selected_audio
        else:
            media = [selected_audio] if selected_audio else []
            replacement_audio = None
        lyrics = choose_lyrics(files)
        image_without_audio = bool(images and not videos and selected_audio is None)
        if len(media) != 1 or lyrics is None or image_without_audio:
            print(f"SKIP {folder.name}: needs lyrics plus one video, one audio file, or one image paired with one audio file")
            failures.append(folder.name)
            continue
        output = finished / f"{folder.name}-with-lyrics.mp4"
        style_file = folder / "style.txt"
        motion_plan_file = folder / "motion-plan.json"
        lyric_start_file = folder / "lyric-start.txt"
        if image_program and motion_plan_file.exists():
            try:
                scene_count = sum(
                    1 for row in scenes_file.read_text(encoding="utf-8-sig").splitlines()
                    if row.strip() and not row.lstrip().startswith("#")
                )
                motion_plan = json.loads(motion_plan_file.read_text(encoding="utf-8-sig"))
                motion_count = len(motion_plan.get("shots", []))
            except (OSError, ValueError, TypeError, json.JSONDecodeError) as error:
                print(f"ERROR {folder.name}: camera motion plan is unreadable: {error}")
                failures.append(folder.name)
                continue
            if scene_count != motion_count:
                print(
                    f"ERROR {folder.name}: camera preflight failed: "
                    f"{scene_count} scene(s) but {motion_count} motion instruction(s). "
                    "Re-save the project to regenerate the motion plan."
                )
                failures.append(folder.name)
                continue
            print(
                f"Camera preflight: {motion_count}/{scene_count} planned moves; "
                f"preset={motion_plan.get('preset', 'custom')}; version={motion_plan.get('version', 'unknown')}"
            )
        dependencies = ([*images, scenes_file] if scenes_file.exists() else [media[0]]) + [lyrics] + ([replacement_audio] if replacement_audio else []) + ([style_file] if style_file.exists() else []) + ([lyric_start_file] if lyric_start_file.exists() else []) + ([audio_lock_file] if audio_lock_file.exists() else [])
        if not args.reuse_subtitles and output.exists() and output.stat().st_mtime >= max(p.stat().st_mtime for p in dependencies):
            print(f"SKIP {folder.name}: output is already up to date")
            continue
        print(f"\nPROCESSING {folder.name}")
        title_file = folder / "title.txt"
        title = title_file.read_text(encoding="utf-8-sig").strip() if title_file.exists() else ""
        if not title:
            title = media[0].stem
        command = [sys.executable, str(root / "lyric_sync.py"), str(media[0]), str(lyrics), "-o", str(output), "--title", title]
        translation_file = folder / "lyrics-en.txt"
        if args.no_subtitles:
            command += ["--no-subtitles"]
        elif translation_file.exists():
            command += ["--translation", str(translation_file)]
        if args.preserve_audio:
            command += ["--preserve-audio"]
        if args.reuse_subtitles:
            command += ["--reuse-subtitles"]
        elif not args.no_subtitles:
            command += ["--require-reviewed-alignment"]
        if replacement_audio:
            command += ["--audio", str(replacement_audio)]
        if scenes_file.exists():
            command += ["--scenes", str(scenes_file)]
        if motion_plan_file.exists():
            command += ["--motion-plan", str(motion_plan_file)]
        # Synthetic haze is disabled globally. Real smoke footage can still be
        # composited through the smoke_plates list below.
        command += ["--mist-style", "none"]
        for raw_plate in render_effects.get("smoke_plates", []):
            plate = Path(str(raw_plate))
            if plate.is_file():
                command += ["--smoke-plate", str(plate)]
            else:
                print(f"WARNING {folder.name}: smoke plate not found: {plate}")
        if render_effects.get("strip_lyric_quotes"):
            command += ["--strip-lyric-quotes"]
        if style_file.exists():
            equalizer_style = style_file.read_text(encoding="utf-8-sig").strip().casefold()
            if equalizer_style:
                command += ["--equalizer-style", equalizer_style]
        if lyric_start_file.exists():
            lyric_start = lyric_start_file.read_text(encoding="utf-8-sig").strip()
            if lyric_start:
                command += ["--lyric-start", lyric_start]
        result = subprocess.run(command)
        if result.returncode:
            failures.append(folder.name)
        else:
            processed += 1

    print(f"\nFinished: {processed} song(s) processed; {len(failures)} failed or skipped due to missing files.")
    if failures:
        print("Check:", ", ".join(failures))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
