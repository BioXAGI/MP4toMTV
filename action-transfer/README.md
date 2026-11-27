# Local action transfer

Latest status: Reference image detail now defaults to Max and reaches the actual H3 graph. Three reference-selection/request bugs are fixed. The newest run received the correct selected image but failed appearance transfer visually. No new GPU render was submitted. See `max-review/REPORT.md` for evidence and limitations.

Open **http://127.0.0.1:8795**. If it is not running, double-click `start_action_transfer.bat` in the MP4MTV folder. Start the existing ComfyUI Desktop backend on port 8000 separately. No downloads or new packages are required on this machine.

1. Upload or paste an absolute local path to a motion video and an appearance image. Click the corresponding Load button for paths.
2. Inspect the previews. Choose the segment start and short duration.
3. Choose Real human for body/head/gaze/expression instructions, or Mannequin for body/head only. Advanced settings contain the editable prompt, reference image detail (Max by default), steps and seed.
4. Click Run action transfer. Refreshing reconnects to persisted job state. When complete, play or download the result.

Defaults: H3 Ref2VA INT8 ConvRot, official Qwen encoder, H3 video VAE, 512×288, 24 fps, 124 frames (5.1667 s), 20 steps, seed 42. Motion is aspect-fitted with black padding and square pixels. It is not stretched, cropped, slowed, looped or padded in time. Appearance images retain their aspect ratio. Output is silent.

Outputs and records: `C:\Users\difen\MP4MTV\work\action-transfer\jobs\<job-id>\`. Each submitted job stores its exact graph, submission intent, reference copies/hashes and parameters. Completed jobs also contain `result.mp4`, `history.json` and `output-check.json`. Imported references are under `work\action-transfer\assets`.

The graph is copied from `C:\Users\difen\Documents\Codex\2026-10-09\task\two-dance-sources-v1\realvideo-expression-v2\workflow-api.json`. The page changes reference names, prompt, short duration, seed, steps, reference image detail and unique output prefix; it keeps the validated graph architecture.

The independent Python service reuses MP4MTV's `durable_ws.observe` reader and existing Python/FFmpeg packages. It does not import the MV production scheduler or require the existing UI/bridge to restart. Existing ports 3002/8788 and the unrelated service on 8790 are left alone. The new service binds exclusively to 127.0.0.1:8795.

## Safety and recovery

- One active action-transfer job at a time, with durable request IDs and no automatic resubmission after an ambiguous network response.
- State survives browser refresh and service restart. ComfyUI history and queue reconcile the exact prompt ID/client ID.
- Cancel uses only the installed atomic `POST /api/jobs/{job_id}/cancel` route. There is no global interrupt or queue-clear fallback. An unresolved submission cannot be cancelled until its exact ID is recovered.
- If ComfyUI loses both queue and history for a submitted job, the record remains in recovery and blocks new submissions. Inspect the exact job manually; the service deliberately does not guess that it is safe to resubmit.
- Local Host/Origin checks and a page token protect mutations. Only registered preview IDs and completed result IDs are served. No arbitrary file-serving endpoint, network paths, shell interpolation or credentials are used.
- Upload limit 300 MB. Supported images: PNG/JPG/WebP up to 40 MP; videos: MP4/MOV/MKV/WebM, 2–600 seconds, up to 4K. Large video imports may take time to decode a browser preview.

## Verification and limits

Run `python -m unittest test_action_transfer.py -v` from MP4MTV. Tests mock ComfyUI and do not queue generation. They cover validation, graph preservation, duplicates, disconnection, recovery, cancellation scope, error text, output provenance, full output decode, HTTP origins and playback byte ranges.

HTTP QA validated both known reference files, image upload, preview range responses, invalid paths/URLs/file types and segment bounds. See `http-qa.json`. JavaScript passed `node --check`.

One real smoke render was submitted through the page’s own import/run endpoints with the exact default prompt/settings. Job `6a4c701dfce44922bd7cfb35cdf933db`, ComfyUI prompt `296c6b44-bf57-4953-88cf-bd4188226e03`: 225.747 seconds of ComfyUI execution, 230.96 seconds including import/preparation/polling; 512×288, 124 frames, 24 fps, 5.166667 seconds. Full output decoding and download hash passed. Repeated identical requests before and after completion returned the same job. See `real-smoke.json` and `output-contact-sheet.jpg`.

**Visual result failed appearance transfer:** the source dancer, clothing and scene remain instead of the Diaochan target. Do not treat successful inference or technical validation as identity/motion approval. No second render was made. The concrete prompt from the earlier validated Diaochan workflow is saved as `validated-diaochan-prompt.txt` for comparison; it is specific to that reference and is not a universal prompt. A retry needs separate authorization under this task’s one-smoke-test limit.

The in-app browser became available later. Browser checks verified input previews, invalid-path errors, refresh reconnection, disabled Run while active, invalid-segment repeated Run without creating another job, mode prompts/defaults, result loading and playback reaching the end without errors. A separate temporary instance verified the disconnected ComfyUI state without stopping the real backend. Screenshot capture consistently failed in the supported browser API, so no UI screenshot is claimed.

The real run exposed a progress-display bug: current ComfyUI `progress_state` messages were ignored. The parser now handles these snapshots and clears progress on node transitions; two regression tests cover the fix. The corrected numeric sampling display was not observed on this real run, which had completed by deployment. There are 21 passing backend tests plus static frontend tests. No second render was made for the fix.

Expression/gaze behavior is prompt conditioning, not guaranteed tracking. Inspect framing manually: matching aspect ratios do not establish matching subject scale. Small/blurred/hidden faces limit expression detail. Shorter duration choices are below H3's reported trained range. Review the actual output before relying on identity or motion fidelity.


## Follow-up diagnosis

Read `diagnosis/DIAGNOSIS.md` for the executed-graph and media comparison. ComfyUI decoded identical RGB image content and all 124 motion frames in both runs; only prompt text materially changed. A final square-pixel metadata bug was fixed and tested, but it does not explain the appearance failure. The generic default is not validated for core appearance transfer. The next proposed check is the exact successful baseline prompt through this UI, after separate authorization; no second GPU render has been submitted.


## Martial Arts (independent mode)

Open http://127.0.0.1:8795/martial for first-frame image + action-prompt generation with FL2VA. This does not transfer motion from a video. Wushu v5 and KungFu 4500 have separate presets. The selected adapter is currently missing, so Run is disabled. No weights were downloaded or render started. See martial-review/REPORT.md for exact publisher URLs, sizes, compatibility, tests and the proposed one-clip pilot. Transfer drafts and existing jobs remain preserved.


Wushu v5 is now installed and hash-verified. One authorized pilot completed: job c1f9e04448644923b7996824f7483aa7 (~110s). Technical pass, partial action adherence (open-palm strike instead of closed-fist punch); see wushu-pilot/REPORT.md and Library preview. KungFu remains missing. No second pilot was run.


Native generation resolution is available on /martial: 512 x 288 (default), 1024 x 576, and 1280 x 736. This changes the actual FL2VA generation canvas. HD GPU execution remains untested; see native-hd-review/REPORT.md for 36 passing backend tests, frontend/browser QA, and preserved-job evidence.

Walking is available at http://127.0.0.1:8795/walking (top navigation on Transfer/Martial). Independent blank-reference draft, Wan2.2 A14B H/L plus The Walk adapters. Defaults512x512,81frames16fps,20steps,seed42,strength0.7; no seamless-loop guarantee. No Walking GPU render performed. See walking-review/REPORT.md for45backend tests and frontend/browser verification.
