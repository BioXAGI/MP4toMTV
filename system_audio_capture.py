"""Record the default Windows playback device through WASAPI loopback."""
from __future__ import annotations

import argparse
import json
import time
import wave
from pathlib import Path

import numpy as np
import soundcard as sc


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True)
    parser.add_argument("--stop-file", required=True)
    parser.add_argument("--ready-file", required=True)
    parser.add_argument("--sample-rate", type=int, default=48_000)
    args = parser.parse_args()

    output = Path(args.output)
    stop_file = Path(args.stop_file)
    ready_file = Path(args.ready_file)
    output.parent.mkdir(parents=True, exist_ok=True)
    speaker = sc.default_speaker()
    if speaker is None:
        raise RuntimeError("Windows has no default playback device.")
    loopback = sc.get_microphone(speaker.id, include_loopback=True)
    if loopback is None:
        raise RuntimeError(f"Windows loopback capture is unavailable for {speaker.name}.")

    frames_written = 0
    with wave.open(str(output), "wb") as wav:
        wav.setnchannels(2)
        wav.setsampwidth(4)  # lossless signed PCM32 capture before FFmpeg PCM24 output
        wav.setframerate(args.sample_rate)
        with loopback.recorder(samplerate=args.sample_rate, channels=2, blocksize=4096) as recorder:
            ready_file.write_text(json.dumps({
                "ready": True,
                "device": speaker.name,
                "sample_rate": args.sample_rate,
                "channels": 2,
            }, ensure_ascii=False), encoding="utf-8")
            while not stop_file.exists():
                block = recorder.record(numframes=4096)
                pcm32 = (np.clip(block, -1.0, 1.0) * 2_147_483_647).astype("<i4")
                wav.writeframesraw(pcm32.tobytes())
                frames_written += len(pcm32)

    ready_file.write_text(json.dumps({
        "ready": False,
        "completed": True,
        "device": speaker.name,
        "sample_rate": args.sample_rate,
        "channels": 2,
        "frames": frames_written,
        "duration_seconds": round(frames_written / args.sample_rate, 3),
        "finished_at": time.time(),
    }, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
