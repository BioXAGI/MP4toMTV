import argparse
import json
import time
import urllib.parse
import urllib.request
from pathlib import Path


def request_json(url: str, payload: bytes | None = None, content_type: str = "application/json") -> dict:
    request = urllib.request.Request(url, data=payload, method="POST" if payload is not None else "GET")
    if payload is not None:
        request.add_header("Content-Type", content_type)
        request.add_header("Content-Length", str(len(payload)))
    with urllib.request.urlopen(request, timeout=120) as response:
        return json.loads(response.read().decode("utf-8"))


def main() -> None:
    parser = argparse.ArgumentParser(description="Send a local video to the MP4MTV Video Learning backend in safe chunks.")
    parser.add_argument("video")
    parser.add_argument("--title", default="")
    parser.add_argument("--mode", default="tutorial", choices=["auto", "tutorial", "dance", "performance", "narrative"])
    parser.add_argument("--frames", type=int, default=18)
    parser.add_argument("--bridge", default="http://127.0.0.1:8788")
    args = parser.parse_args()
    video = Path(args.video).resolve()
    if not video.is_file():
        raise SystemExit(f"Video not found: {video}")
    metadata = json.dumps({"filename": video.name, "title": args.title or video.stem, "frame_count": args.frames, "analysis_mode": args.mode, "total_size": video.stat().st_size}).encode("utf-8")
    initialized = request_json(f"{args.bridge}/video-learning-upload-init", metadata)
    upload_id = initialized["upload_id"]
    chunk_size = 8 * 1024 * 1024
    uploaded = 0
    index = 0
    with video.open("rb") as source:
        while True:
            chunk = source.read(chunk_size)
            if not chunk:
                break
            query = urllib.parse.urlencode({"id": upload_id, "index": index})
            request_json(f"{args.bridge}/video-learning-upload-chunk?{query}", chunk, "application/octet-stream")
            uploaded += len(chunk)
            index += 1
            print(json.dumps({"stage": "upload", "chunks": index, "percent": round(uploaded / video.stat().st_size * 100, 1)}), flush=True)
    completed = request_json(f"{args.bridge}/video-learning-upload-complete", json.dumps({"upload_id": upload_id}).encode("utf-8"))
    job = completed["job"]
    print(json.dumps({"stage": "queued", "job": job, "size": completed.get("size")}), flush=True)
    while True:
        state = request_json(f"{args.bridge}/video-learning-status?{urllib.parse.urlencode({'job': job})}")
        print(json.dumps({key: state.get(key) for key in ("status", "progress", "message", "error")}, ensure_ascii=False), flush=True)
        if state.get("status") == "completed":
            result = state.get("result") or {}
            print(json.dumps({"stage": "completed", "id": result.get("id"), "title": result.get("title"), "frames": result.get("frame_count"), "duration": result.get("duration")}, ensure_ascii=False), flush=True)
            return
        if state.get("status") in {"failed", "missing"}:
            raise SystemExit(state.get("error") or "Video learning failed.")
        time.sleep(2)


if __name__ == "__main__":
    main()
