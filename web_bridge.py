"""Local HTTP bridge between the MP4toMTV web UI and the existing renderer."""
from __future__ import annotations

import json
import base64
import difflib
import hashlib
import io
import math
import mimetypes
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from datetime import datetime
from email.parser import BytesParser
from email.policy import default
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse

import requests
from PIL import Image, ImageOps
from youtube_publish import YOUTUBE_UPLOAD_SCOPE, authorize as authorize_youtube, organize_playlists as organize_youtube_playlists, scan_channel as scan_youtube_channel, upload_video as upload_youtube_video

ROOT = Path(__file__).resolve().parent
INPUT = ROOT / "input"
FINISHED = ROOT / "finished"
WARDROBE_LIBRARY = ROOT / "wardrobe-library"
CHARACTER_LIBRARY = ROOT / "character-library"
CHARACTER_MOVIE_LIBRARY = CHARACTER_LIBRARY / "character-movies"
SUPPORT_LIBRARY = ROOT / "support-elements"
JOBS: dict[str, subprocess.Popen] = {}
AI_JOBS: dict[str, dict] = {}
AI_JOB_STATE = ROOT / "work" / "image-jobs"
RENDER_METADATA: dict[str, dict[str, str]] = {}
AI_SETTINGS = ROOT / "work" / "ai-settings.json"
ENV_FILE = ROOT / ".env"
AUDIO_DNA = ROOT / "work" / "audio-dna"
TRANSCRIPTS = ROOT / "work" / "transcripts"
YOUTUBE_TOKEN = ROOT / "work" / "youtube-token.json"
YOUTUBE_JOB_STATE = ROOT / "work" / "youtube-jobs"
YOUTUBE_JOBS: dict[str, dict] = {}
SYSTEM_CAPTURE: dict[str, object] = {"recording": False}
FOOTAGE_LIBRARY = ROOT / "work" / "footage-library"
FOOTAGE_JOBS: dict[str, dict] = {}
OPENROUTER_VIDEO_JOBS: dict[str, dict] = {}
LONG_MV_JOBS: dict[str, dict] = {}
VIDEO_LEARNING = ROOT / "work" / "video-learning"
VIDEO_LEARNING_JOBS: dict[str, dict] = {}

DEFAULT_YOUTUBE_CHANNEL_HANDLE = "@music_story_ch"
DEFAULT_YOUTUBE_CHANNEL_URL = "https://www.youtube.com/@music_story_ch"
DEFAULT_YOUTUBE_PLAYLIST_URL = "https://www.youtube.com/playlist?list=PLPphBId782uf4IXJrLV1hv_iHAKjCkgiD"

SRT_TIME_RE = re.compile(r"(\d{2}):(\d{2}):(\d{2})[,.](\d{3})")
AUTO_LOUDNESS_THRESHOLD = -18.0
AUTO_LOUDNESS_TARGET = -16.0


def timestamped_srt_name(stem: str) -> str:
    """Return a sortable, collision-resistant local creation-time filename."""
    stamp = datetime.now().astimezone().strftime("%Y%m%d-%H%M%S-%f")[:-3]
    return f"{stem}-{stamp}.srt"


def save_versioned_review_cues(active_path: Path, cues: list[dict]) -> Path:
    """Save the active SRT and an immutable timestamped sibling."""
    save_review_cues(active_path, cues)
    version_path = active_path.with_name(timestamped_srt_name(active_path.stem))
    save_review_cues(version_path, cues)
    return version_path


def _integrated_loudness(path: Path) -> float | None:
    completed = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-vn", "-af",
         "loudnorm=I=-16:TP=-1:LRA=11:print_format=json", "-f", "null", os.devnull],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    for raw in reversed(re.findall(r"\{[\s\S]*?\}", completed.stderr)):
        try:
            value = float(json.loads(raw).get("input_i"))
            return value if math.isfinite(value) else None
        except (TypeError, ValueError, json.JSONDecodeError):
            continue
    return None


def _prepare_loudness_matched_track(source: Path, output: Path) -> dict:
    """Create a concat-safe AAC track, lifting only sources quieter than -18 LUFS."""
    measured = _integrated_loudness(source)
    adjusted = measured is not None and measured < AUTO_LOUDNESS_THRESHOLD
    audio_filter = f"loudnorm=I={AUTO_LOUDNESS_TARGET}:TP=-1:LRA=11" if adjusted else "anull"
    completed = subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", str(source), "-vn",
         "-af", audio_filter, "-c:a", "aac", "-b:a", "256k", "-ar", "48000",
         "-ac", "2", "-movflags", "+faststart", "-y", str(output)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if completed.returncode != 0:
        raise RuntimeError(completed.stderr.strip()[-1200:] or f"Could not prepare audio track {source.name}.")
    return {"input_lufs": round(measured, 2) if measured is not None else None,
            "adjusted": adjusted, "target_lufs": AUTO_LOUDNESS_TARGET if adjusted else None}


def _footage_probe(path: Path) -> dict:
    completed = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type,codec_name,width,height,r_frame_rate", "-of", "json", str(path)], capture_output=True, text=True, encoding="utf-8", errors="replace", check=True)
    payload = json.loads(completed.stdout)
    video = next((row for row in payload.get("streams", []) if row.get("codec_type") == "video"), {})
    return {"duration": round(float(payload.get("format", {}).get("duration") or 0), 2), "width": int(video.get("width") or 0), "height": int(video.get("height") or 0), "fps": video.get("r_frame_rate") or "", "codec": video.get("codec_name") or ""}


def _footage_atmosphere(preview: Path) -> list[str]:
    with Image.open(preview) as image:
        pixels = list(image.convert("RGB").resize((64, 36)).getdata())
    count = max(1, len(pixels)); red = sum(p[0] for p in pixels) / count; green = sum(p[1] for p in pixels) / count; blue = sum(p[2] for p in pixels) / count
    brightness = (red + green + blue) / 3
    tags = ["dark" if brightness < 82 else "bright" if brightness > 165 else "mid-tone"]
    tags += ["cool", "night"] if blue > red * 1.08 else (["warm", "sunset"] if red > blue * 1.12 else ["neutral"])
    return tags


def _scan_footage_job(job_id: str, folder_text: str) -> None:
    job = FOOTAGE_JOBS[job_id]
    try:
        folder = Path(folder_text).expanduser().resolve()
        if not folder.is_dir(): raise ValueError("Reference footage folder was not found.")
        files = sorted(item for item in folder.rglob("*") if item.is_file() and item.suffix.lower() in {".mp4", ".mov", ".mkv", ".avi", ".webm"})
        if not files: raise ValueError("No supported video files were found in this folder.")
        library_id = hashlib.sha1(str(folder).casefold().encode("utf-8")).hexdigest()[:12]
        library = FOOTAGE_LIBRARY / library_id; previews = library / "previews"; previews.mkdir(parents=True, exist_ok=True)
        items = []; job.update(status="running", total=len(files), completed=0, folder=str(folder))
        for index, path in enumerate(files):
            info = _footage_probe(path); key = hashlib.sha1(str(path).casefold().encode("utf-8")).hexdigest()[:16]; preview = previews / f"{key}.jpg"
            if not preview.exists() or preview.stat().st_mtime < path.stat().st_mtime:
                midpoint = max(0.25, min(max(0.25, info["duration"] - 0.25), info["duration"] * 0.45))
                subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-ss", f"{midpoint:.3f}", "-i", str(path), "-frames:v", "1", "-vf", "scale=640:-2", "-q:v", "4", "-y", str(preview)], capture_output=True, check=True)
            words = re.findall(r"[A-Za-z\u4e00-\u9fff]+", path.stem.lower()); tags = sorted(set(words + _footage_atmosphere(preview)))
            items.append({"id": key, "name": path.name, "path": str(path), "preview": preview.name, "tags": tags, **info}); job["completed"] = index + 1
        result = {"library_id": library_id, "folder": str(folder), "count": len(items), "items": items}
        (library / "index.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        FOOTAGE_LIBRARY.mkdir(parents=True, exist_ok=True); (FOOTAGE_LIBRARY / "latest.json").write_text(json.dumps({"library_id": library_id}), encoding="utf-8")
        job.update(status="completed", **result)
    except Exception as error: job.update(status="failed", error=str(error))


def _latest_footage_library() -> dict:
    latest = FOOTAGE_LIBRARY / "latest.json"
    if not latest.exists(): raise ValueError("Scan a reference footage folder first.")
    library_id = json.loads(latest.read_text(encoding="utf-8"))["library_id"]
    return json.loads((FOOTAGE_LIBRARY / library_id / "index.json").read_text(encoding="utf-8"))


def match_reference_footage(values: dict) -> dict:
    library = _latest_footage_library(); lyrics = str(values.get("lyrics", "")); count = max(4, min(30, int(values.get("count", 12))))
    sections = [line.strip() for line in lyrics.splitlines() if line.strip() and not re.match(r"^[\[【].*[\]】]$", line.strip())][:count] or ["Intro", "Verse", "Chorus", "Bridge", "Outro"]
    mood_map = {"雨": ["night", "cool", "dark"], "夜": ["night", "dark", "cool"], "月": ["night", "cool"], "冷": ["cool", "dark"], "孤": ["dark", "cool"], "伤": ["dark", "cool"], "暖": ["warm", "bright"], "爱": ["warm"], "夏": ["warm", "bright"], "光": ["bright", "warm"], "rain": ["night", "cool"], "night": ["night", "dark"], "love": ["warm"], "summer": ["warm", "bright"]}
    unused = list(library["items"]); matches = []
    for number, lyric in enumerate(sections, 1):
        desired = [tag for word, tags in mood_map.items() if word.casefold() in lyric.casefold() for tag in tags]
        ranked = sorted(unused, key=lambda item: (sum(tag in item.get("tags", []) for tag in desired), min(item.get("duration", 0), 20)), reverse=True)
        chosen = ranked[0] if ranked else library["items"][(number - 1) % len(library["items"])]
        if chosen in unused: unused.remove(chosen)
        matches.append({"number": number, "lyric": lyric, "desired": desired, "clip": chosen, "range_start": round(max(0, chosen["duration"] * .35), 2), "range_duration": round(min(6, max(3, chosen["duration"] * .3)), 2)})
    return {"library_id": library["library_id"], "folder": library["folder"], "matches": matches}


def generate_footage_character_frame(values: dict, uploads: dict[str, list[tuple[str, bytes]]]) -> dict:
    """Re-create one indexed footage frame with a user-selected character lock."""
    raw_title = str(values.get("title", "")).strip()
    library_id = Path(str(values.get("library", ""))).name
    preview_name = Path(str(values.get("preview", ""))).name
    lyric = str(values.get("lyric", "")).strip()
    extra_prompt = str(values.get("prompt", "")).strip()
    character_files = uploads.get("character") or []
    if not raw_title:
        raise ValueError("Enter or load a song title first.")
    if not library_id or not preview_name:
        raise ValueError("Choose a matched footage frame first.")
    if not character_files:
        raise ValueError("Choose a character from the Singleshot folder first.")
    preview = (FOOTAGE_LIBRARY / library_id / "previews" / preview_name).resolve()
    preview_root = (FOOTAGE_LIBRARY / library_id / "previews").resolve()
    if not preview.is_file() or preview_root not in preview.parents:
        raise ValueError("The selected footage preview was not found. Refresh the footage match.")
    openai_key, _ = ai_keys()
    if not openai_key:
        raise ValueError("OPENAI_API_KEY is not configured in the project .env file.")
    character_name, character_bytes = character_files[0]
    prompt = (
        "Create one original cinematic 16:9 music-video still. Attached image 1 is a scene and composition guide: "
        "preserve its location type, camera position, lens perspective, lighting direction, atmosphere, spatial layout and visible action, "
        "but do not copy or retain any recognizable person from it. Attached image 2 is the definitive recurring-character identity and wardrobe lock: "
        "use that adult person's recognizable face, exact hairstyle, apparent age, body proportions and complete visible clothing. "
        "Place the locked character naturally inside the scene performing a physically readable action appropriate to the composition; avoid idle standing and mannequin posing. "
        f"Emotional lyric context: {lyric or 'cinematic song moment'}. {extra_prompt} "
        "Keep anatomy realistic, hands coherent and the result visually distinct from other shots. No text, subtitles, logos or watermark."
    )
    generated = openai_image_request(
        openai_key, prompt,
        references=[(preview.name, preview.read_bytes()), (character_name, character_bytes)],
        safety_fallback_references=[(character_name, character_bytes)],
        model=str(values.get("model", "gpt-image-2")),
    )
    folder = INPUT / safe_name(raw_title) / "footage-character-frames"
    folder.mkdir(parents=True, exist_ok=True)
    shot_number = max(1, int(values.get("shot", 1)))
    filename = f"shot-{shot_number:02d}-{time.strftime('%Y%m%d-%H%M%S')}.png"
    output = folder / filename
    output.write_bytes(normalize_generated_image(generated))
    return {"saved": True, "name": f"footage-character-frames/{filename}", "path": str(output), "character": character_name}


def render_green_screen_character(values: dict, uploads: dict[str, list[tuple[str, bytes]]]) -> dict:
    """Composite a reusable chroma-key character clip over an indexed background clip."""
    raw_title = str(values.get("title", "")).strip()
    library_id = Path(str(values.get("library", ""))).name
    clip_id = str(values.get("clip_id", "")).strip()
    character_files = uploads.get("character_clip") or []
    library_asset = str(values.get("library_asset", "")).strip().replace("\\", "/")
    if not raw_title: raise ValueError("Enter or load a song title first.")
    if not library_id or not clip_id: raise ValueError("Choose a matched background clip first.")
    if not character_files and not library_asset: raise ValueError("Choose a character movie from the library or upload a green-screen clip first.")
    index_path = FOOTAGE_LIBRARY / library_id / "index.json"
    if not index_path.is_file(): raise ValueError("The footage library was not found. Scan it again.")
    library = json.loads(index_path.read_text(encoding="utf-8"))
    item = next((row for row in library.get("items", []) if row.get("id") == clip_id), None)
    if not item: raise ValueError("The selected background clip was not found in the index.")
    background = Path(item["path"]).resolve()
    if not background.is_file(): raise ValueError("The original background video is no longer available.")
    transparent_input = False
    if library_asset:
        character_path = (CHARACTER_MOVIE_LIBRARY / library_asset).resolve()
        library_root = CHARACTER_MOVIE_LIBRARY.resolve()
        if not character_path.is_file() or library_root not in character_path.parents:
            raise ValueError("The selected Character Movie Library asset was not found.")
        metadata_path = character_path.parent / "asset.json"
        if metadata_path.is_file():
            try:
                metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
                alpha_master = (character_path.parent / str(metadata.get("master", "character-alpha-master.mov"))).resolve()
                if alpha_master.is_file() and library_root in alpha_master.parents:
                    character_path = alpha_master
            except (OSError, ValueError, json.JSONDecodeError):
                pass
        filename = character_path.name
        suffix = character_path.suffix.lower()
        transparent_input = suffix in {".webm", ".mov"} and ("alpha" in filename.lower() or "master" in filename.lower())
    else:
        filename, character_data = character_files[0]
        suffix = Path(filename).suffix.lower()
    if suffix not in {".mp4", ".mov", ".mkv", ".webm", ".avi"}: raise ValueError("Character clip must be MP4, MOV, MKV, WEBM, or AVI.")
    start = max(0.0, float(values.get("start", 0)))
    duration = max(2.0, min(20.0, float(values.get("duration", 6))))
    similarity = max(0.01, min(0.8, float(values.get("similarity", 0.22))))
    key_color = re.sub(r"[^0-9A-Fa-f]", "", str(values.get("key_color", "00FF00")))[:6]
    if len(key_color) != 6:
        key_color = "00FF00"
    scale = max(0.2, min(1.4, float(values.get("scale", 0.78))))
    position = str(values.get("position", "center"))
    x_expr = {"left": "W*0.08", "center": "(W-w)/2", "right": "W-w-W*0.08"}.get(position, "(W-w)/2")
    work = ROOT / "work" / "chroma-temp" / uuid.uuid4().hex
    work.mkdir(parents=True, exist_ok=True)
    if not library_asset:
        character_path = work / f"character{suffix}"
        character_path.write_bytes(character_data)
    output_folder = INPUT / safe_name(raw_title) / "footage-composites"
    output_folder.mkdir(parents=True, exist_ok=True)
    shot_number = max(1, int(values.get("shot", 1)))
    output = output_folder / f"shot-{shot_number:02d}-chroma-{time.strftime('%Y%m%d-%H%M%S')}.mp4"
    fg_height = max(180, round(1080 * scale))
    foreground_filter = f"[1:v]format=rgba,scale=-2:{fg_height}[fg]" if transparent_input else f"[1:v]chromakey=0x{key_color}:{similarity:.3f}:0.080,despill=green,format=rgba,scale=-2:{fg_height}[fg]"
    filter_graph = f"[0:v]scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080[bg];{foreground_filter};[bg][fg]overlay=x={x_expr}:y=H-h:shortest=1:format=auto[v]"
    try:
        completed = subprocess.run([
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-ss", f"{start:.3f}", "-t", f"{duration:.3f}", "-i", str(background),
            "-stream_loop", "-1", "-i", str(character_path), "-filter_complex", filter_graph, "-map", "[v]", "-map", "0:a?",
            "-t", f"{duration:.3f}", "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "-y", str(output)
        ], capture_output=True, text=True, encoding="utf-8", errors="replace")
        if completed.returncode != 0: raise RuntimeError(completed.stderr.strip()[-1200:] or "FFmpeg chroma-key render failed.")
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return {"saved": True, "name": output.name, "path": str(output)}


def create_character_movie_asset(values: dict, uploads: dict[str, list[tuple[str, bytes]]]) -> dict:
    """Turn a solid-green character clip into reusable alpha video masters."""
    files = uploads.get("character_clip") or []
    if not files:
        raise ValueError("Choose a green-screen character clip first.")
    filename, data = files[0]
    suffix = Path(filename).suffix.lower()
    if suffix not in {".mp4", ".mov", ".mkv", ".webm", ".avi"}:
        raise ValueError("Character clip must be MP4, MOV, MKV, WEBM, or AVI.")
    asset_name = safe_name(str(values.get("name", "")).strip() or Path(filename).stem)
    action = safe_name(str(values.get("action", "custom")).strip() or "custom")
    similarity = max(0.01, min(0.8, float(values.get("similarity", 0.22))))
    asset_dir = CHARACTER_MOVIE_LIBRARY / action / f"{asset_name}-{time.strftime('%Y%m%d-%H%M%S')}"
    asset_dir.mkdir(parents=True, exist_ok=True)
    source = asset_dir / f"source{suffix}"
    source.write_bytes(data)
    alpha_webm = asset_dir / "character-alpha.webm"
    alpha_master = asset_dir / "character-alpha-master.mov"
    poster = asset_dir / "poster.png"
    key_filter = f"chromakey=0x00FF00:{similarity:.3f}:0.080,despill=green"
    commands = [
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", str(source), "-vf", f"{key_filter},format=yuva420p", "-an", "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-b:v", "0", "-crf", "24", "-auto-alt-ref", "0", "-y", str(alpha_webm)],
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", str(source), "-vf", f"{key_filter},format=yuva444p10le", "-an", "-c:v", "prores_ks", "-profile:v", "4", "-pix_fmt", "yuva444p10le", "-y", str(alpha_master)],
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-ss", "0.2", "-i", str(alpha_webm), "-frames:v", "1", "-y", str(poster)],
    ]
    try:
        for command in commands:
            completed = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace")
            if completed.returncode != 0:
                raise RuntimeError(completed.stderr.strip()[-1200:] or "FFmpeg could not create the transparent character movie.")
        metadata = {"name": asset_name, "action": action, "created": time.strftime("%Y-%m-%d %H:%M:%S"), "source": source.name, "webm": alpha_webm.name, "master": alpha_master.name, "poster": poster.name, "similarity": similarity}
        (asset_dir / "asset.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        shutil.rmtree(asset_dir, ignore_errors=True)
        raise
    return {"saved": True, "name": asset_name, "action": action, "asset": alpha_webm.relative_to(CHARACTER_MOVIE_LIBRARY).as_posix(), "master": str(alpha_master), "folder": str(asset_dir)}


def list_character_movies() -> list[dict]:
    CHARACTER_MOVIE_LIBRARY.mkdir(parents=True, exist_ok=True)
    assets = []
    for metadata_path in CHARACTER_MOVIE_LIBRARY.rglob("asset.json"):
        try:
            data = json.loads(metadata_path.read_text(encoding="utf-8"))
            webm = metadata_path.parent / str(data.get("webm", "character-alpha.webm"))
            poster = metadata_path.parent / str(data.get("poster", "poster.png"))
            if webm.is_file():
                assets.append({**data, "asset": webm.relative_to(CHARACTER_MOVIE_LIBRARY).as_posix(), "poster_asset": poster.relative_to(CHARACTER_MOVIE_LIBRARY).as_posix() if poster.is_file() else ""})
        except (OSError, ValueError):
            continue
    return sorted(assets, key=lambda item: item.get("created", ""), reverse=True)


def _media_duration(path: Path) -> float:
    value = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(path)], text=True, encoding="utf-8", errors="replace").strip()
    return max(0.0, float(value))


def _chapter_time(seconds: float) -> str:
    total = max(0, round(seconds)); hours, remainder = divmod(total, 3600); minutes, secs = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}" if hours else f"{minutes:02d}:{secs:02d}"


def _ass_time(seconds: float) -> str:
    centiseconds = max(0, round(seconds * 100)); hours, remainder = divmod(centiseconds, 360000)
    minutes, remainder = divmod(remainder, 6000); secs, centis = divmod(remainder, 100)
    return f"{hours}:{minutes:02d}:{secs:02d}.{centis:02d}"


def _ass_text(value: str) -> str:
    return value.replace("\\", "／").replace("{", "（").replace("}", "）").replace("\r", " ").replace("\n", " ").strip()


def _track_english_titles(track_names: list[str]) -> list[str]:
    """Translate a complete track list once; retain deterministic fallbacks when AI is unavailable."""
    fallbacks = [name if name.isascii() else f"Traditional Chinese Instrumental {index:02d}" for index, name in enumerate(track_names, 1)]
    try:
        openai_key, _ = ai_keys()
        if not openai_key:
            return fallbacks
        schema = {
            "type": "object", "additionalProperties": False,
            "properties": {"titles": {"type": "array", "minItems": len(track_names), "maxItems": len(track_names), "items": {"type": "string"}}},
            "required": ["titles"],
        }
        env = read_env_file()
        response = openai_response_request(openai_key, {
            "model": env.get("OPENAI_YOUTUBE_METADATA_MODEL") or env.get("OPENAI_STORYBOARD_MODEL") or "gpt-5.6-terra",
            "reasoning": {"effort": "low"}, "store": False,
            "input": [
                {"role": "developer", "content": "Translate music track titles into concise, natural English display titles. Preserve meaning and imagery. Return only the required structured data."},
                {"role": "user", "content": "Translate these titles in the same order. Use title case, no quotation marks, no numbering, and at most eight English words each:\n" + "\n".join(f"{index}. {name}" for index, name in enumerate(track_names, 1))},
            ],
            "text": {"format": {"type": "json_schema", "name": "track_english_titles", "strict": True, "schema": schema}},
        })
        payload = response.json()
        output_text = payload.get("output_text", "") or "".join(
            content.get("text", "") for item in payload.get("output", []) for content in item.get("content", []) if content.get("type") == "output_text"
        )
        translated = json.loads(output_text).get("titles", [])
        return [_shorten(translated[index], 80) or fallbacks[index] for index in range(len(track_names))]
    except Exception:
        return fallbacks


