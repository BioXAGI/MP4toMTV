#!/usr/bin/env python3
"""Align official, untimed lyrics to a music video using whisper.cpp."""

from __future__ import annotations

import argparse
import colorsys
import json
import math
import os
import re
import shutil
import subprocess
import sys
import unicodedata
import uuid
from statistics import median
from contextlib import contextmanager
from difflib import SequenceMatcher
from collections import Counter
from pathlib import Path


if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")


TIME_RE = re.compile(r"(\d\d):(\d\d):(\d\d)[,.](\d\d\d)")
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
EQUALIZER_STYLES = ("dots", "neon-blocks", "neon-particles", "mirror-bars")
FALLBACK_PALETTE = ((35, 205, 255), (190, 55, 255))
PROJECT_ROOT = Path(__file__).resolve().parent
# Music-safe automatic loudness matching: only genuinely quiet complete tracks
# are lifted. Already-loud masters retain their original level and dynamics.
AUTO_LOUDNESS_THRESHOLD = -18.0
AUTO_LOUDNESS_TARGET = -16.0
LOUDNESS_FILTER = f"loudnorm=I={AUTO_LOUDNESS_TARGET}:TP=-1:LRA=11"


@contextmanager
def temporary_workspace():
    """Create an isolated scratch folder inside the writable project tree."""
    base = Path(os.environ.get("MP4MTV_TEMP_DIR") or PROJECT_ROOT / "work" / "render-temp")
    base.mkdir(parents=True, exist_ok=True)
    temp = base / f"lyric-sync-{os.getpid()}-{uuid.uuid4().hex[:8]}"
    temp.mkdir(parents=False, exist_ok=False)
    try:
        yield temp
    finally:
        shutil.rmtree(temp, ignore_errors=True)


def run(command: list[str]) -> None:
    print("+", " ".join(f'"{x}"' if " " in x else x for x in command), flush=True)
    subprocess.run(command, check=True)


