#!/usr/bin/env python3
"""Create one MP4MTV project entirely from the command line.

The command uses the same input folder, locked audio, scene order, motion plan,
caption renderer, and output folder as the Web UI.  When a fresh alignment is
required, the first pass deliberately writes a reviewable SRT and exits; this
wrapper verifies that the SRT was freshly produced and immediately launches the
second render pass unless --review-only was requested.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent


def run_batch(title: str, extra: list[str]) -> int:
    command = [sys.executable, str(ROOT / "batch_sync.py"), "--title", title, *extra]
    print("+", subprocess.list2cmdline(command), flush=True)
    return subprocess.run(command, cwd=ROOT).returncode


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("title", help="Exact project-folder name inside input/")
    parser.add_argument(
        "--review-only",
        action="store_true",
        help="Create/update the timed SRT, but stop before video encoding",
    )
    parser.add_argument(
        "--reuse-subtitles",
        action="store_true",
        help="Skip Whisper and render from the existing finished SRT",
    )
    parser.add_argument(
        "--preserve-audio",
        action="store_true",
        help="Preserve source loudness and dynamics",
    )
    parser.add_argument(
        "--no-subtitles",
        action="store_true",
        help="Render without lyric captions or Whisper alignment",
    )
    args = parser.parse_args()

    project = ROOT / "input" / args.title
    if not project.is_dir():
        parser.error(f"project folder not found: {project}")

    common: list[str] = []
    if args.preserve_audio:
        common.append("--preserve-audio")
    if args.no_subtitles:
        common.append("--no-subtitles")

    if args.reuse_subtitles or args.no_subtitles:
        if args.reuse_subtitles:
            common.append("--reuse-subtitles")
        return run_batch(args.title, common)

    review_srt = ROOT / "finished" / f"{args.title}-with-lyrics.srt"
    previous_mtime = review_srt.stat().st_mtime_ns if review_srt.exists() else None
    first_result = run_batch(args.title, common)
    current_mtime = review_srt.stat().st_mtime_ns if review_srt.exists() else None
    fresh_review = current_mtime is not None and current_mtime != previous_mtime

    if args.review_only:
        if fresh_review:
            print(f"Review SRT created: {review_srt}")
            return 0
        return first_result

    if first_result == 0:
        return 0
    if not fresh_review:
        print("ERROR: the alignment pass failed without producing a fresh review SRT.", file=sys.stderr)
        return first_result

    print(f"Fresh timed SRT created: {review_srt}")
    print("Continuing automatically with the reviewed-subtitle render pass.")
    return run_batch(args.title, [*common, "--reuse-subtitles"])


if __name__ == "__main__":
    raise SystemExit(main())