def _long_mv_worker(job_id: str, values: dict, uploads: dict[str, list[tuple[str, bytes]]]) -> None:
    job = LONG_MV_JOBS[job_id]
    project_dir: Path | None = None
    try:
        raw_title = str(values.get("title", "")).strip() or "中国传统音乐精选"
        title = safe_name(raw_title)
        audio_files = uploads.get("audio") or []
        if len(audio_files) < 2: raise ValueError("Choose at least two audio files for a long MV compilation.")
        allowed_audio = {".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg"}
        if any(Path(name).suffix.lower() not in allowed_audio for name, _ in audio_files): raise ValueError("Long MV supports MP3, WAV, M4A, AAC, FLAC and OGG audio.")
        project_dir = INPUT / title / "long-mv"; tracks_dir = project_dir / "tracks"
        tracks_dir.mkdir(parents=True, exist_ok=True)
        job.update(status="preparing", progress=5, title=title, folder=str(project_dir))
        tracks = []; elapsed = 0.0
        for index, (filename, data) in enumerate(audio_files, 1):
            suffix = Path(filename).suffix.lower(); track_name = Path(filename).stem.strip() or f"Track {index}"
            path = tracks_dir / f"{index:02d}-{safe_name(track_name)}{suffix}"; path.write_bytes(data)
            duration = _media_duration(path); tracks.append({"number": index, "name": track_name, "file": path.name, "duration": duration, "start": elapsed}); elapsed += duration
        if elapsed <= 1: raise ValueError("The selected audio files do not contain usable music.")
        track_cards = str(values.get("track_cards", "true")).strip().lower() not in {"0", "false", "no", "off"}
        card_duration = max(2.0, min(10.0, float(values.get("track_card_duration", 5.0))))
        try: supplied_english_titles = [str(item).strip() for item in json.loads(str(values.get("track_english_titles", "[]")))]
        except (TypeError, ValueError, json.JSONDecodeError): supplied_english_titles = []
        if track_cards:
            english_titles = supplied_english_titles if len(supplied_english_titles) == len(tracks) and all(supplied_english_titles) else _track_english_titles([str(row["name"]) for row in tracks])
            for row, english_title in zip(tracks, english_titles): row["english_title"] = english_title
        chapters = "\n".join(f"{_chapter_time(row['start'])} {row['name']}" for row in tracks)
        (project_dir / "chapters.txt").write_text(chapters, encoding="utf-8")
        prepared_dir = project_dir / "loudness-matched-tracks"; prepared_dir.mkdir(parents=True, exist_ok=True)
        for index, row in enumerate(tracks, 1):
            job.update(status=f"matching track loudness {index}/{len(tracks)}", progress=8 + round(6 * index / len(tracks)))
            prepared = prepared_dir / f"{index:02d}.m4a"
            row["loudness"] = _prepare_loudness_matched_track(tracks_dir / row["file"], prepared)
            row["prepared_file"] = prepared.name
        concat_file = project_dir / "audio-concat.txt"
        concat_file.write_text("\n".join(f"file '{(prepared_dir / row['prepared_file']).as_posix()}'" for row in tracks), encoding="utf-8")
        joined_audio = project_dir / "complete-program.m4a"; job.update(status="joining loudness-matched tracks", progress=15)
        completed = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(concat_file), "-vn", "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-movflags", "+faststart", "-y", str(joined_audio)], capture_output=True, text=True, encoding="utf-8", errors="replace")
        if completed.returncode != 0: raise RuntimeError(completed.stderr.strip()[-1400:] or "FFmpeg could not join the selected music.")
        backgrounds_dir = project_dir / "backgrounds"; backgrounds_dir.mkdir(parents=True, exist_ok=True)
        background_files = uploads.get("background") or []
        try: background_asset_ids = [str(value) for value in json.loads(str(values.get("background_assets", "[]"))) if str(value)]
        except (TypeError, ValueError, json.JSONDecodeError): background_asset_ids = []
        background_sources: list[Path] = []
        for index, (bg_name, bg_data) in enumerate(background_files, 1):
            stored = backgrounds_dir / f"uploaded-{index:02d}{Path(bg_name).suffix.lower()}"; stored.write_bytes(bg_data); background_sources.append(stored)
        if background_asset_ids:
            library = _latest_footage_library(); indexed = {str(row.get("id", "")): row for row in library.get("items", [])}
            for asset_id in background_asset_ids:
                item = indexed.get(asset_id)
                if not item: raise ValueError("One selected background video is no longer in the indexed footage library.")
                source = Path(str(item.get("path", ""))).resolve()
                if not source.is_file(): raise ValueError("A selected background video was moved or deleted. Scan the footage library again.")
                background_sources.append(source)
        background_dna = str(values.get("background_dna", "")).strip()
        if not background_sources:
            openai_key, _ = ai_keys()
            if not openai_key: raise ValueError("Choose backgrounds, or configure OPENAI_API_KEY to create one background per song.")
            for index, row in enumerate(tracks, 1):
                job.update(status=f"creating background {index}/{len(tracks)} for {row['name']}", progress=18 + round(14 * index / len(tracks)))
                prompt = "Create one wide 16:9 cinematic background plate for a traditional Chinese instrumental music track. " + f"Track title: {row['name']}. Selected visual DNA: {background_dna or 'Serene Chinese landscape, refined natural depth and elegant seasonal atmosphere.'} Make this scene compositionally distinct from the other songs. Keep a large usable space for a foreground musician. No people, no performers, no text, no logos, no watermark."
                background = backgrounds_dir / f"ai-{index:02d}-{safe_name(row['name'])}.png"; background.write_bytes(normalize_generated_image(openai_image_request(openai_key, prompt, model="gpt-image-2"))); background_sources.append(background)
        assigned_backgrounds = [background_sources[index % len(background_sources)] for index in range(len(tracks))]
        scenes_dir = project_dir / "background-scenes"; scenes_dir.mkdir(parents=True, exist_ok=True); scene_paths = []
        for index, (row, background) in enumerate(zip(tracks, assigned_backgrounds), 1):
            scene = scenes_dir / f"scene-{index:02d}.mp4"; bg_is_image = background.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
            scene_command = ["ffmpeg", "-hide_banner", "-loglevel", "error"] + (["-loop", "1", "-i", str(background)] if bg_is_image else ["-stream_loop", "-1", "-i", str(background)])
            scene_filter = "scale=2048:1152:force_original_aspect_ratio=increase,crop=1920:1080,zoompan=z='min(zoom+0.00008,1.06)':d=1:s=1920x1080:fps=30" if bg_is_image else "scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,fps=30"
            scene_command += ["-t", f"{row['duration']:.3f}", "-vf", scene_filter, "-an", "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p", "-y", str(scene)]
            completed = subprocess.run(scene_command, capture_output=True, text=True, encoding="utf-8", errors="replace")
            if completed.returncode != 0: raise RuntimeError(completed.stderr.strip()[-1200:] or f"Could not prepare background for {row['name']}.")
            scene_paths.append(scene); row["background"] = str(background)
        video_concat = project_dir / "background-concat.txt"; video_concat.write_text("\n".join(f"file '{path.as_posix()}'" for path in scene_paths), encoding="utf-8")
        background_program = project_dir / "complete-background.mp4"
        completed = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(video_concat), "-c", "copy", "-y", str(background_program)], capture_output=True, text=True, encoding="utf-8", errors="replace")
        if completed.returncode != 0: raise RuntimeError(completed.stderr.strip()[-1200:] or "Could not join the per-song backgrounds.")
        library_asset = str(values.get("character_asset", "")).strip().replace("\\", "/"); character: Path | None = None
        if library_asset:
            character = (CHARACTER_MOVIE_LIBRARY / library_asset).resolve(); library_root = CHARACTER_MOVIE_LIBRARY.resolve()
            if not character.is_file() or library_root not in character.parents: raise ValueError("The selected instrument character movie is no longer in the library.")
            metadata_path = character.parent / "asset.json"
            if metadata_path.is_file():
                try:
                    character_metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
                    alpha_master = (character.parent / str(character_metadata.get("master", "character-alpha-master.mov"))).resolve()
                    if alpha_master.is_file() and library_root in alpha_master.parents: character = alpha_master
                except (OSError, ValueError, json.JSONDecodeError):
                    pass
        output = FINISHED / f"{title}-with-lyrics.mp4"; output.parent.mkdir(parents=True, exist_ok=True)
        command = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", str(background_program)]
        input_count = 1
        if character: command += ["-stream_loop", "-1", "-i", str(character)]; input_count += 1
        command += ["-i", str(joined_audio)]; audio_index = input_count
        if character:
            scale = max(0.3, min(1.1, float(values.get("character_scale", 0.72)))); fg_height = round(1080 * scale); position = str(values.get("character_position", "right")); x_expr = {"left": "W*0.04", "center": "(W-w)/2", "right": "W-w-W*0.04"}.get(position, "W-w-W*0.04")
            graph = f"[0:v]setpts=PTS-STARTPTS[bg];[1:v]format=rgba,scale=-2:{fg_height},setpts=PTS-STARTPTS[fg];[bg][fg]overlay=x={x_expr}:y=H-h:shortest=0:format=auto[base]"
        else: graph = "[0:v]setpts=PTS-STARTPTS[base]"
        effect = str(values.get("effect", "validated-neon-mist")).strip()
        effect_strength = max(0.05, min(0.32, float(values.get("effect_strength", 0.24))))
        mist_boxes = [
            (120, 1180, 360, 170, 20), (520, 1390, 460, 210, 27), (1040, 1260, 380, 180, 23),
            (1450, 1510, 420, 200, 31), (760, 1740, 520, 230, 18), (1680, 1880, 300, 150, 25),
        ]
        mist_alpha = min(0.60, effect_strength * 1.65)
        mist_source = "color=c=black:s=1920x1080:r=30," + ",".join(
            f"drawbox=x={x}:y='mod({y}-t*{speed}\\,{1080 + height})-{height}':w={width}:h={height}:color=white@0.62:t=fill"
            for x, y, width, height, speed in mist_boxes
        ) + f",format=rgba,colorkey=black:0.08:0.08,gblur=sigma=58,colorchannelmixer=aa={mist_alpha:.3f}"
        neon_colors = ("0x66e7ff", "0xff5bd6", "0xffd166")
        particle_specs = [(25 + ((index * 269) % 1870), 1090 + ((index * 173) % 980), 5 + ((index * 7) % 10), 55 + ((index * 13) % 105), neon_colors[index % 3]) for index in range(48)]
        particle_alpha = min(1.0, effect_strength * 4.2)
        particle_source = "color=c=black:s=1920x1080:r=30," + ",".join(
            f"drawbox=x={x}:y='mod({y}-t*{speed}\\,1160)-40':w={size}:h={size}:color={color}@1.0:t=fill"
            for x, y, size, speed, color in particle_specs
        ) + f",format=rgba,colorkey=black:0.05:0.05,gblur=sigma=2.8,colorchannelmixer=aa={particle_alpha:.3f}"
        if effect == "validated-neon-mist":
            strength_scale = effect_strength / 0.24
            far_alpha = min(220, round(170 * strength_scale))
            near_alpha = min(190, round(145 * strength_scale))
            spectrum_alpha = min(0.92, 0.48 + effect_strength * 0.92)
            graph += (
                f";[{audio_index}:a:0]showfreqs=s=60x18:r=30:mode=bar:ascale=log:fscale=log:averaging=2:colors=white,"
                "scale=1440:252:flags=neighbor,format=rgba,colorkey=black:0.04:0.08,"
                f"geq=r='55+170*X/W':g='205-95*X/W':b='255':a='if(lt(mod(X\\,24)\\,19)*lt(mod(Y\\,14)\\,9)\\,alpha(X\\,Y)*{spectrum_alpha:.3f}\\,0)'[validatedspectrum];"
                "[base][validatedspectrum]overlay=(W-w)/2:H-h-90[validatedbase];"
                "nullsrc=s=1920x1080:r=30,format=rgba,"
                f"geq=r='132+18*sin(X/300+N/60)':g='166+22*sin(X/360-N/74)':b='225':a='if(gt(Y\\,H*0.30)\\,{far_alpha}*pow((Y-H*0.30)/(H*0.70)\\,0.52)*(0.62+0.20*sin(X/240+(Y+N*6)/135)+0.18*sin(X/460-(Y+N*4)/185))\\,0)',"
                "gblur=sigma=55[validatedmistfar];"
                "[validatedbase][validatedmistfar]overlay=shortest=1:format=auto[validatedmistbase];"
                "nullsrc=s=1920x1080:r=30,format=rgba,"
                f"geq=r='185':g='205':b='244':a='if(gt(Y\\,H*0.60)\\,{near_alpha}*pow((Y-H*0.60)/(H*0.40)\\,0.48)*(0.64+0.36*sin(X/175+(Y+N*9)/105))\\,0)',"
                "gblur=sigma=38[validatedmistnear];"
                "[validatedmistbase][validatedmistnear]overlay=shortest=1:format=auto[validated0]"
            )
            validated_particles = [
                (34, 102, 231, 255, 220, 95, 90, 38, 0.72, 118, 40),
                (26, 255, 91, 214, 215, 62, 245, 46, 0.51, 82, 470),
                (42, 255, 209, 102, 210, 145, 405, 55, 0.42, 147, 760),
                (22, 150, 238, 255, 225, 46, 575, 34, 0.83, 101, 230),
                (38, 210, 150, 255, 205, 120, 735, 62, 0.37, 69, 910),
                (28, 255, 236, 170, 220, 72, 895, 41, 0.64, 132, 610),
                (46, 102, 210, 255, 195, 170, 1055, 66, 0.33, 91, 110),
                (24, 255, 120, 225, 225, 54, 1220, 36, 0.77, 158, 820),
                (36, 255, 218, 120, 210, 105, 1380, 53, 0.48, 76, 350),
                (30, 122, 238, 255, 220, 82, 1535, 43, 0.58, 124, 980),
                (40, 222, 165, 255, 205, 132, 1690, 58, 0.39, 96, 540),
                (20, 255, 245, 200, 230, 38, 1830, 28, 0.91, 171, 690),
            ]
            for index, (size, red, green, blue, alpha, spread, x, drift, drift_speed, rise_speed, offset) in enumerate(validated_particles, start=1):
                center = size / 2
                previous = f"validated{index - 1}"
                current = "v" if index == len(validated_particles) else f"validated{index}"
                graph += (
                    f";nullsrc=s={size}x{size}:r=30,format=rgba,"
                    f"geq=r='{red}':g='{green}':b='{blue}':a='{alpha}*exp(-((X-{center})*(X-{center})+(Y-{center})*(Y-{center}))/{spread})'[validatedparticle{index}];"
                    f"[{previous}][validatedparticle{index}]overlay=x='{x}+{drift}*sin(t*{drift_speed}+{index * 0.37:.2f})':"
                    f"y='H-mod({rise_speed}*t+{offset}\\,H+100)'[{current}]"
                )
        elif effect in {"neon-particles-original", "neon-particles-high"}:
            neon_alpha = min(0.92, 0.50 + effect_strength * 1.35)
            graph += (
                f";[{audio_index}:a:0]showfreqs=s=60x18:r=30:mode=bar:ascale=log:fscale=log:averaging=2:colors=white,"
                "scale=1440:252:flags=neighbor,format=rgba,colorkey=black:0.04:0.08,"
                f"geq=r='70+185*X/W':g='215-115*X/W':b='255':a='if(lt(mod(X\\,24)\\,19)*lt(mod(Y\\,14)\\,9)\\,alpha(X\\,Y)*{neon_alpha:.3f}\\,0)'[neonvisual];"
                "[neonvisual]split=3[neonsharp][neonglowsrc][neonreflectsrc];"
                "[neonglowsrc]gblur=sigma=5,colorchannelmixer=aa=0.50[neonglow];"
                "[neonreflectsrc]vflip,crop=iw:70:0:0,gblur=sigma=2,colorchannelmixer=aa=0.20[neonreflection];"
                "[base][neonglow]overlay=(W-w)/2:H-h-120[neonlit];"
                "[neonlit][neonsharp]overlay=(W-w)/2:H-h-120[neonbars];"
                "[neonbars][neonreflection]overlay=(W-w)/2:H-120[neonbase];"
                "nullsrc=s=375x32:r=30,format=rgba,"
                "geq=r='110+145*X/W':g='225-95*X/W':b='255':"
                "a='if(lt(abs(mod(sin(X*12.9898+floor(Y+N/8)*78.233)*43758.5453\\,1))\\,0.0035)*lt(abs(Y-18)\\,11)\\,225\\,0)',"
                "scale=1500:128:flags=neighbor[neonparticles];"
                "[neonparticles]split=2[neonparticlesharp][neonparticleglowsrc];"
                "[neonparticleglowsrc]gblur=sigma=4,colorchannelmixer=aa=0.62[neonparticleglow];"
                "[neonbase][neonparticleglow]overlay=(W-w)/2:H-270[neonparticlelit];"
                "[neonparticlelit][neonparticlesharp]overlay=(W-w)/2:H-270[v]"
            )
            if effect == "neon-particles-high":
                graph = graph.rsplit("[v]", 1)[0] + f"[neonoriginal];{particle_source}[highparticles];[neonoriginal][highparticles]overlay=shortest=1:format=auto[v]"
        elif effect == "rising-mist":
            graph += f";{mist_source}[mist];[base][mist]overlay=shortest=1:format=auto[v]"
        elif effect == "floating-particles":
            graph += f";{particle_source}[particles];[base][particles]overlay=shortest=1:format=auto[v]"
        elif effect == "rising-mist-particles":
            graph += f";{mist_source}[mist];[base][mist]overlay=shortest=1:format=auto[mistbase];{particle_source}[particles];[mistbase][particles]overlay=shortest=1:format=auto[v]"
        else:
            graph += ";[base]null[v]"
        video_label = "v"
        if track_cards:
            cards_path = project_dir / "track-change-cards.ass"
            card_events = []
            track_total = len(tracks)
            for row in tracks:
                card_start = float(row["start"]); card_end = min(card_start + card_duration, card_start + float(row["duration"]))
                english_title = _ass_text(str(row.get("english_title", "")))
                card_text = f"{{\\fad(320,520)}}{{\\fs26}}NOW PLAYING  ·  {int(row['number']):02d} / {track_total:02d}{{\\fs48}}\\N{_ass_text(str(row['name']))}{{\\fs27}}{{\\c&HDFEFFF&}}\\N{english_title}"
                card_events.append(f"Dialogue: 0,{_ass_time(card_start)},{_ass_time(card_end)},TrackCard,,0,0,0,,{card_text}")
            cards_path.write_text(
                "[Script Info]\nScriptType: v4.00+\nPlayResX: 1920\nPlayResY: 1080\nScaledBorderAndShadow: yes\n\n"
                "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
                "Style: TrackCard,Microsoft YaHei,48,&H00FFFFFF,&H00FFFFFF,&H00202020,&H98000000,-1,0,0,0,100,100,0,0,3,14,0,1,92,92,300,1\n\n"
                "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n" + "\n".join(card_events) + "\n",
                encoding="utf-8-sig",
            )
            filter_cards_path = str(cards_path.resolve()).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")
            graph += f";[v]subtitles=filename='{filter_cards_path}'[vcard]"
            video_label = "vcard"
        job.update(status="rendering long MV", progress=35)
        command += ["-filter_complex", graph, "-map", f"[{video_label}]", "-map", f"{audio_index}:a:0", "-t", f"{elapsed:.3f}", "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart", "-y", str(output)]
        completed = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if completed.returncode != 0: raise RuntimeError(completed.stderr.strip()[-1600:] or "FFmpeg long MV render failed.")
        metadata_values = {"title": raw_title, "lyrics": chapters, "music_style": str(values.get("music_style", "Traditional Chinese instrumental music, guzheng, healing and cinematic")), "mv_theme": str(values.get("mv_theme", "Instrument performance across serene Chinese landscapes")), "target_audience": str(values.get("target_audience", "Listeners of Chinese traditional, guzheng, healing and study music")), "language": "Chinese / instrumental"}
        try: metadata = generate_youtube_metadata(metadata_values)
        except Exception:
            metadata = {"title": f"{raw_title}｜中国传统音乐 · 古筝治愈系长篇合集", "description": "一段适合放松、阅读与安静陪伴的中国传统音乐旅程。\n\nA serene journey through traditional Chinese instrumental music, created for relaxation, reading, study, meditation, and quiet moments. Let the guzheng melodies and cinematic landscapes bring calm, focus, and a gentle sense of escape.", "youtube_tags": ["中国传统音乐", "古筝", "古风音乐", "Chinese traditional music", "Guzheng", "healing music", "study music", "relaxing music", "instrumental music", "中国音乐", "东方音乐", "背景音乐", "长篇音乐", "冥想音乐", "SUNO"], "hashtags": ["#中国传统音乐", "#古筝", "#古风音乐", "#ChineseMusic", "#SUNO"]}
        youtube_description = str(metadata.get("description", "")).strip()
        if chapters not in youtube_description: youtube_description = f"{youtube_description}\n\n曲目 / Chapters\n{chapters}".strip()
        hashtags = " ".join(metadata.get("hashtags", []))
        if hashtags and hashtags not in youtube_description: youtube_description += f"\n\n{hashtags}"
        yt_title = str(metadata.get("title", raw_title))[:100]
        (FINISHED / f"{title}-youtube-title.txt").write_text(yt_title, encoding="utf-8"); (FINISHED / f"{title}-youtube-description.txt").write_text(youtube_description[:5000], encoding="utf-8")
        manifest = {"version": 1, "type": "quick-long-mv", "title": raw_title, "safe_title": title, "created": time.strftime("%Y-%m-%d %H:%M:%S"), "duration": elapsed, "tracks": tracks, "chapters": chapters, "backgrounds": [str(path) for path in assigned_backgrounds], "background_dna_id": str(values.get("background_dna_id", "")), "background_dna": str(values.get("background_dna", "")), "character_asset": library_asset, "effect": effect, "effect_strength": effect_strength, "track_cards": track_cards, "track_card_duration": card_duration, "output": str(output), "youtube": {"title": yt_title, "description": youtube_description[:5000], "tags": metadata.get("youtube_tags", []), "playlist": str(values.get("playlist", "中国传统音乐 · 古筝治愈音乐"))}}
        (project_dir / "project.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        job.update(status="completed", progress=100, output=str(output), duration=elapsed, chapters=chapters, metadata=manifest["youtube"], title=title)
    except Exception as error: job.update(status="failed", error=str(error), progress=0, folder=str(project_dir) if project_dir else "")


def start_long_mv(values: dict, uploads: dict[str, list[tuple[str, bytes]]]) -> dict:
    job_id = uuid.uuid4().hex; LONG_MV_JOBS[job_id] = {"status": "starting", "progress": 0, "error": ""}
    threading.Thread(target=_long_mv_worker, args=(job_id, values, uploads), daemon=True).start()
    return {"job": job_id, "status": "starting"}


def list_long_mv_projects() -> list[dict]:
    projects = []
    for manifest_path in INPUT.glob("*/long-mv/project.json"):
        try:
            data = json.loads(manifest_path.read_text(encoding="utf-8"))
            output = Path(str(data.get("output", "")))
            projects.append({
                "title": str(data.get("title", manifest_path.parent.parent.name)),
                "safe_title": str(data.get("safe_title", manifest_path.parent.parent.name)),
                "created": str(data.get("created", "")), "duration": float(data.get("duration", 0)),
                "track_count": len(data.get("tracks", [])), "output_exists": output.is_file(),
            })
        except (OSError, ValueError, TypeError):
            continue
    return sorted(projects, key=lambda row: row.get("created", ""), reverse=True)


def load_long_mv_project(safe_title: str) -> dict:
    folder = (INPUT / safe_name(safe_title) / "long-mv").resolve(); root = INPUT.resolve()
    manifest = folder / "project.json"
    if root not in folder.parents or not manifest.is_file(): raise ValueError("Saved Long MV project was not found.")
    data = json.loads(manifest.read_text(encoding="utf-8")); output = Path(str(data.get("output", "")))
    data["output_exists"] = output.is_file(); data["folder"] = str(folder)
    return data


def _openrouter_video_worker(local_job_id: str, model: str, prompt: str, duration: int, resolution: str, references: list[tuple[str, bytes]], last_frames: list[tuple[str, bytes]], motion_type: str, image_mode: str) -> None:
    job = OPENROUTER_VIDEO_JOBS[local_job_id]
    try:
        key = read_env_file().get("OPENROUTER_API_KEY", "").strip()
        if not key:
            raise ValueError("OPENROUTER_API_KEY is not configured in the project .env file.")
        headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json", "HTTP-Referer": "http://127.0.0.1:3002", "X-Title": "MP4MTV"}
        job.update(status="submitting")
        payload = {"model": model, "prompt": prompt, "aspect_ratio": "16:9", "duration": duration, "resolution": resolution, "generate_audio": False}
        if references:
            encoded_references = []
            for filename, data in references[:7]:
                media_type = mimetypes.guess_type(filename)[0] or "image/png"
                encoded_references.append({"type": "image_url", "image_url": {"url": f"data:{media_type};base64,{base64.b64encode(data).decode('ascii')}"}})
            if image_mode in {"first_frame", "frame_to_frame"}:
                payload["frame_images"] = [{**encoded_references[0], "frame_type": "first_frame"}]
                if image_mode == "frame_to_frame" and last_frames:
                    last_filename, last_data = last_frames[0]
                    last_media_type = mimetypes.guess_type(last_filename)[0] or "image/png"
                    last_encoded = {"type": "image_url", "image_url": {"url": f"data:{last_media_type};base64,{base64.b64encode(last_data).decode('ascii')}"}, "frame_type": "last_frame"}
                    payload["frame_images"].append(last_encoded)
                # Additional images remain identity/style references. The first image
                # is the exact opening frame and therefore drives true image-to-video.
                if len(encoded_references) > 1:
                    payload["input_references"] = encoded_references[1:]
            else:
                payload["input_references"] = encoded_references
        response = requests.post("https://openrouter.ai/api/v1/videos", headers=headers, json=payload, timeout=90)
        if response.status_code >= 400:
            raise RuntimeError(f"OpenRouter {response.status_code}: {response.text[:800]}")
        submitted = response.json(); polling_url = str(submitted.get("polling_url", ""))
        if polling_url.startswith("/"): polling_url = "https://openrouter.ai" + polling_url
        if not polling_url: raise RuntimeError("OpenRouter returned no polling URL.")
        job.update(status="queued", remote_job_id=submitted.get("id", ""))
        for _ in range(180):
            if job.get("cancelled"): return
            time.sleep(5)
            polled = requests.get(polling_url, headers={"Authorization": f"Bearer {key}"}, timeout=60)
            if polled.status_code >= 400: raise RuntimeError(f"OpenRouter polling failed ({polled.status_code}): {polled.text[:800]}")
            state = polled.json(); status = str(state.get("status", "")).lower()
            job.update(status=("downloading" if status == "completed" else status) or "processing")
            if status == "failed": raise RuntimeError(str(state.get("error") or "OpenRouter video generation failed."))
            if status == "completed":
                asset_slug = "guzheng-performance" if motion_type == "instrument" else "walking-couple"
                output_dir = CHARACTER_MOVIE_LIBRARY / "generated" / f"{asset_slug}-{time.strftime('%Y%m%d-%H%M%S')}"; output_dir.mkdir(parents=True, exist_ok=True)
                output = output_dir / "source.mp4"
                content_url = f"https://openrouter.ai/api/v1/videos/{submitted.get('id')}/content"
                media = requests.get(content_url, headers={"Authorization": f"Bearer {key}"}, timeout=180)
                if media.status_code >= 400: raise RuntimeError(f"OpenRouter download failed ({media.status_code}).")
                output.write_bytes(media.content)
                alpha_webm = output_dir / "character-alpha.webm"; alpha_master = output_dir / "character-alpha-master.mov"; poster = output_dir / "poster.png"
                key_filter = "chromakey=0x00FF00:0.220:0.080,despill=green"
                post_commands = [
                    ["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", str(output), "-vf", f"{key_filter},format=yuva420p", "-an", "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-b:v", "0", "-crf", "24", "-auto-alt-ref", "0", "-y", str(alpha_webm)],
                    ["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", str(output), "-vf", f"{key_filter},format=yuva444p10le", "-an", "-c:v", "prores_ks", "-profile:v", "4", "-pix_fmt", "yuva444p10le", "-y", str(alpha_master)],
                    ["ffmpeg", "-hide_banner", "-loglevel", "error", "-ss", "0.2", "-i", str(alpha_webm), "-frames:v", "1", "-y", str(poster)],
                ]
                for command in post_commands:
                    processed = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace")
                    if processed.returncode != 0: raise RuntimeError(processed.stderr.strip()[-800:] or "Transparent post-processing failed.")
                metadata = {"name": "Guzheng performance loop" if motion_type == "instrument" else "OpenRouter couple motion", "action": "instrument-guzheng-loop-candidate" if motion_type == "instrument" else "walking-loop-candidate", "created": time.strftime("%Y-%m-%d %H:%M:%S"), "source": output.name, "webm": alpha_webm.name, "master": alpha_master.name, "poster": poster.name, "similarity": 0.22, "model": model, "motion_validation": "review-required"}
                (output_dir / "asset.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
                job.update(status="completed", path=str(output), asset=alpha_webm.relative_to(CHARACTER_MOVIE_LIBRARY).as_posix(), name=output.name, cost=(state.get("usage") or {}).get("cost"))
                return
        raise TimeoutError("OpenRouter video generation did not finish within 15 minutes.")
    except Exception as error:
        job.update(status="failed", error=str(error))


def start_openrouter_character_video(values: dict, uploads: dict[str, list[tuple[str, bytes]]] | None = None) -> dict:
    model = str(values.get("model", "minimax/hailuo-3-max")).strip()
    allowed = {"minimax/hailuo-3", "minimax/hailuo-3-max", "x-ai/grok-imagine-video"}
    if model not in allowed: raise ValueError("Unsupported OpenRouter video model.")
    prompt = str(values.get("prompt", "")).strip()
    if not prompt: raise ValueError("Enter a character motion prompt.")
    motion_type = str(values.get("motion_type", "walk")).strip().lower()
    if motion_type not in {"walk", "instrument"}: raise ValueError("Unsupported character motion type.")
    image_mode = str(values.get("image_mode", "first_frame")).strip().lower()
    if image_mode not in {"first_frame", "frame_to_frame", "reference"}: raise ValueError("Unsupported image guidance mode.")
    if motion_type == "walk":
        prompt += (
        " Mandatory continuous-walk constraint: both adults must walk in place for every second of the clip, as if on an invisible treadmill. "
        "Each person must complete at least four clearly visible alternating left-right steps with full foot lift, forward swing, landing, opposite-foot "
        "repeat, knee articulation, weight transfer, and natural counter-swinging arms. Never stop, stand still, pose, sway, freeze, or pause for a glance. "
        "Keep the pelvis and body center fixed in screen coordinates with no travel. The final walking phase must match the opening phase for repetition. "
        "Couple blocking requirement: keep them shoulder-to-shoulder with almost no space between them and holding inside hands throughout. Express affection "
        "only through close spacing, synchronized cadence, relaxed smiles, and comfortable shared body language; intimacy must never interrupt locomotion. "
        "They are lovers, not unrelated models. Never separate them or arrange them as a static lineup. Keep all intimacy non-explicit and music-video suitable."
        )
    else:
        prompt += (
            " Mandatory guzheng-performance constraint: the adult performer plays continuously for every second. The right hand performs small, readable "
            "alternating plucks while the left hand presses and releases strings for gentle vibrato. Preserve her exact face, hairstyle, ornaments, hanfu, "
            "body proportions, and seated position. Keep the complete guzheng, string layout, bridges, stand, and seat rigid and unchanged. Use only subtle "
            "breathing, one natural blink, slight sleeve response, and coordinated finger and wrist motion. No camera motion, zoom, scene change, new props, "
            "extra fingers, warped hands, moving bridges, bending instrument, or background detail. Keep the flat chroma-green background uniform. End with "
            "hands, wrists, sleeves, head, and torso close to their opening positions so the five-second clip can loop seamlessly."
        )
    duration = max(5, min(15, int(values.get("duration", 5))))
    references = (uploads or {}).get("character") or []
    last_frames = (uploads or {}).get("last_frame") or []
    if image_mode == "frame_to_frame" and not last_frames:
        raise ValueError("Choose a last-frame image for frame-to-frame animation.")
    if references and model == "minimax/hailuo-3-max":
        raise ValueError("MiniMax H3 Max does not support character references. Choose MiniMax H3 or Grok Imagine Video.")
    resolution = "720p" if model == "x-ai/grok-imagine-video" else ("2K" if model == "minimax/hailuo-3" else "768p")
    local_job_id = uuid.uuid4().hex
    OPENROUTER_VIDEO_JOBS[local_job_id] = {"status": "starting", "model": model}
    OPENROUTER_VIDEO_JOBS[local_job_id]["reference_count"] = len(references) + len(last_frames)
    threading.Thread(target=_openrouter_video_worker, args=(local_job_id, model, prompt, duration, resolution, references, last_frames, motion_type, image_mode), daemon=True).start()
    return {"job": local_job_id, "status": "starting"}


def srt_seconds(value: str) -> float:
    match = SRT_TIME_RE.search(value)
    if not match:
        raise ValueError(f"Invalid subtitle time: {value}")
    hours, minutes, seconds, millis = map(int, match.groups())
    return hours * 3600 + minutes * 60 + seconds + millis / 1000


def seconds_srt(value: float) -> str:
    total = max(0, round(float(value) * 1000))
    hours, total = divmod(total, 3_600_000)
    minutes, total = divmod(total, 60_000)
    seconds, millis = divmod(total, 1_000)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d},{millis:03d}"


def parse_review_srt(text: str) -> list[dict]:
    cues = []
    for block in re.split(r"\r?\n\s*\r?\n", text.lstrip("\ufeff").strip()):
        rows = block.splitlines()
        timing_index = next((index for index, row in enumerate(rows) if "-->" in row), None)
        if timing_index is None:
            continue
        left, right = rows[timing_index].split("-->", 1)
        text = "\n".join(rows[timing_index + 1:]).strip()
        if text:
            cues.append({"start": srt_seconds(left), "end": srt_seconds(right), "text": text})
    return cues


def authoritative_lyric_text(folder: Path) -> str:
    """Return the project's authored lyrics; speech recognition is never authoritative."""
    for name in ("lyrics.txt", "lyrics-traditional.txt", "lyrics-simplified.txt"):
        path = folder / name
        if path.is_file():
            return path.read_text(encoding="utf-8-sig").strip()
    return ""


def lyric_text_fidelity(cues: list[dict], authored: str) -> float:
    """Score imported subtitle words against authored lyrics while ignoring segmentation."""
    def compact(value: str) -> str:
        return "".join(re.findall(r"[\w\u3400-\u9fff]+", value.lower(), flags=re.UNICODE))

    candidate = compact("\n".join(str(cue.get("text", "")) for cue in cues))
    reference = compact(authored)
    if not candidate or not reference:
        return 0.0
    return difflib.SequenceMatcher(None, candidate, reference, autojunk=False).ratio()


def read_review_cues(path: Path) -> list[dict]:
    return parse_review_srt(path.read_text(encoding="utf-8-sig"))


def save_review_cues(path: Path, cues: list[dict]) -> None:
    if not cues:
        raise ValueError("At least one lyric cue is required.")
    blocks = []
    previous_start = -1.0
    for index, cue in enumerate(cues, 1):
        start, end = float(cue["start"]), float(cue["end"])
        text = str(cue["text"]).strip()
        if not text or start < 0 or end <= start or start < previous_start:
            raise ValueError(f"Invalid timing or empty lyric at line {index}.")
        blocks.append(f"{index}\n{seconds_srt(start)} --> {seconds_srt(end)}\n{text}\n")
        previous_start = start
    path.write_text("\n".join(blocks), encoding="utf-8-sig")


NINE_SHOT_CAMERA_MOVES = [
    {"intent": "push toward the eye-line gap", "hold_seconds": 0.4, "move_seconds": 3.2, "zoom_start": 1.00, "zoom_end": 1.14, "x_start": 0.50, "x_end": 0.62, "y_start": 0.48, "y_end": 0.44},
    {"intent": "pull back to reveal the environment", "hold_seconds": 0.4, "move_seconds": 3.2, "zoom_start": 1.15, "zoom_end": 1.02, "x_start": 0.60, "x_end": 0.50, "y_start": 0.44, "y_end": 0.48},
    {"intent": "push toward hands or the emotional object", "hold_seconds": 0.4, "move_seconds": 3.2, "zoom_start": 1.00, "zoom_end": 1.14, "x_start": 0.42, "x_end": 0.58, "y_start": 0.38, "y_end": 0.62},
    {"intent": "pull into distance across the frame", "hold_seconds": 0.4, "move_seconds": 3.2, "zoom_start": 1.16, "zoom_end": 1.02, "x_start": 0.75, "x_end": 0.25, "y_start": 0.48, "y_end": 0.44},
    {"intent": "lateral tracking move", "hold_seconds": 0.4, "move_seconds": 3.2, "zoom_start": 1.10, "zoom_end": 1.10, "x_start": 0.15, "x_end": 0.85, "y_start": 0.48, "y_end": 0.48},
    {"intent": "vertical reframe toward the symbolic detail", "hold_seconds": 0.4, "move_seconds": 3.2, "zoom_start": 1.08, "zoom_end": 1.14, "x_start": 0.50, "x_end": 0.50, "y_start": 0.20, "y_end": 0.80},
    {"intent": "restrained intimate push", "hold_seconds": 0.4, "move_seconds": 3.2, "zoom_start": 1.03, "zoom_end": 1.12, "x_start": 0.45, "x_end": 0.55, "y_start": 0.50, "y_end": 0.50},
    {"intent": "diagonal pullback", "hold_seconds": 0.4, "move_seconds": 3.2, "zoom_start": 1.16, "zoom_end": 1.02, "x_start": 0.80, "x_end": 0.20, "y_start": 0.70, "y_end": 0.30},
    {"intent": "final slow pullback and release", "hold_seconds": 0.4, "move_seconds": 3.2, "zoom_start": 1.17, "zoom_end": 1.01, "x_start": 0.55, "x_end": 0.50, "y_start": 0.42, "y_end": 0.50},
]

NORTHERN_EXPEDITION_CAMERA_MOVES = [
    {"intent": "establish Hanzhong then travel north with the raised banners", "hold_seconds": 0.55, "move_seconds": 4.2, "zoom_start": 1.03, "zoom_end": 1.12, "x_start": 0.38, "x_end": 0.62, "y_start": 0.48, "y_end": 0.44},
    {"intent": "restrained push into Zhuge Liang's unwavering eyes", "hold_seconds": 0.45, "move_seconds": 3.8, "zoom_start": 1.02, "zoom_end": 1.16, "x_start": 0.48, "x_end": 0.55, "y_start": 0.46, "y_end": 0.40},
    {"intent": "slow pullback revealing the army as a small northbound diagonal", "hold_seconds": 0.35, "move_seconds": 4.6, "zoom_start": 1.18, "zoom_end": 1.02, "x_start": 0.42, "x_end": 0.58, "y_start": 0.54, "y_end": 0.46},
    {"intent": "map-to-army command move along the northward axis", "hold_seconds": 0.35, "move_seconds": 4.0, "zoom_start": 1.13, "zoom_end": 1.08, "x_start": 0.34, "x_end": 0.68, "y_start": 0.62, "y_end": 0.44},
    {"intent": "near-still strategic pause across the enemy distance", "hold_seconds": 0.75, "move_seconds": 3.6, "zoom_start": 1.04, "zoom_end": 1.08, "x_start": 0.45, "x_end": 0.55, "y_start": 0.47, "y_end": 0.45},
    {"intent": "soldier-height lateral track with banners against the wind", "hold_seconds": 0.30, "move_seconds": 4.4, "zoom_start": 1.10, "zoom_end": 1.10, "x_start": 0.28, "x_end": 0.74, "y_start": 0.50, "y_end": 0.48},
    {"intent": "controlled two-shot push for the Jiang Wei eye-line handoff", "hold_seconds": 0.50, "move_seconds": 4.0, "zoom_start": 1.03, "zoom_end": 1.14, "x_start": 0.44, "x_end": 0.57, "y_start": 0.47, "y_end": 0.43},
    {"intent": "descend from broken supply road to the revised map route", "hold_seconds": 0.35, "move_seconds": 4.2, "zoom_start": 1.07, "zoom_end": 1.14, "x_start": 0.40, "x_end": 0.62, "y_start": 0.30, "y_end": 0.68},
    {"intent": "diagonal reveal from Huang Zhong to the layered ghost ranks", "hold_seconds": 0.45, "move_seconds": 4.2, "zoom_start": 1.05, "zoom_end": 1.14, "x_start": 0.30, "x_end": 0.70, "y_start": 0.62, "y_end": 0.40},
    {"intent": "arrow-led Wei River pullback revealing the northbound ghost army", "hold_seconds": 0.45, "move_seconds": 4.6, "zoom_start": 1.16, "zoom_end": 1.02, "x_start": 0.36, "x_end": 0.64, "y_start": 0.47, "y_end": 0.44},
    {"intent": "tactile command-tally handoff then rise to both faces", "hold_seconds": 0.45, "move_seconds": 4.0, "zoom_start": 1.14, "zoom_end": 1.09, "x_start": 0.48, "x_end": 0.55, "y_start": 0.66, "y_end": 0.39},
    {"intent": "wide northward crest with banners gaining height", "hold_seconds": 0.35, "move_seconds": 4.6, "zoom_start": 1.06, "zoom_end": 1.13, "x_start": 0.34, "x_end": 0.67, "y_start": 0.54, "y_end": 0.42},
    {"intent": "decisive push toward Zhuge Liang pointing north", "hold_seconds": 0.50, "move_seconds": 4.2, "zoom_start": 1.01, "zoom_end": 1.17, "x_start": 0.46, "x_end": 0.58, "y_start": 0.50, "y_end": 0.41},
    {"intent": "final high-wide pullback releasing army into dawn sky", "hold_seconds": 0.55, "move_seconds": 5.0, "zoom_start": 1.18, "zoom_end": 1.01, "x_start": 0.58, "x_end": 0.52, "y_start": 0.54, "y_end": 0.43},
]


def write_camera_motion_plan(folder: Path, preset: str, image_count: int) -> Path | None:
    """Persist deterministic camera geometry for the still-image renderer."""
    path = folder / "motion-plan.json"
    if path.exists():
        try:
            current = json.loads(path.read_text(encoding="utf-8-sig"))
            if (current.get("preset") == preset and current.get("customized") is True
                    and len(current.get("shots") or []) == max(1, image_count)):
                validate_camera_motion_plan(current, max(1, image_count))
                return path
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            # Invalid saved plans are replaced by a safe preset below.
            pass
    if preset == "static":
        shots = [{"intent": "locked camera", "hold_seconds": 0.0, "move_seconds": 2.0, "zoom_start": 1.0, "zoom_end": 1.0, "x_start": 0.50, "x_end": 0.50, "y_start": 0.48, "y_end": 0.48} for _ in range(max(1, image_count))]
        path.write_text(json.dumps({"version": 3, "preset": "static", "direction": "locked camera", "shots": shots}, ensure_ascii=False, indent=2), encoding="utf-8")
        return path
    if preset not in {"nine-shot-cinematic", "northern-expedition-cinematic"}:
        path.unlink(missing_ok=True)
        return None
    moves = NORTHERN_EXPEDITION_CAMERA_MOVES if preset == "northern-expedition-cinematic" else NINE_SHOT_CAMERA_MOVES
    shots = []
    for index in range(max(1, image_count)):
        shot = dict(moves[index % len(moves)])
        shot["camera_move"] = index % len(moves) + 1
        shot["move_ratio"] = 0.72
        shots.append(shot)
    path.write_text(json.dumps({
        "version": 5,
        "preset": preset,
        "direction": "northward KG-informed 14-shot camera grammar; duration-aware smoothstep interpolation; 4K transform surface; no oscillation or random motion" if preset == "northern-expedition-cinematic" else "approved nine-move camera grammar; duration-aware smoothstep interpolation; 4K transform surface; no oscillation or random motion",
        "shots": shots,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def validate_camera_motion_plan(plan: dict, expected_shots: int | None = None) -> dict:
    """Reject camera geometry that can crop outside the frame or break FFmpeg."""
    if not isinstance(plan, dict) or not isinstance(plan.get("shots"), list) or not plan["shots"]:
        raise ValueError("Motion plan must contain at least one shot.")
    if expected_shots is not None and len(plan["shots"]) != expected_shots:
        raise ValueError(f"Motion plan has {len(plan['shots'])} shots but this project has {expected_shots} scenes.")
    limits = {
        "zoom_start": (1.0, 1.5), "zoom_end": (1.0, 1.5),
        "x_start": (0.0, 1.0), "x_end": (0.0, 1.0),
        "y_start": (0.0, 1.0), "y_end": (0.0, 1.0),
        "hold_seconds": (0.0, 10.0), "move_seconds": (0.25, 120.0),
        "move_ratio": (0.1, 0.95),
    }
    clean_shots = []
    for index, source in enumerate(plan["shots"], 1):
        if not isinstance(source, dict):
            raise ValueError(f"Motion shot {index} is not an object.")
        shot = dict(source)
        for key, (minimum, maximum) in limits.items():
            default = .72 if key == "move_ratio" else (.4 if key == "hold_seconds" else (3.2 if key == "move_seconds" else (1.0 if key.startswith("zoom") else .5)))
            try:
                value = float(shot.get(key, default))
            except (TypeError, ValueError):
                raise ValueError(f"Motion shot {index} has a non-numeric {key}.")
            if not math.isfinite(value) or value < minimum or value > maximum:
                raise ValueError(f"Motion shot {index} {key} must be between {minimum} and {maximum}.")
            shot[key] = value
        shot["intent"] = str(shot.get("intent", f"shot {index}")).strip()[:160] or f"shot {index}"
        shot["camera_move"] = index
        clean_shots.append(shot)
    return {
        "version": 5,
        "preset": str(plan.get("preset") or "nine-shot-cinematic"),
        "customized": bool(plan.get("customized", False)),
        "direction": str(plan.get("direction") or "duration-aware smoothstep camera plan"),
        "shots": clean_shots,
    }


def load_camera_motion_plan(folder: Path) -> dict:
    scenes = camera_proof_scenes(folder)
    expected = len(scenes)
    path = folder / "motion-plan.json"
    if not path.exists():
        image_count = expected or len([p for p in folder.iterdir() if p.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}])
        write_camera_motion_plan(folder, "nine-shot-cinematic", max(1, image_count))
    return validate_camera_motion_plan(json.loads(path.read_text(encoding="utf-8-sig")), expected or None)


def camera_proof_token(folder: Path) -> str:
    digest = hashlib.sha256()
    digest.update(b"camera-render-v6-local-frame-30fps-faithful-proof")
    for path in (folder / "motion-plan.json", folder / "scenes.txt"):
        if path.exists():
            digest.update(path.read_bytes())
    scenes = camera_proof_scenes(folder)
    for _, image in scenes:
        if image.exists():
            digest.update(image.read_bytes())
    return digest.hexdigest()


def camera_proof_is_approved(folder: Path, token: str) -> bool:
    approval = folder / "camera-proof-approved.json"
    try:
        return json.loads(approval.read_text(encoding="utf-8")).get("token") == token
    except (OSError, json.JSONDecodeError):
        return False


def create_camera_proof(folder: Path, token: str) -> Path:
    output = folder / f"camera-only-proof-{token[:12]}.mp4"
    # A proof can be requested by both the editor and the proof page at nearly
    # the same time. Never let two FFmpeg processes write the same MP4: that
    # produces a large-looking but corrupt file which often displays only its
    # final frame in a browser. Reuse a cache only after a clean ffprobe pass.
    if output.exists() and output.stat().st_size > 1_000_000:
        probe = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=nb_frames", "-of", "json", str(output)],
            capture_output=True, text=True,
        )
        if probe.returncode == 0 and not probe.stderr.strip():
            return output
    scenes = camera_proof_scenes(folder)
    plan = json.loads((folder / "motion-plan.json").read_text(encoding="utf-8-sig"))
    if not scenes or not plan.get("shots"):
        raise ValueError("Camera proof requires a scene manifest and motion plan.")
    # Render every shot at its actual scene duration. A compressed proof can
    # exaggerate velocity and must never be used to approve a slower final move.
    fps = 30
    starts = [start for start, _ in scenes]
    fallback_duration = starts[1] - starts[0] if len(starts) > 1 else 12.0
    durations = [starts[index + 1] - start if index + 1 < len(starts) else fallback_duration for index, start in enumerate(starts)]
    filters, labels, command = [], [], ["ffmpeg", "-hide_banner", "-loglevel", "error"]
    for index, (_, image) in enumerate(scenes):
        duration = max(.5, durations[index])
        command += ["-loop", "1", "-framerate", "30", "-t", str(duration), "-i", str(image)]
        shot = plan["shots"][index] if index < len(plan["shots"]) else plan["shots"][-1]
        frame_count = max(2, round(duration * fps))
        hold = max(0, round(float(shot.get("hold_seconds", .4)) * fps))
        requested = float(shot.get("move_seconds", max(2.0, min(7.0, duration * .42))))
        ratio = float(shot.get("move_ratio", .72 if requested < duration * .5 else requested / duration))
        duration_aware = max(requested, duration * max(.25, min(.88, ratio)))
        final_hold = min(fps, max(0, frame_count - hold - 2))
        moving = max(2, min(frame_count - hold - final_hold, round(duration_aware * fps)))
        p = f"min(max((on-{hold})/{moving}\\,0)\\,1)"
        eased = f"({p})*({p})*(3-2*({p}))"
        zs, ze = float(shot.get("zoom_start", 1)), float(shot.get("zoom_end", 1.14))
        xs, xe = float(shot.get("x_start", .5)), float(shot.get("x_end", .62))
        ys, ye = float(shot.get("y_start", .48)), float(shot.get("y_end", .44))
        label = f"proof{index}"
        filters.append(
            f"[{index}:v]scale=4224:2376:force_original_aspect_ratio=increase,crop=4224:2376,"
            f"zoompan=z='{zs:.4f}+({ze-zs:.4f})*{eased}':"
            f"x='(iw-iw/zoom)*({xs:.4f}+({xe-xs:.4f})*{eased})':"
            f"y='(ih-ih/zoom)*({ys:.4f}+({ye-ys:.4f})*{eased})':"
            f"d=1:s=1920x1080:fps=30,scale=960:540:flags=lanczos,format=yuv420p[{label}]"
        )
        labels.append(f"[{label}]")
    filters.append(f"{''.join(labels)}concat=n={len(labels)}:v=1:a=0[proofout]")
    temp_output = output.with_name(f".{output.stem}-{uuid.uuid4().hex}.tmp.mp4")
    command += ["-filter_complex", ";".join(filters), "-map", "[proofout]", "-an", "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-movflags", "+faststart", "-y", str(temp_output)]
    try:
        subprocess.run(command, check=True)
        probe = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=nb_frames", "-of", "json", str(temp_output)],
            capture_output=True, text=True,
        )
        if probe.returncode != 0 or probe.stderr.strip():
            raise ValueError(f"Camera proof validation failed: {probe.stderr.strip() or 'no readable video stream'}")
        os.replace(temp_output, output)
    finally:
        temp_output.unlink(missing_ok=True)
    return output


def camera_proof_scenes(folder: Path) -> list[tuple[float, Path]]:
    manifest = folder / "scenes.txt"
    scenes = []
    if not manifest.exists():
        return scenes
    for row in manifest.read_text(encoding="utf-8-sig").splitlines():
        if not row.strip() or row.lstrip().startswith("#"):
            continue
        start, filename = row.strip().split(maxsplit=1)
        scenes.append((float(start), (folder / filename).resolve()))
    return scenes


def create_draft_subtitles(title: str, lyrics: str, audio_name: str, audio_data: bytes) -> dict:
    """Create an editable pre-render SRT without Whisper or a video render."""
    title = safe_name(title)
    lines = [line.strip() for line in normalize_lyrics(lyrics).splitlines() if line.strip() and not re.fullmatch(r"\[[^\]]+\]", line.strip())]
    if not title or not lines:
        raise ValueError("Song title and at least one lyric line are required.")
    suffix = Path(audio_name).suffix.lower()
    if suffix not in {".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg", ".mp4"}:
        raise ValueError("Choose a supported song file before preparing lyric timing.")
    folder = INPUT / title
    folder.mkdir(parents=True, exist_ok=True)
    audio_path = folder / f"review-song{suffix}"
    audio_path.write_bytes(audio_data)
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        raise FileNotFoundError("FFprobe is required to prepare lyric timing.")
    duration = float(subprocess.check_output(
        [ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(audio_path)],
        text=True,
    ).strip())
    intro = min(8.0, max(1.0, duration * 0.035))
    usable = max(len(lines) * 0.6, duration - intro - 1.0)
    weights = [max(2.0, min(14.0, len(re.sub(r"\s+", "", line)) ** 0.72)) for line in lines]
    total_weight = sum(weights)
    cursor = intro
    cues = []
    for index, (line, weight) in enumerate(zip(lines, weights)):
        cue_duration = usable * weight / total_weight
        end = duration - 0.25 if index == len(lines) - 1 else min(duration - 0.25, cursor + cue_duration)
        cues.append({"start": round(cursor, 3), "end": round(max(cursor + 0.5, end), 3), "text": line})
        cursor = end
    destination = FINISHED / f"{title}-with-lyrics.srt"
    save_review_cues(destination, cues)
    save_review_cues(folder / "reviewed-lyrics.srt", cues)
    report = {"source": "editable pre-render draft", "status": "review_required", "review_required": True, "line_count": len(cues), "measured_lines": 0, "weak_lines": list(range(1, len(cues) + 1)), "passes": []}
    destination.with_suffix(".alignment.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    (folder / "reviewed-lyrics.alignment.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"saved": str(destination), "cues": cues, "alignment": report, "duration": duration}


def resolve_subtitle_project(raw_title: str) -> tuple[str, Path, Path]:
    """Resolve display/output titles such as ``nor-Title`` to project assets."""
    requested = safe_name(raw_title)
    canonical = re.sub(r"^(?:nor|normalized)[-_ ]+", "", requested, flags=re.IGNORECASE)
    title_candidates = list(dict.fromkeys([requested, canonical]))
    project_title = next((name for name in title_candidates if (INPUT / name).is_dir()), canonical or requested)
    reviewed = INPUT / project_title / "reviewed-lyrics.srt"
    subtitle = reviewed if reviewed.exists() else next(
        (FINISHED / f"{name}-with-lyrics.srt" for name in title_candidates if (FINISHED / f"{name}-with-lyrics.srt").exists()),
        FINISHED / f"{requested}-with-lyrics.srt",
    )
    return project_title, subtitle, INPUT / project_title / "scenes.txt"


def resolve_project_review_audio(folder: Path) -> Path | None:
    """Choose the authoritative project audio, preferring audio-lock.json."""
    supported = {".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg"}
    lock = folder / "audio-lock.json"
    if lock.exists():
        try:
            locked_name = Path(str(json.loads(lock.read_text(encoding="utf-8")).get("audio", ""))).name
            locked = folder / locked_name
            if locked_name and locked.is_file() and locked.suffix.lower() in supported:
                return locked
        except (OSError, json.JSONDecodeError, TypeError):
            pass
    candidates = [item for item in folder.iterdir() if item.is_file() and item.suffix.lower() in supported]
    candidates.sort(key=lambda item: (
        0 if item.name.lower().startswith("quick-song.") else
        1 if item.name.lower().startswith("review-song.") else 2,
        item.name.lower(),
    ))
    return candidates[0] if candidates else None


def sync_project_lyrics_from_cues(folder: Path, cues: list[dict], previous: list[dict]) -> None:
    """Keep render lyric sources aligned when the timing editor deletes cues."""
    (folder / "lyrics.txt").write_text("\n".join(str(cue["text"]).strip() for cue in cues), encoding="utf-8")
    translation = folder / "lyrics-en.txt"
    if not translation.exists():
        return
    english = [line.strip() for line in translation.read_text(encoding="utf-8-sig").splitlines() if line.strip()]
    if len(english) != len(previous):
        return
    retained, cursor = [], 0
    for cue in cues:
        text = str(cue["text"]).strip()
        match = next((index for index in range(cursor, len(previous)) if str(previous[index]["text"]).strip() == text), None)
        if match is None:
            retained.append(english[min(cursor, len(english) - 1)])
        else:
            retained.append(english[match]); cursor = match + 1
    translation.write_text("\n".join(retained), encoding="utf-8")

def extract_video_reference_frames(filename: str, data: bytes, requested_count: str) -> dict:
    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        raise ValueError("FFmpeg and ffprobe are required to extract movie frames.")
    suffix = Path(filename).suffix.lower()
    if suffix not in {".mp4", ".mov", ".m4v", ".webm", ".mkv"}:
        raise ValueError("Upload an MP4, MOV, M4V, WebM, or MKV movie clip.")
    count = max(3, min(12, int(requested_count or "8")))
    temp_root = ROOT / "work" / "video-frame-temp"
    temp_root.mkdir(parents=True, exist_ok=True)
    job_dir = Path(tempfile.mkdtemp(prefix="clip-", dir=temp_root))
    source = job_dir / f"source{suffix}"
    source.write_bytes(data)
    try:
        duration_result = subprocess.run(
            [ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(source)],
            check=True, capture_output=True, text=True,
        )
        duration = float(duration_result.stdout.strip())
        if duration <= 0:
            raise ValueError("The movie clip has no readable duration.")
        frames = []
        stem = safe_name(Path(filename).stem)[:40] or "movie"
        for index in range(count):
            timestamp = duration * (index + 1) / (count + 1)
            output = job_dir / f"{stem}-frame-{index + 1:02d}.jpg"
            subprocess.run([
                ffmpeg, "-y", "-v", "error", "-ss", f"{timestamp:.3f}", "-i", str(source),
                "-frames:v", "1", "-vf", "scale='min(1280,iw)':-2", "-q:v", "2", str(output),
            ], check=True)
            frames.append({
                "name": output.name,
                "timestamp": round(timestamp, 2),
                "data_url": "data:image/jpeg;base64," + base64.b64encode(output.read_bytes()).decode("ascii"),
            })
        return {"frames": frames, "duration": round(duration, 2), "source": filename}
    finally:
        shutil.rmtree(job_dir, ignore_errors=True)

def save_ai_job(job_id: str) -> None:
    AI_JOB_STATE.mkdir(parents=True, exist_ok=True)
    (AI_JOB_STATE / f"{job_id}.json").write_text(json.dumps(AI_JOBS[job_id], ensure_ascii=False), encoding="utf-8")


def load_ai_job(job_id: str) -> dict | None:
    path = AI_JOB_STATE / f"{job_id}.json"
    if not path.is_file():
        return None
    try:
        job = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if job.get("status") in {"starting", "running", "generating"}:
        job.update(status="failed", error="The local bridge restarted before this image job completed. Click Generate again; completed files already saved in the song folder are preserved.")
        AI_JOBS[job_id] = job
        save_ai_job(job_id)
    return job


def ai_job_cancelled(job_id: str) -> bool:
    return AI_JOBS.get(job_id, {}).get("status") in {"cancel_requested", "cancelled"}


def stop_ai_job(job_id: str) -> None:
    job = AI_JOBS.get(job_id) or load_ai_job(job_id)
    if not job:
        raise KeyError(job_id)
    AI_JOBS[job_id] = job
    if job.get("status") not in {"completed", "failed", "cancelled"}:
        job.update(status="cancel_requested", error="Generation stopped by user.")
        save_ai_job(job_id)
def review_transcribed_lyrics(transcript: str, filename: str, language: str) -> dict:
    openai_key, _ = ai_keys()
    if not openai_key:
        return {"lyrics": transcript, "uncertain_lines": [], "review_status": "skipped", "review_message": "LLM review was skipped because no OpenAI API key is configured."}
    schema = {
        "type": "object", "additionalProperties": False,
        "properties": {
            "corrected_lyrics": {"type": "string"},
            "uncertain_lines": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["corrected_lyrics", "uncertain_lines"],
    }
    response = openai_response_request(openai_key, {
        "model": os.environ.get("OPENAI_LYRIC_REVIEW_MODEL", os.environ.get("OPENAI_STORYBOARD_MODEL", "gpt-5.6-terra")),
        "reasoning": {"effort": "medium"}, "store": False,
        "input": [
            {"role": "developer", "content": "You are a conservative multilingual song-lyric proofreader. Correct only highly likely ASR homophones, wrong characters, broken words, punctuation, and section labels. Preserve the original line order, repetitions, language, meaning, and number of lyric lines. Never invent missing verses or rewrite for style. Put any line whose intended wording is not reliably inferable into uncertain_lines."},
            {"role": "user", "content": f"Source filename: {filename}\nLanguage hint: {language}\n\nWhisper transcript:\n{transcript}"},
        ],
        "text": {"format": {"type": "json_schema", "name": "lyric_review", "strict": True, "schema": schema}},
    })
    payload = response.json()
    output_text = payload.get("output_text", "") or "".join(
        content.get("text", "") for item in payload.get("output", []) for content in item.get("content", []) if content.get("type") == "output_text"
    )
    reviewed = json.loads(output_text)
    corrected = str(reviewed.get("corrected_lyrics", "")).strip() or transcript
    return {"lyrics": corrected, "uncertain_lines": reviewed.get("uncertain_lines", []), "review_status": "completed", "review_message": "LLM proofreading completed."}


def lyric_transcript_score(transcript: str) -> float:
    """Prefer substantial, varied speech over repeated music-label hallucinations."""
    lines = [re.sub(r"\s+", " ", line).strip() for line in transcript.splitlines() if line.strip()]
    if not lines:
        return 0.0
    normalized = [re.sub(r"[^\w\u3400-\u9fff]+", "", line.casefold()) for line in lines]
    content = sum(len(re.findall(r"[\w\u3400-\u9fff]", line)) for line in lines)
    unique_ratio = len(set(normalized)) / len(normalized)
    repeated = len(lines) - len(set(normalized))
    labels = {"zitherharp", "music", "instrumental", "backgroundmusic", "applause"}
    label_hits = sum(line in labels for line in normalized)
    return max(0.0, content * (0.35 + 0.65 * unique_ratio) - repeated * 12 - label_hits * 30)


def clean_whisper_lyric_labels(transcript: str) -> str:
    lines = [line.strip() for line in transcript.splitlines() if line.strip()]
    normalized = [re.sub(r"[^\w\u3400-\u9fff]+", "", line.casefold()) for line in lines]
    labels = {"zitherharp", "music", "instrumental", "backgroundmusic", "applause"}
    counts = {label: normalized.count(label) for label in labels}
    return "\n".join(line for line, key in zip(lines, normalized) if not (key in labels and counts[key] >= 2)).strip()


def extract_audio_lyrics(filename: str, data: bytes, language: str = "auto", llm_review: bool = True) -> dict:
    """Transcribe sung vocals locally with whisper.cpp and save an editable text file."""
    ffmpeg = shutil.which("ffmpeg")
    whisper_candidates = list((ROOT / "tools").rglob("whisper-cli.exe"))
    model = ROOT / "tools" / "models" / "ggml-small.bin"
    if not ffmpeg or not whisper_candidates or not model.exists():
        raise RuntimeError("Local Whisper is not installed. Run setup.ps1 first.")
    language = language if language in {"auto", "en", "zh"} else "auto"
    suffix = Path(filename).suffix.lower()
    if suffix not in {".wav", ".mp3", ".m4a", ".aac", ".flac", ".mp4", ".mov", ".m4v", ".webm", ".mkv"}:
        raise ValueError("Lyric extraction supports common audio files and MP4, MOV, M4V, WebM, or MKV video files.")
    TRANSCRIPTS.mkdir(parents=True, exist_ok=True)
    token = uuid.uuid4().hex
    source = TRANSCRIPTS / f".tmp-{token}-source{suffix}"
    wav = TRANSCRIPTS / f".tmp-{token}-audio-16k.wav"
    focused_wav = TRANSCRIPTS / f".tmp-{token}-audio-vocal-focus.wav"
    output_base = TRANSCRIPTS / f".tmp-{token}-transcript"
    focused_base = TRANSCRIPTS / f".tmp-{token}-transcript-vocal-focus"
    extraction_method = "clean mono"
    raw_passes: dict[str, str] = {}
    try:
        source.write_bytes(data)
        subprocess.run([ffmpeg, "-y", "-v", "error", "-i", str(source), "-vn", "-ac", "1", "-ar", "16000", str(wav)], check=True)
        def whisper_pass(audio_path: Path, result_base: Path) -> str:
            subprocess.run([
                str(whisper_candidates[0]), "-m", str(model), "-f", str(audio_path),
                "-l", language, "-otxt", "-np", "-of", str(result_base),
            ], check=True, capture_output=True)
            result_file = result_base.with_suffix(".txt")
            return result_file.read_text(encoding="utf-8-sig").strip() if result_file.exists() else ""

        transcript = whisper_pass(wav, output_base)
        raw_passes["clean"] = transcript
        clean_lines = [line.strip() for line in transcript.splitlines() if line.strip()]
        clean_unique = len({re.sub(r"\W+", "", line.casefold()) for line in clean_lines})
        weak_clean_pass = len(transcript) < 40 or (len(clean_lines) >= 4 and clean_unique <= max(2, len(clean_lines) // 4))
        if weak_clean_pass:
            subprocess.run([
                ffmpeg, "-y", "-v", "error", "-i", str(source), "-vn", "-ac", "1", "-ar", "16000",
                "-af", "highpass=f=110,lowpass=f=7800,afftdn=nf=-25,dynaudnorm=f=250:g=9", str(focused_wav),
            ], check=True)
            focused_transcript = whisper_pass(focused_wav, focused_base)
            raw_passes["vocal_focus"] = focused_transcript
            if lyric_transcript_score(focused_transcript) > lyric_transcript_score(transcript):
                transcript = focused_transcript
                extraction_method = "vocal-focus fallback"
        transcript = clean_whisper_lyric_labels(transcript)
        if not transcript:
            raise RuntimeError("Whisper did not detect any lyrics in this audio.")
    finally:
        for scratch in (source, wav, focused_wav, output_base.with_suffix(".txt"), focused_base.with_suffix(".txt")):
            try:
                scratch.unlink(missing_ok=True)
            except OSError:
                pass
    raw_saved = TRANSCRIPTS / f"{safe_name(Path(filename).stem)}-raw-whisper.txt"
    raw_saved.write_text(transcript + "\n", encoding="utf-8")
    for pass_name, pass_text in raw_passes.items():
        (TRANSCRIPTS / f"{safe_name(Path(filename).stem)}-raw-whisper-{pass_name}.txt").write_text(pass_text + "\n", encoding="utf-8")
    if llm_review:
        try:
            review = review_transcribed_lyrics(transcript, filename, language)
        except Exception as error:
            review = {"lyrics": transcript, "uncertain_lines": ["LLM review failed; manually review the raw Whisper transcript."], "review_status": "failed", "review_message": f"LLM proofreading failed without discarding the transcript: {error}"}
    else:
        review = {"lyrics": transcript, "uncertain_lines": [], "review_status": "disabled", "review_message": "LLM proofreading was disabled."}
    saved = TRANSCRIPTS / f"{safe_name(Path(filename).stem)}-extracted-lyrics.txt"
    saved.write_text(review["lyrics"] + "\n", encoding="utf-8")
    return {"source": filename, "language": language, "extraction_method": extraction_method, "raw_lyrics": transcript, "raw_saved_path": str(raw_saved.resolve()), "saved_path": str(saved.resolve()), **review}


def create_audio_dna(filename: str, data: bytes, clip_seconds: float = 6.0, piece_count: int = 3, reduce_vocals: bool = False) -> dict:
    """Extract a short set of contrasting, characteristic windows into one WAV."""
    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        raise RuntimeError("FFmpeg and FFprobe are required for Audio DNA analysis.")
    # Three seconds is long enough to preserve a compact rhythmic or melodic
    # hook while making short Music DNA references practical in the web UI.
    clip_seconds = max(3.0, min(20.0, float(clip_seconds)))
    piece_count = max(1, min(12, int(piece_count)))
    suffix = Path(filename).suffix.lower()
    if suffix not in {".wav", ".mp3", ".m4a", ".aac", ".flac"}:
        raise ValueError("Audio DNA supports WAV, MP3, M4A, AAC, and FLAC files.")
    AUDIO_DNA.mkdir(parents=True, exist_ok=True)
    source = AUDIO_DNA / f".tmp-{uuid.uuid4().hex}-{safe_upload_name(filename)}"
    try:
        source.write_bytes(data)
        probe = json.loads(subprocess.check_output([
            ffprobe, "-v", "error", "-show_streams", "-show_format", "-of", "json", str(source)
        ], text=True, encoding="utf-8", errors="replace"))
        duration = float(probe.get("format", {}).get("duration") or 0)
        audio_stream = next((stream for stream in probe.get("streams", []) if stream.get("codec_type") == "audio"), None)
        if not audio_stream or duration <= 0:
            raise ValueError("The uploaded file does not contain readable audio.")
        clip_seconds = min(clip_seconds, duration)
        source_channels = int(audio_stream.get("channels") or 0)
        vocal_reduction_applied = bool(reduce_vocals and source_channels >= 2)
        piece_count = min(piece_count, max(1, int(duration // clip_seconds)))
        raw = subprocess.check_output([
            ffmpeg, "-v", "error", "-i", str(source), "-vn", "-ac", "1", "-ar", "8000", "-f", "s16le", "-"
        ])
        sample_count = len(raw) // 2
        samples = struct.unpack(f"<{sample_count}h", raw[:sample_count * 2]) if sample_count else ()
        energies = []
        textures = []
        dynamics = []
        for offset in range(0, sample_count, 8000):
            block = samples[offset:offset + 8000]
            rms = math.sqrt(sum(value * value for value in block) / max(1, len(block)))
            energies.append(rms)
            crossings = sum(1 for left, right in zip(block, block[1:]) if (left < 0) != (right < 0))
            textures.append(crossings / max(1, len(block) - 1))
            dynamics.append(max((abs(value) for value in block), default=0) / max(1.0, rms))
        window = max(1, int(math.ceil(clip_seconds)))
        def average(values: list[float], start: int) -> float:
            block = values[start:start + window]
            return sum(block) / max(1, len(block))
        latest_start = max(0, int(duration - clip_seconds))
        candidates = [{
            "start": second,
            "energy_raw": average(energies, second),
            "texture_raw": average(textures, second),
            "dynamic_raw": average(dynamics, second),
        } for second in range(latest_start + 1)]
        for key in ("energy_raw", "texture_raw", "dynamic_raw"):
            low = min((item[key] for item in candidates), default=0)
            high = max((item[key] for item in candidates), default=1)
            span = high - low or 1
            for item in candidates:
                item[key.replace("_raw", "")] = (item[key] - low) / span
        selected_candidates = []
        if candidates:
            selected_candidates.append(max(candidates, key=lambda item: item["energy"] * .55 + item["dynamic"] * .25 + item["texture"] * .20))
        while len(selected_candidates) < piece_count:
            available = [item for item in candidates if all(abs(item["start"] - chosen["start"]) >= clip_seconds for chosen in selected_candidates)]
            if not available:
                break
            def distinctiveness(item: dict) -> float:
                feature_distance = min(
                    math.sqrt(sum((item[key] - chosen[key]) ** 2 for key in ("energy", "texture", "dynamic")))
                    for chosen in selected_candidates
                )
                time_distance = min(abs(item["start"] - chosen["start"]) / max(1.0, duration) for chosen in selected_candidates)
                return feature_distance * .72 + time_distance * .28
            selected_candidates.append(max(available, key=distinctiveness))
        selected = [{
            "start": round(float(item["start"]), 2),
            "end": round(min(duration, float(item["start"]) + clip_seconds), 2),
            "energy": item["energy_raw"],
            "character": "high-impact" if item["energy"] > .66 else "textural" if item["texture"] > .58 else "dynamic contrast",
        } for item in sorted(selected_candidates, key=lambda item: item["start"])]
        peak = max((item["energy"] for item in selected), default=1.0) or 1.0
        fade = min(0.15, clip_seconds / 10)
        output_name = f"{safe_name(Path(filename).stem)}-music-dna-{uuid.uuid4().hex[:8]}.wav"
        output = AUDIO_DNA / output_name
        fragment_paths = []
        for index, item in enumerate(selected):
            fragment_name = f"{output.stem}-fragment-{index + 1:02d}.wav"
            fragment = AUDIO_DNA / fragment_name
            fragment_duration = max(0.1, item["end"] - item["start"])
            audio_filters = []
            if vocal_reduction_applied:
                audio_filters.append("pan=mono|c0=0.5*c0-0.5*c1,volume=2")
            audio_filters.extend([
                f"afade=t=in:st=0:d={fade}",
                f"afade=t=out:st={max(0, fragment_duration-fade)}:d={fade}",
            ])
            subprocess.run([
                ffmpeg, "-y", "-v", "error", "-ss", str(item["start"]), "-i", str(source),
                "-t", str(fragment_duration), "-af", ",".join(audio_filters),
                "-c:a", "pcm_s16le", str(fragment)
            ], check=True)
            fragment_paths.append(fragment)
            item["file"] = fragment_name
            item["energy"] = round(item["energy"] / peak * 100)
        merge_audio_dna_fragments(fragment_paths, output, ffmpeg)
        result = {
            "source": filename,
            "duration": round(duration, 2),
            "sample_rate": int(audio_stream.get("sample_rate") or 0),
            "channels": int(audio_stream.get("channels") or 0),
            "codec": audio_stream.get("codec_name", "unknown"),
            "clip_seconds": round(clip_seconds, 2),
            "pieces": selected,
            "output": output_name,
            "saved_path": str(output.resolve()),
            "output_duration": round(clip_seconds * len(selected), 2),
            "vocal_reduction_requested": bool(reduce_vocals),
            "vocal_reduction_applied": vocal_reduction_applied,
            "vocal_reduction_note": "Centered stereo vocals reduced by left-right cancellation; centered instruments may also be reduced." if vocal_reduction_applied else ("The source is mono, so center-channel vocal reduction was not applied." if reduce_vocals else "Original mix preserved."),
        }
        audio_dna_manifest_path(output_name).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        return result
    finally:
        try:
            source.unlink(missing_ok=True)
        except OSError:
            pass


def audio_dna_manifest_path(output_name: str) -> Path:
    return AUDIO_DNA / f"{Path(output_name).name}.json"


def merge_audio_dna_fragments(fragments: list[Path], output: Path, ffmpeg: str | None = None) -> None:
    if not fragments:
        output.unlink(missing_ok=True)
        return
    ffmpeg = ffmpeg or shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("FFmpeg is required to rebuild the Music DNA sample.")
    command = [ffmpeg, "-y", "-v", "error"]
    for fragment in fragments:
        command.extend(["-i", str(fragment)])
    labels = "".join(f"[{index}:a]" for index in range(len(fragments)))
    command.extend(["-filter_complex", f"{labels}concat=n={len(fragments)}:v=0:a=1[out]", "-map", "[out]", "-c:a", "pcm_s16le", str(output)])
    subprocess.run(command, check=True)


def delete_audio_dna_fragment(output_name: str, fragment_name: str) -> dict:
    output_name = Path(output_name).name
    fragment_name = Path(fragment_name).name
    manifest = audio_dna_manifest_path(output_name)
    if not manifest.exists():
        raise ValueError("Music DNA manifest was not found. Create the sample again to manage its fragments.")
    result = json.loads(manifest.read_text(encoding="utf-8"))
    pieces = result.get("pieces") or []
    matching = next((piece for piece in pieces if Path(str(piece.get("file", ""))).name == fragment_name), None)
    if not matching:
        raise ValueError("Music DNA fragment was not found.")
    fragment = AUDIO_DNA / fragment_name
    if fragment.parent.resolve() != AUDIO_DNA.resolve():
        raise ValueError("Invalid Music DNA fragment path.")
    fragment.unlink(missing_ok=True)
    remaining = [piece for piece in pieces if piece is not matching]
    result["pieces"] = remaining
    output = AUDIO_DNA / output_name
    if remaining:
        paths = [AUDIO_DNA / Path(str(piece["file"])).name for piece in remaining]
        if not all(path.exists() for path in paths):
            raise ValueError("A remaining Music DNA fragment is missing from disk.")
        merge_audio_dna_fragments(paths, output)
        result["output_duration"] = round(sum(float(piece["end"]) - float(piece["start"]) for piece in remaining), 2)
        manifest.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        return {"deleted": fragment_name, "result": result}
    output.unlink(missing_ok=True)
    manifest.unlink(missing_ok=True)
    return {"deleted": fragment_name, "result": None}


def read_env_file(path: Path = ENV_FILE) -> dict[str, str]:
    """Read the small local .env file without requiring python-dotenv."""
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for raw_line in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].lstrip()
        key, separator, value = line.partition("=")
        key = key.strip()
        if not separator or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key):
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
            value = value[1:-1]
        values[key] = value
    return values


def ensure_youtube_channel_footer(description: str) -> str:
    """Append the reusable channel footer once and keep YouTube's size limit."""
    env = read_env_file()
    handle = env.get("YOUTUBE_CHANNEL_HANDLE", DEFAULT_YOUTUBE_CHANNEL_HANDLE).strip()
    channel_url = env.get("YOUTUBE_CHANNEL_URL", DEFAULT_YOUTUBE_CHANNEL_URL).strip()
    playlist_url = env.get("YOUTUBE_PLAYLIST_URL", DEFAULT_YOUTUBE_PLAYLIST_URL).strip()
    footer_lines = [
        line for line in (
            f"🎵 更多原创音乐：{handle}" if handle else "",
            f"频道主页：{channel_url}" if channel_url else "",
            f"播放列表：{playlist_url}" if playlist_url else "",
        ) if line
    ]
    if not footer_lines:
        return description.strip()[:5000]

    current = description.strip()
    # A previously appended channel URL identifies this footer reliably, even
    # if a user has edited nearby wording. Avoid adding a second copy.
    if channel_url and channel_url.casefold() in current.casefold():
        return current[:5000].rstrip()

    footer = "\n".join(footer_lines)
    separator = "\n\n" if current else ""
    body_limit = max(0, 5000 - len(separator) - len(footer))
    return f"{current[:body_limit].rstrip()}{separator}{footer}"[:5000]


def start_system_audio_capture(title: str) -> dict:
    if SYSTEM_CAPTURE.get("recording"):
        raise RuntimeError(f"System audio is already recording {SYSTEM_CAPTURE.get('title', 'audio')}.")
    folder = INPUT / safe_name(title)
    folder.mkdir(parents=True, exist_ok=True)
    output_name = f"recorded-{time.strftime('%Y%m%d-%H%M%S')}.wav"
    output = folder / output_name
    raw_output = folder / f".{output.stem}-capture.wav"
    stop_file = folder / f".{output.stem}.stop"
    ready_file = folder / f".{output.stem}.ready.json"
    process = subprocess.Popen(
        [sys.executable, str(ROOT / "system_audio_capture.py"), "--output", str(raw_output), "--stop-file", str(stop_file), "--ready-file", str(ready_file)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
    )
    deadline = time.monotonic() + 12
    while time.monotonic() < deadline and not ready_file.exists() and process.poll() is None:
        time.sleep(0.1)
    if not ready_file.exists():
        error = process.stderr.read().strip() if process.stderr else ""
        raise RuntimeError(error or "Windows loopback capture did not start.")
    ready = json.loads(ready_file.read_text(encoding="utf-8"))
    SYSTEM_CAPTURE.update(
        recording=True, title=safe_name(title), output=str(output), raw_output=str(raw_output),
        stop_file=str(stop_file), ready_file=str(ready_file), started_at=time.time(), process=process,
        device=ready.get("device", "Default Windows output"),
    )
    return {key: value for key, value in SYSTEM_CAPTURE.items() if key != "process"}


def stop_system_audio_capture() -> dict:
    if not SYSTEM_CAPTURE.get("recording"):
        raise RuntimeError("No system-audio recording is active.")
    output = Path(str(SYSTEM_CAPTURE["output"]))
    raw_output = Path(str(SYSTEM_CAPTURE["raw_output"]))
    stop_file = Path(str(SYSTEM_CAPTURE["stop_file"]))
    ready_file = Path(str(SYSTEM_CAPTURE["ready_file"]))
    process = SYSTEM_CAPTURE.get("process")
    stop_file.touch()
    if not isinstance(process, subprocess.Popen):
        raise RuntimeError("The system-audio recorder process was lost.")
    try:
        process.wait(timeout=15)
    except subprocess.TimeoutExpired:
        process.terminate()
        process.wait(timeout=5)
    if process.returncode != 0:
        error = process.stderr.read().strip() if process.stderr else ""
        raise RuntimeError(error or "Windows loopback capture failed.")
    if not raw_output.exists() or raw_output.stat().st_size <= 44:
        raise RuntimeError("The recording contains no audio data.")
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise FileNotFoundError("FFmpeg is required but was not found in PATH.")
    completed = subprocess.run(
        [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-i", str(raw_output), "-ar", "48000", "-ac", "2", "-c:a", "pcm_s24le", str(output)],
        capture_output=True, text=True,
    )
    if completed.returncode != 0:
        raise RuntimeError(completed.stderr.strip() or "FFmpeg could not create the PCM24 WAV.")
    result = {
        "recording": False,
        "title": str(SYSTEM_CAPTURE["title"]),
        "name": output.name,
        "output": str(output),
        "duration_seconds": round(time.time() - float(SYSTEM_CAPTURE["started_at"]), 1),
        "size": output.stat().st_size,
        "device": str(SYSTEM_CAPTURE.get("device", "Default Windows output")),
        "format": "48 kHz stereo PCM24 WAV",
    }
    for temporary in (raw_output, stop_file, ready_file):
        temporary.unlink(missing_ok=True)
    SYSTEM_CAPTURE.clear()
    SYSTEM_CAPTURE["recording"] = False
    return result


def safe_name(value: str) -> str:
    value = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "-", value).strip(" .")
    return value[:80] or "Untitled Song"


def open_folder_in_explorer(folder: Path) -> None:
    """Open a verified local directory with the operating-system shell."""
    resolved = folder.resolve()
    resolved.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        os.startfile(str(resolved))  # type: ignore[attr-defined]
    else:
        subprocess.Popen(["xdg-open", str(resolved)])


def safe_upload_name(value: str) -> str:
    """Sanitize an uploaded filename without truncating its extension."""
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "-", Path(value).name).strip(" .")
    suffix = Path(cleaned).suffix[:12]
    stem = Path(cleaned).stem if suffix else cleaned
    max_stem = max(1, 80 - len(suffix))
    return f"{stem[:max_stem]}{suffix}" if cleaned else "upload.bin"


def import_working_project(payload: dict) -> dict:
    """Promote a prepared working folder into INPUT and make it subtitle-ready."""
    source_text = str(payload.get("source", "")).strip().strip('"')
    if not source_text:
        raise ValueError("Enter the absolute path of the prepared working folder.")
    source = Path(source_text).expanduser().resolve()
    if not source.is_dir():
        raise ValueError(f"Working folder was not found: {source}")
    title_file = source / "title.txt"
    suggested = title_file.read_text(encoding="utf-8-sig").strip() if title_file.exists() else source.name
    title = safe_name(str(payload.get("title", "")).strip() or suggested)
    destination = (INPUT / title).resolve()
    if source == destination:
        raise ValueError("The selected folder is already the MP4MTV input project.")
    destination.mkdir(parents=True, exist_ok=True)

    copied: list[str] = []
    image_suffixes = {".png", ".jpg", ".jpeg", ".webp"}
    for item in sorted(source.iterdir()):
        if item.is_file() and (item.suffix.lower() in image_suffixes or item.name in {
            "scenes.txt", "motion-plan.json", "render-effects.json", "style.txt",
            "lyrics.txt", "lyrics-en.txt", "visual-dna.json", "project-state.json",
        }):
            shutil.copy2(item, destination / item.name)
            copied.append(item.name)
    (destination / "title.txt").write_text(title, encoding="utf-8")

    audio_suffixes = {".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg"}
    audio_candidates = [item for item in source.iterdir() if item.is_file() and item.suffix.lower() in audio_suffixes]
    audio_candidates.sort(key=lambda item: (
        0 if item.name.lower().startswith("quick-song.") else
        1 if item.name.lower().startswith("review-song.") else 2,
        item.name.lower(),
    ))
    if not audio_candidates:
        raise ValueError("No WAV, MP3, M4A, AAC, FLAC or OGG audio was found in the working folder.")
    source_audio = audio_candidates[0]
    render_audio = destination / f"quick-song{source_audio.suffix.lower()}"
    shutil.copy2(source_audio, render_audio)
    (destination / "render-audio.txt").write_text(render_audio.name, encoding="utf-8")
    (destination / "audio-lock.json").write_text(json.dumps({
        "audio": render_audio.name,
        "source": source_audio.name,
        "locked": True,
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    lyrics_path = destination / "lyrics.txt"
    if not lyrics_path.exists() or not lyrics_path.read_text(encoding="utf-8-sig").strip():
        raise ValueError("lyrics.txt is required to create the editable SRT.")
    source_reviewed = source / "reviewed-lyrics.srt"
    if source_reviewed.exists():
        shutil.copy2(source_reviewed, destination / "reviewed-lyrics.srt")
        subtitle_mode = "copied reviewed SRT"
        cue_count = len(read_review_cues(destination / "reviewed-lyrics.srt"))
        duration = float(subprocess.check_output([
            shutil.which("ffprobe") or "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=nw=1:nk=1", str(render_audio),
        ], text=True, encoding="utf-8").strip())
    else:
        draft = create_draft_subtitles(
            title,
            lyrics_path.read_text(encoding="utf-8-sig"),
            render_audio.name,
            render_audio.read_bytes(),
        )
        subtitle_mode = "created editable draft SRT"
        cue_count = len(draft["cues"])
        duration = float(draft["duration"])
    return {
        "title": title,
        "source": str(source),
        "destination": str(destination),
        "copied": copied,
        "image_count": len([name for name in copied if Path(name).suffix.lower() in image_suffixes]),
        "audio": render_audio.name,
        "duration": duration,
        "subtitle_mode": subtitle_mode,
        "cue_count": cue_count,
        "editor_url": f"http://127.0.0.1:8788/subtitle-editor?title={quote(title)}",
    }


def normalize_lyrics(value: str) -> str:
    """Preserve every lyric line while normalizing pasted section formatting."""
    value = value.replace("\r\n", "\n").replace("\r", "\n").replace("\u00a0", " ")
    normalized = []
    for raw in value.split("\n"):
        line = raw.strip()
        section = re.fullmatch(r"\*{0,2}\s*(\[[^\]\n]+\])\s*\*{0,2}", line)
        normalized.append(section.group(1) if section else line)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(normalized)).strip()


def character_anchor(value: str) -> str:
    return {
        "Man": "MAIN CHARACTER: one adult man is the sole principal recurring character; keep his identity consistent and do not substitute a woman as the lead",
        "Woman": "MAIN CHARACTER: one adult woman is the sole principal recurring character; keep her identity consistent and do not substitute a man as the lead",
        "Both": "MAIN CHARACTERS: one adult man and one adult woman are the two principal recurring characters; keep both identities consistent",
    }.get(value, "MAIN CHARACTERS: one adult man and one adult woman are the two principal recurring characters; keep both identities consistent")


def ethnicity_anchor(value: str) -> str:
    labels = {
        "Unspecified": "ethnicity is not specified; do not add an ethnicity requirement",
        "Chinese": "the principal character or characters are ethnically Chinese",
        "Korean": "the principal character or characters are ethnically Korean",
        "Japanese": "the principal character or characters are ethnically Japanese",
        "Asian": "the principal character or characters are Asian",
        "Southeast Asian": "the principal character or characters are Southeast Asian",
        "South Asian": "the principal character or characters are South Asian",
        "Black": "the principal character or characters are Black or of African descent",
        "White": "the principal character or characters are White or of European descent",
        "Latino": "the principal character or characters are Latino or Hispanic",
        "Middle Eastern": "the principal character or characters are Middle Eastern or North African",
        "Indigenous": "the principal character or characters are Indigenous",
        "Mixed": "the principal character or characters are mixed-race or multiracial",
    }
    return f"ETHNICITY: {labels.get(value, labels['Unspecified'])}"


def identity_anchor(main_character: str, ethnicity: str) -> str:
    return f"{character_anchor(main_character)}. {ethnicity_anchor(ethnicity)}"


def write_youtube_metadata(title: str, metadata: dict[str, str]) -> tuple[Path, Path]:
    """Create UTF-8 YouTube title and description files beside the finished video."""
    genre = metadata.get("genre", "").strip()
    mood = metadata.get("mood", "").strip()
    promo = metadata.get("promo_description", "").strip() or "An original cinematic AI music video."
    style_prompt = metadata.get("style_prompt", "").strip()
    youtube_title = f"{title} | Official Lyric Music Video"
    tags = ["#SUNOAI", "#AIMusic", "#LyricVideo", "#MusicVideo"]
    for value in (genre, mood):
        tag = "".join(character for character in value.title() if character.isalnum())
        if tag:
            tags.append(f"#{tag}")
    description_lines = [
        f"🎵 {title}",
        "",
        promo,
        "",
    ]
    if genre or mood:
        description_lines.extend([f"Style: {' · '.join(value for value in (genre, mood) if value)}", ""])
    if style_prompt:
        description_lines.extend([f"Music direction: {style_prompt}", ""])
    description_lines.extend([
        "Created with AI-assisted music and visual storytelling.",
        "",
        " ".join(dict.fromkeys(tags)),
        "",
        "YouTube tags: SUNO AI, AI music, lyric video, music video, original song",
    ])
    title_path = FINISHED / f"{title}-youtube-title.txt"
    description_path = FINISHED / f"{title}-youtube-description.txt"
    title_path.write_text(youtube_title, encoding="utf-8")
    description_path.write_text("\n".join(description_lines), encoding="utf-8")
    return title_path, description_path


def youtube_client_secret() -> Path:
    raw = read_env_file().get("YOUTUBE_CLIENT_SECRET", "./youtube-client-secret.json").strip()
    path = Path(raw)
    return path if path.is_absolute() else ROOT / path


def save_youtube_job(job_id: str) -> None:
    YOUTUBE_JOB_STATE.mkdir(parents=True, exist_ok=True)
    (YOUTUBE_JOB_STATE / f"{job_id}.json").write_text(
        json.dumps(YOUTUBE_JOBS[job_id], ensure_ascii=False, indent=2), encoding="utf-8"
    )


def run_youtube_authorization(job_id: str) -> None:
    try:
        YOUTUBE_JOBS[job_id].update(status="waiting_for_authorization", message="Complete Google authorization in the browser.")
        save_youtube_job(job_id)
        def publish_url(url: str) -> None:
            YOUTUBE_JOBS[job_id].update(
                status="waiting_for_authorization",
                message="Google approval is ready. Open the authorization link, approve access, then return here.",
                authorization_url=url,
            )
            save_youtube_job(job_id)
        authorize_youtube(youtube_client_secret(), YOUTUBE_TOKEN, publish_url)
        YOUTUBE_JOBS[job_id].update(status="completed", message="YouTube connected.")
    except Exception as error:
        YOUTUBE_JOBS[job_id].update(status="failed", error=str(error))
    save_youtube_job(job_id)


def run_youtube_upload(job_id: str, title: str, youtube_title: str, description: str, tags: list[str], playlist: str, privacy: str) -> None:
    try:
        video = FINISHED / f"{title}-with-lyrics.mp4"
        if not video.exists():
            raise FileNotFoundError(f"Render the video first. Missing: {video.name}")
        YOUTUBE_JOBS[job_id].update(status="uploading", progress=0, message="Starting resumable YouTube upload…")
        save_youtube_job(job_id)

        def update_progress(percent: int) -> None:
            YOUTUBE_JOBS[job_id].update(progress=percent, message=f"Uploading to YouTube… {percent}%")
            save_youtube_job(job_id)

        upload_description = ensure_youtube_channel_footer(description)
        thumbnail = prepare_youtube_thumbnail(title)
        result = upload_youtube_video(
            video, thumbnail, youtube_title, upload_description, tags, playlist, privacy,
            youtube_client_secret(), YOUTUBE_TOKEN, update_progress,
        )
        thumbnail_message = (
            " Custom cover thumbnail uploaded."
            if result.get("thumbnail_uploaded")
            else f" Video uploaded; custom thumbnail was not applied: {result.get('thumbnail_error', 'no cover art found')}"
        )
        playlist_message = ""
        if result.get("playlist"):
            if result.get("playlist_added"):
                playlist_message = f" Added to playlist after {result.get('playlist_attempts', 1)} attempt(s)."
            else:
                playlist_message = f" Video is safe, but playlist addition failed after retries: {result.get('playlist_error', 'unknown playlist error')}"
        YOUTUBE_JOBS[job_id].update(status="completed", progress=100, message=f"YouTube upload completed.{thumbnail_message}{playlist_message}", **result)
    except Exception as error:
        YOUTUBE_JOBS[job_id].update(status="failed", error=str(error))
    save_youtube_job(job_id)


def prepare_youtube_thumbnail(title: str) -> Path | None:
    """Find the project cover and produce a YouTube-safe 1280x720 JPEG."""
    folder = INPUT / safe_name(title)
    if not folder.is_dir():
        return None
    images = [item for item in folder.iterdir() if item.is_file() and item.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}]
    priorities = ("youtube-cover-bilingual", "ai-cover", "00-ai-cover", "cover")
    cover = next((item for stem in priorities for item in images if item.stem.casefold() == stem), None)
    if cover is None:
        cover = next((item for item in images if "cover" in item.stem.casefold()), None)
    if cover is None:
        return None
    output_dir = ROOT / "work" / "youtube-thumbnails"
    output_dir.mkdir(parents=True, exist_ok=True)
    output = output_dir / f"{safe_name(title)}.jpg"
    with Image.open(cover) as source:
        rgb = source.convert("RGB")
        canvas = ImageOps.fit(rgb, (1280, 720), method=Image.Resampling.LANCZOS)
        for quality in (92, 86, 80, 74, 68):
            canvas.save(output, "JPEG", quality=quality, optimize=True, progressive=True)
            if output.stat().st_size <= 2_000_000:
                break
    return output


def youtube_duration_seconds(value: str) -> int:
    match = re.fullmatch(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", str(value or ""))
    if not match:
        return 0
    hours, minutes, seconds = (int(part or 0) for part in match.groups())
    return hours * 3600 + minutes * 60 + seconds


def youtube_card_terms(video: dict) -> set[str]:
    text = " ".join([video.get("title", ""), *video.get("tags", []), video.get("description", "")[:800]]).casefold()
    latin = set(re.findall(r"[a-z0-9]{2,}", text))
    chinese = set(re.findall(r"[\u3400-\u9fff]{2}", text))
    return latin | chinese


def build_youtube_card_plan(catalog: dict) -> dict:
    videos = catalog.get("videos", [])
    public_targets = [video for video in videos if video.get("privacy") == "public"]
    public_playlists = [item for item in catalog.get("playlists", []) if item.get("privacy") == "public"]
    terms = {video.get("id", ""): youtube_card_terms(video) for video in videos}
    plans = []
    for source in videos:
        duration = youtube_duration_seconds(source.get("duration", ""))
        candidates = []
        for target in public_targets:
            if target.get("id") == source.get("id"):
                continue
            overlap = len(terms.get(source.get("id", ""), set()) & terms.get(target.get("id", ""), set()))
            candidates.append((overlap, int(target.get("views", 0)), target))
        candidates.sort(key=lambda row: (row[0], row[1]), reverse=True)
        recommended = candidates[0][2] if candidates else None
        score = candidates[0][0] if candidates else 0
        timestamp = max(10, min(max(10, duration - 20), round(duration * 0.62))) if duration else 30
        playlist = public_playlists[0] if public_playlists else None
        plans.append({
            "source_id": source.get("id", ""),
            "source_title": source.get("title", ""),
            "source_privacy": source.get("privacy", ""),
            "made_for_kids": bool(source.get("made_for_kids")),
            "duration_seconds": duration,
            "timestamp_seconds": timestamp,
            "target_type": "video" if recommended else ("playlist" if playlist else "none"),
            "target_id": recommended.get("id", "") if recommended else (playlist.get("id", "") if playlist else ""),
            "target_title": recommended.get("title", "") if recommended else (playlist.get("title", "") if playlist else ""),
            "reason": f"Related metadata match ({score} shared terms); review before saving in Studio." if recommended else "No public related video found; review a public playlist instead.",
            "eligible": not bool(source.get("made_for_kids")),
            "studio_url": f"https://studio.youtube.com/video/{source.get('id', '')}/edit",
        })
    return {
        "channel": catalog.get("channel", {}),
        "videos": videos,
        "playlists": catalog.get("playlists", []),
        "plans": plans,
        "notice": "YouTube's Data API cannot write info cards. Review this plan, then add each card in YouTube Studio.",
    }


YOUTUBE_PLAYLIST_GROUPS = (
    {
        "key": "heartbreak", "title": "雨夜伤感情歌｜失恋・错过・想念",
        "description": "关于失恋、错过、重逢与深夜想念的原创华语情歌。",
        "keywords": ("想起", "别后", "别等", "失眠", "记得爱", "記得愛", "喜欢你", "心电讯息", "对不起", "還愛你", "还爱你", "后来", "告别", "错过", "失恋", "分离"),
    },
    {
        "key": "romantic", "title": "浪漫慢摇｜Dream Pop・夜色・微醺",
        "description": "梦幻女声、城市夜色、微醺慢摇与浪漫电子流行。",
        "keywords": ("微醺", "月光慢摇", "心电讯息", "一纸相思", "白羊座女孩", "潮汐深处", "summer boss", "夏日主角", "慢摇", "电子", "夜色", "dream pop"),
    },
    {
        "key": "folk", "title": "城市民谣｜治愈・成长・人生旅途",
        "description": "写给城市生活、成长、远方与慢慢变好的原创民谣。",
        "keywords": ("总会有人", "别知己", "再亮的城", "一点点懂", "背包", "看透", "民谣", "成长", "旅途", "远方", "治愈"),
    },
    {
        "key": "ancient", "title": "古风相思｜江南・宿命・前世今生",
        "description": "江南烟雨、古典相思、宿命重逢与前世今生的国风歌曲。",
        "keywords": ("花影成双", "琵琶落雁", "中秋相思", "雨落西湖", "渡我不渡她", "一夜同舟", "古风", "相思", "西湖", "前世", "女儿国"),
    },
    {
        "key": "epic", "title": "史诗国风｜战争・仙侠・英雄",
        "description": "英雄、山河、战争与仙侠世界的史诗国风音乐影像。",
        "keywords": ("不负山河", "白袍", "渡劫", "史诗", "战争", "英雄", "山河", "仙侠"),
    },
    {
        "key": "atmospheric", "title": "氛围电子｜Dreamscape・ASMR・实验音乐",
        "description": "氛围电子、梦境音景、ASMR与实验性中文音乐影像。",
        "keywords": ("潮汐深处", "纸伞听雨", "微醺", "一纸相思", "白羊座女孩", "asmr", "atmospheric", "氛围", "电子", "梦幻"),
    },
)


def build_youtube_playlist_plan(catalog: dict) -> dict:
    public_videos = [video for video in catalog.get("videos", []) if video.get("privacy") == "public"]
    groups = [{**definition, "videos": []} for definition in YOUTUBE_PLAYLIST_GROUPS]
    for video in public_videos:
        title = str(video.get("title", "")).casefold()
        metadata = " ".join([title, " ".join(video.get("tags", [])), str(video.get("description", ""))[:1200].casefold()])
        scores = []
        for index, group in enumerate(groups):
            score = sum((5 if keyword.casefold() in title else 1) for keyword in group["keywords"] if keyword.casefold() in metadata)
            if score:
                scores.append((score, index))
        for score, index in sorted(scores, reverse=True)[:2]:
            groups[index]["videos"].append({
                "id": video.get("id", ""), "title": video.get("title", ""),
                "views": int(video.get("views", 0)), "score": score,
            })
    planned = []
    for group in groups:
        group["videos"].sort(key=lambda item: (item["views"], item["score"]), reverse=True)
        planned.append({key: value for key, value in group.items() if key != "keywords"})
    return {
        "channel": catalog.get("channel", {}), "groups": planned,
        "public_video_count": len(public_videos),
        "notice": "Preview only. Applying creates or reuses selected playlists and adds missing videos. Nothing is deleted.",
    }


def ai_keys() -> tuple[str, str]:
    env_file = read_env_file()
    if ENV_FILE.exists():
        # Once .env exists it is authoritative, preventing an obsolete shell
        # variable or browser-saved key from unexpectedly taking precedence.
        return env_file.get("OPENAI_API_KEY", ""), env_file.get("APIFRAME_API_KEY", "")
    saved = {}
    if AI_SETTINGS.exists():
        try:
            saved = json.loads(AI_SETTINGS.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
    return (
        os.environ.get("OPENAI_API_KEY", saved.get("openai", "")),
        os.environ.get("APIFRAME_API_KEY", saved.get("apiframe", "")),
    )


def api_request(method: str, url: str, **kwargs) -> requests.Response:
    """Call an external API without inheriting accidental OS proxy settings.

    Set MP4MTV_USE_SYSTEM_PROXY=1 in .env only when a real corporate proxy is
    required. This prevents launch environments from silently injecting a
    dead loopback proxy such as 127.0.0.1:9.
    """
    setting = read_env_file().get("MP4MTV_USE_SYSTEM_PROXY", "").casefold()
    session = requests.Session()
    session.trust_env = setting in {"1", "true", "yes", "on"}
    return session.request(method, url, **kwargs)


def validate_openai_key(key: str) -> None:
    """Reject an OpenAI key before presenting it as configured in the UI."""
    response = api_request(
        "GET",
        "https://api.openai.com/v1/models",
        headers={"Authorization": f"Bearer {key}"},
        timeout=30,
    )
    if response.status_code == 401:
        raise ValueError("OpenAI rejected this API key. Create or copy a valid key, then try again.")
    if not response.ok:
        raise RuntimeError(f"Could not verify the OpenAI key (HTTP {response.status_code}).")


def apiframe_request(method: str, url: str, api_key: str, **kwargs) -> requests.Response:
    """Retry transient APIframe failures and preserve the provider error."""
    headers = dict(kwargs.pop("headers", {}))
    headers.setdefault("X-API-Key", api_key)
    response = None
    for attempt in range(4):
        response = api_request(method, url, headers=headers, **kwargs)
        if response.status_code not in {429, 500, 502, 503, 504}:
            break
        retry_after = response.headers.get("Retry-After", "")
        try:
            delay = max(1.0, min(20.0, float(retry_after)))
        except ValueError:
            delay = 2.0 * (attempt + 1)
        if attempt < 3:
            time.sleep(delay)
    if response is None:
        raise RuntimeError("APIframe did not return a response.")
    if not response.ok:
        try:
            payload = response.json()
            detail = payload.get("error") or payload.get("message") or str(payload)
        except ValueError:
            detail = response.text.strip()[:500]
        raise RuntimeError(f"APIframe {response.status_code}: {detail or response.reason}")
    return response


def openai_response_request(api_key: str, payload: dict) -> requests.Response:
    """Retry transient Responses API failures and retain actionable provider errors."""
    response = None
    for attempt in range(5):
        response = api_request(
            "POST",
            "https://api.openai.com/v1/responses",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json=payload,
            timeout=240,
        )
        if response.status_code == 429:
            try:
                if response.json().get("error", {}).get("code") == "credit_balance_exhausted":
                    break
            except ValueError:
                pass
        if response.status_code not in {429, 500, 502, 503, 504}:
            break
        retry_after = response.headers.get("Retry-After", "")
        try:
            delay = max(2.0, min(30.0, float(retry_after)))
        except ValueError:
            delay = min(30.0, 3.0 * (attempt + 1))
        if attempt < 4:
            time.sleep(delay)
    if response is None:
        raise RuntimeError("OpenAI did not return a response.")
    if not response.ok:
        try:
            error = response.json().get("error", {})
            detail = error.get("message") or str(error)
            code = error.get("code") or error.get("type")
        except ValueError:
            detail = response.text.strip()[:500]
            code = None
        suffix = f" ({code})" if code else ""
        raise RuntimeError(f"OpenAI Responses API {response.status_code}{suffix}: {detail or response.reason}")
    return response


def compatible_storyboard_request(provider: str, prompt: str, schema: dict) -> dict:
    """Call an explicitly configured OpenAI-compatible art-director endpoint."""
    env = read_env_file()
    settings = {
        "deepseek": ("DEEPSEEK_API_KEY", "DEEPSEEK_BASE_URL", "DEEPSEEK_STORYBOARD_MODEL", "https://api.deepseek.com/v1", "deepseek-chat"),
        "minimax": ("MINIMAX_API_KEY", "MINIMAX_BASE_URL", "MINIMAX_STORYBOARD_MODEL", "", ""),
        "custom": ("ART_DIRECTOR_API_KEY", "ART_DIRECTOR_BASE_URL", "ART_DIRECTOR_MODEL", "", ""),
    }
    if provider not in settings:
        raise RuntimeError(f"Unknown art-director provider: {provider}")
    key_name, url_name, model_name, default_url, default_model = settings[provider]
    api_key = env.get(key_name, "")
    base_url = env.get(url_name, default_url).rstrip("/")
    model = env.get(model_name, default_model)
    if not api_key or not base_url or not model:
        raise RuntimeError(f"Configure {key_name}, {url_name}, and {model_name} in .env before using {provider.title()}.")
    response = api_request(
        "POST", f"{base_url}/chat/completions",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json={
            "model": model,
            "messages": [
                {"role": "system", "content": "You are a music-video director and storyboard artist. Return only valid JSON matching the supplied schema."},
                {"role": "user", "content": f"{prompt}\n\nRequired JSON Schema:\n{json.dumps(schema, ensure_ascii=False)}"},
            ],
            "response_format": {"type": "json_object"},
        }, timeout=240,
    )
    if not response.ok:
        try:
            detail = response.json().get("error", {}).get("message") or response.text[:500]
        except ValueError:
            detail = response.text[:500]
        raise RuntimeError(f"{provider.title()} art director {response.status_code}: {detail}")
    text = response.json().get("choices", [{}])[0].get("message", {}).get("content", "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.I | re.S)
    return json.loads(text)


def _shorten(value: object, limit: int) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()[:limit].strip()


def sanitize_youtube_metadata(raw: dict, song_title: str) -> dict:
    """Apply concise editorial limits and YouTube API limits deterministically."""
    title = _shorten(raw.get("title") or song_title, 100)
    alternatives = [_shorten(item, 100) for item in raw.get("alternative_titles", []) if _shorten(item, 100)][:3]
    while len(alternatives) < 3:
        alternatives.append(_shorten(f"{song_title} | Official Music Video", 100))
    hashtags: list[str] = []
    for item in [*raw.get("hashtags", []), "#SUNO"]:
        tag = re.sub(r"\s+", "", str(item or "").strip())
        tag = tag if tag.startswith("#") else f"#{tag}"
        if tag != "#" and tag.casefold() not in {value.casefold() for value in hashtags}:
            hashtags.append(tag[:100])
    hashtags = hashtags[:12]
    if "#suno" not in {tag.casefold() for tag in hashtags}:
        hashtags[-1 if hashtags else 0:] = ["#SUNO"]
    tags: list[str] = []
    for item in [song_title, *raw.get("youtube_tags", [])]:
        tag = _shorten(item, 100).strip("#, ")
        if tag and tag.casefold() not in {value.casefold() for value in tags}:
            if len(",".join([*tags, tag]).encode("utf-8")) <= 500 and len(tags) < 25:
                tags.append(tag)
    description = str(raw.get("description") or "").strip()[:1500].strip()
    if "#suno" not in description.casefold():
        description = f"{description}\n\n{' '.join(hashtags)}".strip()
    return {
        "title": title, "alternative_titles": alternatives,
        "description": description[:1800].strip(),
        "short_description": str(raw.get("short_description") or "").strip()[:600].strip(),
        "hook": _shorten(raw.get("hook"), 220), "hashtags": hashtags,
        "youtube_tags": tags,
        "thumbnail_text": [_shorten(item, 9) for item in raw.get("thumbnail_text", []) if _shorten(item, 9)][:3],
        "seo_angle": _shorten(raw.get("seo_angle"), 300),
        "english_title": _shorten(raw.get("english_title"), 80),
        "series_name": _shorten(raw.get("series_name"), 80),
        "series_name_english": _shorten(raw.get("series_name_english"), 80),
        "playlist_title": _shorten(raw.get("playlist_title"), 150),
        "cover_chinese_text": _shorten(raw.get("cover_chinese_text"), 18),
        "cover_english_text": _shorten(raw.get("cover_english_text"), 48),
        "description_cta": str(raw.get("description_cta") or "").strip()[:500].strip(),
        "pinned_comment": str(raw.get("pinned_comment") or "").strip()[:800].strip(),
        "end_screen_text": _shorten(raw.get("end_screen_text"), 120),
        "next_video_search": _shorten(raw.get("next_video_search"), 120),
        "cover_visual_direction": str(raw.get("cover_visual_direction") or "").strip()[:1800].strip(),
    }


def generate_youtube_metadata(values: dict) -> dict:
    openai_key, _ = ai_keys()
    if not openai_key:
        raise RuntimeError("OpenAI key is not configured. Add OPENAI_API_KEY to .env.")
    song_title = _shorten(values.get("title"), 100)
    if not song_title:
        raise ValueError("Song title is required.")
    schema = {
        "type": "object", "additionalProperties": False,
        "properties": {
            "title": {"type": "string"},
            "alternative_titles": {"type": "array", "minItems": 3, "maxItems": 3, "items": {"type": "string"}},
            "description": {"type": "string"}, "short_description": {"type": "string"}, "hook": {"type": "string"},
            "hashtags": {"type": "array", "minItems": 8, "maxItems": 12, "items": {"type": "string"}},
            "youtube_tags": {"type": "array", "minItems": 15, "maxItems": 25, "items": {"type": "string"}},
            "thumbnail_text": {"type": "array", "minItems": 3, "maxItems": 3, "items": {"type": "string"}},
            "seo_angle": {"type": "string"},
            "english_title": {"type": "string"},
            "series_name": {"type": "string"},
            "series_name_english": {"type": "string"},
            "playlist_title": {"type": "string"},
            "cover_chinese_text": {"type": "string"},
            "cover_english_text": {"type": "string"},
            "description_cta": {"type": "string"},
            "pinned_comment": {"type": "string"},
            "end_screen_text": {"type": "string"},
            "next_video_search": {"type": "string"},
            "cover_visual_direction": {"type": "string"},
        },
        "required": ["title", "alternative_titles", "description", "short_description", "hook", "hashtags", "youtube_tags", "thumbnail_text", "seo_angle", "english_title", "series_name", "series_name_english", "playlist_title", "cover_chinese_text", "cover_english_text", "description_cta", "pinned_comment", "end_screen_text", "next_video_search", "cover_visual_direction"],
    }
    prompt = f"""Create compact YouTube metadata for this music video.
Song title: {song_title}
Preferred English / international title: {values.get('english_title') or 'Not specified'}
Episode promotion / historical hook: {values.get('cover_promotion') or 'Not specified'}
Original lyric author / lyricist credit: {values.get('lyric_author') or 'Not specified'}
Lyrics: {str(values.get('lyrics') or '')[:14000]}
Music style / genre: {values.get('music_style') or 'Not specified'}
MV theme / visual concept: {values.get('mv_theme') or 'Not specified'}
Target audience: {values.get('target_audience') or 'Chinese-speaking music listeners age 20–45'}
Language: {values.get('language') or 'Mandarin'}
Current YouTube Research trend candidates: {', '.join(str(item) for item in values.get('trend_keywords', []) if str(item).strip()) or 'None supplied'}

Internally analyze emotion, story, strongest visual image and lyric hook, audience, genre and mood; do not output that analysis. Make the title emotional but never clickbait and keep the exact Chinese song title visible. When an English title is supplied, include it naturally in the best title and English description. When an episode promotion or historical hook is supplied, preserve its facts and use it once naturally; do not turn every Three Kingdoms song into Red Cliffs. If a lyric author is supplied, include a clear, respectful lyricist credit in the description exactly once; never imply the uploader wrote the original lyrics. Prefer song name + emotional hook + genre or MV descriptor. Use natural Chinese search phrases and selective English discovery terms. Write a human, cinematic, specific bilingual description of 100–180 words total: begin with a concise Chinese promotion, then add a clearly separated concise English promotion for international listeners. The English paragraph must communicate the song's mood, listening use, historical episode and visual atmosphere naturally; it must not merely repeat keywords. Use no filler and only 1–2 very short lyric excerpts. Short description: 40–70 words and bilingual when space permits. Return 8–12 hashtags including #SUNO and at least two useful English discovery hashtags. For Three Kingdoms projects include precise discovery terms such as Three Kingdoms, 三国志 and the actual episode/person only when relevant. Return 15–25 relevant YouTube tags mixing exact-title, genre, emotion, audience-intent and English discovery terms. Thumbnail options must each be fewer than 10 Chinese characters.

Also build a Suggested Videos package. Choose one narrow, reusable thematic series in Chinese and natural English, plus an exact playlist title. Create a standalone English song title. Cover Chinese text must be a strong emotional or story hook (18 characters maximum); cover English text must be a short natural international hook (48 characters maximum), not a literal keyword pile. description_cta must be a concise bilingual next-watch/playlist paragraph with placeholders [NEXT_VIDEO_URL] and [PLAYLIST_URL]. pinned_comment must be a concise bilingual question plus the same two placeholders. end_screen_text must be a short bilingual next-video instruction. next_video_search describes the closest catalog match to select next by theme, mood and genre. cover_visual_direction must be a specific 90–150 word image brief derived from the song's strongest story image and promotional hook: state cast count, meaningful physical action, setting, foreground/midground/background, camera angle/lens, lighting, palette and clean title-safe region. It must propose a fresh thumbnail composition, not a generic portrait, collage, or repetition of an earlier cover.

Treat the supplied YouTube Research phrases as candidate discovery signals. Select only the 2–5 phrases that accurately describe this exact song. Blend selected phrases naturally into the English description and YouTube tags; never repeat them mechanically, never use an instrumental keyword for a vocal song unless an instrumental version is actually present, and never use historical/fable/drama keywords for an unrelated modern romance. For a genuine Chinese mythology narrative, prioritize the exact reusable playlist title "中国神话音乐故事" and English series name "Chinese Mythology Music Stories", and consider "chinese mythology music", "chinese mythology songs", "chinese fables and folk stories", and "traditional chinese songs with lyrics" according to the actual music and lyric format. Keep every field concise and avoid repeated copy."""
    env = read_env_file()
    response = openai_response_request(openai_key, {
        "model": env.get("OPENAI_YOUTUBE_METADATA_MODEL") or env.get("OPENAI_STORYBOARD_MODEL") or "gpt-5.6-terra",
        "reasoning": {"effort": "medium"}, "store": False,
        "input": [
            {"role": "developer", "content": "You are a YouTube music marketing strategist and human-sounding copywriter. Return only structured metadata."},
            {"role": "user", "content": prompt},
        ],
        "text": {"format": {"type": "json_schema", "name": "youtube_music_metadata", "strict": True, "schema": schema}},
    })
    payload = response.json()
    output_text = payload.get("output_text", "") or "".join(
        content.get("text", "") for item in payload.get("output", []) for content in item.get("content", []) if content.get("type") == "output_text"
    )
    return sanitize_youtube_metadata(json.loads(output_text), song_title)


def generate_cover_art_direction(values: dict) -> dict:
    openai_key, _ = ai_keys()
    if not openai_key:
        raise RuntimeError("OpenAI key is not configured. Add OPENAI_API_KEY to .env.")
    title = _shorten(values.get("title"), 100)
    if not title:
        raise ValueError("Song title is required.")
    schema = {
        "type": "object", "additionalProperties": False,
        "properties": {"cover_prompt": {"type": "string"}, "concept": {"type": "string"}},
        "required": ["cover_prompt", "concept"],
    }
    prompt = f"""Write one detailed, production-ready visual direction for a 16:9 YouTube music-video cover.
Song title: {title}
Exact English / international title: {values.get('english_title') or 'None'}
Exact cover promotion line: {values.get('cover_promotion') or 'None'}
Lyrics: {str(values.get('lyrics') or '')[:12000]}
Music style: {values.get('music_style') or 'Not specified'}
Story premise/treatment: {str(values.get('story') or '')[:5000]}
Visual identity: {values.get('visual_identity') or 'Custom'}
Visual DNA: {str(values.get('visual_dna') or '')[:4000]}
Character/cast lock: {str(values.get('character_text') or '')[:3000]}
Reference roles available: {values.get('reference_roles') or []}
User's current cover idea: {str(values.get('current_prompt') or '')[:3000]}

The cover_prompt must be a compact 140–240 word art-director brief. Specify: one strong emotional concept tied to the lyrics; exact visible cast count and a meaningful physical action rather than standing still; expression and body language; setting, era and production design; foreground/midground/background; focal placement and intentional clean negative space for the title; shot size, camera angle and lens; lighting direction; controlled palette and color contrast; atmosphere/weather; wardrobe and identity continuity; image medium/texture consistent with the supplied Visual Identity and DNA; and thumbnail readability at small size. Avoid generic portrait poses, centered passport composition, visual clutter, tiny faces, muddy darkness, extra people, duplicated limbs, malformed hands, embedded lyrics, random words, logos and watermarks. Do not invent conflicts with supplied character, wardrobe, era, location, Visual ID or DNA. Mention that only the exact Chinese song title, supplied English title and supplied cover promotion line may appear, omitting any field marked None, with no other text. Return visual direction only—not an image-generation preamble or analysis."""
    env = read_env_file()
    response = openai_response_request(openai_key, {
        "model": env.get("OPENAI_COVER_PROMPT_MODEL") or env.get("OPENAI_STORYBOARD_MODEL") or "gpt-5.6-terra",
        "reasoning": {"effort": "medium"}, "store": False,
        "input": [
            {"role": "developer", "content": "You are an expert music-cover art director. Produce specific, coherent, thumbnail-effective visual direction."},
            {"role": "user", "content": prompt},
        ],
        "text": {"format": {"type": "json_schema", "name": "cover_art_direction", "strict": True, "schema": schema}},
    })
    payload = response.json()
    output_text = payload.get("output_text", "") or "".join(
        content.get("text", "") for item in payload.get("output", []) for content in item.get("content", []) if content.get("type") == "output_text"
    )
    result = json.loads(output_text)
    return {"cover_prompt": str(result.get("cover_prompt", "")).strip()[:5000], "concept": _shorten(result.get("concept"), 300)}


def sanitize_image_prompt_for_safety(prompt: str) -> str:
    """Rewrite false-positive-prone romance wording into an all-ages art brief."""
    replacements = (
        (r"\bintimate\b", "warm"),
        (r"\bembracing\b|\bclose embrace\b|\bembrace\b", "standing together with respectful warmth"),
        (r"\bkissing\b|\bkiss\b", "sharing affectionate eye contact"),
        (r"\bbarefoot\b|\bbare feet\b", "wearing simple beach sandals"),
        (r"\bwet sand\b", "reflective shoreline"),
        (r"\bluminous skin\b", "luminous faces"),
        (r"\bfluid body movement\b", "natural dance-like movement"),
        (r"\bbodies\b", "figures"),
        (r"\blightweight summer clothing\b", "modest full-coverage casual resort clothing"),
        (r"\bmedium close-up\b|\bclose-up\b", "medium portrait"),
        (r"\bshoulder-to-shoulder\b", "side by side"),
        (r"\bshoulder\b", "side"),
        (r"\bshared? (?:quiet )?breath\b|\bbreath\b", "calm moment"),
        (r"\bbody language\b", "expressions and posture"),
        (r"\bskin tones?\b|\bwarm skin\b", "warm facial tones"),
        (r"\bprivate smile\b", "gentle smile"),
        (r"\bstand(?:ing)? close\b", "stand nearby"),
        (r"\bno explicit sensuality\b|\bexplicit sensuality\b|\bsensuality\b", ""),
    )
    safe = prompt
    for pattern, replacement in replacements:
        safe = re.sub(pattern, replacement, safe, flags=re.IGNORECASE)
    safe = re.sub(r"\s+", " ", safe).strip()
    return (
        "MAINSTREAM ALL-AGES MUSIC-VIDEO IMAGE. All depicted people are clearly adults wearing modest, "
        "full-coverage everyday clothing. Convey romance through respectful eye contact, holding hands, "
        "walking side by side, and gentle dance-like movement with neutral posing. " + safe
    )


def sanitize_image_prompt_for_historical_action(prompt: str) -> str:
    """Keep historical stakes while removing graphic or direct injury language."""
    replacements = (
        (r"\bblood[- ]?stained\b|\bbloodied\b|\bcovered in blood\b|\bblood spatter\b", "marked by dust and rain"),
        (r"\bblood\b|\bgore\b", "battlefield dust"),
        (r"\bkill(?:ed|ing|s)?\b|\bslay(?:ing|s|n)?\b|\bexecute(?:d|s|ing)?\b", "overcome"),
        (r"\bdead bodies?\b|\bcorpses?\b|\bsevered limbs?\b", "abandoned armor and banners"),
        (r"\bwound(?:ed|s|ing)?\b|\binjur(?:y|ies|ed)\b", "battle-worn condition"),
        (r"\bmassacre\b|\bslaughter\b", "decisive historical confrontation"),
        (r"\bstab(?:bed|bing|s)?\b|\bimpal(?:e|ed|ing)\b|\bdecapitat(?:e|ed|ing|ion)\b", "force back"),
        (r"\bblade(?:s)? (?:through|into)\b", "weapons held clear of"),
        (r"\battacks?\b", "advances against"),
        (r"\bexplosive battle\b|\bviolent battle\b", "large-scale historical confrontation"),
        (r"血染(?:白袍|战袍|衣甲)?", "战尘沾染白袍"),
        (r"鲜血|流血|血迹|血泊|血肉", "战尘"),
        (r"杀出|杀入|斩杀|击杀|诛杀", "突围"),
        (r"万人刀|刀山|刀锋擦肩", "重重军阵"),
        (r"尸体|尸首|断肢|残肢", "遗落的甲胄与旌旗"),
        (r"屠杀|血战|死战", "决战"),
        (r"葬沙场|战死沙场", "守到最后"),
    )
    safe = prompt
    for pattern, replacement in replacements:
        safe = re.sub(pattern, replacement, safe, flags=re.IGNORECASE)
    safe = re.sub(r"\s+", " ", safe).strip()
    return (
        "NON-GRAPHIC HISTORICAL EPIC FOR A MAINSTREAM ALL-AGES AUDIENCE. Show strategic tension, heroic resolve, "
        "armies in formation, cavalry movement, banners, smoke, weather, defensive maneuvers and cinematic scale. "
        "Weapons may be carried or raised, but show no weapon making contact with a person, no visible injury, no blood, "
        "no bodies, no suffering and no graphic aftermath. Emphasize escape, protection, command decisions and atmosphere. "
        + safe
    )


def sanitize_image_prompt_for_unspecified_safety(prompt: str) -> str:
    """Conservative fallback when the Images API omits a violation category."""
    safe = sanitize_image_prompt_for_historical_action(prompt)
    replacements = (
        (r"\bintimate\b|\bsensual\b|\bseductive\b", "emotionally warm"),
        (r"\bkissing\b|\bkiss\b|\bembracing\b|\bembrace\b", "sharing a respectful glance"),
        (r"\bvisible infant face\b|\binfant(?:'s)? (?:small )?face (?:is )?visible[^.]*", "fully covered securely swaddled bundle remains visible"),
        (r"\b(?:tiny|small) (?:relaxed )?infant hand emerges[^.]*", "one small fold of the swaddling cloth catches the light"),
        (r"\binfant Liu Shan\b", "Liu Shan represented only as a fully covered secure swaddled bundle"),
        (r"\binfant\b(?!\s+(?:bundle|Liu Shan))", "fully covered swaddled infant bundle"),
        (r"婴儿刘禅|幼主刘禅", "完全包裹且固定妥当的刘禅襁褓（不露面部或皮肤）"),
        (r"婴儿|幼儿|孩子的脸|婴儿的手", "完全包裹的襁褓（不露面部或皮肤）"),
    )
    for pattern, replacement in replacements:
        safe = re.sub(pattern, replacement, safe, flags=re.IGNORECASE)
    safe = re.sub(r"\s+", " ", safe).strip()
    return (
        "CONSERVATIVE MAINSTREAM SAFETY VERSION. All people are respectfully depicted and fully clothed. "
        "Any minor required by the historical story appears only as a fully covered, securely fastened swaddled bundle "
        "with no visible face, skin or anatomy. No sexual context, injury, blood, weapon contact, suffering or graphic detail. "
        + safe
    )


def _image_safety_violations(response) -> set[str]:
    if response.status_code != 400:
        return set()
    try:
        detail = json.dumps(response.json(), ensure_ascii=False).lower()
    except ValueError:
        detail = response.text.lower()
    if "safety" not in detail:
        return set()
    violations = set(re.findall(r"(?:safety_violations|violations?)\s*[=:]\s*\[?['\"]?([a-z_-]+)", detail))
    for category in ("sexual", "violence"):
        if category in detail:
            violations.add(category)
    if not violations and ("rejected by the safety system" in detail or "safety system" in detail):
        violations.add("unspecified")
    return violations


def openai_image_request(api_key: str, prompt: str, references: list[tuple[str, bytes]] | None = None,
                         safety_fallback_references: list[tuple[str, bytes]] | None = None,
                         model: str = "gpt-image-2") -> bytes:
    """Generate one scene through a supported OpenAI Images model."""
    headers = {"Authorization": f"Bearer {api_key}"}
    response = None
    active_prompt = prompt
    active_references = references
    sexual_sanitized = False
    violence_sanitized = False
    unspecified_sanitized = False
    reference_safety_stage = 0
    for attempt in range(7):
        if active_references:
            response = api_request(
                "POST",
                "https://api.openai.com/v1/images/edits",
                headers=headers,
                data={"model": model, "prompt": active_prompt, "size": "1536x1024", "quality": "medium", "output_format": "png"},
                files=[("image[]", (filename, data, "image/jpeg")) for filename, data in active_references],
                timeout=300,
            )
        else:
            response = api_request(
                "POST",
                "https://api.openai.com/v1/images/generations",
                headers={**headers, "Content-Type": "application/json"},
                json={"model": model, "prompt": active_prompt, "size": "1536x1024", "quality": "medium", "output_format": "png", "n": 1},
                timeout=300,
            )
        safety_violations = _image_safety_violations(response)
        if "sexual" in safety_violations and not sexual_sanitized:
            active_prompt = sanitize_image_prompt_for_safety(active_prompt)
            sexual_sanitized = True
            continue
        if "violence" in safety_violations and not violence_sanitized:
            active_prompt = sanitize_image_prompt_for_historical_action(active_prompt)
            violence_sanitized = True
            continue
        if "unspecified" in safety_violations and not unspecified_sanitized:
            active_prompt = sanitize_image_prompt_for_unspecified_safety(active_prompt)
            unspecified_sanitized = True
            continue
        if safety_violations and reference_safety_stage == 0 and active_references:
            # A support/style reference can itself trip the edit endpoint's
            # classifier. Retain only definitive cast references if supplied.
            active_references = safety_fallback_references or None
            reference_safety_stage = 1
            continue
        if safety_violations and reference_safety_stage == 1 and active_references:
            # Last-resort generation keeps the sanitized art direction but
            # removes image inputs so one problematic attachment cannot abort
            # an otherwise valid batch.
            active_references = None
            reference_safety_stage = 2
            continue
        if response.status_code not in {429, 500, 502, 503, 504}:
            break
        if attempt < 3:
            time.sleep(2.0 * (attempt + 1))
    if response is None:
        raise RuntimeError("OpenAI did not return a response.")
    if not response.ok:
        try:
            payload = response.json()
            detail = payload.get("error", {}).get("message") or payload.get("error") or payload.get("message") or str(payload)
        except ValueError:
            detail = response.text.strip()[:500]
        raise RuntimeError(f"OpenAI Images API {response.status_code}: {detail or response.reason}")
    result = response.json().get("data", [{}])[0]
    if result.get("b64_json"):
        return base64.b64decode(result["b64_json"])
    if result.get("url"):
        download = api_request("GET", result["url"], timeout=120)
        download.raise_for_status()
        return download.content
    raise RuntimeError("OpenAI completed image generation without returning image data.")


def normalize_generated_image(data: bytes) -> bytes:
    """Center-crop generated artwork to an exact 16:9 PNG."""
    try:
        picture = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
    except (OSError, ValueError) as error:
        raise RuntimeError(f"The generated image could not be decoded: {error}") from error

    width, height = picture.size
    target_ratio = 16 / 9
    current_ratio = width / height
    if current_ratio > target_ratio:
        crop_width = round(height * target_ratio)
        left = (width - crop_width) // 2
        picture = picture.crop((left, 0, left + crop_width, height))
    elif current_ratio < target_ratio:
        crop_height = round(width / target_ratio)
        top = (height - crop_height) // 2
        picture = picture.crop((0, top, width, top + crop_height))

    buffer = io.BytesIO()
    picture.save(buffer, format="PNG", optimize=True)
    return buffer.getvalue()


def reference_role_anchor(roles: list[str]) -> str:
    if not roles:
        return "No reference images are currently assigned."
    return "REFERENCE ASSIGNMENTS: " + "; ".join(
        f"reference image {index + 1} is the {role.lower()}"
        for index, role in enumerate(roles)
    ) + ". Treat character references as identity locks, location references as environment guides, prop references as object locks, visual-style references only as art-direction guides, story-theme/motif references as narrative-world guides, and pose/action-only references strictly as body-mechanics and camera-angle guides. A pose/action reference never controls identity, face, hair, clothing, ethnicity, age, colors, location, or rendering style."


CHARACTER_ROLE_KINDS = ("Male lead", "Female lead", "Supporting character", "Child character", "Duo leads")


def is_character_reference_role(role: str) -> bool:
    return any(role == kind or role.startswith(f"{kind} — ") for kind in CHARACTER_ROLE_KINDS)


def supporting_character_rule(roles: list[str]) -> str:
    supporting_count = sum(role == "Supporting character" or role.startswith("Supporting character — ") for role in roles)
    if not supporting_count:
        return "Do not invent a recurring supporting character unless the lyrics clearly require one."
    label = "supporting character" if supporting_count == 1 else f"{supporting_count} distinct supporting characters"
    return (
        f"The uploaded references include {label}. The supporting character is mandatory story material, not background decoration. "
        "In story_treatment, explicitly define each supporting character's relationship to the protagonist, personal motivation, narrative function, and effect on the protagonist's decision. "
        "Give each supporting character a clear introduction, at least one consequential interaction or reaction, and a resolved final state across multiple appropriate shots. "
        "In every shot where one appears, name them as SUPPORTING CHARACTER and identify the matching reference image number; describe their visible action, expression, blocking, and interaction with the protagonist. "
        "Do not merge their identity with a lead, replace a lead with them, or omit them from the image_prompt."
    )


def shot_uniqueness_rule(index: int) -> str:
    assignments = (
        "24mm low wide; subject on left third; movement toward frame-right; foreground crossing the lens",
        "85mm right-side profile close-up; subject on right third; hands visible at separate depths",
        "35mm high three-quarter environmental frame; diagonal blocking; people occupy less than half the image",
        "50mm over-shoulder from behind the secondary subject; interrupted eye line; asymmetric faces",
        "28mm lateral full-body frame; movement toward frame-left; reflective foreground",
        "65mm seated side composition; unequal body heights; opposing torso angles; negative space on left",
        "40mm low doorway frame; one subject entering depth while another turns across the visual axis",
        "90mm elevated detail; off-center face plus expressive hands; compressed background",
        "32mm rear three-quarter environmental view; movement away on a deep diagonal; foreground bokeh on right",
        "55mm low frontal-oblique medium frame; torso twisting across the image; no square shoulders",
        "24mm overhead architectural wide; small figures on separate depth planes; no centered portrait",
        "75mm view through glass from the opposite side; action and reflection placed on different thirds",
    )
    return (
        f"MANDATORY UNIQUE FRAME {index + 1}: {assignments[index % len(assignments)]}. "
        "This image must not repeat another scene's pose family, crop, camera height, camera side, subject placement, gesture or movement direction."
    )


def develop_storyboard(title: str, lyrics: str, style: str, count: int, main_character: str = "Both", ethnicity: str = "Unspecified", additional_prompt: str = "", story_mode: str = "Still Image Lyric Montage", approved_treatment: str = "", reference_roles: list[str] | None = None, story_premise: str = "", visual_identity: str = "", visual_dna: str = "", art_director: str = "openai", response_request=None, character_rule_override: str = "") -> dict:
    openai_key, _ = ai_keys()
    if art_director == "openai" and not openai_key:
        raise RuntimeError("OpenAI key is not configured. Open AI SETUP in the UI.")
    shot_schema = {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "number": {"type": "integer"},
            "section": {"type": "string"},
            "story": {"type": "string"},
            "location_name_zh": {"type": "string"},
            "image_prompt": {"type": "string"},
            "composition": {"type": "string", "enum": ["single_character", "multi_character", "scene_only", "object_detail"]},
            "reference_indices": {"type": "array", "items": {"type": "integer"}},
            "use_hand_prop": {"type": "boolean"},
            "hand_prop": {"type": "string"},
        },
        "required": ["number", "section", "story", "location_name_zh", "image_prompt", "composition", "reference_indices", "use_hand_prop", "hand_prop"],
    }
    schema = {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "story_treatment": {"type": "string"},
            "visual_bible": {"type": "string"},
            "shots": {"type": "array", "minItems": count, "maxItems": count, "items": shot_schema},
        },
        "required": ["story_treatment", "visual_bible", "shots"],
    }
    lyrics = normalize_lyrics(lyrics)
    character_rule = character_rule_override or identity_anchor(main_character, ethnicity)
    roles = reference_roles or []
    reference_rule = reference_role_anchor(roles)
    supporting_rule = supporting_character_rule(roles)
    still_image_mode = story_mode == "Still Image Lyric Montage"
    mode_rule = {
        "Still Image Lyric Montage": "Design a simple sequence of self-contained, emotionally readable still tableaux that reflect the lyrics. Use memories, present-day solitude, landscapes, symbolic objects, and recurring motifs. Do not invent missions, disasters, mysteries, technical systems, villains, complicated causality, or actions that require intermediate movie footage to understand.",
        "Narrative Film": "Tell a clear cause-and-effect short film with a goal, obstacle, turning point, decision, consequence, and resolution.",
        "Romance": "Tell an emotionally specific relationship story with changing intimacy, conflict, separation or revelation, and a resolved final image.",
        "Performance": "Build a cinematic performance film whose staging, locations, coverage, and emotional intensity escalate with the music.",
        "Dream / Abstract": "Use dream logic and visual metaphor, but preserve a legible emotional progression and recurring symbols.",
        "Mixed": "Intercut a cause-and-effect narrative with motivated performance coverage; both strands must converge at the climax.",
    }.get(story_mode, "Design a simple sequence of self-contained, emotionally readable still tableaux that reflect the lyrics.")
    premise_rule = story_premise.strip() or "No separate premise supplied; infer the story from the lyrics and selected story mode."
    if story_premise.strip():
        treatment_rule = (
            "Create a completely new, concise still-image treatment from the authoritative premise/theme. Discard the previous plot. Translate the theme into an uncomplicated emotional progression and a few recurring visual motifs; every proposed moment must be understandable in one frozen image."
            if still_image_mode else
            "Create a completely new story_treatment from the authoritative premise/theme. The previous treatment is obsolete context: do not preserve or remix its plot, locations, chronology, character actions, symbols, ending, or shot concepts unless the new premise explicitly repeats them. Avoid superficial substitutions of names, colors, props, or locations; invent a genuinely different cause-and-effect visual narrative. Return the new treatment, then derive every shot exclusively from that new treatment."
        )
    elif approved_treatment.strip():
        treatment_rule = (
            "Revise the following user-edited treatment as the story foundation. "
            "Preserve its intentional story details while improving continuity, causality, visual progression, and compliance with the story mode, cast rules, and additional visual direction. "
            f"Return the revised treatment: {approved_treatment.strip()}"
        )
    else:
        treatment_rule = (
            "First write a concise mood treatment: the central emotion, a simple progression from opening to ending, and two or three recurring motifs. Avoid a plot synopsis."
            if still_image_mode else
            "First write a concise story_treatment defining the protagonist's goal, emotional conflict, beginning, turning point, climax, resolution, location progression, recurring visual symbol, and an ending image that resolves the opening image."
        )
    sequence_rule = (
        "Distribute the shots across the lyric sections in order. Each shot must work as a strong standalone illustration and communicate one clear emotion at a glance. Favor visual echoes and contrasts—together versus alone, warm memory versus cool present, paired objects versus a single object—over plot mechanics. Gentle time progression is enough. Do not require the viewer to infer off-screen travel, repairs, investigations, exchanges, or multi-step actions. The story field should briefly state the lyric connection, visible subject, emotion, and motif; it does not need to invent causal continuity."
        if still_image_mode else
        "Use every lyric section when planning the complete arc; do not illustrate lines literally and do not omit the ending. Map the available shots across these beats in order: establish world, introduce desire, reveal problem, first attempt, complication, emotional turn, failure or discovery, climactic decision, consequence, visual resolution. When fewer shots are requested, combine adjacent beats; when more are requested, expand actions and reactions without adding filler. Every shot must cause, answer, or meaningfully contrast with the previous shot. The story field must state the narrative purpose, visible action, character emotion/body language, continuity from the previous shot, lyric section, and transition into the next shot."
    )
    prompt = f"""Create exactly {count} sequential shots for a cinematic 16:9 lyric music video.
Song title: {title}\nMusic style: {style}\nStory mode: {story_mode}. {mode_rule}\nMain character rule: {character_rule}\n{reference_rule}\nSupporting-character rule: {supporting_rule}\nAuthoritative story premise/theme: {premise_rule}\nSelected visual identity: {visual_identity.strip() or 'No preset selected; develop an original look from the song.'}\nProject-specific visual DNA: {visual_dna.strip() or 'None supplied; create a distinctive project-specific visual language.'}\nAdditional visual direction: {additional_prompt.strip() or 'None supplied; infer from the lyrics and style.'}\n{treatment_rule}\nLyrics:\n{lyrics}
When an authoritative story premise is supplied, preserve its timeline, mystery, relationships, causal rules, reveal, and emotional truth. Expand it cinematically without contradicting or replacing it. Story-theme/motif reference images establish the world, atmosphere, technology, phenomena, and recurring symbols; select their reference numbers only for shots where those elements are actually visible. Pose / action only references supply body mechanics, limb placement, motion direction and camera angle only. Assign a pose/action reference only to a single_character or multi_character shot whose visible action benefits from it; never copy its person, face, hair, wardrobe, colors, setting or art style, and never assign it to scene_only or object_detail shots.
{sequence_rule}
Vary coverage intentionally across establishing wide, medium, close-up, insert/detail, over-shoulder, and environmental frames; avoid a sequence of similar portraits.
For every shot, choose composition precisely: single_character for exactly one visible recurring person, multi_character for two or more visible recurring people, scene_only when no recognizable person should appear, and object_detail for a prop/detail without visible faces. Set reference_indices to only the uploaded reference numbers actually required in that shot. Include all visible character references in multi_character shots; never include a character reference in scene_only or object_detail unless the person is visibly present. Include a location, style, or prop reference only when it materially applies. The image_prompt must explicitly state the exact visible cast count and identify each included reference number by its assigned role. Never introduce an unrequested extra person.
Treat cards, flowers, letters, photographs, gifts, phones, and similar hand-held objects as optional story actions, never as permanent character attributes. Set use_hand_prop true only when physically holding the named object is essential to that specific shot's cause-and-effect action; a lyric mentioning an object is not sufficient. Use hand_prop as the short object name when true and an empty string when false. Normally allow a hand-held prop in no more than two shots, and explicitly describe empty, relaxed, or naturally occupied hands in the following shot so the object does not persist.
Set location_name_zh to an empty string unless the Additional visual direction explicitly activates a special location-card rule for this project. When activated, use one concise accurate Chinese place name for each shot and reserve a clean lower-left safe area for it.
The visual_bible must lock character appearance, wardrobe states, hero props, geography, screen direction, weather, time progression, recurring symbol, palette, lighting, lens language, era, and art direction. Every image_prompt must be standalone and include visible action, emotion/body language, exact location/time, shot size, camera angle, lens/depth of field, lighting/color, continuity details, and cinematic 16:9 composition. Do not request text, captions, logos, or watermarks unless the project's special location-card rule is explicitly active. For every character shot, describe a physically committed moment already in progress using planted foot or contact point, weight distribution, torso rotation, opposing arm/leg mechanics, movement direction, environmental reaction, and a camera angle that reveals the action. Avoid idle standing, mannequin symmetry, both feet parallel, front-facing fashion poses, and vague words such as dynamic without visible mechanics. Reference images define identity and style, never a mandatory repeated pose."""
    if art_director != "openai":
        result = compatible_storyboard_request(art_director, prompt, schema)
    else:
        response = (response_request or openai_response_request)(openai_key, {
            "model": os.environ.get("OPENAI_STORYBOARD_MODEL", "gpt-5.6-terra"),
            "reasoning": {"effort": "medium"},
            "store": False,
            "input": [
                {"role": "developer", "content": "You are a music-video director and storyboard artist. Return production-ready visual plans."},
                {"role": "user", "content": prompt},
            ],
            "text": {"format": {"type": "json_schema", "name": "music_video_storyboard", "strict": True, "schema": schema}},
        })
        payload = response.json()
        output_text = payload.get("output_text", "")
        if not output_text:
            for item in payload.get("output", []):
                for content in item.get("content", []):
                    if content.get("type") == "output_text":
                        output_text += content.get("text", "")
        result = json.loads(output_text)
    result["visual_bible"] = f"{character_rule}. {result.get('visual_bible', '')}".strip()
    for shot in result.get("shots", []):
        shot["image_prompt"] = f"{character_rule}. {shot.get('image_prompt', '')}".strip()
    return result


def rewrite_single_shot(values: dict) -> dict:
    """Create a deliberately different visual solution for one existing shot."""
    current = values.get("shot") or {}
    schema = {
        "type": "object", "additionalProperties": False,
        "properties": {
            "story": {"type": "string"}, "location_name_zh": {"type": "string"}, "image_prompt": {"type": "string"},
            "composition": {"type": "string", "enum": ["single_character", "multi_character", "scene_only", "object_detail"]},
            "reference_indices": {"type": "array", "items": {"type": "integer"}},
            "use_hand_prop": {"type": "boolean"}, "hand_prop": {"type": "string"},
        },
        "required": ["story", "location_name_zh", "image_prompt", "composition", "reference_indices", "use_hand_prop", "hand_prop"],
    }
    existing_location_label = str(current.get("location_name_zh", "")).strip()
    location_rewrite_rule = (
        f'This project uses location cards. Set location_name_zh to a concise Chinese name for the rewritten location (currently “{existing_location_label}”) and reserve a clean lower-left safe area for it.'
        if existing_location_label else
        "Set location_name_zh to an empty string; this project does not use printed location cards."
    )
    prompt = f"""Rewrite one music-video still as a substantially different visual idea, not a paraphrase and not the same pose, framing, or location. Preserve the song section, emotional meaning, recurring-character identity, continuity constraints, and assigned references. Obey the visual identity and DNA. Return one production-ready standalone 16:9 image prompt with exact cast count, visible action, location/time, shot size, camera angle, lens/depth, lighting/color, and continuity. {location_rewrite_rule} No other text, captions, logos, or watermark.
Song: {values.get('title', '')}
Lyrics/context: {values.get('lyrics', '')}
Section: {current.get('section', '')}
Current story to rethink: {current.get('story', '')}
Current prompt to replace: {current.get('image_prompt', '')}
Visual bible: {values.get('visual_bible', '')}
Visual identity: {values.get('visual_identity', '')}
Visual DNA: {values.get('visual_dna', '')}
Available reference roles: {values.get('reference_roles', [])}"""
    provider = values.get("art_director", "openai")
    if provider != "openai":
        return compatible_storyboard_request(provider, prompt, schema)
    openai_key, _ = ai_keys()
    if not openai_key:
        raise RuntimeError("OpenAI key is not configured. Open AI SETUP in the UI.")
    response = openai_response_request(openai_key, {
        "model": os.environ.get("OPENAI_STORYBOARD_MODEL", "gpt-5.6-terra"),
        "reasoning": {"effort": "medium"}, "store": False,
        "input": [{"role": "developer", "content": "You are a music-video art director. Return only the requested shot JSON."}, {"role": "user", "content": prompt}],
        "text": {"format": {"type": "json_schema", "name": "rewritten_music_video_shot", "strict": True, "schema": schema}},
    })
    payload = response.json()
    output_text = payload.get("output_text", "")
    if not output_text:
        output_text = "".join(content.get("text", "") for item in payload.get("output", []) for content in item.get("content", []) if content.get("type") == "output_text")
    return json.loads(output_text)


def create_shot_dna(values: dict) -> dict:
    """Extract reusable action and composition mechanics from an existing shot prompt."""
    current = values.get("shot") or {}
    schema = {
        "type": "object", "additionalProperties": False,
        "properties": {
            "name": {"type": "string"},
            "shot_dna": {"type": "string"},
        },
        "required": ["name", "shot_dna"],
    }
    prompt = f"""Read the existing music-video still prompt below and create compact SHOT DNA.
SHOT DNA controls only the physical action, pose mechanics, subject blocking, camera position, lens perspective, foreground layering, and environmental motion. It must not redefine face, identity, hairstyle, wardrobe, ethnicity, location, era, palette, lighting, rendering style, or story facts.

Convert vague or static posing into one physically committed instant already in progress. State planted/contact points, weight distribution, torso rotation, opposing arm/leg mechanics, direction of force or travel, asymmetric silhouettes, environmental reaction, and the camera angle that makes the motion readable. For two people, give each a distinct action vector and clear spatial relationship. Avoid mannequin stance, parallel feet, centered fashion posing, and merely saying “dynamic.” Keep it reusable and between 70 and 120 words.

Song section: {current.get('section', '')}
Story purpose: {current.get('story', '')}
Existing prompt to analyze: {current.get('image_prompt', '')}
Composition: {current.get('composition', '')}

Return a short descriptive name and the Shot DNA only."""
    openai_key, _ = ai_keys()
    if not openai_key:
        raise RuntimeError("OpenAI key is not configured. Open AI SETUP in the UI.")
    env = read_env_file()
    response = openai_response_request(openai_key, {
        "model": env.get("OPENAI_SHOT_DNA_MODEL") or "gpt-5.4-mini",
        "reasoning": {"effort": "low"}, "store": False,
        "input": [
            {"role": "developer", "content": "You are a shot-design specialist. Extract concise reusable motion mechanics, not a new story or art style."},
            {"role": "user", "content": prompt},
        ],
        "text": {"format": {"type": "json_schema", "name": "shot_dna", "strict": True, "schema": schema}},
    })
    payload = response.json()
    output_text = payload.get("output_text", "") or "".join(
        content.get("text", "") for item in payload.get("output", [])
        for content in item.get("content", []) if content.get("type") == "output_text"
    )
    result = json.loads(output_text)
    return {"name": _shorten(result.get("name"), 80), "shot_dna": _shorten(result.get("shot_dna"), 1800)}


def create_shot_dna_batch(values: dict) -> dict:
    """Create Shot DNA for all character shots in one economical model call."""
    shots = [shot for shot in (values.get("shots") or []) if shot.get("composition") in {"single_character", "multi_character"}]
    if not shots:
        return {"items": []}
    selected_family = str(values.get("shot_dna_family", "")).strip()
    schema = {
        "type": "object", "additionalProperties": False,
        "properties": {
            "items": {
                "type": "array",
                "items": {
                    "type": "object", "additionalProperties": False,
                    "properties": {
                        "number": {"type": "integer"}, "name": {"type": "string"}, "shot_dna": {"type": "string"},
                    },
                    "required": ["number", "name", "shot_dna"],
                },
            },
        },
        "required": ["items"],
    }
    source = "\n\n".join(
        f"SHOT {int(shot.get('number') or index + 1)}\nSection: {shot.get('section', '')}\nPurpose: {str(shot.get('story', ''))[:1200]}\nPrompt: {str(shot.get('image_prompt', ''))[:3500]}\nComposition: {shot.get('composition', '')}"
        for index, shot in enumerate(shots)
    )
    family_rule = (
        f"USER-SELECTED SHOT FAMILY: {selected_family}. Treat this as a thematic action vocabulary, not one pose to repeat. Adapt it into a different physical action and camera solution for every shot."
        if selected_family else
        "No shot family was selected; invent the most suitable varied action vocabulary from the song sequence."
    )
    prompt = f"""Create distinct reusable SHOT DNA for every supplied character shot in one pass.
Shot DNA controls only physical action, pose mechanics, subject blocking, camera position, lens perspective, foreground layering and environmental motion. Preserve each existing story purpose, but do not redefine identity, face, hair, wardrobe, ethnicity, location, era, palette, lighting or rendering style.

{family_rule}

For every item, describe a physically committed instant already in progress: planted/contact points, weight distribution, torso rotation, opposing arm/leg mechanics, direction of force or travel, asymmetric silhouettes, environmental reaction, and the camera angle that makes it readable. For two people give each a different action vector. Every shot must differ from every other shot in at least four of these dimensions: action, body orientation, contact/gesture, shot size, camera height, camera side, lens, foreground, subject placement and movement direction. Do not repeat the same walking, standing, sitting, embracing, looking, phone-holding or crying pose. Do not create two centered waist-up portraits. Avoid mannequin stance, parallel feet, centered fashion posing and the vague word dynamic. Each shot_dna must be 55–100 words. Return exactly one item for each supplied shot using its original number.

{source}"""
    openai_key, _ = ai_keys()
    if not openai_key:
        raise RuntimeError("OpenAI key is not configured. Open AI SETUP in the UI.")
    env = read_env_file()
    response = openai_response_request(openai_key, {
        "model": env.get("OPENAI_SHOT_DNA_MODEL") or "gpt-5.4-mini",
        "reasoning": {"effort": "low"}, "store": False,
        "input": [
            {"role": "developer", "content": "You are a film blocking and action-design specialist. Produce varied, concise motion mechanics for a full still-image sequence."},
            {"role": "user", "content": prompt},
        ],
        "text": {"format": {"type": "json_schema", "name": "shot_dna_batch", "strict": True, "schema": schema}},
    })
    payload = response.json()
    output_text = payload.get("output_text", "") or "".join(
        content.get("text", "") for item in payload.get("output", [])
        for content in item.get("content", []) if content.get("type") == "output_text"
    )
    result = json.loads(output_text)
    uniqueness_assignments = [
        "wide 24mm ground-level frame, subject on left third, movement toward frame-right, strong foreground layer",
        "tight 85mm profile close-up from the right side, subject on right third, hands visible at different depths",
        "35mm high three-quarter view, diagonal blocking from lower-right to upper-left, environment occupying most of frame",
        "50mm over-shoulder frame from behind the secondary subject, asymmetric faces and interrupted eye line",
        "28mm lateral tracking-style wide, full body visible, movement toward frame-left, reflective foreground crossing lens",
        "65mm seated side two-shot, unequal body heights and opposing torso angles, negative space on left",
        "40mm doorway frame from a low left angle, one subject entering depth while the other turns across the axis",
        "90mm hand-and-expression detail from above eye level, compressed background and off-center face",
        "32mm rear three-quarter environmental frame, subject moving away on a deep diagonal, foreground bokeh on right",
        "55mm frontal-oblique medium shot from below shoulder height, body twisting across frame rather than facing squarely",
        "24mm overhead architectural wide, small figures separated across different depth planes, no centered portrait",
        "75mm reflection composition from the opposite side of glass, face and action on different thirds without duplication",
    ]
    items = []
    for index, item in enumerate(result.get("items", [])):
        number = int(item.get("number", 0))
        if number <= 0:
            continue
        assignment = uniqueness_assignments[index % len(uniqueness_assignments)]
        dna = f"{_shorten(item.get('shot_dna'), 1500)} ANTI-REPETITION FRAME ASSIGNMENT: {assignment}. Do not reuse the pose, crop, camera side or subject placement of any other shot in this sequence."
        items.append({"number": number, "name": _shorten(item.get("name"), 80), "shot_dna": _shorten(dna, 1800)})
    return {"items": items}


def generate_scene_images(job_id: str, title: str, storyboard: dict, references: list[tuple[str, bytes]], model: str, make_cover: bool, promo_description: str, main_character: str = "Both", ethnicity: str = "Unspecified", reference_roles: list[str] | None = None, allow_hand_props: bool = False, test_only: bool = False, selective: bool = False, character_set: bool = False) -> None:
    try:
        if ai_job_cancelled(job_id):
            AI_JOBS[job_id]["status"] = "cancelled"
            save_ai_job(job_id)
            return
        openai_key, apiframe_key = ai_keys()
        normalized_references = []
        original_reference_names = []
        for reference_index, (filename, data) in enumerate(references[:8]):
            original_reference_names.append(Path(filename).stem)
            # Normalize every browser-uploaded reference. APIframe's legacy
            # upload endpoint is strict about MIME type, filename, orientation,
            # and its 2 MB limit; phone formats and Unicode filenames can
            # otherwise return an opaque HTTP 400.
            try:
                picture = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
                picture.thumbnail((1800, 1800), Image.Resampling.LANCZOS)
                buffer = io.BytesIO()
                picture.save(buffer, format="JPEG", quality=88, optimize=True)
                data = buffer.getvalue()
                if len(data) > 1_900_000:
                    buffer = io.BytesIO()
                    picture.thumbnail((1400, 1400), Image.Resampling.LANCZOS)
                    picture.save(buffer, format="JPEG", quality=80, optimize=True)
                    data = buffer.getvalue()
                filename = f"reference-{reference_index + 1}.jpg"
                mime = "image/jpeg"
            except (OSError, ValueError) as error:
                raise RuntimeError(f"The reference image could not be decoded: {error}") from error
            normalized_references.append((filename, data))
        folder = INPUT / safe_name(title)
        folder.mkdir(parents=True, exist_ok=True)
        shots = storyboard.get("shots", [])
        active_roles = (reference_roles or [])[:len(normalized_references)]
        three_kingdoms_file_roles = {
            "three-kingdoms-zhao-yun.png": "Male lead — Zhao Yun · 赵云",
            "three-kingdoms-guan-yu.png": "Male lead — Guan Yu · 关羽",
            "three-kingdoms-zhang-fei.png": "Male lead — Zhang Fei · 张飞",
            "three-kingdoms-zhang-liao.png": "Male lead — Zhang Liao · 张辽",
            "three-kingdoms-lu-bu.png": "Male lead — Lü Bu · 吕布",
            "three-kingdoms-diao-chan.png": "Female lead — Diao Chan · 貂蝉",
        }
        active_roles = list(active_roles)
        for reference_index, reference_name in enumerate(original_reference_names[:len(normalized_references)]):
            corrected_role = three_kingdoms_file_roles.get(Path(reference_name).name.lower())
            if not corrected_role:
                continue
            while len(active_roles) <= reference_index:
                active_roles.append("")
            active_roles[reference_index] = corrected_role
        generation_folder: Path | None = None
        if not test_only and not selective and not character_set and model != "compare-all":
            versions_root = folder / "generations"
            versions_root.mkdir(parents=True, exist_ok=True)
            # Preserve one legacy/root-only set when versioning is first enabled.
            # Every subsequent full run is already represented by its own folder.
            has_versioned_images = any(
                item.is_file() and re.fullmatch(r"ai-(?:cover|\d+)\.png", item.name, re.IGNORECASE)
                for item in versions_root.rglob("*.png")
            )
            if not has_versioned_images:
                legacy_files = [
                    item for item in folder.iterdir()
                    if item.is_file() and re.fullmatch(r"ai-(?:cover|\d+)\.png", item.name, re.IGNORECASE)
                ]
                if legacy_files:
                    legacy_folder = versions_root / f"{time.strftime('%Y%m%d-%H%M%S')}-previous"
                    legacy_folder.mkdir(parents=True, exist_ok=True)
                    for item in legacy_files:
                        shutil.copy2(item, legacy_folder / item.name)
            character_labels = [role.split("—", 1)[-1].strip() for role in active_roles if is_character_reference_role(role)]
            raw_character_label = character_labels[0] if character_labels else "no-character"
            # Keep the directory comfortably below legacy Windows MAX_PATH.
            # The timestamp makes this short label unique without repeating long source filenames.
            character_label = safe_name(raw_character_label)[:28].rstrip(" .-") or "character"
            generation_folder = versions_root / f"{time.strftime('%Y%m%d-%H%M%S')}-{character_label}"
            generation_folder.mkdir(parents=True, exist_ok=True)
            AI_JOBS[job_id]["generation_folder"] = str(generation_folder.resolve())
            save_ai_job(job_id)
        support_roles = {"Location", "Prop / object", "Story theme / motif", "Visual style", "Crowd / group", "Pose / action only"}
        for index, role in enumerate(active_roles):
            if role not in support_roles or index >= len(normalized_references):
                continue
            SUPPORT_LIBRARY.mkdir(parents=True, exist_ok=True)
            safe_stem = re.sub(r"[^A-Za-z0-9._-]+", "-", original_reference_names[index]).strip("-.") or f"support-{index + 1}"
            (SUPPORT_LIBRARY / f"{safe_stem}.jpg").write_bytes(normalized_references[index][1])
        story_premise = str(storyboard.get("story_premise", "")).strip()
        premise_rule = (
            f"AUTHORITATIVE STORY PREMISE / THEME: {story_premise}. Preserve these facts, relationships, causal rules, reveal, and ending truth in every applicable image."
            if story_premise
            else ""
        )
        visual_identity = str(storyboard.get("visual_identity", "")).strip()
        visual_dna = str(storyboard.get("visual_dna", "")).strip()
        identity_style_rule = f"AUTHORITATIVE VISUAL IDENTITY: {visual_identity}. Apply this aesthetic consistently without copying the sample composition." if visual_identity else ""
        final_style_lock = (
            f"FINAL MANDATORY STYLE LOCK: {visual_identity}. This is the controlling image medium and rendering style. "
            "Override any conflicting style or medium wording inherited from the storyboard shot. "
            "If this identity is anime, donghua, illustration, ink, manga, collage, or stop-motion, do not render photorealistic live-action photography."
            if visual_identity else ""
        )
        dna_rule = f"AUTHORITATIVE PROJECT VISUAL DNA: {visual_dna}" if visual_dna else ""
        final_dna_lock = (
            f"FINAL MANDATORY PROJECT DNA: {visual_dna}. Override any conflicting era, location condition, transportation type, furniture age, palette, lens, or texture wording inherited from the visual bible or shot prompt."
            if visual_dna else ""
        )
        bible = f"{identity_anchor(main_character, ethnicity)}. {premise_rule} {identity_style_rule} {dna_rule} {storyboard.get('visual_bible', '')}".strip()
        tasks = []
        openai_image_models = {"gpt-image-2", "gpt-image-2.5-flare"}
        allowed_models = openai_image_models | {"flux-2-dev", "wan-image-2.7", "ideogram-character"}
        if model == "compare-all":
            if not shots:
                raise RuntimeError("Create a storyboard before comparing image models.")
            comparison_prompt = f"{bible}. {shots[0].get('image_prompt', '')}. Preserve the exact reference identity, face, hair, wardrobe, palette, and cinematic treatment. Cinematic 16:9 composition. No text, captions, logos, or watermark."
            comparison_indices = shots[0].get("reference_indices") or list(range(1, len(normalized_references) + 1))
            tasks = [(f"compare-{name}.png", comparison_prompt, name, comparison_indices) for name in sorted(allowed_models)]
        elif make_cover:
            cover_direction = str(storyboard.get("cover_art_prompt", "")).strip()
            english_title = str(storyboard.get("english_title", "")).strip()
            cover_promotion = str(storyboard.get("cover_promotion", "")).strip()
            fresh_cover = bool(storyboard.get("fresh_cover", False))
            cover_variation = str(storyboard.get("cover_variation", "")).strip()
            cover_direction_rule = (
                f"AUTHORITATIVE USER COVER DIRECTION: {cover_direction}. Follow this specifically for subject, framing, mood, palette, setting, and layout, while retaining the required exact title lines."
                if cover_direction else ""
            )
            cover_text = [f'the exact Chinese song title "{title}" as the largest, bold, highly readable headline']
            if english_title:
                cover_text.append(f'the exact English / international title "{english_title}" as a large readable second title')
            if cover_promotion:
                cover_text.append(f'the exact episode promotion line "{cover_promotion}" as supporting text')
            elif promo_description.strip():
                cover_text.append(f'the exact promotional line "{promo_description.strip()}" as smaller supporting text')
            cover_prompt = (
                f"{bible}. Create a cinematic 16:9 YouTube music-video cover that establishes the same story world and recurring character used throughout the scene series. "
                f"{cover_direction_rule} "
                f"Include {'; '.join(cover_text)}. "
                + (f"FRESH COVER VARIATION {cover_variation}: redesign the image from scratch. Do not reuse the previous cover's pose, crop, camera distance, subject placement, or collage layout. Use one decisive story moment with readable physical action and a clearly different composition. " if fresh_cover else "")
                + "Keep all text inside generous safe margins, use strong thumbnail contrast, and do not add any other words, logos, badges, or watermarks. Preserve the reference identity, face, hair, wardrobe, and visual treatment."
            )
            requested_cover_filename = Path(str(storyboard.get("cover_filename", "ai-cover.png"))).name
            if not re.fullmatch(r"[A-Za-z0-9._-]+\.png", requested_cover_filename):
                requested_cover_filename = "ai-cover.png"
            tasks.append((requested_cover_filename, cover_prompt, model, list(range(1, len(normalized_references) + 1))))
        if model != "compare-all":
            for index, shot in enumerate(shots):
                prop_name = str(shot.get("hand_prop", "")).strip()
                if allow_hand_props and shot.get("use_hand_prop") and prop_name:
                    prop_rule = f"This shot alone requires the character to visibly hold one {prop_name}; do not add any other hand-held object."
                else:
                    prop_rule = "No character holds a card, flower, letter, photograph, gift, phone, or other prop. Show empty, relaxed, or naturally occupied hands; remove any such object even if it is mentioned elsewhere in the story or lyrics."
                shot_dna = str(shot.get("shot_dna", "")).strip()
                shot_dna_rule = f"MANDATORY SHOT DNA — ACTION AND CAMERA MECHANICS: {shot_dna}. Override static or conflicting pose language in the earlier shot prompt." if shot_dna else ""
                location_name_zh = str(shot.get("location_name_zh", "")).strip()
                location_label_rule = (
                    f'LOCATION TITLE — REQUIRED FOR THIS PROJECT: Print exactly “{location_name_zh}” once in the lower-left safe area. '
                    "Use restrained cinematic Chinese typography, medium-small size, warm off-white or pale gold, with a subtle dark translucent backing or soft shadow so it remains readable. "
                    "Keep it clear of faces, hands, weapons and important action. Spell the Chinese characters correctly. Do not print any other words."
                    if location_name_zh else "No text, captions, location names, logos, badges, signatures, or watermark."
                )
                prompt = f"{bible}. {shot.get('image_prompt', '')}. {shot_dna_rule} {shot_uniqueness_rule(index)} {prop_rule} Preserve the exact same recurring character identity, face, hair, wardrobe design, color palette, and cinematic treatment across the complete series. {final_style_lock} {location_label_rule}"
                shot_indices = shot.get("reference_indices")
                if shot_indices is None:
                    shot_indices = list(range(1, len(normalized_references) + 1))
                original_index = max(0, int(shot.get("number", index + 1)) - 1) if selective else index
                requested_filename = Path(str(shot.get("output_filename", ""))).name
                if character_set and re.fullmatch(r"character-[A-Za-z0-9_-]+\.png", requested_filename):
                    filename = requested_filename
                else:
                    filename = f"test-{job_id[:8]}-{index:02d}.png" if test_only else f"ai-{original_index:02d}.png"
                tasks.append((filename, prompt, model, shot_indices))
        needs_openai = any(task_model in openai_image_models for _, _, task_model, _ in tasks)
        needs_apiframe = any(task_model not in openai_image_models for _, _, task_model, _ in tasks)
        if needs_openai and not openai_key:
            raise RuntimeError("OpenAI key is not configured. Open AI SETUP in the UI.")
        if needs_apiframe and not apiframe_key:
            raise RuntimeError("APIframe key is not configured. Open AI SETUP in the UI.")
        reference_urls = []
        if normalized_references and needs_apiframe:
            for filename, data in normalized_references:
                if ai_job_cancelled(job_id):
                    AI_JOBS[job_id]["status"] = "cancelled"
                    save_ai_job(job_id)
                    return
                upload = api_request(
                    "POST",
                    "https://api.apiframe.ai/v2/uploads",
                    headers={"X-API-Key": apiframe_key},
                    files={"file": (filename, data, "image/jpeg")},
                    timeout=120,
                )
                if not upload.ok:
                    try:
                        upload_error = upload.json()
                        detail = upload_error.get("error") or upload_error.get("message") or upload_error.get("errors") or upload_error
                    except ValueError:
                        detail = upload.text.strip()[:500]
                    raise RuntimeError(f"Reference upload failed ({upload.status_code}): {detail or upload.reason}")
                reference_url = upload.json().get("url")
                if not reference_url:
                    raise RuntimeError("APIframe did not return a reference image URL.")
                reference_urls.append(reference_url)
        AI_JOBS[job_id].update(status="generating", total=len(tasks), completed=0, files=[None] * len(tasks))
        save_ai_job(job_id)
        remote_jobs = []
        for index, (filename, prompt, task_model, reference_indices) in enumerate(tasks):
            if ai_job_cancelled(job_id):
                AI_JOBS[job_id]["status"] = "cancelled"
                save_ai_job(job_id)
                return
            task_model = task_model if task_model in allowed_models else "gpt-image-2"
            selected_positions = [value - 1 for value in reference_indices if isinstance(value, int) and 1 <= value <= len(normalized_references)]
            selected_references = [normalized_references[position] for position in selected_positions]
            selected_urls = [reference_urls[position] for position in selected_positions if position < len(reference_urls)]
            selected_assignment = "; ".join(
                f"attached image {attached + 1} is project reference {position + 1}, assigned as {active_roles[position] if position < len(active_roles) else 'visual reference'}"
                for attached, position in enumerate(selected_positions)
            )
            wardrobe_attachments = [
                attached + 1
                for attached, position in enumerate(selected_positions)
                if position < len(active_roles) and active_roles[position].startswith("Wardrobe reference")
            ]
            wardrobe_contract = ""
            if wardrobe_attachments:
                wardrobe_contract = (
                    f"MANDATORY WARDROBE CONTRACT: attached image {wardrobe_attachments[0]} controls the clothing. "
                    "Reproduce its recognizable garment silhouette, neckline, sleeve shape, layering, fabric, pattern, trim and dominant colors. "
                    "Apply those clothes to the target character, but never copy the wardrobe model's face, hair, age, body or identity. "
                    "Ignore and replace any conflicting clothing description, preset wardrobe, palette suggestion or clothing visible in the identity photo. "
                    "The result is incorrect if the target character is not visibly wearing this referenced outfit."
                )
            character_attachments = [
                (attached + 1, active_roles[position])
                for attached, position in enumerate(selected_positions)
                if position < len(active_roles) and is_character_reference_role(active_roles[position])
            ]
            character_contract = ""
            if character_attachments and not character_set:
                individual_contracts = " ".join(
                    (f"Attached image {attachment} is the definitive two-person identity and wardrobe lock for {role}. It contains two distinct recurring adult leads. Preserve the woman and man as separate recognizable people, including each face, body proportions, exact hairstyle and complete original outfit. For a one-person frame use the correct requested lead from the sheet; for a two-person frame reproduce both. Never merge them, exchange their clothing, or omit identity-defining accessories such as glasses."
                     if role == "Duo leads" or role.startswith("Duo leads — ") else
                     f"Attached image {attachment} is the definitive identity and wardrobe lock for {role}; match that person's recognizable face, face geometry, exact hair length, part, texture and style, apparent age, skin tone and body proportions. Reproduce the complete visible outfit from that character sheet: garment type, silhouette, neckline, sleeve shape, layers, fabric, pattern, trim and dominant colors. Do not redesign, simplify, recolor or substitute the clothes.")
                    for attachment, role in character_attachments
                )
                character_contract = (
                    f"MANDATORY MULTI-CHARACTER CONTRACT: {individual_contracts} "
                    "Keep every attached character as a distinct person. Never merge faces, hair, clothing, age, gender presentation, or body features between references. "
                    "Show only the characters requested by the shot, but when two or more named cast members are requested, preserve each matching identity simultaneously. "
                    "A separate mandatory wardrobe reference overrides clothing only for the character identified by the shot prompt. Ignore conflicting identity details inherited from older prompts."
                )
            role_contracts = []
            for attached, position in enumerate(selected_positions):
                role = active_roles[position] if position < len(active_roles) else ""
                if role == "Visual style":
                    role_contracts.append(f"Attached image {attached + 1} is the authoritative rendering style: match its medium, mark-making, color treatment, contrast, lighting and finish, without copying its subject or composition.")
                elif role == "Location":
                    role_contracts.append(f"Attached image {attached + 1} is the authoritative location/production design: preserve its architecture, materials, condition, era and key spatial features; do not substitute a generic or older environment.")
                elif role == "Prop / object":
                    role_contracts.append(f"Attached image {attached + 1} is the authoritative object design whenever that object is visible: match its shape, material, color and distinctive details.")
                elif role == "Pose / action only":
                    role_contracts.append(
                        f"POSE-ONLY ISOLATION CONTRACT: attached image {attached + 1} controls only body mechanics, limb placement, weight distribution, movement direction, action timing and camera angle. "
                        "Translate that movement onto the assigned project character while preserving the character reference's exact face, hairstyle, body identity and complete clothing. "
                        "Do not copy or blend the pose model's identity, face, hair, age, ethnicity, body features, wardrobe, colors, location, lighting or art style. "
                        "Show a physically committed action already in progress—not a static imitation, neutral stance or front-facing pose."
                    )
            reference_contract = f"SHOT-SPECIFIC REFERENCES: {selected_assignment or 'none; do not copy a person from any reference'}. {character_contract} {wardrobe_contract} {' '.join(role_contracts)}"
            prompt = f"{prompt} {final_dna_lock} FINAL MANDATORY REFERENCE CONTRACTS — THESE OVERRIDE ALL EARLIER CONFLICTS: {reference_contract}"
            if task_model in openai_image_models:
                path = folder / filename
                safety_character_references = [
                    normalized_references[position]
                    for position in selected_positions
                    if position < len(active_roles) and is_character_reference_role(active_roles[position])
                ]
                generated = openai_image_request(
                    openai_key,
                    prompt,
                    selected_references,
                    safety_fallback_references=safety_character_references,
                    model=task_model,
                )
                if ai_job_cancelled(job_id):
                    AI_JOBS[job_id]["status"] = "cancelled"
                    save_ai_job(job_id)
                    return
                generated_bytes = normalize_generated_image(generated)
                path.write_bytes(generated_bytes)
                if generation_folder is not None:
                    (generation_folder / filename).write_bytes(generated_bytes)
                AI_JOBS[job_id]["files"][index] = path.name
                AI_JOBS[job_id]["completed"] += 1
                save_ai_job(job_id)
                continue
            elif task_model == "flux-2-dev":
                params_key = "fluxParams"
                params = {"aspect_ratio": "16:9", "go_fast": True}
                if selected_urls:
                    params["input_images"] = selected_urls
            elif task_model == "wan-image-2.7":
                params_key = "wanImage27Params"
                params = {"aspect_ratio": "16:9", "thinking_mode": True}
                if selected_urls:
                    params["image"] = selected_urls[0]
            else:
                params_key = "ideogramParams"
                params = {"aspect_ratio": "16:9", "rendering_speed": "default", "style_type": "Realistic", "magic_prompt_option": "Off"}
                character_positions = [position for position in selected_positions if position < len(active_roles) and is_character_reference_role(active_roles[position])]
                if character_positions:
                    params["character_reference_image"] = reference_urls[character_positions[0]]
            submit = apiframe_request(
                "POST",
                "https://api.apiframe.ai/v2/images/generate",
                apiframe_key,
                headers={"Content-Type": "application/json", "Idempotency-Key": f"{job_id}-{index}"},
                json={"model": task_model, "prompt": prompt[:2000], params_key: params},
                timeout=60,
            )
            remote_jobs.append((index, filename, submit.json()["jobId"]))
            if index + 1 < len(tasks):
                time.sleep(0.75)
        pending = {index: (filename, remote_id) for index, filename, remote_id in remote_jobs}
        deadline = time.time() + 1800
        while pending and time.time() < deadline:
            if ai_job_cancelled(job_id):
                AI_JOBS[job_id]["status"] = "cancelled"
                save_ai_job(job_id)
                return
            for index, (filename, remote_id) in list(pending.items()):
                poll = apiframe_request("GET", f"https://api.apiframe.ai/v2/jobs/{remote_id}", apiframe_key, timeout=30)
                data = poll.json()
                status = str(data.get("status", "")).upper()
                if status == "COMPLETED":
                    url = data.get("result", {}).get("images", [None])[0]
                    if not url:
                        raise RuntimeError(f"Scene {index + 1} completed without an image URL.")
                    image = api_request("GET", url, timeout=120)
                    image.raise_for_status()
                    path = folder / filename
                    generated_bytes = normalize_generated_image(image.content)
                    path.write_bytes(generated_bytes)
                    if generation_folder is not None:
                        (generation_folder / filename).write_bytes(generated_bytes)
                    AI_JOBS[job_id]["files"][index] = path.name
                    pending.pop(index)
                    AI_JOBS[job_id]["completed"] += 1
                    save_ai_job(job_id)
                elif status in {"FAILED", "CANCELLED", "CANCELED"}:
                    raise RuntimeError(data.get("error") or f"Scene {index + 1} generation failed.")
            if pending:
                time.sleep(4)
        if pending:
            raise RuntimeError("Image generation timed out.")
        if character_set:
            CHARACTER_LIBRARY.mkdir(parents=True, exist_ok=True)
            for generated_name in AI_JOBS[job_id].get("files", []):
                if not generated_name or not str(generated_name).lower().startswith("character-"):
                    continue
                source = folder / Path(str(generated_name)).name
                if source.is_file():
                    shutil.copy2(source, CHARACTER_LIBRARY / source.name)
                    if "-duo-" in source.name.lower():
                        singleshot_folder = CHARACTER_LIBRARY / "singleshot"
                        singleshot_folder.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(source, singleshot_folder / source.name)
        AI_JOBS[job_id]["status"] = "completed"
        save_ai_job(job_id)
    except Exception as error:
        if ai_job_cancelled(job_id):
            AI_JOBS[job_id].update(status="cancelled", error="Generation stopped by user.")
        else:
            AI_JOBS[job_id].update(status="failed", error=str(error))
        save_ai_job(job_id)


def _video_learning_probe(path: Path) -> float:
    completed = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(path)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if completed.returncode != 0:
        raise RuntimeError(completed.stderr.strip()[-800:] or "Could not read the reference video.")
    return max(0.1, float(completed.stdout.strip()))


def _video_learning_extract_frames(video: Path, output: Path, count: int, requested_timestamps: list[float] | None = None) -> list[dict]:
    duration = _video_learning_probe(video)
    count = max(4, min(36, count))
    # Avoid the unstable first/last decoded frame while covering the full edit.
    timestamps = requested_timestamps or [duration * (index + 0.5) / count for index in range(count)]
    timestamps = sorted({max(0.05, min(duration - 0.05, float(value))) for value in timestamps})[:count]
    frames: list[dict] = []
    frames_dir = output / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    for index, timestamp in enumerate(timestamps, 1):
        target = frames_dir / f"frame-{index:03d}.jpg"
        completed = subprocess.run(
            ["ffmpeg", "-hide_banner", "-loglevel", "error", "-ss", f"{timestamp:.3f}", "-i", str(video),
             "-frames:v", "1", "-vf", "scale='min(1600,iw)':-2", "-q:v", "2", "-y", str(target)],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        if completed.returncode == 0 and target.exists() and target.stat().st_size:
            frames.append({"number": index, "timestamp": round(timestamp, 3), "name": target.name})
    if len(frames) < 3:
        raise RuntimeError("Too few frames could be extracted from this video.")
    return frames


def _video_learning_tutorial_frame_times(duration: float, transcript: dict, count: int) -> list[float]:
    """Prioritize silent/gap timestamps, then fill the timeline for visual tutorial evidence."""
    segments = sorted(transcript.get("segments") or [], key=lambda item: float(item.get("start", 0)))
    gaps: list[tuple[float, float]] = []
    cursor = 0.0
    for segment in segments:
        start = max(0.0, float(segment.get("start", 0)))
        end = min(duration, float(segment.get("end", start)))
        if start - cursor >= 2.0:
            gaps.append((start - cursor, (cursor + start) / 2))
        cursor = max(cursor, end)
    if duration - cursor >= 2.0:
        gaps.append((duration - cursor, (cursor + duration) / 2))
    # Reserve no more than one third for the longest silent demonstrations; distribute the rest.
    gap_slots = min(len(gaps), max(1, count // 3))
    candidates = [midpoint for _, midpoint in sorted(gaps, reverse=True)[:gap_slots]]
    timeline_slots = max(1, count - len(candidates))
    candidates.extend(duration * (index + 0.5) / timeline_slots for index in range(timeline_slots))
    candidates.sort()
    deduped: list[float] = []
    for value in candidates:
        value = max(0.05, min(duration - 0.05, value))
        if all(abs(value - prior) >= 0.45 for prior in deduped):
            deduped.append(value)
        if len(deduped) >= count:
            break
    return sorted(deduped)


def _video_learning_transcribe(video: Path, output: Path) -> dict:
    """Create a timestamped local transcript for tutorial knowledge extraction."""
    ffmpeg = shutil.which("ffmpeg")
    whisper_candidates = list((ROOT / "tools").rglob("whisper-cli.exe"))
    model = ROOT / "tools" / "models" / "ggml-small.bin"
    if not ffmpeg or not whisper_candidates or not model.exists():
        return {"available": False, "sufficient": False, "text": "", "segments": [], "message": "Local Whisper is not installed; visual analysis was used."}
    wav = output / "tutorial-audio-16k.wav"
    result_base = output / "tutorial-transcript"
    try:
        subprocess.run([ffmpeg, "-y", "-v", "error", "-i", str(video), "-vn", "-ac", "1", "-ar", "16000", str(wav)], check=True, capture_output=True)
        subprocess.run([str(whisper_candidates[0]), "-m", str(model), "-f", str(wav), "-l", "auto", "-osrt", "-otxt", "-np", "-of", str(result_base)], check=True, capture_output=True)
        text_path = result_base.with_suffix(".txt")
        srt_path = result_base.with_suffix(".srt")
        text = text_path.read_text(encoding="utf-8-sig").strip() if text_path.exists() else ""
        segments: list[dict] = []
        if srt_path.exists():
            srt = srt_path.read_text(encoding="utf-8-sig")
            def seconds(value: str) -> float:
                hour, minute, rest = value.replace(",", ".").split(":")
                return int(hour) * 3600 + int(minute) * 60 + float(rest)
            for block in re.split(r"\r?\n\r?\n", srt.strip()):
                lines = [line.strip() for line in block.splitlines() if line.strip()]
                timing = next((line for line in lines if " --> " in line), "")
                if not timing:
                    continue
                start, end = timing.split(" --> ", 1)
                spoken = " ".join(line for line in lines if line != timing and not line.isdigit())
                if spoken:
                    segments.append({"start": round(seconds(start), 3), "end": round(seconds(end), 3), "text": spoken})
        duration = _video_learning_probe(video)
        content_chars = len(re.findall(r"[\w\u3400-\u9fff]", text))
        spoken_seconds = sum(max(0.0, segment["end"] - segment["start"]) for segment in segments)
        coverage = min(1.0, spoken_seconds / max(duration, 0.1))
        sufficient = content_chars >= max(120, int(duration * 1.1)) and coverage >= 0.28
        (output / "tutorial-transcript.json").write_text(json.dumps({"text": text, "segments": segments, "coverage": coverage, "sufficient": sufficient}, ensure_ascii=False, indent=2), encoding="utf-8")
        return {"available": True, "sufficient": sufficient, "text": text, "segments": segments, "coverage": round(coverage, 3), "message": "Transcript is sufficient; vision was limited to supporting evidence." if sufficient else "Transcript has gaps; denser visual evidence was captured."}
    except Exception as error:
        return {"available": False, "sufficient": False, "text": "", "segments": [], "message": f"Transcription failed; visual analysis was used: {error}"}
    finally:
        wav.unlink(missing_ok=True)


def _video_learning_analyze(title: str, frames_dir: Path, frames: list[dict], analysis_mode: str = "auto", transcript: dict | None = None) -> dict:
    api_key, _ = ai_keys()
    if not api_key:
        raise ValueError("OPENAI_API_KEY is not configured in .env.")
    schema = {
        "type": "object", "additionalProperties": False,
        "properties": {
            "summary": {"type": "string"},
            "style_dna": {"type": "string"},
            "palette_lighting": {"type": "string"},
            "camera_lens": {"type": "string"},
            "composition_blocking": {"type": "string"},
            "editing_rhythm": {"type": "string"},
            "locations_world": {"type": "string"},
            "content_type": {"type": "string"},
            "cast_count_rules": {"type": "string"},
            "facial_expression_language": {"type": "string"},
            "relationship_arc": {"type": "string"},
            "interaction_language": {"type": "string"},
            "dramatic_subtext": {"type": "string"},
            "acting_skills_reference": {"type": "string"},
            "pose_motion_language": {"type": "string"},
            "choreography_structure": {"type": "string"},
            "formations_spacing": {"type": "string"},
            "camera_movement": {"type": "string"},
            "transition_grammar": {"type": "string"},
            "continuity_rules": {"type": "string"},
            "physics_quality_rules": {"type": "string"},
            "audio_motion_sync": {"type": "string"},
            "timecoded_video_prompt": {"type": "string"},
            "transcript_summary": {"type": "string"},
            "tutorial_procedures": {"type": "array", "items": {"type": "string"}},
            "tutorial_key_terms": {"type": "array", "items": {"type": "string"}},
            "tutorial_warnings": {"type": "array", "items": {"type": "string"}},
            "tutorial_visual_evidence": {"type": "array", "items": {"type": "string"}},
            "tutorial_chapters": {"type": "array", "items": {
                "type": "object", "additionalProperties": False,
                "properties": {"start": {"type": "number"}, "end": {"type": "number"}, "title": {"type": "string"}, "spoken_knowledge": {"type": "string"}, "visual_evidence": {"type": "string"}, "actionable_steps": {"type": "array", "items": {"type": "string"}}},
                "required": ["start", "end", "title", "spoken_knowledge", "visual_evidence", "actionable_steps"],
            }},
            "actions": {"type": "array", "items": {"type": "string"}},
            "symbols_motifs": {"type": "array", "items": {"type": "string"}},
            "reusable_prompt_blocks": {"type": "array", "items": {"type": "string"}},
            "avoid_copying": {"type": "array", "items": {"type": "string"}},
            "shots": {"type": "array", "items": {
                "type": "object", "additionalProperties": False,
                "properties": {
                    "frame_number": {"type": "integer"}, "timestamp": {"type": "number"},
                    "shot_type": {"type": "string"}, "visible_action": {"type": "string"},
                    "camera": {"type": "string"}, "composition": {"type": "string"},
                    "lighting_color": {"type": "string"}, "location": {"type": "string"},
                    "facial_expression": {"type": "string"}, "eye_line": {"type": "string"},
                    "interaction_partner": {"type": "string"}, "interaction_cue_response": {"type": "string"},
                    "proximity_touch": {"type": "string"}, "emotional_intent": {"type": "string"},
                    "dramatic_beat": {"type": "string"}, "subtext_confidence": {"type": "string"},
                    "body_pose": {"type": "string"}, "hand_gesture": {"type": "string"},
                    "footwork_weight": {"type": "string"}, "formation_spacing": {"type": "string"},
                    "motion_direction": {"type": "string"}, "transition_mechanism": {"type": "string"},
                    "observation_confidence": {"type": "string"},
                    "mv_use": {"type": "string"},
                },
                "required": ["frame_number", "timestamp", "shot_type", "visible_action", "camera", "composition", "lighting_color", "location", "facial_expression", "eye_line", "interaction_partner", "interaction_cue_response", "proximity_touch", "emotional_intent", "dramatic_beat", "subtext_confidence", "body_pose", "hand_gesture", "footwork_weight", "formation_spacing", "motion_direction", "transition_mechanism", "observation_confidence", "mv_use"],
            }},
        },
        "required": ["summary", "style_dna", "palette_lighting", "camera_lens", "composition_blocking", "editing_rhythm", "locations_world", "content_type", "cast_count_rules", "facial_expression_language", "relationship_arc", "interaction_language", "dramatic_subtext", "acting_skills_reference", "pose_motion_language", "choreography_structure", "formations_spacing", "camera_movement", "transition_grammar", "continuity_rules", "physics_quality_rules", "audio_motion_sync", "timecoded_video_prompt", "transcript_summary", "tutorial_procedures", "tutorial_key_terms", "tutorial_warnings", "tutorial_visual_evidence", "tutorial_chapters", "actions", "symbols_motifs", "reusable_prompt_blocks", "avoid_copying", "shots"],
    }
    content: list[dict] = [{"type": "input_text", "text": (
        "You are an MV visual-language analyst. Study these chronological reference-video frames and extract reusable cinematic knowledge for original music-video creation. "
        "Describe shot grammar, blocking, visible actions, camera distance/angle, palette progression, lighting, locations, motifs and editing rhythm. "
        "Do not identify or reproduce people, celebrities, logos, readable text, copyrighted characters, exact costumes, or an exact frame composition. "
        "Convert observations into general directing principles that can be safely combined with a new song, new characters and new locations. "
        "Analyze performance in unusually concrete detail: facial expression and changes, eye line, head angle, hand shape and gesture, elbows and shoulders, torso/chest/hip accents, body pose, weight transfer, knees, foot placement and floor contact. "
        "When two or more principal characters are present, analyze dramatic interaction as a cue-response chain: who initiates a look or movement, who notices, delays, mirrors, accepts, avoids or withdraws, and how proximity, orientation, touch, interrupted touch, shared objects and reaction shots change the relationship. Track the emotional arc and turning points across time. "
        "Use practical screen-acting concepts as descriptive references: objective and obstacle, playable action, beat change, reaction before response, listening behavior, subtext, status/power shift, eyeline continuity, emotional continuity, restrained micro-expression and motivated physical business. Do not diagnose inner psychology or assert romance merely from gender or proximity. "
        "For every inferred intention, separate observable evidence from interpretation and state subtext confidence. A useful emotional_intent names the playable intention (for example reassure, test trust, conceal hurt, invite closeness, resist, protect), not a vague adjective. "
        "For dance or ensemble performance, recover the visible choreography structure, leader/center changes, formations, spacing, counts, travel direction, preparation before turns or jumps, landings, hair/fabric response, and interaction/collision constraints. "
        "Analyze camera path, framing that preserves hands and feet, motivated foreground wipes, match-action or match-spin transitions, screen direction, light/weather continuity, and physical travel logic between connected locations. "
        "Never claim motion that cannot be inferred from sampled frames: explicitly say uncertain or not visible and lower observation_confidence. Distinguish observation from a reusable directing recommendation. "
        "Create a detailed timecoded_video_prompt that a video generator can execute. It must include cast-count lock, identity/wardrobe continuity, chronological sections, precise but anatomically plausible actions, camera moves, transitions, environment continuity, and negative constraints against duplication, morphing, collisions, body penetration, floating feet, excessive blur and random teleporting. "
        "In tutorial mode, audio transcription is the primary knowledge source. Build searchable chapters, concepts, prerequisites, exact procedures and warnings from the spoken words. Use frames only as supporting evidence for demonstrations, UI controls, diagrams, settings, hand actions, before/after results or silent steps. Never invent a visual step that is not visible. "
        f"Requested analysis mode: {analysis_mode}. Reference title: {title}. Frame metadata: {json.dumps(frames, ensure_ascii=False)}. Timestamped transcript: {json.dumps(transcript or {}, ensure_ascii=False)}"
    )}]
    for frame in frames:
        source = frames_dir / frame["name"]
        content.append({"type": "input_text", "text": f"Frame {frame['number']} at {frame['timestamp']:.2f}s"})
        content.append({"type": "input_image", "image_url": "data:image/jpeg;base64," + base64.b64encode(source.read_bytes()).decode("ascii")})
    model = read_env_file().get("VIDEO_LEARNING_MODEL", "gpt-4.1-mini")
    response = openai_response_request(api_key, {
        "model": model,
        "input": [{"role": "user", "content": content}],
        "text": {"format": {"type": "json_schema", "name": "mv_video_knowledge", "strict": True, "schema": schema}},
    })
    payload = response.json()
    output_text = payload.get("output_text", "") or "".join(
        item.get("text", "") for block in payload.get("output", []) for item in block.get("content", []) if item.get("type") == "output_text"
    )
    return json.loads(output_text)


def _run_video_learning(job_id: str, title: str, filename: str, data: bytes | None, frame_count: int, analysis_mode: str, local_path: str = "") -> None:
    job = VIDEO_LEARNING_JOBS[job_id]
    try:
        item_id = f"{time.strftime('%Y%m%d-%H%M%S')}-{safe_name(Path(filename).stem)[:60]}-{job_id[:6]}"
        folder = VIDEO_LEARNING / item_id
        folder.mkdir(parents=True, exist_ok=True)
        if local_path:
            source = Path(local_path).resolve()
            if not source.is_file():
                raise ValueError("The selected local video path no longer exists.")
        else:
            source = folder / safe_upload_name(filename)
            source.write_bytes(data or b"")
        transcript = None
        effective_frames = frame_count
        if analysis_mode == "tutorial":
            job.update(status="transcribing", progress=10, message="Extracting tutorial audio and creating a timestamped transcript…", item_id=item_id)
            transcript = _video_learning_transcribe(source, folder)
            if transcript.get("sufficient"):
                # Roughly one visual checkpoint per five minutes, plus opening/closing context.
                effective_frames = min(frame_count, max(6, math.ceil(_video_learning_probe(source) / 300) + 2))
            else:
                # Sparse speech needs denser visual support, but never exceeds the selected hard cap.
                effective_frames = min(frame_count, max(12, math.ceil(_video_learning_probe(source) / 120)))
        job.update(status="extracting", progress=32 if analysis_mode == "tutorial" else 12, message=("Transcript is sufficient; capturing a small set of visual evidence…" if transcript and transcript.get("sufficient") else "Extracting representative frames…"), item_id=item_id)
        tutorial_times = _video_learning_tutorial_frame_times(_video_learning_probe(source), transcript, effective_frames) if transcript else None
        frames = _video_learning_extract_frames(source, folder, effective_frames, tutorial_times)
        job.update(status="analyzing", progress=48, message=f"Analyzing {len(frames)} frames with vision…")
        knowledge = _video_learning_analyze(title or Path(filename).stem, folder / "frames", frames, analysis_mode, transcript)
        record = {
            "id": item_id, "title": title or Path(filename).stem, "source_name": source.name, "source_path": str(source) if local_path else "",
            "created": time.strftime("%Y-%m-%d %H:%M:%S"), "duration": round(_video_learning_probe(source), 3),
            "frame_count": len(frames), "analysis_mode": analysis_mode, "transcript": transcript, "frames": frames, "knowledge": knowledge,
        }
        (folder / "knowledge.json").write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
        job.update(status="completed", progress=100, message="Video knowledge is ready.", result=record)
    except Exception as error:
        job.update(status="failed", progress=100, error=str(error), message="Video learning failed.")


def start_video_learning(values: dict[str, str], uploads: dict[str, list[tuple[str, bytes]]]) -> dict:
    uploaded = (uploads.get("video") or [None])[0]
    if not uploaded:
        raise ValueError("Choose a reference video file.")
    filename, data = uploaded
    if not data:
        raise ValueError("The selected video is empty.")
    frame_count = max(4, min(36, int(values.get("frame_count", "18"))))
    analysis_mode = values.get("analysis_mode", "auto").strip().lower()
    if analysis_mode not in {"auto", "dance", "performance", "narrative", "tutorial"}:
        analysis_mode = "auto"
    job_id = uuid.uuid4().hex
    VIDEO_LEARNING.mkdir(parents=True, exist_ok=True)
    VIDEO_LEARNING_JOBS[job_id] = {"status": "queued", "progress": 0, "message": "Queued…"}
    threading.Thread(target=_run_video_learning, args=(job_id, values.get("title", "").strip(), filename, data, frame_count, analysis_mode), daemon=True).start()
    return {"job": job_id}


def init_video_learning_chunk_upload(values: dict) -> dict:
    filename = safe_upload_name(str(values.get("filename", "video.mp4")))
    if Path(filename).suffix.lower() not in {".mp4", ".mov", ".m4v", ".mkv", ".webm", ".avi"}:
        raise ValueError("Choose a supported video file.")
    upload_id = uuid.uuid4().hex
    folder = VIDEO_LEARNING / "_uploads" / upload_id
    folder.mkdir(parents=True, exist_ok=False)
    metadata = {"filename": filename, "title": str(values.get("title", "")).strip(), "frame_count": max(4, min(36, int(values.get("frame_count", 18)))), "analysis_mode": str(values.get("analysis_mode", "auto")).strip().lower(), "total_size": max(0, int(values.get("total_size", 0)))}
    (folder / "upload.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"upload_id": upload_id}


def save_video_learning_chunk(upload_id: str, index: int, data: bytes) -> dict:
    folder = VIDEO_LEARNING / "_uploads" / Path(upload_id).name
    if not (folder / "upload.json").is_file():
        raise ValueError("Chunk upload session was not found.")
    if index < 0 or index > 10000 or not data:
        raise ValueError("Invalid upload chunk.")
    (folder / f"chunk-{index:05d}.part").write_bytes(data)
    return {"received": len(data), "index": index}


def complete_video_learning_chunk_upload(values: dict) -> dict:
    upload_id = Path(str(values.get("upload_id", ""))).name
    folder = VIDEO_LEARNING / "_uploads" / upload_id
    metadata_path = folder / "upload.json"
    if not metadata_path.is_file():
        raise ValueError("Chunk upload session was not found.")
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    chunks = sorted(folder.glob("chunk-*.part"))
    if not chunks:
        raise ValueError("No video chunks were uploaded.")
    source = folder / safe_upload_name(metadata["filename"])
    with source.open("wb") as destination:
        for chunk in chunks:
            with chunk.open("rb") as incoming:
                shutil.copyfileobj(incoming, destination, length=1024 * 1024)
    expected = int(metadata.get("total_size", 0))
    if expected and source.stat().st_size != expected:
        raise ValueError(f"Uploaded video is incomplete ({source.stat().st_size} of {expected} bytes).")
    for chunk in chunks:
        chunk.unlink(missing_ok=True)
    analysis_mode = metadata.get("analysis_mode", "auto")
    if analysis_mode not in {"auto", "dance", "performance", "narrative", "tutorial"}:
        analysis_mode = "auto"
    job_id = uuid.uuid4().hex
    VIDEO_LEARNING_JOBS[job_id] = {"status": "queued", "progress": 0, "message": "Chunked upload complete; queued for learning…"}
    threading.Thread(target=_run_video_learning, args=(job_id, metadata.get("title", ""), source.name, None, int(metadata.get("frame_count", 18)), analysis_mode, str(source)), daemon=True).start()
    return {"job": job_id, "size": source.stat().st_size}


def list_video_learning() -> list[dict]:
    VIDEO_LEARNING.mkdir(parents=True, exist_ok=True)
    items = []
    for path in VIDEO_LEARNING.glob("*/knowledge.json"):
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
            items.append({key: record.get(key) for key in ("id", "title", "source_name", "created", "duration", "frame_count")})
        except (OSError, json.JSONDecodeError):
            continue
    return sorted(items, key=lambda item: str(item.get("created", "")), reverse=True)


def load_video_learning(item_id: str) -> dict:
    safe_id = Path(item_id).name
    path = VIDEO_LEARNING / safe_id / "knowledge.json"
    if not path.exists():
        raise ValueError("Video knowledge item was not found.")
    return json.loads(path.read_text(encoding="utf-8"))


def search_video_learning(query: str) -> list[dict]:
    words = [word.casefold() for word in re.findall(r"[\w\u3400-\u9fff]+", query) if len(word) > 1]
    results = []
    for summary in list_video_learning():
        record = load_video_learning(str(summary["id"]))
        blob = json.dumps(record.get("knowledge", {}), ensure_ascii=False).casefold()
        score = sum(blob.count(word) for word in words)
        if not words or score:
            results.append({**summary, "score": score, "summary": record.get("knowledge", {}).get("summary", "")})
    return sorted(results, key=lambda item: (item["score"], item.get("created", "")), reverse=True)


def build_video_knowledge_graph() -> dict:
    """Build a lyric-intent → technique → evidence graph. Sources remain metadata."""
    nodes: list[dict] = []
    edges: list[dict] = []
    seen: set[str] = set()

    def add_node(node_id: str, node_type: str, label: str, summary: str, **extra: object) -> None:
        if node_id in seen:
            return
        seen.add(node_id)
        nodes.append({"id": node_id, "type": node_type, "label": label[:90], "summary": summary[:1200], **extra})

    def add_edge(source: str, relation: str, target: str) -> None:
        if source in seen and target in seen:
            edges.append({"source": source, "relation": relation, "target": target})

    intents = {
        "longing": ("Longing / 思念", "Express distance, absence, memory and an emotional pull toward someone.", ["longing", "miss", "memory", "nostalgia", "思念", "想念", "回忆", "怀念"]),
        "intimacy": ("Intimacy / 亲密", "Express trust, closeness, tenderness and an unspoken bond.", ["intimate", "closeness", "tender", "romance", "亲密", "温柔", "靠近", "爱"]),
        "heartbreak": ("Heartbreak / 失落", "Express separation, restrained pain, regret and emotional withdrawal.", ["heartbreak", "sad", "pain", "separation", "melanch", "失去", "悲伤", "离别", "遗憾"]),
        "tension": ("Tension / 张力", "Express uncertainty, conflict, anticipation or an unresolved relationship.", ["tension", "conflict", "suspense", "uncertain", "张力", "冲突", "犹豫", "压迫"]),
        "joy": ("Joy / 欢愉", "Express release, celebration, confidence and shared energy.", ["joy", "happy", "bright", "celebr", "快乐", "欢快", "明亮", "庆祝"]),
        "determination": ("Determination / 坚定", "Express resolve, courage, persistence and forward momentum.", ["determination", "resolve", "hero", "power", "坚定", "勇气", "英雄", "力量"]),
        "dreamlike": ("Dreamlike / 梦境", "Express memory, unreality, mystery and poetic ambiguity.", ["dream", "abstract", "mystery", "ethereal", "梦", "朦胧", "神秘", "诗意"]),
        "reflection": ("Reflection / 内省", "Express solitude, listening, contemplation and gradual realization.", ["reflect", "solitary", "introspection", "quiet", "内省", "孤独", "安静", "释然"]),
        "clarity": ("Clarity / 聚焦", "Direct attention clearly to the lyric's central action or emotional beat.", ["focus", "clear", "emphasis", "attention", "聚焦", "清晰", "强调", "重点"]),
    }
    for key, (label, summary, _) in intents.items():
        add_node(f"intent:{key}", "expression_intent", label, summary)

    # Universal reviewed tutorial knowledge remains available even when no raw
    # tutorial-ingestion record is currently present on disk.
    core_tutorial = [
        ("core:tutorial:ink-pencil", "color_style_technique", "Ink-pencil animation / 水墨铅笔动画", "Use xuan-paper texture, sparse graphite and ink line, restrained watercolor wash, charcoal black and deep moss green for poetic historical memory rather than glossy 3D rendering.", ["dreamlike", "longing"]),
        ("core:tutorial:low-hero", "framing_technique", "Low-angle heroic framing / 低机位英雄构图", "Place the camera near ground level, preserve readable hands and feet, and use a clear planted silhouette to express strength without anatomical distortion.", ["determination", "clarity"]),
        ("core:tutorial:wide-low-lens", "camera_technique", "Wide low-view lens / 广角低视点", "Use a moderately wide upward-looking view to increase presence while controlling perspective so the face and limbs do not stretch unnaturally.", ["determination", "tension"]),
        ("core:tutorial:mist-history", "setting_technique", "Abstract mist-wash historical space / 抽象雾洗历史空间", "Use negative space, thin atmospheric layers and paper texture to suggest history or memory instead of filling the frame with literal architecture.", ["dreamlike", "longing", "reflection"]),
        ("core:tutorial:stable-stance", "acting_technique", "Wide stable stance / 宽阔稳定站姿", "Separate both feet on a believable ground plane and keep the center of mass supported before adding expressive upper-body gesture.", ["determination", "clarity"]),
        ("core:tutorial:asymmetric-arms", "acting_technique", "Asymmetric arm gesture / 双臂非对称展开", "Use unequal arm directions to create a readable triangular silhouette and visual energy; avoid mirrored mannequin posing.", ["determination", "tension"]),
        ("core:tutorial:restrained-face", "acting_technique", "Restrained focused expression / 克制专注表情", "Direct emotion through eye focus, slight head angle and controlled mouth tension instead of generic shouting or exaggerated facial acting.", ["intimacy", "tension", "reflection"]),
        ("core:tutorial:joint-silhouette", "motion_technique", "Readable joints and silhouette / 关节与剪影清楚", "Keep hands, elbows, knees, weight-bearing feet and the outer body contour legible through pose, wardrobe and effects so motion can be inferred safely.", ["clarity", "determination"]),
        ("core:tutorial:no-copy", "warning", "Do not copy source identity / 不复制原人物", "Reuse the demonstrated technique, not the tutorial person's identity, exact costume, logo, proprietary character or exact frame composition.", ["clarity"]),
        ("core:tutorial:no-cheap-game", "warning", "Avoid cheap game rendering / 避免廉价游戏质感", "Avoid plastic 3D gloss, saturated neon aura, generic energy effects and visual noise when the intended emotion requires cinematic or poetic restraint.", ["dreamlike", "reflection"]),
        ("core:tutorial:no-limb-error", "warning", "Avoid limb failure / 避免肢体错误", "Reject cropped hands, floating feet, broken joint chains, fused bodies and unreadable limb overlap before image or video generation proceeds.", ["clarity"]),
    ]
    for node_id, node_type, label, summary, linked_intents in core_tutorial:
        add_node(node_id, node_type, label, summary, source_id="universal-core", source_title="Reviewed tutorial learning", reviewed=True)
        for intent in linked_intents:
            add_edge(f"intent:{intent}", "EXPRESSED_BY" if node_type != "warning" else "GUARDED_BY", node_id)

    technique_nodes: list[str] = []
    evidence_by_source: dict[str, list[str]] = {}
    for item in list_video_learning():
        record = load_video_learning(str(item["id"]))
        knowledge = record.get("knowledge") or {}
        source_title = str(record.get("title") or item["id"])
        fields = [
            ("style", "color_style_technique", "Color, light and texture", knowledge.get("palette_lighting") or knowledge.get("style_dna")),
            ("framing", "framing_technique", "Frame and character position", knowledge.get("composition_blocking")),
            ("camera", "camera_technique", "Camera and lens movement", knowledge.get("camera_movement") or knowledge.get("camera_lens")),
            ("acting", "acting_technique", "Facial expression and acting", knowledge.get("acting_skills_reference") or knowledge.get("facial_expression_language")),
            ("interaction", "interaction_technique", "Character interaction", knowledge.get("interaction_language") or knowledge.get("relationship_arc")),
            ("setting", "setting_technique", "Setting and atmosphere", knowledge.get("locations_world")),
            ("audience", "audience_technique", "Audience and background behavior", knowledge.get("formations_spacing")),
            ("choreography", "motion_technique", "Body movement and choreography", knowledge.get("choreography_structure") or knowledge.get("pose_motion_language")),
            ("transition", "transition_technique", "Transition and visual handoff", knowledge.get("transition_grammar")),
            ("continuity", "continuity_technique", "Identity and scene continuity", knowledge.get("continuity_rules")),
        ]
        for suffix, node_type, label, value in fields:
            if not value:
                continue
            node_id = f"{node_type}:{item['id']}:{suffix}"
            add_node(node_id, node_type, label, str(value), source_id=item["id"], source_title=source_title, timestamp=0)
            technique_nodes.append(node_id)
            blob = f"{knowledge.get('summary', '')} {value}".casefold()
            matched = [key for key, (_, _, words) in intents.items() if any(word.casefold() in blob for word in words)] or ["clarity"]
            for key in matched[:3]:
                add_edge(f"intent:{key}", "EXPRESSED_BY", node_id)
        for index, procedure in enumerate((knowledge.get("tutorial_procedures") or knowledge.get("actions") or [])[:18]):
            node_id = f"procedure:{item['id']}:{index}"
            add_node(node_id, "procedure", "Action technique", str(procedure), source_id=item["id"], source_title=source_title, timestamp=0)
            technique_nodes.append(node_id); add_edge("intent:clarity", "EXPRESSED_BY", node_id)
        for index, warning in enumerate((knowledge.get("tutorial_warnings") or knowledge.get("avoid_copying") or [])[:12]):
            node_id = f"warning:{item['id']}:{index}"
            add_node(node_id, "warning", "Avoid / failure guard", str(warning), source_id=item["id"], source_title=source_title, timestamp=0)
        frames = record.get("frames") or []
        for index, frame in enumerate(frames[:18]):
            node_id = f"evidence:{item['id']}:{index}"
            add_node(node_id, "evidence", f"Evidence · {float(frame.get('timestamp', 0)):.1f}s", f"Supporting frame from {source_title}; use to verify technique, not as a search root.", source_id=item["id"], source_title=source_title, timestamp=float(frame.get("timestamp", 0)), asset=frame.get("name", ""))
            evidence_by_source.setdefault(str(item["id"]), []).append(node_id)
        related = [node_id for node_id in technique_nodes if f":{item['id']}:" in node_id]
        evidence = evidence_by_source.get(str(item["id"]), [])
        for index, technique_id in enumerate(related):
            if evidence:
                add_edge(technique_id, "SUPPORTED_BY", evidence[index % len(evidence)])
        warnings = [node["id"] for node in nodes if node["type"] == "warning" and node.get("source_id") == item["id"]]
        for technique_id in related:
            for warning_id in warnings[:2]: add_edge(technique_id, "AVOIDS", warning_id)

    # Include locally tested tutorial transcripts even before external semantic analysis.
    for transcript_path in VIDEO_LEARNING.glob("*/tutorial-transcript.json"):
        folder = transcript_path.parent
        if (folder / "knowledge.json").exists():
            continue
        try:
            transcript = json.loads(transcript_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        item_id = folder.name
        domain_words = {
            "camera_technique": ["camera", "shot", "lens", "镜头", "运镜"], "framing_technique": ["frame", "position", "composition", "构图", "位置"],
            "acting_technique": ["face", "expression", "emotion", "表情", "情绪"], "interaction_technique": ["interaction", "couple", "look", "互动", "眼神"],
            "color_style_technique": ["color", "light", "palette", "颜色", "光线"], "setting_technique": ["scene", "setting", "background", "场景", "背景"],
            "prompt_technique": ["prompt", "提示词", "generate", "生成"],
        }
        extracted: list[str] = []
        for segment in transcript.get("segments") or []:
            text = str(segment.get("text") or "").strip()
            lower = text.casefold()
            matched_type = next((kind for kind, words in domain_words.items() if any(word in lower for word in words)), "")
            if not matched_type or len(text) < 18 or text in extracted:
                continue
            node_id = f"{matched_type}:{item_id}:{len(extracted)}"
            add_node(node_id, matched_type, matched_type.replace("_", " ").title(), text, source_id=item_id, source_title=item_id, timestamp=float(segment.get("start", 0)))
            add_edge("intent:clarity", "EXPRESSED_BY", node_id); extracted.append(text)
            if len(extracted) >= 16: break
        frames = sorted((folder / "frames").glob("frame-*.jpg"))[:18]
        for index, frame in enumerate(frames):
            node_id = f"evidence:{item_id}:{index}"
            add_node(node_id, "evidence", f"Evidence frame {index + 1}", "Supporting frame selected from transcript gaps.", source_id=item_id, source_title=item_id, timestamp=0, asset=frame.name)
            for technique_id in [node["id"] for node in nodes if node.get("source_id") == item_id and node["type"] != "evidence"]:
                if index == 0 or index % max(1, len(frames) // 3) == 0: add_edge(technique_id, "SUPPORTED_BY", node_id)
    return {"nodes": nodes, "edges": edges, "counts": {"nodes": len(nodes), "edges": len(edges)}}


def compile_video_knowledge_brief(values: dict) -> dict:
    graph = build_video_knowledge_graph()
    requested = {str(item) for item in values.get("node_ids", [])}
    objective = str(values.get("objective", "")).strip()
    selected = [node for node in graph["nodes"] if node["id"] in requested]
    automatic = not requested
    if automatic:
        words = {
            word.casefold()
            for word in re.findall(r"[A-Za-z0-9_\-]+", objective)
            if len(word.strip()) > 1
        }
        for sequence in re.findall(r"[\u3400-\u9fff]+", objective):
            words.update(sequence[index:index + 2] for index in range(max(0, len(sequence) - 1)))
        candidates = [node for node in graph["nodes"] if node.get("type") not in {"evidence", "expression_intent"}]
        intent_terms = {
            "longing": ["longing", "miss", "memory", "思念", "想念", "怀念", "回忆"],
            "intimacy": ["intimacy", "romance", "tender", "亲密", "温柔", "靠近", "爱"],
            "heartbreak": ["heartbreak", "separation", "regret", "离别", "遗憾", "失去", "悲伤"],
            "tension": ["tension", "conflict", "danger", "冲突", "危险", "压迫", "犹豫"],
            "joy": ["joy", "happy", "celebration", "快乐", "欢快", "庆祝", "明亮"],
            "determination": ["determination", "resolve", "hero", "坚定", "勇气", "英雄", "力量"],
            "dreamlike": ["dream", "ethereal", "myth", "梦", "朦胧", "神话", "诗意"],
            "reflection": ["reflection", "solitude", "quiet", "内省", "孤独", "安静", "释然"],
            "clarity": ["focus", "clear", "重点", "聚焦", "清晰", "强调"],
        }
        objective_folded = objective.casefold()
        matched_intents = {
            f"intent:{intent}"
            for intent, terms in intent_terms.items()
            if any(term.casefold() in objective_folded for term in terms)
        }
        intent_targets = {
            str(edge["target"])
            for edge in graph["edges"]
            if edge.get("source") in matched_intents and edge.get("relation") in {"EXPRESSED_BY", "GUARDED_BY"}
        }
        scored: list[tuple[int, dict]] = []
        for node in candidates:
            blob = f"{node.get('label', '')} {node.get('summary', '')} {node.get('type', '')}".casefold()
            score = sum(3 if word in str(node.get("label", "")).casefold() else 1 for word in words if word in blob)
            if node.get("id") in intent_targets:
                score += 6
            if score:
                scored.append((score, node))
        scored.sort(key=lambda item: (-item[0], str(item[1].get("id", ""))))
        selected = [node for _, node in scored[:12]]
    sections: dict[str, list[str]] = {}
    for node in selected:
        sections.setdefault(str(node["type"]), []).append(str(node.get("summary") or node.get("label")))
    lines = ["UNIVERSAL CORE KNOWLEDGE SCAN", f"Objective: {objective or 'Use relevant reviewed knowledge for this shot.'}"]
    lines.append("Knowledge applied: " + (", ".join(str(node["id"]) for node in selected) if selected else "[] — scan completed; no relevant reviewed tutorial node was found"))
    for node_type, entries in sections.items():
        lines.append(f"\n{node_type.replace('_', ' ').upper()}")
        lines.extend(f"- {entry}" for entry in entries)
    lines.append("\nEVIDENCE RULE\n- Apply only the selected reusable principles. Do not copy identities, exact frames, logos, costumes or copyrighted characters. Preserve character, wardrobe, lighting, screen direction and physical continuity.")
    return {"brief": "\n".join(lines), "selected_nodes": selected, "automatic": automatic, "scan_completed": True}


class Handler(BaseHTTPRequestHandler):
    def cors(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self.cors()
        self.end_headers()

    def send_json(self, payload: dict, status: int = 200) -> None:
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.cors()
        self.end_headers()
        self.wfile.write(json.dumps(payload, ensure_ascii=False).encode("utf-8"))

    def read_json(self) -> dict:
        size = int(self.headers.get("Content-Length", "0"))
        return json.loads(self.rfile.read(size).decode("utf-8"))

    def read_multipart(self) -> tuple[dict[str, str], dict[str, list[tuple[str, bytes]]]]:
        size = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(size)
        message = BytesParser(policy=default).parsebytes(
            b"Content-Type: " + self.headers["Content-Type"].encode() + b"\r\n\r\n" + raw
        )
        values: dict[str, str] = {}
        uploads: dict[str, list[tuple[str, bytes]]] = {}
        for part in message.iter_parts():
            name = part.get_param("name", header="content-disposition")
            filename = part.get_filename()
            if filename:
                uploads.setdefault(name, []).append((safe_upload_name(filename), part.get_payload(decode=True)))
            else:
                payload = part.get_payload(decode=True) or b""
                values[name] = payload.decode("utf-8", errors="strict")
        return values, uploads

    def do_GET(self) -> None:
        request = urlparse(self.path)
        from guided_flow import dispatch
        if dispatch(self, request): return
        if request.path == "/subtitle-editor":
            page = r'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>MP4MTV · SRT Timing Editor</title><style>
body{margin:0;background:#f2efe7;color:#161616;font:15px/1.35 system-ui,"Microsoft YaHei",sans-serif}.editor-dock{position:sticky;top:0;z-index:20;background:#f2efe7;border-bottom:2px solid #111;box-shadow:0 8px 20px #0002}header{background:#111;color:#fff;padding:10px 20px;display:flex;gap:10px;align-items:center;flex-wrap:wrap}header b{font-size:21px}header select{min-width:280px;max-width:440px;padding:8px;border:2px solid #f7c948;background:#fff;font-weight:750}button{border:2px solid #111;background:#f7c948;padding:8px 12px;font-weight:800;cursor:pointer}button:disabled{opacity:.45}.wrap{max-width:1320px;margin:auto;padding:14px 18px}.dock-inner{padding-top:10px;padding-bottom:10px}.deck{display:grid;grid-template-columns:1fr auto auto;gap:10px;align-items:center;background:#fff;border:2px solid #111;padding:9px}audio{width:100%}.tools{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin:8px 0}.status{padding:7px 10px;background:#dce8ff;border:2px solid #111;font-weight:700}.cue{display:grid;grid-template-columns:50px 145px 145px minmax(260px,1fr) auto;gap:8px;align-items:center;background:#fff;border:1px solid #777;padding:8px;margin:7px 0;scroll-margin-top:230px}.cue.active{outline:4px solid #f7c948}.cue input{box-sizing:border-box;width:100%;padding:8px;border:1px solid #777;font:inherit}.actions{display:flex;gap:5px;flex-wrap:wrap}.actions button{padding:6px 8px;font-size:12px}.danger{background:#f3a6a6}@media(max-width:850px){header{padding:8px}header select{min-width:180px;flex:1}.wrap{padding:8px}.cue{grid-template-columns:40px 1fr 1fr;scroll-margin-top:330px}.cue .lyric{grid-column:1/-1}.actions{grid-column:1/-1;position:sticky;right:0}.deck{grid-template-columns:1fr}.tools span{display:none}}
</style></head><body><div class="editor-dock"><header><b>SRT TIMING EDITOR</b><select id="project-select" aria-label="Load subtitle project"><option value="">LOAD PROJECT…</option></select><button id="load-project">LOAD PROJECT</button><span id="project"></span><button id="save">SAVE TIMING</button><button id="render">SAVE + RE-RENDER</button></header><div class="wrap dock-inner"><div class="deck"><audio id="audio" controls preload="metadata"></audio><b id="clock">0.000s</b><button id="reload">RELOAD SRT</button></div><div class="tools"><button id="minus">ALL −0.5s</button><button id="plus">ALL +0.5s</button><span>Play or scrub, pause at a lyric boundary, then use SET START / SET END.</span></div><div id="status" class="status">Loading projects…</div></div></div><main class="wrap"><div id="cues"></div></main><script>
let title=new URLSearchParams(location.search).get('title')||'';const projectSelect=document.querySelector('#project-select'),audio=document.querySelector('#audio'),clock=document.querySelector('#clock'),list=document.querySelector('#cues'),status=document.querySelector('#status');let cues=[];audio.ontimeupdate=()=>clock.textContent=audio.currentTime.toFixed(3)+'s';
const esc=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
function render(){list.innerHTML=cues.map((c,i)=>`<div class="cue" data-i="${i}"><b>${i+1}</b><label>START<input type="number" min="0" step="0.001" data-f="start" value="${c.start.toFixed(3)}"></label><label>END<input type="number" min="0" step="0.001" data-f="end" value="${c.end.toFixed(3)}"></label><label class="lyric">LYRIC<input data-f="text" value="${esc(c.text)}"></label><div class="actions"><button data-a="play">▶ CUE</button><button data-a="start">SET START</button><button data-a="end">SET END</button><button class="danger" data-a="delete">DELETE</button></div></div>`).join('')}
list.oninput=e=>{const row=e.target.closest('.cue');if(!row)return;const i=+row.dataset.i,f=e.target.dataset.f;cues[i][f]=f==='text'?e.target.value:+e.target.value};list.onclick=e=>{const b=e.target.closest('button'),row=e.target.closest('.cue');if(!b||!row)return;const i=+row.dataset.i,a=b.dataset.a;if(a==='play'){audio.currentTime=cues[i].start;audio.play()}if(a==='start'){cues[i].start=+audio.currentTime.toFixed(3);cues[i].end=Math.max(cues[i].end,cues[i].start+.5);render()}if(a==='end'){cues[i].end=Math.max(+(audio.currentTime.toFixed(3)),cues[i].start+.5);render()}if(a==='delete'){cues.splice(i,1);render()}};
async function loadProjects(){const r=await fetch('/subtitle-projects',{cache:'no-store'}),d=await r.json();if(!r.ok)throw Error(d.error||'Project list failed');projectSelect.innerHTML='<option value="">LOAD PROJECT…</option>'+d.projects.map(p=>`<option value="${esc(p.title)}">${esc(p.title)} · ${p.cue_count} cues · ${esc(p.audio_file)}</option>`).join('');if(title&&d.projects.some(p=>p.title===title))projectSelect.value=title;status.textContent=`${d.projects.length} subtitle project(s) available. Choose one and click LOAD PROJECT.`;return d.projects}
async function load(){if(!title)throw Error('Choose a project first.');status.textContent='Loading locked audio and active SRT…';document.querySelector('#project').textContent=title;audio.pause();audio.src='/project-review-audio?title='+encodeURIComponent(title)+'&v='+Date.now();audio.load();const r=await fetch('/subtitle-review?title='+encodeURIComponent(title),{cache:'no-store'}),d=await r.json();if(!r.ok)throw Error(d.error||'Load failed');cues=d.cues;render();history.replaceState(null,'','/subtitle-editor?title='+encodeURIComponent(title));status.textContent=`Loaded ${cues.length} cues from ${d.subtitle_file}. Audio is locked to this disk project.`}
async function openSelectedProject(){const selected=projectSelect.value.trim();if(!selected)throw Error('Choose a project first.');title=selected;await load()}
async function save(renderAfter=false){status.textContent='Saving exact cue timing…';const path=renderAfter?'/rerender-reviewed-subtitles':'/save-subtitle-review',r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({title,cues})}),d=await r.json();if(!r.ok)throw Error(d.error||'Save failed');status.textContent=renderAfter?`Saved ${d.cue_count||cues.length} cues and started re-rendering.`:`Saved ${cues.length} cues${d.version?' as '+d.version.split(/[\\/]/).pop():''}.`}
document.querySelector('#load-project').onclick=()=>openSelectedProject().catch(e=>status.textContent=e.message);projectSelect.onchange=()=>{if(projectSelect.value)openSelectedProject().catch(e=>status.textContent=e.message)};document.querySelector('#reload').onclick=()=>loadProjects().then(()=>title?load():null).catch(e=>status.textContent=e.message);document.querySelector('#save').onclick=()=>save(false).catch(e=>status.textContent=e.message);document.querySelector('#render').onclick=()=>save(true).catch(e=>status.textContent=e.message);document.querySelector('#minus').onclick=()=>{cues=cues.map(c=>({...c,start:Math.max(0,c.start-.5),end:Math.max(.5,c.end-.5)}));render()};document.querySelector('#plus').onclick=()=>{cues=cues.map(c=>({...c,start:c.start+.5,end:c.end+.5}));render()};load().catch(e=>status.textContent=e.message);
</script></body></html>'''
            encoded = page.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(encoded)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(encoded)
            return
        if request.path == "/video-learning-status":
            job_id = parse_qs(request.query).get("job", [""])[0]
            self.send_json(VIDEO_LEARNING_JOBS.get(job_id, {"status": "missing", "progress": 0, "error": "Video-learning job was not found."})); return
        if request.path == "/video-learning-comments":
            try:
                import youtube_comments
                import youtube_studio
                q = parse_qs(request.query)
                secret = youtube_studio.read_env(ROOT).get("YOUTUBE_CLIENT_SECRET", "./youtube-client-secret.json")
                secret_path = Path(secret)
                if not secret_path.is_absolute(): secret_path = ROOT / secret_path
                self.send_json(youtube_comments.fetch_comments(q.get("url", [""])[0], secret_path, ROOT / "work" / "youtube-token.json", q.get("page", [""])[0]))
            except Exception as error: self.send_json({"error": str(error)}, 400)
            return
        if request.path == "/video-learning-library":
            self.send_json({"items": list_video_learning()}); return
        if request.path == "/video-knowledge-graph":
            self.send_json(build_video_knowledge_graph()); return
        if request.path == "/video-learning-item":
            try: self.send_json(load_video_learning(parse_qs(request.query).get("id", [""])[0]))
            except ValueError as error: self.send_json({"error": str(error)}, 404)
            return
        if request.path == "/video-learning-asset":
            query = parse_qs(request.query); item_id = Path(query.get("id", [""])[0]).name; name = Path(query.get("name", [""])[0]).name
            asset = VIDEO_LEARNING / item_id / "frames" / name
            if not asset.exists(): self.send_error(404); return
            self.send_response(200); self.send_header("Content-Type", mimetypes.guess_type(asset.name)[0] or "image/jpeg"); self.send_header("Content-Length", str(asset.stat().st_size)); self.send_header("Cache-Control", "no-store"); self.cors(); self.end_headers(); self.wfile.write(asset.read_bytes()); return
        if request.path == "/quick-long-mv-projects":
            self.send_json({"projects": list_long_mv_projects()}); return
        if request.path == "/quick-long-mv-project":
            try: self.send_json(load_long_mv_project(parse_qs(request.query).get("title", [""])[0]))
            except ValueError as error: self.send_json({"error": str(error)}, 404)
            return
        if request.path == "/quick-long-mv-track":
            query = parse_qs(request.query)
            safe_title = safe_name(query.get("title", [""])[0])
            filename = Path(query.get("file", [""])[0]).name
            folder = (INPUT / safe_title / "long-mv" / "tracks").resolve()
            asset = (folder / filename).resolve()
            if not filename or asset.parent != folder or not asset.is_file():
                self.send_error(404); return
            self.send_response(200)
            self.send_header("Content-Type", mimetypes.guess_type(asset.name)[0] or "application/octet-stream")
            self.send_header("Content-Length", str(asset.stat().st_size))
            self.send_header("Cache-Control", "no-store")
            self.cors(); self.end_headers(); self.wfile.write(asset.read_bytes()); return
        if request.path == "/quick-long-mv-backgrounds":
            try:
                library = _latest_footage_library()
                self.send_json({"library_id": library.get("library_id", ""), "folder": library.get("folder", ""), "items": library.get("items", [])})
            except Exception:
                self.send_json({"library_id": "", "folder": "", "items": []})
            return
        if request.path == "/quick-long-mv-status":
            job_id = parse_qs(request.query).get("job", [""])[0]
            self.send_json(LONG_MV_JOBS.get(job_id) or {"status": "missing", "error": "Long MV job was not found."}); return
        if request.path == "/footage-status":
            job_id = parse_qs(request.query).get("job", [""])[0]
            self.send_json(FOOTAGE_JOBS.get(job_id) or {"status": "missing", "error": "Footage scan job was not found."}); return
        if request.path == "/footage-preview":
            query = parse_qs(request.query); library_id = Path(query.get("library", [""])[0]).name; filename = Path(query.get("name", [""])[0]).name
            asset = FOOTAGE_LIBRARY / library_id / "previews" / filename
            if not asset.is_file(): self.send_error(404); return
            self.send_response(200); self.send_header("Content-Type", "image/jpeg"); self.send_header("Cache-Control", "no-store"); self.cors(); self.end_headers(); self.wfile.write(asset.read_bytes()); return
        if request.path == "/footage-character-output":
            query = parse_qs(request.query)
            folder = (INPUT / safe_name(query.get("title", [""])[0]) / "footage-character-frames").resolve()
            filename = Path(query.get("name", [""])[0]).name
            asset = (folder / filename).resolve()
            if not asset.is_file() or asset.parent != folder:
                self.send_error(404); return
            self.send_response(200); self.send_header("Content-Type", "image/png"); self.send_header("Cache-Control", "no-store"); self.cors(); self.end_headers(); self.wfile.write(asset.read_bytes()); return
        if request.path == "/footage-composite-output":
            query = parse_qs(request.query)
            folder = (INPUT / safe_name(query.get("title", [""])[0]) / "footage-composites").resolve()
            filename = Path(query.get("name", [""])[0]).name
            asset = (folder / filename).resolve()
            if not asset.is_file() or asset.parent != folder:
                self.send_error(404); return
            self.send_response(200); self.send_header("Content-Type", "video/mp4"); self.send_header("Content-Length", str(asset.stat().st_size)); self.send_header("Cache-Control", "no-store"); self.cors(); self.end_headers(); self.wfile.write(asset.read_bytes()); return
        if request.path == "/character-movie-library":
            self.send_json({"assets": list_character_movies(), "folder": str(CHARACTER_MOVIE_LIBRARY.resolve())}); return
        if request.path == "/openrouter-video-status":
            job_id = parse_qs(request.query).get("job", [""])[0]
            self.send_json(OPENROUTER_VIDEO_JOBS.get(job_id) or {"status": "missing", "error": "OpenRouter video job was not found."}); return
        if request.path == "/character-movie-asset":
            relative_name = parse_qs(request.query).get("name", [""])[0].replace("\\", "/")
            asset = (CHARACTER_MOVIE_LIBRARY / relative_name).resolve(); library_root = CHARACTER_MOVIE_LIBRARY.resolve()
            if not asset.is_file() or library_root not in asset.parents: self.send_error(404); return
            content_type = mimetypes.guess_type(asset.name)[0] or "application/octet-stream"
            self.send_response(200); self.send_header("Content-Type", content_type); self.send_header("Content-Length", str(asset.stat().st_size)); self.send_header("Cache-Control", "no-store"); self.cors(); self.end_headers(); self.wfile.write(asset.read_bytes()); return
        if request.path == "/active-renders":
            active = []
            for render_title, process in list(JOBS.items()):
                if process.poll() is None:
                    output = FINISHED / f"{render_title}-with-lyrics.mp4"
                    active.append({
                        "title": render_title,
                        "status": "rendering",
                        "size": output.stat().st_size if output.exists() else 0,
                    })
            self.send_json({"renders": active})
            return
        if request.path == "/camera-proof":
            title = safe_name(parse_qs(request.query).get("title", [""])[0])
            folder = INPUT / title
            token = camera_proof_token(folder) if folder.is_dir() else ""
            proof = folder / f"camera-only-proof-{token[:12]}.mp4"
            if not token or not proof.is_file():
                self.send_error(404, "Camera proof was not found"); return
            self.send_response(200); self.send_header("Content-Type", "video/mp4"); self.send_header("Content-Length", str(proof.stat().st_size)); self.send_header("Cache-Control", "no-store"); self.cors(); self.end_headers(); self.wfile.write(proof.read_bytes()); return
        if request.path == "/motion-plan":
            try:
                title = safe_name(parse_qs(request.query).get("title", [""])[0])
                folder = INPUT / title
                if not title or not folder.is_dir():
                    self.send_json({"error": "Project folder was not found."}, 404); return
                plan = load_camera_motion_plan(folder)
                token = camera_proof_token(folder)
                self.send_json({"title": title, "plan": plan, "token": token, "approved": camera_proof_is_approved(folder, token)})
            except (ValueError, OSError, json.JSONDecodeError) as error:
                self.send_json({"error": str(error)}, 400)
            return
        if request.path == "/youtube-status":
            job_id = parse_qs(request.query).get("job", [""])[0]
            job = YOUTUBE_JOBS.get(job_id)
            if not job:
                path = YOUTUBE_JOB_STATE / f"{Path(job_id).name}.json"
                if job_id and path.exists():
                    try:
                        job = json.loads(path.read_text(encoding="utf-8"))
                    except (OSError, json.JSONDecodeError):
                        job = None
            self.send_json(job or {"status": "missing", "error": "YouTube job not found."})
            return
        if request.path == "/youtube-connection":
            connected = False
            reconnect_required = False
            connection_error = ""
            if YOUTUBE_TOKEN.exists():
                try:
                    # Validate the grant instead of treating any token file as
                    # a live connection. Expired credentials are refreshed here.
                    from youtube_publish import credentials as youtube_credentials
                    youtube_credentials(youtube_client_secret(), YOUTUBE_TOKEN)
                    connected = True
                except Exception as error:
                    connection_error = str(error)
                    reconnect_required = YOUTUBE_TOKEN.exists()
            self.send_json({
                "connected": connected,
                "reconnect_required": reconnect_required,
                "connection_error": connection_error,
                "client_configured": youtube_client_secret().exists(),
                "client_secret_path": str(youtube_client_secret()),
            })
            return
        if request.path == "/ai-status":
            openai_key, apiframe_key = ai_keys()
            self.send_json({"openai": bool(openai_key), "apiframe": bool(apiframe_key)})
            return
        if request.path == "/image-generation-status":
            job_id = parse_qs(request.query).get("job", [""])[0]
            job = AI_JOBS.get(job_id) or load_ai_job(job_id)
            self.send_json(job or {"status": "missing", "error": "This image job does not exist. Start a new generation request."})
            return
        if request.path == "/asset":
            query = parse_qs(request.query)
            folder = INPUT / safe_name(query.get("title", [""])[0])
            filename = Path(query.get("name", [""])[0]).name
            asset = folder / filename
            if not asset.exists() or asset.parent.resolve() != folder.resolve():
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", mimetypes.guess_type(asset.name)[0] or "application/octet-stream")
            self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
            self.send_header("Pragma", "no-cache")
            self.send_header("Expires", "0")
            self.cors()
            self.end_headers()
            self.wfile.write(asset.read_bytes())
            return
        if request.path == "/wardrobe-library":
            WARDROBE_LIBRARY.mkdir(parents=True, exist_ok=True)
            images = sorted(item.name for item in WARDROBE_LIBRARY.iterdir() if item.is_file() and item.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"})
            self.send_json({"images": images, "folder": str(WARDROBE_LIBRARY.resolve())})
            return
        if request.path == "/character-library":
            CHARACTER_LIBRARY.mkdir(parents=True, exist_ok=True)
            character_images = [item for item in CHARACTER_LIBRARY.rglob("*") if item.is_file() and item.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}]
            images = [item.relative_to(CHARACTER_LIBRARY).as_posix() for item in sorted(character_images, key=lambda item: (item.stat().st_mtime, item.name.lower()), reverse=True)]
            self.send_json({"images": images, "folder": str(CHARACTER_LIBRARY.resolve())})
            return
        if request.path == "/support-library":
            SUPPORT_LIBRARY.mkdir(parents=True, exist_ok=True)
            images = sorted(item.name for item in SUPPORT_LIBRARY.iterdir() if item.is_file() and item.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"})
            self.send_json({"images": images, "folder": str(SUPPORT_LIBRARY.resolve())})
            return
        if request.path == "/support-library-asset":
            filename = Path(parse_qs(request.query).get("name", [""])[0]).name
            asset = SUPPORT_LIBRARY / filename
            if not asset.exists() or asset.parent.resolve() != SUPPORT_LIBRARY.resolve():
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", mimetypes.guess_type(asset.name)[0] or "application/octet-stream")
            self.cors()
            self.end_headers()
            self.wfile.write(asset.read_bytes())
            return
        if request.path == "/character-library-asset":
            relative_name = parse_qs(request.query).get("name", [""])[0].replace("\\", "/").lstrip("/")
            asset = (CHARACTER_LIBRARY / relative_name).resolve()
            library_root = CHARACTER_LIBRARY.resolve()
            if not asset.exists() or not asset.is_file() or library_root not in asset.parents:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", mimetypes.guess_type(asset.name)[0] or "application/octet-stream")
            self.cors()
            self.end_headers()
            self.wfile.write(asset.read_bytes())
            return
        if request.path == "/wardrobe-asset":
            filename = Path(parse_qs(request.query).get("name", [""])[0]).name
            asset = WARDROBE_LIBRARY / filename
            if not asset.exists() or asset.parent.resolve() != WARDROBE_LIBRARY.resolve():
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", mimetypes.guess_type(asset.name)[0] or "application/octet-stream")
            self.cors()
            self.end_headers()
            self.wfile.write(asset.read_bytes())
            return
        if request.path == "/audio-dna-asset":
            filename = Path(parse_qs(request.query).get("name", [""])[0]).name
            asset = AUDIO_DNA / filename
            if not asset.exists() or asset.parent.resolve() != AUDIO_DNA.resolve():
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", "audio/wav")
            ascii_name = re.sub(r"[^A-Za-z0-9._-]", "_", asset.name) or "music-dna.wav"
            self.send_header(
                "Content-Disposition",
                f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(asset.name)}",
            )
            self.cors()
            self.end_headers()
            self.wfile.write(asset.read_bytes())
            return
        if request.path == "/audio-dna-latest":
            source = Path(parse_qs(request.query).get("source", [""])[0]).name.lower()
            manifests = sorted(AUDIO_DNA.glob("*.wav.json"), key=lambda item: item.stat().st_mtime, reverse=True)
            for manifest in manifests:
                try:
                    result = json.loads(manifest.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    continue
                if source and Path(str(result.get("source", ""))).name.lower() != source:
                    continue
                output = AUDIO_DNA / Path(str(result.get("output", ""))).name
                if output.is_file():
                    self.send_json(result)
                    return
            self.send_json({"error": "No saved Music DNA was found for this audio source."}, 404)
            return
        if request.path == "/subtitle-projects":
            INPUT.mkdir(parents=True, exist_ok=True)
            projects = []
            for folder in (item for item in INPUT.iterdir() if item.is_dir()):
                project_title, subtitle, _ = resolve_subtitle_project(folder.name)
                audio = resolve_project_review_audio(folder)
                if project_title != folder.name or not subtitle.is_file() or audio is None:
                    continue
                projects.append({
                    "title": project_title,
                    "subtitle_file": subtitle.name,
                    "audio_file": audio.name,
                    "cue_count": len(read_review_cues(subtitle)),
                    "updated": int(max(subtitle.stat().st_mtime, audio.stat().st_mtime) * 1000),
                })
            projects.sort(key=lambda item: item["updated"], reverse=True)
            self.send_json({"projects": projects})
            return
        if request.path == "/folder-projects":
            INPUT.mkdir(parents=True, exist_ok=True)
            projects = []
            for folder in sorted((item for item in INPUT.iterdir() if item.is_dir()), key=lambda item: item.stat().st_mtime, reverse=True):
                files = [item for item in folder.iterdir() if item.is_file()]
                if not files:
                    continue
                projects.append({
                    "title": folder.name,
                    "updated": int(folder.stat().st_mtime * 1000),
                    "has_lyrics": (folder / "lyrics.txt").exists(),
                    "audio_count": sum(item.suffix.lower() in {".mp3", ".wav", ".m4a", ".mp4", ".aac", ".flac"} for item in files),
                    "image_count": sum(item.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"} for item in files),
                })
            self.send_json({"projects": projects})
            return
        if request.path == "/folder-project":
            title = safe_name(parse_qs(request.query).get("title", [""])[0])
            folder = INPUT / title
            if not folder.is_dir() or folder.resolve().parent != INPUT.resolve():
                self.send_json({"error": "Song folder was not found."}, 404)
                return
            files = [item for item in folder.iterdir() if item.is_file()]
            audio = [item.name for item in files if item.suffix.lower() in {".mp3", ".wav", ".m4a", ".mp4", ".aac", ".flac"}]
            audio.sort(key=lambda name: (0 if name.lower().startswith("quick-song.") else 1, name.lower()))
            images = [
                item.name for item in files
                if item.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}
                and not item.name.lower().startswith("test-")
                and not item.name.lower().startswith("character-")
            ]
            characters = [item.name for item in files if item.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"} and item.name.lower().startswith("character-")]
            images.sort(key=lambda name: (0 if name.lower() == "ai-cover.png" else 1, name.lower()))
            state_path = folder / "project-state.json"
            try:
                state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}
            except (OSError, json.JSONDecodeError):
                state = {}
            self.send_json({
                "title": title,
                "lyrics": (folder / "lyrics.txt").read_text(encoding="utf-8") if (folder / "lyrics.txt").exists() else "",
                "style": (folder / "style.txt").read_text(encoding="utf-8") if (folder / "style.txt").exists() else "",
                "audio": audio,
                "images": images,
                "characters": sorted(characters),
                "state": state,
            })
            return
        if request.path == "/subtitle-review":
            requested_title = parse_qs(request.query).get("title", [""])[0]
            project_title, subtitle, scenes_path = resolve_subtitle_project(requested_title)
            alignment_path = subtitle.with_suffix(".alignment.json")
            if not requested_title.strip() or not subtitle.exists():
                self.send_json({"error": "No rendered subtitle file was found for this project."}, 404)
                return
            alignment = {}
            if alignment_path.exists():
                try:
                    alignment = json.loads(alignment_path.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    pass
            scene_starts = []
            if scenes_path.exists():
                for row in scenes_path.read_text(encoding="utf-8-sig").splitlines():
                    try:
                        scene_starts.append(float(row.strip().split(maxsplit=1)[0]))
                    except (ValueError, IndexError):
                        continue
            self.send_json({"title": project_title, "subtitle_title": subtitle.stem.removesuffix("-with-lyrics"), "subtitle_file": subtitle.name, "subtitle_modified": datetime.fromtimestamp(subtitle.stat().st_mtime).astimezone().isoformat(), "cues": read_review_cues(subtitle), "alignment": alignment, "scene_starts": scene_starts})
            return
        if request.path == "/project-review-audio":
            title = safe_name(parse_qs(request.query).get("title", [""])[0])
            folder = INPUT / title
            audio = resolve_project_review_audio(folder) if folder.is_dir() else None
            if audio is None:
                self.send_error(404, "Project audio was not found")
                return
            size = audio.stat().st_size
            start, end = 0, size - 1
            range_header = self.headers.get("Range", "")
            match = re.match(r"bytes=(\d*)-(\d*)", range_header)
            if match:
                if match.group(1):
                    start = min(size - 1, int(match.group(1)))
                if match.group(2):
                    end = min(size - 1, int(match.group(2)))
                end = max(start, end)
                self.send_response(206)
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            else:
                self.send_response(200)
            self.send_header("Content-Type", mimetypes.guess_type(audio.name)[0] or "audio/mpeg")
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(end - start + 1))
            self.cors()
            self.end_headers()
            with audio.open("rb") as stream:
                stream.seek(start)
                remaining = end - start + 1
                while remaining:
                    chunk = stream.read(min(64 * 1024, remaining))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    remaining -= len(chunk)
            return
        if request.path == "/open-folder":
            raw_title = parse_qs(request.query).get("title", [""])[0].strip()
            folder = INPUT / safe_name(raw_title) if raw_title else INPUT
            try:
                open_folder_in_explorer(folder)
                self.send_json({"folder": str(folder.resolve()), "opened": True})
            except OSError as error:
                self.send_json({"error": f"Windows could not open the folder: {error}"}, 500)
            return
        if request.path == "/system-audio-status":
            self.send_json({key: value for key, value in SYSTEM_CAPTURE.items() if key != "process"})
            return
        if request.path == "/open-wardrobe":
            try:
                open_folder_in_explorer(WARDROBE_LIBRARY)
                self.send_json({"folder": str(WARDROBE_LIBRARY.resolve()), "opened": True})
            except OSError as error:
                self.send_json({"error": f"Windows could not open the wardrobe folder: {error}"}, 500)
            return
        if request.path == "/open-character-library":
            try:
                open_folder_in_explorer(CHARACTER_LIBRARY)
                self.send_json({"folder": str(CHARACTER_LIBRARY.resolve()), "opened": True})
            except OSError as error:
                self.send_json({"error": f"Windows could not open the character folder: {error}"}, 500)
            return
        if request.path == "/open-support-library":
            try:
                open_folder_in_explorer(SUPPORT_LIBRARY)
                self.send_json({"folder": str(SUPPORT_LIBRARY.resolve()), "opened": True})
            except OSError as error:
                self.send_json({"error": f"Windows could not open the support-elements folder: {error}"}, 500)
            return
        if request.path == "/open-finished":
            try:
                open_folder_in_explorer(FINISHED)
                self.send_json({"folder": str(FINISHED.resolve()), "opened": True})
            except OSError as error:
                self.send_json({"error": f"Windows could not open the folder: {error}"}, 500)
            return
        if request.path == "/status":
            title = safe_name(parse_qs(request.query).get("title", ["Untitled Song"])[0])
            job = JOBS.get(title)
            output = FINISHED / f"{title}-with-lyrics.mp4"
            subtitle = FINISHED / f"{title}-with-lyrics.srt"
            alignment_path = FINISHED / f"{title}-with-lyrics.alignment.json"
            alignment = {}
            if alignment_path.exists():
                try:
                    alignment = json.loads(alignment_path.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    alignment = {"status": "unknown", "review_required": True, "source": "unreadable report"}
            if job and job.poll() is None:
                status = "rendering"
            elif output.exists() and output.stat().st_size > 0:
                # A valid output is authoritative after the process stops. This
                # also recovers projects rendered manually after an earlier UI
                # job failed, instead of leaving Quick MV upload disabled.
                status = "completed"
            elif subtitle.exists() and bool(alignment.get("review_required")):
                # The aligner deliberately stops before an expensive render
                # when sung-word timing needs a human decision. This is a
                # successful review handoff, not a renderer failure.
                status = "review_required"
            elif job and job.returncode:
                status = "failed"
            else:
                status = "failed" if job else "idle"
            youtube_title = FINISHED / f"{title}-youtube-title.txt"
            youtube_description = FINISHED / f"{title}-youtube-description.txt"
            if status == "completed" and (not youtube_title.exists() or not youtube_description.exists()):
                youtube_title, youtube_description = write_youtube_metadata(title, RENDER_METADATA.get(title, {}))
            payload = {
                "status": status,
                "video": str(output),
                "subtitle": str(subtitle),
                "youtube_title": str(youtube_title),
                "youtube_description": str(youtube_description),
                "youtube_title_text": youtube_title.read_text(encoding="utf-8-sig") if youtube_title.exists() else f"{title} | Official Lyric Music Video",
                "youtube_description_text": youtube_description.read_text(encoding="utf-8-sig") if youtube_description.exists() else "",
                "size": output.stat().st_size if output.exists() else 0,
            }
            if alignment:
                payload["alignment"] = alignment
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.cors()
            self.end_headers()
            self.wfile.write(json.dumps(payload).encode())
            return
        if request.path != "/health":
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.cors()
        self.end_headers()
        self.wfile.write(b'{"ready":true}')

    def do_POST(self) -> None:
        request = urlparse(self.path); request_path = request.path
        from guided_flow import dispatch
        if dispatch(self, request, post=True): return
        if request_path == "/import-working-project":
            try:
                self.send_json(import_working_project(self.read_json()), 201)
            except (ValueError, OSError, json.JSONDecodeError, subprocess.SubprocessError) as error:
                self.send_json({"error": str(error)}, 400)
            except Exception as error:
                self.send_json({"error": str(error)}, 500)
            return
        if request_path == "/video-learning-upload-chunk":
            try:
                query = parse_qs(request.query); upload_id = query.get("id", [""])[0]; index = int(query.get("index", ["-1"])[0]); size = int(self.headers.get("Content-Length", "0")); self.send_json(save_video_learning_chunk(upload_id, index, self.rfile.read(size)))
            except (ValueError, OSError) as error: self.send_json({"error": str(error)}, 400)
            return
        if request_path == "/video-learning-upload-init":
            try: self.send_json(init_video_learning_chunk_upload(self.read_json()), 201)
            except (ValueError, json.JSONDecodeError) as error: self.send_json({"error": str(error)}, 400)
            return
        if request_path == "/video-learning-upload-complete":
            try: self.send_json(complete_video_learning_chunk_upload(self.read_json()), 202)
            except (ValueError, json.JSONDecodeError, OSError) as error: self.send_json({"error": str(error)}, 400)
            return
        if request_path == "/video-learning-start":
            try:
                values, uploads = self.read_multipart(); self.send_json(start_video_learning(values, uploads), 202)
            except (ValueError, json.JSONDecodeError) as error: self.send_json({"error": str(error)}, 400)
            except Exception as error: self.send_json({"error": str(error)}, 500)
            return
        if request_path == "/video-learning-search":
            try:
                values = self.read_json(); self.send_json({"results": search_video_learning(str(values.get("query", "")).strip())})
            except Exception as error: self.send_json({"error": str(error)}, 500)
            return
        if request_path == "/video-knowledge-compile":
            try: self.send_json(compile_video_knowledge_brief(self.read_json()))
            except Exception as error: self.send_json({"error": str(error)}, 500)
            return
        if request_path == "/quick-long-mv":
            try:
                values, uploads = self.read_multipart(); self.send_json(start_long_mv(values, uploads), 202)
            except (ValueError, json.JSONDecodeError) as error: self.send_json({"error": str(error)}, 400)
            except Exception as error: self.send_json({"error": str(error)}, 500)
            return
        if request_path == "/footage-scan":
            try:
                values = self.read_json(); folder = str(values.get("folder", "")).strip()
                if not folder: raise ValueError("Choose a reference footage folder.")
                job_id = uuid.uuid4().hex; FOOTAGE_JOBS[job_id] = {"status": "starting", "completed": 0, "total": 0}
                threading.Thread(target=_scan_footage_job, args=(job_id, folder), daemon=True).start(); self.send_json({"job": job_id, "status": "starting"}, 202)
            except (ValueError, json.JSONDecodeError) as error: self.send_json({"error": str(error)}, 400)
            return
        if request_path == "/footage-match":
            try: self.send_json(match_reference_footage(self.read_json()))
            except (ValueError, json.JSONDecodeError) as error: self.send_json({"error": str(error)}, 400)
            except Exception as error: self.send_json({"error": str(error)}, 500)
            return
        if request_path == "/footage-character-frame":
            try:
                values, uploads = self.read_multipart()
                self.send_json(generate_footage_character_frame(values, uploads))
            except (ValueError, json.JSONDecodeError) as error: self.send_json({"error": str(error)}, 400)
            except Exception as error: self.send_json({"error": str(error)}, 502)
            return
        if request_path == "/footage-chroma-render":
            try:
                values, uploads = self.read_multipart()
                self.send_json(render_green_screen_character(values, uploads))
            except (ValueError, json.JSONDecodeError) as error: self.send_json({"error": str(error)}, 400)
            except Exception as error: self.send_json({"error": str(error)}, 500)
            return
        if request_path == "/character-movie-create":
            try:
                values, uploads = self.read_multipart()
                self.send_json(create_character_movie_asset(values, uploads))
            except (ValueError, json.JSONDecodeError) as error: self.send_json({"error": str(error)}, 400)
            except Exception as error: self.send_json({"error": str(error)}, 500)
            return
        if request_path == "/openrouter-character-video":
            try:
                content_type = self.headers.get("Content-Type", "")
                if content_type.startswith("multipart/form-data"):
                    values, uploads = self.read_multipart()
                else:
                    values, uploads = self.read_json(), {}
                self.send_json(start_openrouter_character_video(values, uploads), 202)
            except (ValueError, json.JSONDecodeError) as error: self.send_json({"error": str(error)}, 400)
            except Exception as error: self.send_json({"error": str(error)}, 500)
            return
        if request_path == "/cancel-image-generation":
            try:
                values = self.read_json()
                job_id = str(values.get("job", "")).strip()
                stop_ai_job(job_id)
                self.send_json({"job": job_id, "status": AI_JOBS[job_id]["status"]})
            except KeyError:
                self.send_json({"error": "Image generation job not found."}, 404)
            except Exception as error:
                self.send_json({"error": str(error)}, 500)
            return
        if request_path == "/system-audio-start":
            try:
                data = self.read_json()
                raw_title = str(data.get("title", "")).strip()
                if not raw_title:
                    raise ValueError("Enter the song title before recording.")
                self.send_json(start_system_audio_capture(raw_title))
            except (ValueError, json.JSONDecodeError) as error:
                self.send_json({"error": str(error)}, 400)
            except Exception as error:
                self.send_json({"error": str(error)}, 500)
            return
        if request_path == "/system-audio-stop":
            try:
                self.send_json(stop_system_audio_capture())
            except Exception as error:
                self.send_json({"error": str(error)}, 500)
            return
        if request_path == "/youtube-card-plan":
            try:
                catalog = scan_youtube_channel(youtube_client_secret(), YOUTUBE_TOKEN)
                self.send_json(build_youtube_card_plan(catalog))
            except Exception as error:
                self.send_json({"error": str(error)}, 502)
            return
        if request_path == "/youtube-playlist-plan":
            try:
                catalog = scan_youtube_channel(youtube_client_secret(), YOUTUBE_TOKEN)
                self.send_json(build_youtube_playlist_plan(catalog))
            except Exception as error:
                self.send_json({"error": str(error)}, 502)
            return
        if request_path == "/youtube-playlist-organize":
            try:
                values = self.read_json()
                groups = values.get("groups", [])
                if not isinstance(groups, list) or not groups:
                    raise ValueError("Select at least one playlist group to apply.")
                self.send_json(organize_youtube_playlists(youtube_client_secret(), YOUTUBE_TOKEN, groups))
            except (ValueError, json.JSONDecodeError) as error:
                self.send_json({"error": str(error)}, 400)
            except Exception as error:
                self.send_json({"error": str(error)}, 502)
            return
        if request_path == "/youtube-metadata":
            try:
                self.send_json(generate_youtube_metadata(self.read_json()))
            except (ValueError, json.JSONDecodeError) as error:
                self.send_json({"error": str(error)}, 400)
            except Exception as error:
                self.send_json({"error": str(error)}, 502)
            return
        if request_path == "/cover-art-direction":
            try:
                self.send_json(generate_cover_art_direction(self.read_json()))
            except (ValueError, json.JSONDecodeError) as error:
                self.send_json({"error": str(error)}, 400)
            except Exception as error:
                self.send_json({"error": str(error)}, 502)
            return
        if request_path == "/youtube-authorize":
            job_id = uuid.uuid4().hex
            YOUTUBE_JOBS[job_id] = {"type": "authorization", "status": "starting", "progress": 0}
            save_youtube_job(job_id)
            threading.Thread(target=run_youtube_authorization, args=(job_id,), daemon=True).start()
            self.send_json({"job": job_id, "status": "starting"}, 202)
            return
        if request_path == "/youtube-upload":
            try:
                data = self.read_json()
                title = safe_name(str(data.get("title", "")))
                youtube_title = str(data.get("youtube_title", "")).strip()
                description = str(data.get("description", "")).strip()
                raw_tags = data.get("tags", [])
                tags = [str(item).strip() for item in (raw_tags if isinstance(raw_tags, list) else str(raw_tags).split(",")) if str(item).strip()]
                playlist = str(data.get("playlist", "")).strip()
                privacy = str(data.get("privacy", "private")).lower()
                if not title or not youtube_title:
                    self.send_json({"error": "Project title and YouTube title are required."}, 400)
                    return
                if privacy not in {"private", "unlisted", "public"}:
                    self.send_json({"error": "Choose private, unlisted, or public privacy."}, 400)
                    return
                job_id = uuid.uuid4().hex
                YOUTUBE_JOBS[job_id] = {"type": "upload", "status": "starting", "progress": 0, "privacy": privacy}
                save_youtube_job(job_id)
                threading.Thread(
                    target=run_youtube_upload,
                    args=(job_id, title, youtube_title, description, tags, playlist, privacy),
                    daemon=True,
                ).start()
                self.send_json({"job": job_id, "status": "starting"}, 202)
            except (ValueError, json.JSONDecodeError) as error:
                self.send_json({"error": str(error)}, 400)
            return
        if request_path == "/import-subtitles":
            try:
                values, uploads = self.read_multipart()
                title = safe_name(values.get("title", ""))
                files = uploads.get("subtitle") or []
                if not title or len(files) != 1:
                    self.send_json({"error": "Choose a project and upload exactly one SRT file."}, 400)
                    return
                filename, data = files[0]
                if Path(filename).suffix.lower() != ".srt":
                    self.send_json({"error": "The selected file must use the .srt extension."}, 400)
                    return
                try:
                    text = data.decode("utf-8-sig")
                except UnicodeDecodeError:
                    text = data.decode("gb18030")
                cues = parse_review_srt(text)
                if not cues:
                    raise ValueError("The SRT contains no valid timed lyric cues.")
                project_folder = INPUT / title
                project_folder.mkdir(parents=True, exist_ok=True)
                authored = authoritative_lyric_text(project_folder)
                if authored:
                    fidelity = lyric_text_fidelity(cues, authored)
                    if fidelity < 0.72:
                        raise ValueError(
                            f"Import rejected: subtitle words match only {fidelity:.0%} of the authoritative lyrics.txt. "
                            "Speech-recognition text cannot replace authored lyrics. Keep these timestamps as reference, "
                            "then edit timing against the existing Chinese lyric cues in the project editor."
                        )
                destination = FINISHED / f"{title}-with-lyrics.srt"
                if destination.exists():
                    backup = FINISHED / f"{title}-with-lyrics.backup-{int(time.time())}.srt"
                    shutil.copy2(destination, backup)
                save_review_cues(destination, cues)
                save_review_cues(project_folder / "reviewed-lyrics.srt", cues)
                report = {
                    "source": "imported SRT",
                    "status": "review_required",
                    "review_required": True,
                    "line_count": len(cues),
                    "measured_lines": 0,
                    "weak_lines": list(range(1, len(cues) + 1)),
                    "passes": [],
                }
                destination.with_suffix(".alignment.json").write_text(
                    json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
                )
                (project_folder / "reviewed-lyrics.alignment.json").write_text(
                    json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
                )
                scenes_path = project_folder / "scenes.txt"
                scene_starts = []
                if scenes_path.exists():
                    for row in scenes_path.read_text(encoding="utf-8-sig").splitlines():
                        try:
                            scene_starts.append(float(row.strip().split(maxsplit=1)[0]))
                        except (ValueError, IndexError):
                            continue
                self.send_json({"saved": str(destination), "cues": cues, "scene_starts": scene_starts, "alignment": report})
            except (ValueError, TypeError, UnicodeError) as error:
                self.send_json({"error": str(error)}, 400)
            return
        if request_path == "/prepare-draft-subtitles":
            try:
                values, uploads = self.read_multipart()
                audio_files = uploads.get("audio") or []
                if len(audio_files) != 1:
                    self.send_json({"error": "Choose exactly one song file before preparing the SRT."}, 400)
                    return
                filename, data = audio_files[0]
                self.send_json(create_draft_subtitles(values.get("title", ""), values.get("lyrics", ""), filename, data))
            except (ValueError, TypeError, UnicodeError, subprocess.SubprocessError) as error:
                self.send_json({"error": str(error)}, 400)
            except Exception as error:
                self.send_json({"error": str(error)}, 500)
            return
        if request_path == "/save-subtitle-review":
            try:
                payload = self.read_json()
                title = safe_name(str(payload.get("title", "")))
                subtitle = FINISHED / f"{title}-with-lyrics.srt"
                if not title or not subtitle.exists():
                    self.send_json({"error": "No subtitle file was found for this project."}, 404)
                    return
                cues = payload.get("cues") or []
                project_folder = INPUT / title
                previous = read_review_cues(project_folder / "reviewed-lyrics.srt") if (project_folder / "reviewed-lyrics.srt").exists() else read_review_cues(subtitle)
                finished_version = save_versioned_review_cues(subtitle, cues)
                project_folder.mkdir(parents=True, exist_ok=True)
                project_version = save_versioned_review_cues(project_folder / "reviewed-lyrics.srt", cues)
                sync_project_lyrics_from_cues(project_folder, cues, previous)
                report = {
                    "source": "manual review",
                    "status": "verified",
                    "review_required": False,
                    "line_count": len(payload.get("cues") or []),
                    "measured_lines": len(payload.get("cues") or []),
                    "weak_lines": [],
                    "passes": [],
                }
                (FINISHED / f"{title}-with-lyrics.alignment.json").write_text(
                    json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
                )
                (project_folder / "reviewed-lyrics.alignment.json").write_text(
                    json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
                )
                self.send_json({"saved": str(subtitle), "version": str(project_version), "finished_version": str(finished_version), "alignment": report})
            except (ValueError, KeyError, TypeError, json.JSONDecodeError) as error:
                self.send_json({"error": str(error)}, 400)
            return
        if request_path == "/rerender-reviewed-subtitles":
            try:
                payload = self.read_json()
                title = safe_name(str(payload.get("title", "")))
                subtitle = FINISHED / f"{title}-with-lyrics.srt"
                project_folder = INPUT / title
                persistent_subtitle = project_folder / "reviewed-lyrics.srt"
                proof_token = camera_proof_token(project_folder) if project_folder.is_dir() else ""
                if proof_token and not camera_proof_is_approved(project_folder, proof_token):
                    proof = create_camera_proof(project_folder, proof_token)
                    self.send_json({
                        "error": "CAMERA-ONLY PROOF REQUIRED before any render that rebuilds visuals.",
                        "proof_required": True,
                        "proof": str(proof),
                        "proof_url": f"http://127.0.0.1:8788/camera-proof?title={quote(title)}&v={proof_token[:12]}",
                        "proof_token": proof_token,
                    }, 409)
                    return
                submitted_cues = payload.get("cues") or []
                project_version = None
                finished_version = None
                if submitted_cues:
                    # The editor payload is authoritative. Persist it atomically
                    # before spawning FFmpeg so re-render can never fall back to
                    # an older proportional or Whisper-generated draft.
                    project_folder.mkdir(parents=True, exist_ok=True)
                    previous_cues = read_review_cues(persistent_subtitle) if persistent_subtitle.exists() else []
                    project_version = save_versioned_review_cues(persistent_subtitle, submitted_cues)
                    finished_version = save_versioned_review_cues(subtitle, submitted_cues)
                    sync_project_lyrics_from_cues(project_folder, submitted_cues, previous_cues)
                persistent_cues = read_review_cues(persistent_subtitle) if persistent_subtitle.exists() else []
                if not title or not project_folder.is_dir() or (not persistent_cues and (not subtitle.exists() or not read_review_cues(subtitle))):
                    self.send_json({"error": "The project or reviewed subtitle file was not found."}, 404)
                    return
                if persistent_cues:
                    save_review_cues(subtitle, persistent_cues)
                    alignment = FINISHED / f"{title}-with-lyrics.alignment.json"
                    verified_report = {
                        "source": "persistent manually reviewed SRT",
                        "status": "verified", "review_required": False,
                        "line_count": len(persistent_cues), "measured_lines": len(persistent_cues),
                        "weak_lines": [], "passes": [],
                    }
                    alignment.write_text(json.dumps(verified_report, ensure_ascii=False, indent=2), encoding="utf-8")
                    (project_folder / "reviewed-lyrics.alignment.json").write_text(
                        json.dumps(verified_report, ensure_ascii=False, indent=2), encoding="utf-8"
                    )
                current = JOBS.get(title)
                if current and current.poll() is None:
                    self.send_json({"error": "This project is already rendering."}, 409)
                    return
                log = (ROOT / "batch-output.log").open("a", encoding="utf-8")
                JOBS[title] = subprocess.Popen(
                    [sys.executable, str(ROOT / "batch_sync.py"), "--title", title, "--reuse-subtitles"],
                    cwd=ROOT, stdout=log, stderr=subprocess.STDOUT,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                self.send_json({"status": "started", "title": title, "cue_count": len(persistent_cues), "subtitle": str(subtitle), "version": str(project_version) if project_version else "", "finished_version": str(finished_version) if finished_version else ""}, 202)
            except (ValueError, TypeError, json.JSONDecodeError) as error:
                self.send_json({"error": str(error)}, 400)
            return
        if request_path == "/approve-camera-proof":
            try:
                payload = self.read_json()
                title = safe_name(str(payload.get("title", "")))
                folder = INPUT / title
                token = camera_proof_token(folder) if folder.is_dir() else ""
                if not token or payload.get("token") != token:
                    self.send_json({"error": "The camera proof is stale. Generate and review the current proof."}, 409); return
                (folder / "camera-proof-approved.json").write_text(json.dumps({"token": token, "approved": datetime.now().astimezone().isoformat()}, indent=2), encoding="utf-8")
                self.send_json({"approved": True, "token": token})
            except Exception as error:
                self.send_json({"error": str(error)}, 400)
            return
        if request_path == "/motion-plan":
            try:
                payload = self.read_json()
                title = safe_name(str(payload.get("title", "")))
                folder = INPUT / title
                if not title or not folder.is_dir():
                    self.send_json({"error": "Project folder was not found."}, 404); return
                scene_count = len(camera_proof_scenes(folder))
                plan = dict(payload.get("plan") or {})
                plan["customized"] = True
                plan = validate_camera_motion_plan(plan, scene_count or None)
                target = folder / "motion-plan.json"
                temporary = folder / "motion-plan.json.tmp"
                temporary.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
                temporary.replace(target)
                (folder / "camera-proof-approved.json").unlink(missing_ok=True)
                token = camera_proof_token(folder)
                self.send_json({"saved": str(target), "plan": plan, "token": token, "approved": False, "message": "Motion saved. Generate and approve the new camera-only proof before rendering."})
            except (ValueError, TypeError, OSError, json.JSONDecodeError) as error:
                self.send_json({"error": str(error)}, 400)
            return
        if request_path == "/extract-video-frames":
            try:
                values, uploads = self.read_multipart()
                videos = uploads.get("video") or []
                if len(videos) != 1:
                    self.send_json({"error": "Upload exactly one movie clip."}, 400)
                    return
                filename, data = videos[0]
                self.send_json(extract_video_reference_frames(filename, data, values.get("count", "8")))
            except (ValueError, TypeError) as error:
                self.send_json({"error": str(error)}, 400)
            except subprocess.CalledProcessError as error:
                self.send_json({"error": f"FFmpeg could not extract frames from this clip ({error.returncode})."}, 500)
            except Exception as error:
                self.send_json({"error": str(error)}, 500)
            return
        if request_path == "/save-reference-image":
            try:
                values, uploads = self.read_multipart()
                images = uploads.get("image") or []
                if len(images) != 1:
                    self.send_json({"error": "Upload exactly one reference image."}, 400)
                    return
                role = values.get("role", "Visual style")
                filename, data = images[0]
                if is_character_reference_role(role):
                    destination = CHARACTER_LIBRARY
                elif role.startswith("Wardrobe reference"):
                    destination = WARDROBE_LIBRARY
                else:
                    destination = SUPPORT_LIBRARY
                destination.mkdir(parents=True, exist_ok=True)
                target = destination / Path(filename).name
                target.write_bytes(data)
                self.send_json({"saved": target.name, "folder": str(destination.resolve()), "role": role})
            except Exception as error:
                self.send_json({"error": str(error)}, 500)
            return
        if request_path == "/analyze-audio-dna":
            try:
                values, uploads = self.read_multipart()
                audio_uploads = uploads.get("audio") or []
                if len(audio_uploads) != 1:
                    self.send_json({"error": "Upload exactly one WAV or MP3 audio file."}, 400)
                    return
                filename, data = audio_uploads[0]
                result = create_audio_dna(
                    filename, data, values.get("clip_seconds", "6"), values.get("piece_count", "3"), values.get("reduce_vocals", "false").lower() == "true"
                )
                self.send_json(result)
            except ValueError as error:
                self.send_json({"error": str(error)}, 400)
            except subprocess.CalledProcessError as error:
                self.send_json({"error": f"FFmpeg could not analyze this audio file ({error.returncode})."}, 500)
            except Exception as error:
                self.send_json({"error": str(error)}, 500)
            return
        if request_path == "/analyze-project-audio-dna":
            try:
                values = self.read_json()
                folder = INPUT / safe_name(str(values.get("title", "")))
                if not folder.exists() or folder.parent.resolve() != INPUT.resolve():
                    self.send_json({"error": "The saved song folder was not found."}, 404)
                    return
                preferred = ["quick-song.wav"]
                candidates = [folder / name for name in preferred if (folder / name).is_file()]
                candidates.extend(sorted(
                    item for item in folder.iterdir()
                    if item.is_file() and item.suffix.lower() in {".wav", ".mp3", ".m4a", ".aac", ".flac"} and item not in candidates
                ))
                if not candidates:
                    self.send_json({"error": "No WAV, MP3, M4A, AAC, or FLAC file exists in this saved song folder."}, 404)
                    return
                source = candidates[0]
                result = create_audio_dna(
                    source.name,
                    source.read_bytes(),
                    values.get("clip_seconds", 6),
                    values.get("piece_count", 3),
                    bool(values.get("reduce_vocals", False)),
                )
                self.send_json(result)
            except ValueError as error:
                self.send_json({"error": str(error)}, 400)
            except subprocess.CalledProcessError as error:
                self.send_json({"error": f"FFmpeg could not analyze this saved audio file ({error.returncode})."}, 500)
            except Exception as error:
                self.send_json({"error": str(error)}, 500)
            return
        if request_path == "/delete-audio-dna-fragment":
            try:
                values = self.read_json()
                self.send_json(delete_audio_dna_fragment(str(values.get("output", "")), str(values.get("fragment", ""))))
            except ValueError as error:
                self.send_json({"error": str(error)}, 400)
            except subprocess.CalledProcessError as error:
                self.send_json({"error": f"FFmpeg could not rebuild the Music DNA sample ({error.returncode})."}, 500)
            except Exception as error:
                self.send_json({"error": str(error)}, 500)
            return
        if request_path == "/extract-lyrics":
            try:
                values, uploads = self.read_multipart()
                audio_uploads = uploads.get("audio") or []
                if len(audio_uploads) != 1:
                    self.send_json({"error": "Upload exactly one audio file."}, 400)
                    return
                filename, data = audio_uploads[0]
                self.send_json(extract_audio_lyrics(filename, data, values.get("language", "auto"), values.get("llm_review", "true").lower() == "true"))
            except ValueError as error:
                self.send_json({"error": str(error)}, 400)
            except subprocess.CalledProcessError as error:
                self.send_json({"error": f"Local audio transcription failed ({error.returncode})."}, 500)
            except Exception as error:
                self.send_json({"error": str(error)}, 500)
            return
        if request_path == "/configure-ai":
            try:
                values = self.read_json()
                existing = {}
                if AI_SETTINGS.exists():
                    existing = json.loads(AI_SETTINGS.read_text(encoding="utf-8"))
                if values.get("openai"):
                    candidate = values["openai"].strip()
                    validate_openai_key(candidate)
                    existing["openai"] = candidate
                if values.get("apiframe"):
                    existing["apiframe"] = values["apiframe"].strip()
                AI_SETTINGS.parent.mkdir(parents=True, exist_ok=True)
                AI_SETTINGS.write_text(json.dumps(existing), encoding="utf-8")
                self.send_json({"saved": True, "openai": bool(existing.get("openai")), "apiframe": bool(existing.get("apiframe"))})
            except ValueError as error:
                self.send_json({"error": str(error)}, 400)
            except Exception as error:
                self.send_json({"error": str(error)}, 500)
            return
        if request_path == "/storyboard":
            try:
                values = self.read_json()
                if not str(values.get("title", "")).strip() or not str(values.get("lyrics", "")).strip():
                    self.send_json({"error": "Song title and lyrics are required."}, 400)
                    return
                count = max(1, min(14, int(values.get("count", 10))))
                storyboard = develop_storyboard(values.get("title", "Untitled"), values.get("lyrics", ""), values.get("style", ""), count, values.get("main_character", "Both"), values.get("ethnicity", "Unspecified"), values.get("additional_prompt", ""), values.get("story_mode", "Still Image Lyric Montage"), values.get("story_treatment", ""), values.get("reference_roles", []), values.get("story_premise", ""), values.get("visual_identity", ""), values.get("visual_dna", ""), values.get("art_director", "openai"))
                title = safe_name(values.get("title", "Untitled"))
                folder = INPUT / title
                folder.mkdir(parents=True, exist_ok=True)
                project_state = {
                    "storyboard": storyboard.get("shots", []),
                    "visualBible": storyboard.get("visual_bible", ""),
                    "storyTreatment": storyboard.get("story_treatment", ""),
                    "storyMode": values.get("story_mode", "Still Image Lyric Montage"),
                    "storyPremise": values.get("story_premise", ""),
                    "mainCharacter": values.get("main_character", "Both"),
                    "ethnicity": values.get("ethnicity", "Unspecified"),
                    "additionalVisualPrompt": values.get("additional_prompt", ""),
                    "visualIdentityId": values.get("visual_identity", ""),
                    "artDirector": values.get("art_director", "openai"),
                    "shotCount": count,
                    "englishTitle": values.get("english_title", ""),
                    "coverPromotion": values.get("cover_promotion", ""),
                    "printLyrics": bool(values.get("print_lyrics", True)),
                    "englishLyrics": values.get("english_lyrics", ""),
                    "lyricAuthor": values.get("lyric_author", ""),
                    "updated": int(time.time() * 1000),
                }
                (folder / "project-state.json").write_text(
                    json.dumps(project_state, ensure_ascii=False, indent=2), encoding="utf-8"
                )
                self.send_json(storyboard)
            except Exception as error:
                self.send_json({"error": str(error)}, 500)
            return
        if request_path == "/rewrite-shot":
            try:
                self.send_json({"shot": rewrite_single_shot(self.read_json())})
            except Exception as error:
                self.send_json({"error": str(error)}, 500)
            return
        if request_path == "/shot-dna":
            try:
                self.send_json(create_shot_dna(self.read_json()))
            except Exception as error:
                self.send_json({"error": str(error)}, 500)
            return
        if request_path == "/shot-dna-batch":
            try:
                self.send_json(create_shot_dna_batch(self.read_json()))
            except Exception as error:
                self.send_json({"error": str(error)}, 500)
            return
        if request_path == "/quick-project-media":
            try:
                values, uploads = self.read_multipart()
                raw_title = str(values.get("title", "")).strip()
                if not raw_title:
                    self.send_json({"error": "Song title is required before saving audio."}, 400)
                    return
                audio_uploads = uploads.get("audio") or []
                if not audio_uploads:
                    self.send_json({"error": "Choose an MP3, WAV or M4A song first."}, 400)
                    return
                original_name, data = audio_uploads[0]
                suffix = Path(original_name).suffix.lower()
                if suffix not in {".mp3", ".wav", ".m4a", ".aac", ".flac"}:
                    self.send_json({"error": "Quick MV supports MP3, WAV, M4A, AAC and FLAC audio."}, 400)
                    return
                folder = INPUT / safe_name(raw_title)
                folder.mkdir(parents=True, exist_ok=True)
                # Only replace the app-managed quick audio copy. Never remove a
                # user's other source or render files from the project folder.
                for previous in folder.glob("quick-song.*"):
                    if previous.is_file() and previous.parent.resolve() == folder.resolve():
                        previous.unlink()
                target = folder / f"quick-song{suffix}"
                target.write_bytes(data)
                (folder / "render-audio.txt").write_text(target.name, encoding="utf-8")
                lyrics = str(values.get("lyrics", "")).strip()
                if lyrics:
                    (folder / "lyrics.txt").write_text(normalize_lyrics(lyrics), encoding="utf-8")
                (folder / "title.txt").write_text(raw_title, encoding="utf-8")
                self.send_json({"saved": True, "audio": target.name, "path": str(target)})
            except Exception as error:
                self.send_json({"error": str(error)}, 500)
            return
        if request_path == "/generate-scenes":
            try:
                values, uploads = self.read_multipart()
                storyboard = json.loads(values.get("storyboard", "{}"))
                if not str(values.get("title", "")).strip():
                    self.send_json({"error": "Song title is required."}, 400)
                    return
                make_cover = values.get("make_cover", "true").lower() == "true"
                if not storyboard.get("shots") and not make_cover:
                    self.send_json({"error": "At least one storyboard shot is required."}, 400)
                    return
                job_id = uuid.uuid4().hex
                references = uploads.get("reference") or []
                try:
                    reference_roles = json.loads(values.get("reference_roles", "[]"))
                except (TypeError, json.JSONDecodeError):
                    reference_roles = []
                promo_description = values.get("promo_description", "Official music video · A cinematic story in music")
                selected_model = values.get("model", "gpt-image-2")
                allow_hand_props = values.get("allow_hand_props", "false").lower() == "true"
                test_only = values.get("test_only", "false").lower() == "true"
                selective = values.get("selective", "false").lower() == "true"
                character_set = values.get("character_set", "false").lower() == "true"
                total = 4 if selected_model == "compare-all" else len(storyboard.get("shots", [])) + (1 if make_cover else 0)
                AI_JOBS[job_id] = {
                    "status": "starting", "total": total, "completed": 0, "files": [], "error": "",
                    "title": values.get("title", "Untitled"), "model": selected_model,
                    "reference_names": [name for name, _ in references],
                    "reference_roles": reference_roles,
                    "shot_reference_indices": [shot.get("reference_indices", []) for shot in storyboard.get("shots", [])],
                    "character_set": character_set, "test_only": test_only,
                }
                save_ai_job(job_id)
                threading.Thread(target=generate_scene_images, args=(job_id, values.get("title", "Untitled"), storyboard, references, selected_model, make_cover, promo_description, values.get("main_character", "Both"), values.get("ethnicity", "Unspecified"), reference_roles, allow_hand_props, test_only, selective, character_set), daemon=True).start()
                self.send_json({"job": job_id, "status": "starting"}, 202)
            except Exception as error:
                self.send_json({"error": str(error)}, 500)
            return
        if request_path != "/render":
            self.send_error(404)
            return
        try:
            values, uploads = self.read_multipart()

            title = safe_name(values.get("title", "Untitled Song"))
            if not str(values.get("title", "")).strip():
                self.send_json({"error": "Song title is required."}, 400)
                return
            if not str(values.get("lyrics", "")).strip():
                self.send_json({"error": "Lyrics are required."}, 400)
                return
            if not uploads.get("audio") or not uploads.get("images"):
                self.send_json({"error": "One audio file and at least one image are required."}, 400)
                return
            folder = INPUT / title
            folder.mkdir(parents=True, exist_ok=True)
            lyrics = normalize_lyrics(values.get("lyrics", ""))
            reviewed_subtitle = folder / "reviewed-lyrics.srt"
            reviewed_cues = read_review_cues(reviewed_subtitle) if reviewed_subtitle.exists() else []
            # A manually imported/reviewed SRT is the authoritative, persistent
            # lyric source. Do not let stale or accidentally truncated browser
            # text replace it during a later full rebuild.
            if reviewed_cues:
                # Bilingual reviewed cues contain Chinese on line one and English
                # on line two. Keep only the upper/original line in lyrics.txt;
                # lyrics-en.txt remains the authoritative translation source.
                lyrics = "\n".join(
                    (str(cue["text"]).splitlines() or [""])[0].strip()
                    for cue in reviewed_cues
                )
            (folder / "lyrics.txt").write_text(lyrics, encoding="utf-8")
            english_lyrics = str(values.get("english_lyrics", "")).strip()
            translation_path = folder / "lyrics-en.txt"
            if english_lyrics:
                translation_path.write_text(normalize_lyrics(english_lyrics), encoding="utf-8")
            (folder / "title.txt").write_text(title, encoding="utf-8")
            (folder / "style.txt").write_text(values.get("style", "neon-particles"), encoding="utf-8")
            RENDER_METADATA[title] = {
                "promo_description": values.get("promo_description", ""),
                "genre": values.get("genre", ""),
                "mood": values.get("mood", ""),
                "style_prompt": values.get("style_prompt", ""),
                "lyric_author": values.get("lyric_author", ""),
            }
            audio_path = None
            for filename, data in uploads.get("audio", []):
                audio_path = folder / filename
                audio_path.write_bytes(data)
            if audio_path:
                (folder / "render-audio.txt").write_text(audio_path.name, encoding="utf-8")
            image_paths = []
            for index, (filename, data) in enumerate(uploads.get("images", [])):
                path = folder / f"{index:02d}-{filename}"
                path.write_bytes(data)
                image_paths.append(path)

            write_camera_motion_plan(folder, values.get("camera_preset", "nine-shot-cinematic"), len(image_paths))
            state_path = folder / "project-state.json"
            try:
                project_state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}
            except (OSError, json.JSONDecodeError):
                project_state = {}
            project_state["cameraPreset"] = values.get("camera_preset", "nine-shot-cinematic")
            project_state["updated"] = int(time.time() * 1000)
            state_path.write_text(json.dumps(project_state, ensure_ascii=False, indent=2), encoding="utf-8")

            if len(image_paths) > 1:
                # Spread every supplied image across the complete song. A small
                # set therefore gets longer scenes while a larger set cuts more
                # frequently, with the last image held through the ending.
                duration = 12.0 * len(image_paths)
                ffprobe = shutil.which("ffprobe")
                if audio_path and ffprobe:
                    try:
                        duration = float(subprocess.check_output(
                            [ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(audio_path)],
                            text=True,
                        ).strip())
                    except (OSError, ValueError, subprocess.SubprocessError):
                        pass
                interval = duration / len(image_paths)
                rows = [f"{index * interval:.3f} {path.name}" for index, path in enumerate(image_paths)]
                (folder / "scenes.txt").write_text("\n".join(rows), encoding="utf-8")

            proof_token = camera_proof_token(folder)
            if not camera_proof_is_approved(folder, proof_token):
                proof = create_camera_proof(folder, proof_token)
                self.send_json({
                    "error": "CAMERA-ONLY PROOF REQUIRED: review and approve the proof before full rendering.",
                    "proof_required": True,
                    "proof": str(proof),
                    "proof_url": f"http://127.0.0.1:8788/camera-proof?title={quote(title)}&v={proof_token[:12]}",
                    "proof_token": proof_token,
                }, 409)
                return

            # A render request is an explicit rebuild request. Preserve any
            # current deliverables, then remove them from the finished surface
            # so batch_sync cannot classify the project as already up to date.
            current_video = FINISHED / f"{title}-with-lyrics.mp4"
            current_subtitle = FINISHED / f"{title}-with-lyrics.srt"
            current_alignment = FINISHED / f"{title}-with-lyrics.alignment.json"
            current_youtube_title = FINISHED / f"{title}-youtube-title.txt"
            current_youtube_description = FINISHED / f"{title}-youtube-description.txt"
            existing = [path for path in (current_video, current_subtitle, current_alignment, current_youtube_title, current_youtube_description) if path.exists()]
            if existing:
                backup = ROOT / "work" / "render-backups" / f"{title}-{int(time.time())}"
                backup.mkdir(parents=True, exist_ok=True)
                for path in existing:
                    path.replace(backup / path.name)

            reuse_reviewed = bool(reviewed_cues)
            if reuse_reviewed:
                save_review_cues(current_subtitle, reviewed_cues)
                stored_report = folder / "reviewed-lyrics.alignment.json"
                if stored_report.exists():
                    shutil.copy2(stored_report, current_alignment)
                else:
                    current_alignment.write_text(json.dumps({
                        "source": "persistent manually reviewed SRT",
                        "status": "verified",
                        "review_required": False,
                        "line_count": len(reviewed_cues),
                        "measured_lines": len(reviewed_cues),
                        "weak_lines": [],
                        "passes": [],
                    }, ensure_ascii=False, indent=2), encoding="utf-8")

            log = (ROOT / "batch-output.log").open("a", encoding="utf-8")
            command = [sys.executable, str(ROOT / "batch_sync.py"), "--title", title]
            if values.get("print_lyrics", "true").lower() != "true":
                command.append("--no-subtitles")
            if reuse_reviewed:
                command.append("--reuse-subtitles")
            if values.get("preserve_audio", "false").lower() == "true":
                command.append("--preserve-audio")
            JOBS[title] = subprocess.Popen(
                command,
                cwd=ROOT, stdout=log, stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            self.send_response(202)
            self.send_header("Content-Type", "application/json")
            self.cors()
            self.end_headers()
            self.wfile.write(json.dumps({"folder": str(folder), "status": "started"}).encode())
        except Exception as error:
            self.send_response(500)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.cors()
            self.end_headers()
            self.wfile.write(str(error).encode())

    def log_message(self, format: str, *args: object) -> None:
        print("[MP4toMTV]", format % args)


if __name__ == "__main__":
    bridge_port = int(os.environ.get("MP4MTV_BRIDGE_PORT", "8788"))
    print(f"MP4toMTV web bridge ready at http://127.0.0.1:{bridge_port}")
    print("Leave this window open while using Make MTV.")
    ThreadingHTTPServer(("127.0.0.1", bridge_port), Handler).serve_forever()