def integrated_loudness(ffmpeg: Path, source: Path) -> float | None:
    """Measure the complete source in LUFS using FFmpeg's EBU R128 analyzer."""
    completed = subprocess.run(
        [ffmpeg, "-hide_banner", "-nostats", "-i", str(source), "-vn", "-af",
         "loudnorm=I=-16:TP=-1:LRA=11:print_format=json", "-f", "null", os.devnull],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    matches = re.findall(r"\{[\s\S]*?\}", completed.stderr)
    for raw in reversed(matches):
        try:
            value = float(json.loads(raw).get("input_i"))
            return value if math.isfinite(value) else None
        except (TypeError, ValueError, json.JSONDecodeError):
            continue
    return None


def ms(value: str) -> int:
    h, m, s, n = map(int, TIME_RE.fullmatch(value.strip()).groups())
    return ((h * 60 + m) * 60 + s) * 1000 + n


def stamp(value: int) -> str:
    value = max(0, round(value))
    h, value = divmod(value, 3_600_000)
    m, value = divmod(value, 60_000)
    s, value = divmod(value, 1_000)
    return f"{h:02d}:{m:02d}:{s:02d},{value:03d}"


def clean_words(text: str) -> list[str]:
    text = unicodedata.normalize("NFKD", text.casefold())
    text = "".join(c for c in text if not unicodedata.combining(c))
    # Keep Latin words as tokens and CJK ideographs as individual tokens.
    return re.findall(r"[a-z0-9']+|[\u3400-\u9fff]", text)


def read_lyrics(path: Path) -> list[str]:
    lines = []
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        # Web/project imports occasionally lose the opening ``[`` from a
        # section label (for example ``Verse 1]``).  Treat common malformed
        # labels as metadata instead of feeding them to the vocal aligner;
        # even a short bogus line can greedily move the monotonic cursor into
        # a later verse and make otherwise correct lyrics look unreliable.
        section_label = re.fullmatch(
            r"\[?(?:verse|chorus|pre[- ]?chorus|bridge|intro|outro|hook|"
            r"refrain|interlude|instrumental|break|final chorus)\b[^\]]*\]?",
            line,
            flags=re.IGNORECASE,
        )
        chinese_section_label = re.fullmatch(
            r"[\[【]?(?:主歌(?:[一二三四五六七八九十0-9]+)?|副歌(?:重复|變奏|变奏)?|"
            r"前副歌|桥段|橋段|引子|间奏|間奏|尾声|尾聲|结尾|結尾)[\]】]?",
            line,
        )
        if (
            not line
            or re.fullmatch(r"[-—–_*`]{3,}", line)
            or re.fullmatch(r"\[[^]]+\]", line)
            or section_label
            or chinese_section_label
            or re.fullmatch(r"[（(].*[）)]", line)
        ):
            continue
        lines.append(line)
    if not lines:
        raise ValueError("The lyrics file contains no lyric lines.")
    return lines


def media_duration_ms(ffprobe: str, media: Path) -> int:
    """Return the full media duration for deterministic lyric fallback timing."""
    result = subprocess.run(
        [ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(media)],
        check=True,
        capture_output=True,
        text=True,
    )
    return max(1_000, round(float(result.stdout.strip()) * 1_000))


def proportional_alignment(lines: list[str], duration_ms: int, lyric_start_ms: int | None = None) -> list[tuple[int, int, str, float]]:
    """Allocate every lyric deterministically when sung vocals defeat ASR.

    Timing is proportional to pronounceable token count and reserves short,
    duration-aware intro/outro regions. This is deliberately a last resort:
    reliable Whisper anchors always win when they exist.
    """
    intro = lyric_start_ms if lyric_start_ms is not None else min(15_000, max(2_000, round(duration_ms * 0.075)))
    intro = max(0, min(intro, duration_ms - 1_000))
    outro = min(8_000, max(2_000, round(duration_ms * 0.035)))
    usable_end = max(intro + len(lines) * 500, duration_ms - outro)
    weights = [max(4, len(clean_words(line))) for line in lines]
    total = sum(weights)
    cursor = intro
    consumed = 0
    output = []
    for line, weight in zip(lines, weights):
        consumed += weight
        boundary = intro + (usable_end - intro) * consumed // total
        end = max(cursor + 500, boundary)
        output.append((cursor, end, line, 0.0))
        cursor = end
    return output


def infer_language(requested: str, lines: list[str]) -> str:
    """Choose a stable Whisper language from the lyric script when set to auto."""
    if requested.casefold() != "auto":
        return requested
    text = "".join(lines)
    if re.search(r"[\u3040-\u30ff]", text):
        return "ja"
    if re.search(r"[\uac00-\ud7af]", text):
        return "ko"
    cjk = len(re.findall(r"[\u3400-\u9fff]", text))
    latin = len(re.findall(r"[A-Za-z]", text))
    return "zh" if cjk >= 4 and cjk >= latin else "auto"


def parse_srt(path: Path) -> list[tuple[int, int, str]]:
    cues = []
    blocks = re.split(r"\r?\n\s*\r?\n", path.read_text(encoding="utf-8-sig").strip())
    for block in blocks:
        rows = block.splitlines()
        timing_index = next((i for i, row in enumerate(rows) if "-->" in row), None)
        if timing_index is None:
            continue
        left, right = rows[timing_index].split("-->", 1)
        match_left, match_right = TIME_RE.search(left), TIME_RE.search(right)
        if match_left and match_right:
            text = " ".join(rows[timing_index + 1 :]).strip()
            if text:
                cues.append((ms(match_left.group()), ms(match_right.group()), text))
    return cues


def timed_words(cues: list[tuple[int, int, str]]) -> list[tuple[str, int, int]]:
    result = []
    for start, end, text in cues:
        words = clean_words(text)
        if not words:
            continue
        # Whisper sometimes wraps an instrumental intro into its first vocal
        # segment, returning a cue that starts at 0 even though singing begins
        # much later. Do not distribute lyric tokens across that non-vocal
        # lead-in. Estimate a generous sung duration and anchor it to the cue's
        # reliable end timestamp instead.
        if start == 0 and end - start > 12_000:
            estimated_vocal_span = min(end, max(4_000, len(words) * 600))
            start = end - estimated_vocal_span
        span = max(1, end - start)
        for i, word in enumerate(words):
            result.append((word, start + span * i // len(words), start + span * (i + 1) // len(words)))
    return result


def dtw_words(path: Path) -> list[tuple[str, int, int]]:
    """Read Whisper DTW token positions as lyric tokens with millisecond spans."""
    data = json.loads(path.read_text(encoding="utf-8"))
    tokens = []
    for segment in data.get("transcription", []):
        for token in segment.get("tokens", []):
            position = token.get("t_dtw", -1)
            words = clean_words(token.get("text", ""))
            if position is not None and position >= 0 and words:
                tokens.append((words, int(position) * 10))
    # whisper.cpp can emit decoded segments out of chronological order when
    # prompted with a long lyric sheet. DTW positions are absolute, so restore
    # timeline order before the monotonic lyric matcher consumes them.
    tokens.sort(key=lambda item: item[1])
    tokens = [item for index, item in enumerate(tokens) if index == 0 or item != tokens[index - 1]]
    result = []
    for index, (words, start) in enumerate(tokens):
        next_start = tokens[index + 1][1] if index + 1 < len(tokens) else start + max(500, len(words) * 350)
        span = max(len(words) * 80, next_start - start)
        for word_index, word in enumerate(words):
            word_start = start + span * word_index // len(words)
            word_end = start + span * (word_index + 1) // len(words)
            result.append((word, word_start, word_end))
    return result


def make_audio_variants(ffmpeg: str, source: Path, temp: Path) -> list[tuple[str, Path]]:
    """Create complementary ASR inputs for vocals embedded in dense music.

    The clean mono pass preserves the source.  The vocal-focus pass removes
    sub-bass/air, suppresses steady noise and evens out the vocal level.  This
    is intentionally lightweight and local; it works even when a Demucs-style
    stem separator is not installed.
    """
    clean = temp / "audio-clean.wav"
    focused = temp / "audio-vocal-focus.wav"
    run([ffmpeg, "-y", "-i", str(source), "-vn", "-ac", "1", "-ar", "16000", str(clean)])
    run([
        ffmpeg, "-y", "-i", str(source), "-vn", "-ac", "1", "-ar", "16000",
        "-af", "highpass=f=110,lowpass=f=7800,afftdn=nf=-25,dynaudnorm=f=250:g=9",
        str(focused),
    ])
    return [("clean", clean), ("vocal-focus", focused)]


def candidate_quality(candidate: list[tuple[int, int, str, float]], line_count: int) -> tuple[float, float]:
    coverage = len(candidate) / max(1, line_count)
    mean_score = sum(row[3] for row in candidate) / max(1, len(candidate))
    return coverage, mean_score


def consensus_alignment(
    lines: list[str],
    candidates: list[tuple[str, list[tuple[int, int, str, float]], list[tuple[str, int, int]]]],
) -> tuple[list[tuple[int, int, str, float]], str, list[dict[str, object]]]:
    """Choose robust timestamps from independent Whisper passes.

    If two or more passes recognize the same lyric occurrence, use the median
    timestamp.  A single strong pass remains usable, while disagreements are
    retained as low-confidence review markers instead of being hidden.
    """
    indexed: list[dict[int, tuple[int, int, str, float]]] = []
    diagnostics: list[dict[str, object]] = []
    for name, candidate, _words in candidates:
        mapping: dict[int, tuple[int, int, str, float]] = {}
        cursor = 0
        for cue in candidate:
            match = next((i for i in range(cursor, len(lines)) if lines[i] == cue[2]), None)
            if match is not None:
                mapping[match] = cue
                cursor = match + 1
        coverage, mean_score = candidate_quality(candidate, len(lines))
        diagnostics.append({"pass": name, "matched": len(mapping), "coverage": round(coverage, 3), "mean_score": round(mean_score, 3)})
        indexed.append(mapping)

    anchors: list[tuple[int, int, str, float]] = []
    for line_index, line in enumerate(lines):
        observations = [mapping[line_index] for mapping in indexed if line_index in mapping and mapping[line_index][3] >= 0.35]
        if not observations:
            continue
        starts = sorted(row[0] for row in observations)
        ends = sorted(row[1] for row in observations)
        start = int(median(starts))
        end = int(median(ends))
        agreement = 1.0
        if len(starts) > 1:
            spread = max(starts) - min(starts)
            agreement = max(0.0, 1.0 - spread / 4000)
        score = (sum(row[3] for row in observations) / len(observations)) * (0.65 + 0.35 * agreement)
        anchors.append((start, max(start + 500, end), line, score))

    if not anchors:
        raise RuntimeError("No trustworthy lyric anchors were found across the Whisper passes.")
    best_words = max(candidates, key=lambda item: candidate_quality(item[1], len(lines)))[2]
    completed = fill_missing_lyrics(lines, anchors, best_words) if len(anchors) < len(lines) else anchors
    source = "multi-pass consensus" if len(candidates) > 1 else candidates[0][0]
    return stabilize_alignment(completed), source, diagnostics


def write_alignment_report(path: Path, source: str, aligned: list[tuple[int, int, str, float]], diagnostics: list[dict[str, object]]) -> dict[str, object]:
    weak = [index + 1 for index, row in enumerate(aligned) if row[3] < 0.45]
    measured = sum(1 for row in aligned if row[3] > 0)
    review_required = bool(weak) or source.startswith("proportional")
    report = {
        "source": source,
        "status": "review_required" if review_required else "verified",
        "review_required": review_required,
        "line_count": len(aligned),
        "measured_lines": measured,
        "weak_lines": weak,
        "passes": diagnostics,
    }
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def align(lines: list[str], transcript: list[tuple[str, int, int]], warn: bool = True) -> list[tuple[int, int, str, float]]:
    spoken = [word for word, _, _ in transcript]
    cursor = 0
    output = []
    for line in lines:
        target = clean_words(line)
        expected = max(1, len(target))
        # Long instrumental intros can make Whisper emit many repeated filler
        # tokens before the first real vocal. Search far enough ahead to reach
        # that first verse without changing the monotonic alignment cursor.
        # Only the opening line needs a wide search to cross a long instrumental
        # intro.  For later lines, keep the window local: repeated choruses can
        # otherwise match a cleaner rendition minutes later and leave a huge
        # subtitle hole in the middle of the song.
        lookahead = max(320, expected * 12) if not output else max(96, expected * 8)
        search_end = min(len(spoken), cursor + lookahead)
        best = None
        min_len, max_len = max(1, expected - 3), expected + 5
        for start in range(max(0, cursor - 2), search_end):
            # After vocals have started, an individual lyric must not jump
            # across an entire section to a later repeated chorus. Normal
            # instrumental turnarounds in these songs are under 12 seconds.
            if output and transcript[start][1] > output[-1][1] + 12_000:
                break
            for size in range(min_len, max_len + 1):
                end = start + size
                if end > len(spoken):
                    break
                score = SequenceMatcher(None, target, spoken[start:end], autojunk=False).ratio()
                distance_penalty = min(0.30, max(0, start - cursor) * 0.003)
                candidate = (score - distance_penalty, score, start, end)
                if best is None or candidate > best:
                    best = candidate
        if best is None:
            raise RuntimeError("Not enough recognized vocals to align all lyric lines.")
        _, score, start, end = best
        if score < 0.28:
            if warn:
                print(f"Warning: omitting lyric line not detected in vocals: {line}")
            continue
        start_ms, end_ms = transcript[start][1], transcript[end - 1][2]
        if output:
            start_ms = max(start_ms, output[-1][1] + 20)
        end_ms = max(start_ms + 700, end_ms)
        output.append((start_ms, end_ms, line, score))
        cursor = max(cursor + 1, end)
    if not output:
        raise RuntimeError("None of the supplied lyric lines could be matched to the vocals.")
    # Whisper can occasionally treat music at the head of a track as the
    # opening lyric and return an exact 0 ms match. Keep the first frame clean
    # instead of printing a subtitle the instant playback begins.
    first_start, first_end, first_line, first_score = output[0]
    if first_start < 1800:
        guarded_start = min(1800, max(first_start, first_end - 700))
        output[0] = (guarded_start, first_end, first_line, first_score)
    return output


def fill_missing_lyrics(
    lines: list[str],
    aligned: list[tuple[int, int, str, float]],
    transcript: list[tuple[str, int, int]],
) -> list[tuple[int, int, str, float]]:
    """Interpolate lines Whisper missed between reliable, ordered anchors.

    Long songs and mixed Chinese/English vocals commonly leave holes even when
    the recognized anchors are trustworthy.  Preserve those anchors and give
    only the omitted official lyric lines proportional timings in the gaps.
    """
    anchors = []
    search_from = 0
    for cue in aligned:
        for index in range(search_from, len(lines)):
            if lines[index] == cue[2]:
                anchors.append((index, cue))
                search_from = index + 1
                break
    if not anchors:
        return aligned

    track_end = max((end for _, _, end in transcript), default=anchors[-1][1][1])
    completed: list[tuple[int, int, str, float]] = []
    boundaries = [(-1, (1800, 1800, "", 0.0)), *anchors, (len(lines), (track_end, track_end, "", 0.0))]
    for boundary_index in range(len(boundaries) - 1):
        left_index, left = boundaries[boundary_index]
        right_index, right = boundaries[boundary_index + 1]
        if left_index >= 0:
            completed.append(left)
        missing = list(range(left_index + 1, right_index))
        if not missing:
            continue
        gap_start = left[1]
        gap_end = right[0]
        if gap_end <= gap_start:
            # Crowded anchors sometimes overlap. Use the available span up to
            # the next anchor without moving any trusted cue backwards.
            gap_end = max(gap_start + 700 * len(missing), right[1])
        weights = [max(2, len(clean_words(lines[index]))) for index in missing]
        total = sum(weights)
        cursor = gap_start
        consumed = 0
        for index, weight in zip(missing, weights):
            consumed += weight
            end = gap_start + (gap_end - gap_start) * consumed // total
            end = max(cursor + 350, end)
            completed.append((cursor, end, lines[index], 0.0))
            cursor = end
    return completed


def write_srt(path: Path, aligned: list[tuple[int, int, str, float]]) -> None:
    chunks = []
    for index, (start, end, line, _) in enumerate(aligned, 1):
        chunks.append(f"{index}\n{stamp(start)} --> {stamp(end)}\n{line}\n")
    path.write_text("\n".join(chunks), encoding="utf-8-sig")


def stabilize_alignment(aligned: list[tuple[int, int, str, float]]) -> list[tuple[int, int, str, float]]:
    """Resolve small anchor/interpolation overlaps without scrambling lyrics.

    Whisper anchors can overlap a newly interpolated cue by a few hundred
    milliseconds. First shorten the preceding cue when it has spare duration;
    if that is insufficient, move the current cue forward. Later natural gaps
    absorb the adjustment, while every lyric remains ordered and readable.
    """
    stable: list[tuple[int, int, str, float]] = []
    for start, end, line, score in aligned:
        if stable and start < stable[-1][1]:
            previous_start, previous_end, previous_line, previous_score = stable[-1]
            shortened_end = max(previous_start + 300, start)
            if shortened_end < previous_end:
                stable[-1] = (previous_start, shortened_end, previous_line, previous_score)
            if start < stable[-1][1]:
                start = stable[-1][1] + 20
        end = max(start + 300, end)
        stable.append((start, end, line, score))
    return stable


def refine_cue_boundaries(
    aligned: list[tuple[int, int, str, float]], lyric_start_ms: int | None = None
) -> list[tuple[int, int, str, float]]:
    """Keep ASR segment boundaries from swallowing instrumental gaps.

    Whisper may correctly locate a phrase but make its enclosing segment last
    through a long musical break.  Preserve measured starts, cap only the
    display duration, and honor an explicit first-vocal anchor exactly.
    """
    refined = []
    for index, (start, end, line, score) in enumerate(aligned):
        if index == 0 and lyric_start_ms is not None:
            start = lyric_start_ms
        token_count = max(1, len(clean_words(line)))
        readable = max(2_500, min(9_000, 1_000 + token_count * 450))
        end = min(end, start + readable)
        if index + 1 < len(aligned):
            end = min(end, aligned[index + 1][0])
        refined.append((start, max(start + 500, end), line, score))
    return stabilize_alignment(refined)


def validate_alignment(lines: list[str], aligned: list[tuple[int, int, str, float]]) -> None:
    """Fail closed when an aligner would create missing or scrambled lyrics."""
    if len(aligned) != len(lines) or [row[2] for row in aligned] != lines:
        raise RuntimeError("Lyric timing did not preserve every official lyric line in order.")
    durations = [end - start for start, end, _, _ in aligned]
    typical = max(700, int(median(durations)))
    for index, (start, end, _, _) in enumerate(aligned):
        if end <= start or end - start < 300:
            raise RuntimeError(f"Lyric timing collapsed near line {index + 1}; video was not rendered.")
        if index and start < aligned[index - 1][1]:
            raise RuntimeError(f"Lyric timing moved backwards near line {index + 1}; video was not rendered.")
        # This threshold adapts to the song's established line pace.  Full-length
        # songs commonly contain 30–45 second instrumental breaks, so a 30 second
        # hard floor incorrectly rejected valid Verse 2 entrances.  Sixty seconds
        # still catches a repeated chorus stealing a match minutes later while
        # allowing legitimate instrumental interludes.
        if index and start - aligned[index - 1][1] > max(60_000, typical * 14):
            raise RuntimeError(f"Suspicious lyric gap before line {index + 1}; video was not rendered.")


def find_executable(name: str, tools: Path) -> str:
    local = next(iter(tools.rglob(name + ".exe")), None) if tools.exists() else None
    found = str(local) if local else shutil.which(name)
    if not found:
        raise FileNotFoundError(f"{name} was not found. Run setup.ps1 first.")
    return found


def contains_video(ffprobe: str, media: Path) -> bool:
    result = subprocess.run(
        # Uppercase V excludes attached cover images found in many audio files.
        [ffprobe, "-v", "error", "-select_streams", "V:0", "-show_entries", "stream=index", "-of", "csv=p=0", str(media)],
        check=True,
        capture_output=True,
        text=True,
    )
    return bool(result.stdout.strip())


def contains_cover_art(ffprobe: str, media: Path) -> bool:
    result = subprocess.run(
        [ffprobe, "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=index", "-of", "csv=p=0", str(media)],
        check=True,
        capture_output=True,
        text=True,
    )
    return bool(result.stdout.strip())


def cover_palette(ffmpeg: str, image: Path) -> tuple[tuple[int, int, int], tuple[int, int, int]]:
    """Sample two vivid cover colors, expanding monochromatic art analogously."""
    try:
        result = subprocess.run(
            [ffmpeg, "-v", "error", "-i", str(image), "-vf", "scale=64:64", "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
            check=True,
            capture_output=True,
        )
        pixels = [tuple(result.stdout[i : i + 3]) for i in range(0, len(result.stdout) - 2, 3)]
        bins = Counter((r // 16 * 16, g // 16 * 16, b // 16 * 16) for r, g, b in pixels)
        candidates = []
        for color, count in bins.items():
            r, g, b = color
            h, saturation, value = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
            if value < 0.20 or saturation < 0.18:
                continue
            candidates.append((count * (0.35 + saturation) * (0.4 + value), color, count, h, saturation, value))
        if not candidates:
            return FALLBACK_PALETTE
        candidates.sort(reverse=True, key=lambda item: item[0])
        first = candidates[0][1]
        first_hue = candidates[0][3]
        second = max(
            candidates[1:] or candidates,
            key=lambda item: (
                item[2] ** 0.5
                * (0.2 + item[4])
                * (0.2 + item[5])
                * (0.2 + 4 * min(abs(first_hue - item[3]), 1 - abs(first_hue - item[3])))
            ),
        )[1]
        def vivid(color: tuple[int, int, int]) -> tuple[int, int, int]:
            h, saturation, value = colorsys.rgb_to_hsv(*(channel / 255 for channel in color))
            return tuple(round(channel * 255) for channel in colorsys.hsv_to_rgb(h, max(0.68, saturation), max(0.82, value)))

        if sum((a - b) ** 2 for a, b in zip(first, second)) < 1_600:
            # A cover dominated by one hue is valid input, not a sampling
            # failure. Preserve that hue for the first color and create a
            # nearby analogous accent so the gradient remains visible while
            # still belonging to the artwork's palette.
            _, first_saturation, _ = colorsys.rgb_to_hsv(*(channel / 255 for channel in first))
            first = tuple(
                round(channel * 255)
                for channel in colorsys.hsv_to_rgb(first_hue, max(0.72, first_saturation), 0.94)
            )
            second = tuple(
                round(channel * 255)
                for channel in colorsys.hsv_to_rgb((first_hue + 0.09) % 1.0, max(0.68, first_saturation * 0.9), 0.86)
            )
            return first, second

        return vivid(first), vivid(second)
    except (OSError, subprocess.CalledProcessError, ValueError):
        return FALLBACK_PALETTE


def read_scenes(path: Path) -> list[tuple[float, Path]]:
    """Read ``seconds image`` rows, resolving images beside the manifest."""
    scenes = []
    for line_number, raw in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        try:
            start_text, image_text = line.split(maxsplit=1)
            start = float(start_text)
        except ValueError as error:
            raise ValueError(f"Invalid scene row {line_number} in {path}: {raw}") from error
        image = Path(image_text.strip().strip('"'))
        if not image.is_absolute():
            image = path.parent / image
        if start < 0 or not image.exists() or image.suffix.casefold() not in IMAGE_EXTENSIONS:
            raise ValueError(f"Invalid scene row {line_number} in {path}: {raw}")
        scenes.append((start, image))
    if not scenes or scenes[0][0] != 0 or any(b[0] <= a[0] for a, b in zip(scenes, scenes[1:])):
        raise ValueError("Scenes must start at 0 and use strictly increasing timestamps.")
    return scenes


def main() -> int:
    parser = argparse.ArgumentParser(description="AI-align official lyrics and burn them onto a music video or still image.")
    parser.add_argument("video", type=Path, help="Input video, audio file, or still image")
    parser.add_argument("lyrics", type=Path, help="UTF-8 text file; one subtitle line per line")
    parser.add_argument("-o", "--output", type=Path, help="Output MP4 path")
    parser.add_argument("--language", default="auto", help="Language code such as en, es, zh, or auto")
    parser.add_argument("--model", type=Path, help="Whisper.cpp model path")
    parser.add_argument("--font-size", type=int, default=28)
    parser.add_argument("--title", help="Song title shown during the first three seconds")
    parser.add_argument("--audio", type=Path, help="Optional higher-quality replacement audio")
    parser.add_argument("--scenes", type=Path, help="Scene manifest containing: start_seconds image_path")
    parser.add_argument("--equalizer-style", choices=EQUALIZER_STYLES, default="neon-particles", help="Still-image equalizer design")
    parser.add_argument("--image-motion", choices=("cinematic-drift", "static"), default="cinematic-drift", help="Camera treatment for still images")
    parser.add_argument("--motion-plan", type=Path, help="Optional saved JSON shot-direction plan for deterministic lens motion")
    parser.add_argument("--mist-style", choices=("soft", "stage", "none"), default="none", help=argparse.SUPPRESS)
    parser.add_argument("--smoke-plate", type=Path, action="append", default=[], help="Black-background smoke MOV; repeat to alternate plates across scene shots")
    parser.add_argument("--strip-lyric-quotes", action="store_true", help="Remove straight and curly quotation marks from printed lyrics")
    parser.add_argument("--require-reviewed-alignment", action="store_true", help="Stop before rendering when automatic lyric timing requires human review")
    parser.add_argument("--reuse-subtitles", action="store_true", help="Render using the existing output SRT without running Whisper")
    parser.add_argument("--force-proportional", action="store_true", help="Skip Whisper and create deterministic duration-aware subtitles")
    parser.add_argument("--lyric-start", type=float, help="Known first-vocal time in seconds, used by deterministic timing")
    parser.add_argument("--preserve-audio", action="store_true", help="Skip loudness normalization and preserve the source dynamics")
    parser.add_argument("--no-subtitles", action="store_true", help="Render the video without captions and skip Whisper")
    parser.add_argument("--translation", type=Path, help="Optional one-line-per-lyric English translation for bilingual captions")
    parser.add_argument("--subtitles-only", action="store_true")
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    tools = root / "tools"
    ffmpeg = find_executable("ffmpeg", tools)
    ffprobe = find_executable("ffprobe", tools)
    whisper = find_executable("whisper-cli", tools)
    from audio_storage import resolve_audio
    if args.audio:
        args.audio = resolve_audio(args.audio)
    loudness_source = args.audio or args.video
    measured_lufs = None if args.preserve_audio else integrated_loudness(ffmpeg, loudness_source)
    audio_filter = LOUDNESS_FILTER if measured_lufs is not None and measured_lufs < AUTO_LOUDNESS_THRESHOLD else "anull"
    if args.preserve_audio:
        print("Audio loudness: preserve mode requested; no gain adjustment.", flush=True)
    elif measured_lufs is None:
        print("Audio loudness: analysis unavailable; preserving source level.", flush=True)
    elif audio_filter == "anull":
        print(f"Audio loudness: {measured_lufs:.1f} LUFS; already loud enough, preserving source level.", flush=True)
    else:
        print(f"Audio loudness: {measured_lufs:.1f} LUFS; automatically matching to {AUTO_LOUDNESS_TARGET:.0f} LUFS (true peak -1 dBTP).", flush=True)
    model = args.model or tools / "models" / "ggml-small.bin"
    if not args.no_subtitles and not args.force_proportional and not args.reuse_subtitles and not model.exists():
        raise FileNotFoundError(f"Whisper model not found: {model}. Run setup.ps1 first.")
    if not args.video.exists() or not args.lyrics.exists() or (args.audio and not args.audio.exists()) or (args.scenes and not args.scenes.exists()) or (args.translation and not args.translation.exists()) or (args.motion_plan and not args.motion_plan.exists()) or any(not plate.exists() for plate in args.smoke_plate):
        raise FileNotFoundError("The video, lyrics, or replacement audio file does not exist.")
    scenes = read_scenes(args.scenes) if args.scenes else []
    motion_plan = json.loads(args.motion_plan.read_text(encoding="utf-8-sig")) if args.motion_plan else {}
    motion_shots = motion_plan.get("shots", []) if isinstance(motion_plan, dict) else []
    is_still_image = bool(scenes) or args.video.suffix.casefold() in IMAGE_EXTENSIONS
    if is_still_image and not args.audio:
        raise ValueError("A still image input requires an audio file supplied with --audio.")

    lines = read_lyrics(args.lyrics)
    if args.strip_lyric_quotes:
        quote_chars = str.maketrans("", "", "\"'“”‘’")
        lines = [line.translate(quote_chars) for line in lines]
    translations = read_lyrics(args.translation) if args.translation else []
    if translations and len(translations) != len(lines):
        raise ValueError(f"English translation has {len(translations)} lines; expected {len(lines)} non-empty lyric lines.")
    def english_subtitle_rows(rows):
        return [(start, end, translations[index], score) for index, (start, end, _, score) in enumerate(rows)]
    language = infer_language(args.language, lines)
    if args.language == "auto" and language != "auto":
        print(f"Inferred lyric language: {language}")
    output = args.output or args.video.with_name(args.video.stem + "-with-lyrics.mp4")
    subtitle = output.with_suffix(".srt")
    english_subtitle = output.with_name(output.stem + "-en.srt")
    lyric_start_ms = round(args.lyric_start * 1_000) if args.lyric_start is not None else None
    if args.no_subtitles:
        aligned = []
        print("Lyric printing disabled: skipping Whisper and subtitle generation.")
    elif args.reuse_subtitles:
        reused_cues = parse_srt(subtitle) if subtitle.exists() else []
        if not reused_cues:
            raise FileNotFoundError(f"Reusable subtitles not found or empty: {subtitle}")
        if len(reused_cues) != len(lines):
            raise ValueError(f"Reviewed SRT has {len(reused_cues)} cues; expected {len(lines)} lyric cues.")
        # Preserve reviewed timestamps while separating primary Chinese and
        # optional English into independent overlay tracks.
        chinese_rows = [(start, end, lines[index], 1.0) for index, (start, end, _) in enumerate(reused_cues)]
        write_srt(subtitle, chinese_rows)
        if translations:
            write_srt(english_subtitle, english_subtitle_rows(chinese_rows))
            print("Applied separate caption tracks: primary Chinese; small English below.")
        else:
            english_subtitle.unlink(missing_ok=True)
        aligned = []
        print(f"Reusing timed subtitles: {subtitle}")
    elif args.force_proportional:
        duration = media_duration_ms(ffprobe, args.audio or args.video)
        aligned = proportional_alignment(lines, duration, lyric_start_ms)
        validate_alignment(lines, aligned)
        write_srt(subtitle, aligned)
        if translations:
            write_srt(english_subtitle, english_subtitle_rows(aligned))
        write_alignment_report(output.with_suffix(".alignment.json"), "proportional (forced)", aligned, [])
        print(f"Created deterministic timed subtitles: {subtitle}")
    else:
        with temporary_workspace() as temp:
            audio_source = args.audio or args.video
            variants = make_audio_variants(ffmpeg, audio_source, temp)
            prompt_chunks = [
                ("opening", " ".join(lines[: min(8, len(lines))])[:300]),
                ("mid-song", " ".join(lines[max(0, len(lines) // 2 - 3) : min(len(lines), len(lines) // 2 + 5)])[:300]),
            ]
            pass_specs = [
                (variants[0][0] + "-opening", variants[0][1], prompt_chunks[0][1]),
                (variants[1][0] + "-opening", variants[1][1], prompt_chunks[0][1]),
                (variants[1][0] + "-mid-song", variants[1][1], prompt_chunks[1][1]),
            ]
            candidates = []
            for pass_index, (pass_name, wav, prompt) in enumerate(pass_specs):
                transcript_base = temp / f"transcript-{pass_index}"
                command = [
                    whisper, "-m", str(model), "-f", str(wav), "-osrt", "-ojf",
                    "-of", str(transcript_base), "--prompt", prompt, "-l", language,
                    "--split-on-word", "--max-len", "48",
                ]
                run(command)
                words = timed_words(parse_srt(transcript_base.with_suffix(".srt")))
                dtw = dtw_words(transcript_base.with_suffix(".json"))
                for source_name, source_words in (("segment", words), ("DTW", dtw)):
                    if not source_words:
                        continue
                    try:
                        candidate = align(lines, source_words, warn=False)
                        candidates.append((f"{pass_name}/{source_name}", candidate, source_words))
                    except RuntimeError:
                        continue

            diagnostics = []
            if not candidates:
                duration = media_duration_ms(ffprobe, audio_source)
                print("Warning: all enhanced Whisper passes failed; proportional timing requires review.")
                aligned = proportional_alignment(lines, duration, lyric_start_ms)
                timing_source = "proportional fallback"
            else:
                aligned, timing_source, diagnostics = consensus_alignment(lines, candidates)
                coverage = sum(1 for row in aligned if row[3] > 0) / max(1, len(lines))
                weak_anchor_share = sum(1 for row in aligned if row[3] < 0.45) / max(1, len(aligned))
                if coverage < 0.35 or weak_anchor_share > 0.65:
                    duration = media_duration_ms(ffprobe, audio_source)
                    print(f"Warning: enhanced anchors remain unreliable ({coverage:.0%} measured, {weak_anchor_share:.0%} weak); proportional timing requires review.")
                    aligned = proportional_alignment(lines, duration, lyric_start_ms)
                    timing_source = "proportional fallback"
                else:
                    print(f"Using {timing_source} lyric timing ({coverage:.0%} measured anchors).")
            aligned = refine_cue_boundaries(stabilize_alignment(aligned), lyric_start_ms)
            validate_alignment(lines, aligned)
            write_srt(subtitle, aligned)
            if translations:
                write_srt(english_subtitle, english_subtitle_rows(aligned))
            report = write_alignment_report(output.with_suffix(".alignment.json"), timing_source, aligned, diagnostics)
            print(f"Alignment status: {report['status']} ({report['source']})")

            if args.require_reviewed_alignment and report["review_required"]:
                print(
                    "LYRIC REVIEW REQUIRED: timed SRT and alignment report were created, "
                    "but the final video was not rendered. Review the cues, then render with --reuse-subtitles.",
                    flush=True,
                )
                return 2

    weak = [(i + 1, score) for i, (*_, score) in enumerate(aligned) if score < 0.45]
    if not args.reuse_subtitles and not args.no_subtitles:
        print(f"Created timed subtitles: {subtitle}")
    if weak:
        print("Warning: review these low-confidence lyric lines:", ", ".join(str(i) for i, _ in weak))
    if not args.subtitles_only:
        escaped = subtitle.resolve().as_posix().replace(":", r"\:").replace("'", r"\'") if not args.no_subtitles else ""
        style = f"FontName=Microsoft YaHei,FontSize={args.font_size},Bold=1,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BorderStyle=1,Outline=3,Shadow=1,Alignment=2,MarginV=58"
        subtitle_filter = f"subtitles='{escaped}':force_style='{style}'"
        if translations and english_subtitle.exists():
            escaped_english = english_subtitle.resolve().as_posix().replace(":", r"\:").replace("'", r"\'")
            english_style = "FontName=Arial,FontSize=11,Bold=0,PrimaryColour=&H00E8E8E8,OutlineColour=&H00000000,BorderStyle=1,Outline=2,Shadow=0,Alignment=2,MarginV=25"
            subtitle_filter += f",subtitles='{escaped_english}':force_style='{english_style}'"
        title = args.title or args.video.stem
        escaped_title = title.replace("\\", r"\\").replace("'", r"\'").replace(":", r"\:").replace("%", r"\%")
        title_filter = (
            r"drawtext=fontfile='C\:/Windows/Fonts/msyh.ttc':"
            f"text='{escaped_title}':fontcolor=white:fontsize=64:borderw=4:bordercolor=black:"
            "x=(w-text_w)/2:y=(h-text_h)/2:enable='between(t,0,3)'"
        )
        text_filter = title_filter if args.no_subtitles else f"{title_filter},{subtitle_filter}"
        if is_still_image:
            # Keep lyric alignment/SRT generation independent from rendering. The
            # audio is split only here so it can drive both the soundtrack and a
            # transparent frequency-bar overlay above the subtitles.
            scene_images = [image for _, image in scenes] if scenes else [args.video]
            sampled_palettes = [cover_palette(ffmpeg, image) for image in scene_images]
            palette_start = tuple(round(sum(pair[0][channel] for pair in sampled_palettes) / len(sampled_palettes)) for channel in range(3))
            palette_end = tuple(round(sum(pair[1][channel] for pair in sampled_palettes) / len(sampled_palettes)) for channel in range(3))
            start_hex = "0x" + "".join(f"{channel:02x}" for channel in palette_start)
            end_hex = "0x" + "".join(f"{channel:02x}" for channel in palette_end)
            r1, g1, b1 = palette_start
            r2, g2, b2 = palette_end
            particle_color = tuple(min(255, round((a + b) / 2 * 1.12)) for a, b in zip(palette_start, palette_end))
            print(f"Equalizer palette: {start_hex} -> {end_hex}")
            if args.equalizer_style in {"neon-blocks", "neon-particles"}:
                visualizer = (
                    "[eqin]showfreqs=s=60x18:r=30:mode=bar:ascale=log:fscale=log:averaging=2:"
                    "colors=white,scale=1440:252:flags=neighbor,format=rgba,"
                    "colorkey=black:0.04:0.08,"
                    f"geq=r='{r1}+({r2-r1})*X/W':g='{g1}+({g2-g1})*X/W':b='{b1}+({b2-b1})*X/W':"
                    "a='if(lt(mod(X\\,24)\\,19)*lt(mod(Y\\,14)\\,9)\\,alpha(X\\,Y)*0.68\\,0)'[visual];"
                )
            elif args.equalizer_style == "mirror-bars":
                visualizer = (
                    "[eqin]showfreqs=s=96x42:r=30:mode=bar:ascale=sqrt:fscale=log:averaging=3:"
                    "colors=white,scale=1440:252:flags=neighbor,format=rgba,"
                    "colorkey=black:0.04:0.08,"
                    f"geq=r='{r1}+({r2-r1})*X/W':g='{g1}+({g2-g1})*X/W':b='{b1}+({b2-b1})*X/W':"
                    "a='if(lt(mod(X\\,15)\\,8)\\,alpha(X\\,Y)*0.62\\,0)'[visual];"
                )
            else:
                visualizer = (
                    "[eqin]showfreqs=s=150x36:r=30:mode=bar:ascale=log:fscale=log:averaging=2:"
                    f"colors={start_hex}|{end_hex},scale=1500:252:flags=neighbor,format=rgba,"
                    "colorkey=black:0.05:0.08,"
                    "geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':"
                    "a='if(lte(hypot(mod(X\\,10)-5\\,mod(Y\\,7)-3.5)\\,2.65)\\,alpha(X\\,Y)\\,0)'[visual];"
                )
            if args.equalizer_style == "neon-particles":
                particle_effect = (
                    "nullsrc=s=375x32:r=30,format=rgba,"
                    f"geq=r='{particle_color[0]}':g='{particle_color[1]}':b='{particle_color[2]}':"
                    "a='if(lt(abs(mod(sin(X*12.9898+floor(Y+N/8)*78.233)*43758.5453\\,1))\\,0.0035)"
                    "*lt(abs(Y-18)\\,11)\\,210\\,0)',"
                    "scale=1500:128:flags=neighbor[particles];"
                    "[particles]split=2[particlesharp][particleglowsrc];"
                    "[particleglowsrc]gblur=sigma=4,colorchannelmixer=aa=0.55[particleglow];"
                    "[withreflection][particleglow]overlay=(W-w)/2:H-398[particlelit];"
                    "[particlelit][particlesharp]overlay=(W-w)/2:H-398[withfx];"
                )
                final_layer = "[withfx]"
            else:
                particle_effect = ""
                final_layer = "[withreflection]"
            if scenes:
                background_parts = []
                total_duration = media_duration_ms(ffprobe, args.audio) / 1_000
                for index, (start, _) in enumerate(scenes):
                    end = scenes[index + 1][0] if index + 1 < len(scenes) else total_duration
                    frame_count = max(2, round(max(0.1, end - start) * 30))
                    # Every looped scene is a separate FFmpeg input, therefore
                    # zoompan's `on` already starts at zero for every shot.
                    # Subtracting the global scene start froze shots 2+ at frame
                    # zero for most or all of their duration.
                    local_frame = "on"
                    shot = motion_shots[index] if index < len(motion_shots) else {}
                    hold_frames = max(0, round(float(shot.get("hold_seconds", 1.0 if index == 0 else 0.35)) * 30))
                    # A camera move should be a deliberate beat, not a tiny drift for the
                    # entire shot.  Clamp the interpolation after move_seconds so the
                    # composition has a stable final hold.
                    shot_duration = max(0.1, end - start)
                    requested_move_seconds = float(shot.get("move_seconds", max(2.0, min(7.0, shot_duration * 0.42))))
                    # Long music-video scenes must not finish their camera move in
                    # the first few seconds and then look frozen. New plans store a
                    # duration ratio; older plans are automatically stretched when
                    # their fixed move occupies less than half of the scene.
                    move_ratio = float(shot.get("move_ratio", 0.72 if requested_move_seconds < shot_duration * 0.5 else requested_move_seconds / shot_duration))
                    duration_aware_seconds = max(requested_move_seconds, shot_duration * max(0.25, min(0.88, move_ratio)))
                    final_hold_frames = min(round(1.0 * 30), max(0, frame_count - hold_frames - 2))
                    moving_frames = max(2, min(frame_count - hold_frames - final_hold_frames, round(duration_aware_seconds * 30)))
                    linear = f"min(max(({local_frame}-{hold_frames})/{moving_frames}\\,0)\\,1)"
                    eased = f"({linear})*({linear})*(3-2*({linear}))"
                    if args.image_motion == "cinematic-drift":
                        zoom_start = float(shot.get("zoom_start", 1.0))
                        zoom_end = float(shot.get("zoom_end", 1.032))
                        x_start = float(shot.get("x_start", 0.50))
                        x_end = float(shot.get("x_end", 0.50))
                        y_start = float(shot.get("y_start", 0.48))
                        y_end = float(shot.get("y_end", 0.48))
                        zoom = f"{zoom_start:.4f}+({zoom_end-zoom_start:.4f})*{eased}"
                        x = f"(iw-iw/zoom)*({x_start:.4f}+({x_end-x_start:.4f})*{eased})"
                        y = f"(ih-ih/zoom)*({y_start:.4f}+({y_end-y_start:.4f})*{eased})"
                        # zoompan's crop origin is integer-valued. At 1080p that turns a
                        # slow move into repeated frames followed by one-pixel jumps. Do
                        # the transform on a 4K surface instead, then downsample once;
                        # one crop step becomes half an output pixel and Lanczos preserves
                        # the continuous eased trajectory without the visible staircase.
                        background_parts.append(
                            f"[{index}:v:0]scale=4224:2376:force_original_aspect_ratio=increase,"
                            f"crop=4224:2376,zoompan=z='{zoom}':x='{x}':y='{y}':d=1:s=3840x2160:fps=30,"
                            f"scale=1920:1080:flags=lanczos,format=yuv420p[scene{index}];"
                        )
                    else:
                        background_parts.append(
                            f"[{index}:v:0]scale=1920:1080:force_original_aspect_ratio=decrease,"
                            f"pad=1920:1080:(ow-iw)/2:(oh-ih)/2:color=#101522,fps=30,format=yuv420p[scene{index}];"
                        )
                current = "scene0"
                for index, (start, _) in enumerate(scenes[1:], 1):
                    output_label = "bgraw" if index == len(scenes) - 1 else f"scene_mix{index}"
                    background_parts.append(
                        f"[{current}][scene{index}]xfade=transition=fade:duration=0.8:offset={max(0, start - 0.4):.3f}[{output_label}];"
                    )
                    current = output_label
                if len(scenes) == 1:
                    background_parts.append("[scene0]null[bgraw];")
                background_filter = "".join(background_parts)
                audio_index = len(scene_images)
            else:
                if args.image_motion == "cinematic-drift":
                    background_filter = (
                        "[0:v:0]scale=4224:2376:force_original_aspect_ratio=increase,crop=4224:2376,"
                        "zoompan=z='1+0.032*(min(max((on-90)/4800\\,0)\\,1))^2*(3-2*min(max((on-90)/4800\\,0)\\,1))':"
                        "x='(iw-iw/zoom)*0.5':y='(ih-ih/zoom)*0.48':d=1:s=3840x2160:fps=30,"
                        "scale=1920:1080:flags=lanczos,format=yuv420p[bgraw];"
                    )
                else:
                    background_filter = (
                        "[0:v:0]scale=1920:1080:force_original_aspect_ratio=decrease,"
                        "pad=1920:1080:(ow-iw)/2:(oh-ih)/2:color=#101522,fps=30[bgraw];"
                    )
                audio_index = 1
            # Procedural full-frame haze was removed system-wide because it
            # lowers image contrast and looks artificial. Atmospheric motion is
            # now supplied only by explicitly selected real smoke video plates.
            atmosphere_filter = "[bgraw]null[bg];"
            smoke_filter = ""
            effect_background_label = "bg"
            if args.smoke_plate:
                smoke_start_index = audio_index + 1
                smoke_parts = []
                for plate_index, _ in enumerate(args.smoke_plate):
                    input_index = smoke_start_index + plate_index
                    smoke_parts.append(
                        f"[{input_index}:v:0]setpts=PTS-STARTPTS,scale=1920:1080:force_original_aspect_ratio=increase,"
                        "crop=1920:1080,format=gray,"
                        "lut=y='if(lt(val,7),0,min(125,(val-7)*0.86))'[smokealpha"
                        f"{plate_index}];"
                        f"color=c=0xf7f9fc:s=1920x1080:r=30:d={total_duration:.3f},format=rgba[smokewhite{plate_index}];"
                        f"[smokewhite{plate_index}][smokealpha{plate_index}]alphamerge[smoke{plate_index}];"
                    )
                current_smoke_bg = "bg"
                for plate_index, _ in enumerate(args.smoke_plate):
                    ranges = []
                    for scene_index, (scene_start, _) in enumerate(scenes):
                        if scene_index % len(args.smoke_plate) != plate_index:
                            continue
                        scene_end = scenes[scene_index + 1][0] if scene_index + 1 < len(scenes) else total_duration
                        ranges.append(f"between(t,{scene_start:.3f},{scene_end:.3f})")
                    enable = "+".join(ranges) if ranges else "0"
                    output_label = f"smokebg{plate_index}"
                    smoke_parts.append(
                        f"[{current_smoke_bg}][smoke{plate_index}]overlay=0:0:shortest=0:eof_action=repeat:"
                        f"enable='{enable}'[{output_label}];"
                    )
                    current_smoke_bg = output_label
                smoke_filter = "".join(smoke_parts)
                effect_background_label = current_smoke_bg
            image_filter = (
                background_filter
                + atmosphere_filter
                + smoke_filter
                + f"[{audio_index}:a:0]{audio_filter},asplit=2[aout][eqin];"
                + visualizer
                + "[visual]split=3[sharp][glowsrc][reflectsrc];"
                "[glowsrc]gblur=sigma=5,colorchannelmixer=aa=0.42[glow];"
                "[reflectsrc]vflip,crop=iw:70:0:0,gblur=sigma=2,colorchannelmixer=aa=0.16[reflection];"
                f"[{effect_background_label}][glow]overlay=(W-w)/2:H-h-300[lit];"
                "[lit][sharp]overlay=(W-w)/2:H-h-300[withvisual];"
                "[withvisual][reflection]overlay=(W-w)/2:H-300[withreflection];"
                + particle_effect
                + final_layer
                + f"{text_filter}[v]"
            )
            image_inputs = [item for image in scene_images for item in ("-loop", "1", "-framerate", "30", "-i", str(image))]
            smoke_inputs = [item for plate in args.smoke_plate for item in ("-stream_loop", "-1", "-i", str(plate))]
            render = [ffmpeg, "-y", *image_inputs, "-i", str(args.audio), *smoke_inputs, "-filter_complex", image_filter, "-map", "[v]", "-map", "[aout]", "-shortest", "-c:v", "libx264", "-crf", "18", "-preset", "medium", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "320k", str(output)]
        elif contains_video(ffprobe, args.video):
            if args.audio:
                render = [ffmpeg, "-y", "-i", str(args.video), "-i", str(args.audio), "-vf", text_filter, "-map", "0:v:0", "-map", "1:a:0", "-af", audio_filter, "-shortest", "-c:v", "libx264", "-crf", "18", "-preset", "medium", "-c:a", "aac", "-b:a", "320k", str(output)]
            else:
                render = [ffmpeg, "-y", "-i", str(args.video), "-vf", text_filter, "-af", audio_filter, "-c:v", "libx264", "-crf", "18", "-preset", "medium", "-c:a", "aac", "-b:a", "320k", str(output)]
        elif contains_cover_art(ffprobe, args.video):
            cover_filter = (
                "[0:v:0]scale=1920:1080:force_original_aspect_ratio=decrease,"
                "pad=1920:1080:(ow-iw)/2:(oh-ih)/2:color=#101522,"
                f"loop=loop=-1:size=1:start=0,fps=30,{text_filter}[v]"
            )
            render = [ffmpeg, "-y", "-i", str(args.video), "-filter_complex", cover_filter, "-map", "[v]", "-map", "0:a:0", "-af", audio_filter, "-shortest", "-c:v", "libx264", "-crf", "18", "-preset", "medium", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "320k", str(output)]
        else:
            render = [ffmpeg, "-y", "-f", "lavfi", "-i", "color=c=#101522:s=1920x1080:r=30", "-i", str(args.video), "-vf", text_filter, "-af", audio_filter, "-shortest", "-c:v", "libx264", "-crf", "18", "-preset", "medium", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "320k", str(output)]
        run(render)
        print(f"Created lyric video: {output}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        raise SystemExit(1)
