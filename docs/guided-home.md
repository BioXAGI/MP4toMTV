# Guided homepage

The default homepage now offers a local flow: select an `input/` song folder and recording/lyrics,
generate and review a shot plan, generate and select reviewed images, then
choose still-image or native-video mode and explicitly review/start.
The full previous professional workspace remains available. Once opened, it stays
mounted when hidden, so switching views preserves its unsaved component state.
Existing local-storage settings and project files are not rewritten.

## What actually works

* Folder discovery lists recordings, lyric text, images and timed captions.
  Multiple recordings remain unselected until the user chooses one. Existing
  audio locks/settings are surfaced as notices and preserved.
* Still mode uses one explicitly selected approved image or the complete reviewed
  shot-image sequence and an existing style,
  with the selected recording and **reviewed SRT**. It launches the existing
  `lyric_sync.py` renderer with `--reuse-subtitles --preserve-audio`; no Whisper,
  paid API or GPU generation is required. Untimed lyrics alone cannot start it.
* The renderer checks decode/duration/black output and audio. Freeze detection is
  recorded but intentionally not a failure for this still-image mode. Results
  stop at final visual review. Approval is hash-bound and copies the validated
  result to `finished/<song title>/still-<input-fingerprint>/`, preserving originals.
* Native mode requires `approved-manifest.json` or `*.durable.json` in the selected
  folder. Its character, outfit, style, workflow and input versions remain locked.
  The selected recording must match the approved plan's hash. No plan is invented
  and no existing production batch is imported.
* Native starts are disabled unless the bridge is launched with
  `MP4MTV_GUIDED_GPU_ENABLED=1` **after a coordinated GPU handoff**. Queue occupancy
  blocks starts. The durable lease remains cooperative with legacy runners.
* Resume on an already registered native job can reconcile/download/assemble with
  GPU starts disabled. It does not bypass visual holds or uncertainty handling.
  When enabled, native submission is scoped to the requested song ID.
* Repeated identical starts return one persisted job. Review holds, saved progress,
  previews with byte-range seeking, safe resume, and open-finished-folder actions
  are backed by the local bridge. Native visual approvals use the existing durable
  approval ledger. Still approvals store exact input and output hashes plus review
  events. Crash recovery recognizes matching completed-publication receipts.

## Activation and isolated preview

The real-data homepage is active at `http://127.0.0.1:3002/`, using the bridge on 8788. Activation followed an empty ComfyUI queue, no bridge active renders, and no production render/FFmpeg workers. Only the frontend and bridge were restarted. ComfyUI was not restarted. Native GPU starts are disabled (`MP4MTV_GUIDED_GPU_ENABLED=0`), and the explicit Biyue stop remains in force.

The separate `http://127.0.0.1:3003/` preview uses synthetic fixtures through bridge 8790. It is not the production entry point. Its professional links still target existing production services; use those for inspection only.

At a future safe restart, use the existing commands:

```powershell
# From MP4MTV:
$env:MP4MTV_GUIDED_GPU_ENABLED='0'
python -X utf8 web_bridge.py
# In a separate terminal, from MP4MTV/web-ui:
npm run build
npm run start -- --port 3002
```

Do not restart the bridge while legacy jobs are active. Leave GPU starts disabled until explicitly authorized; an idle queue does not release the Biyue user stop. No startup task or new package was installed.
`MP4MTV_BRIDGE_URL` selects the proxy target at frontend build time; its default
remains `http://127.0.0.1:8788`. `MP4MTV_GUIDED_ROOT` is an isolation override for
fixtures, not a production folder migration.

Backups of pre-edit files are under `task-2/guided-backups`. Reverting those files
and removing the new guided component/module/docs restores the old entry flow.
Keep any generated job records and media as recovery evidence.

## Checks and limits

Backend suite:

```powershell
python -m pytest -q test_guided_flow.py test_durable_jobs.py test_create_mtv.py test_lyric_sync_validation.py -p no:cacheprovider
```

Browser tests used the user's available Codex in-app browser, with real UI actions:
folder selection, ambiguous audio, both modes, missing captions, a mocked missing
dependency, double-click start, cancel/back, progress, preview, visual hold,
approval of a synthetic CPU video, open-finished action, native read-only resume,
connection failure/recovery, and returning from the professional interface.
The CPU video was 1920×1080, one second, with audio and captions, and used exactly
one render attempt despite a double-click. Native generation was not run.

The upstream panel reuses the existing professional storyboard builder and OpenAI
transport. Provider/model configuration is shown before separate plan and image
batch confirmations. Planning sends selected lyric text and reference descriptions;
image generation sends approved prompts and selected reference pixels. The song
recording stays local. Existing API credentials are required; API charges can apply.
A read-only model-list check succeeded, but no paid generation was run in testing.
MiniMax H3 configuration and the professional workspace remain unchanged.

Plans, requests, revisions, input hashes, provider receipts, image candidates and
reviewer approvals persist in `work/guided-creative/`. Generated/local candidate
copies live under the selected folder's `guided-assets/`. Editing a plan invalidates
its image selections and downstream render approval; original assets and revision
history remain. The worker runs independently of the browser/chat. Reopen the same
folder to recover its state. Explicit Resume only retries known rejected requests
(up to two attempts); interrupted/uncertain provider submissions remain held and
must be resolved from provider evidence, never blindly repeated. Successful images
are skipped when explicitly retrying a partial batch.

Character, scene, pose and costume references pin registry IDs and content hashes.
Only approved character/outfit references are selectable. Registry approval or file
changes block continuation. Each shot chooses references from the approved pool;
image identity, anatomy, outfit and continuity still require human review.
Timings initially use equal intervals from probed song duration and are explicitly
**estimated, not lyric-aligned**. Review/edit them, and supply reviewed timed captions.
Native video still requires a separately approved workflow manifest; this panel does
not invent a native workflow or release GPU holds.

Folder selection covers `input/` folders and nested subfolders. The pasted-path
field accepts absolute or relative paths within `input/`; external roots and parent
traversal are rejected. Assets are discovered only in that exact folder.
Full-project TypeScript checking still reports pre-existing errors in the large
professional page; the guided component has a separate clean strict type check.
The isolated Vite production build succeeds.

## Explicit production stop

The user stopped Diaochan/Biyue generation for review at 16:26 UTC. `guided-production-holds.json` records that stop using English and Chinese aliases. Guided start, resume and worker entry/loop reject these projects even if the GPU is idle or GPU starts are enabled. Their media remains available for review. Do not remove the hold without explicit user authorization. This guard does not operate or cancel the separate legacy production worker; its owner is applying the production pause.

Final activation checks: 60 CPU/mock backend tests passed; final isolated and real-data builds passed; focused strict typing and lint passed. Read-only browser smoke checks verified 98 real folders, actual Sorry audio/lyrics/images/SRT discovery, Biyue stop visibility, and professional navigation. Full-project typing retains nine existing errors in the unchanged professional implementation. No production render or approval was performed.

Nested-folder regression fix: recursive discovery and pasted Unicode paths now resolve to one canonical input-relative ID. Assets are discovered only in that exact folder, with specific missing-audio/image/lyrics/captions notices. Parent and sibling assets are never silently paired. The reported `input/锦马超/full-song-20261007` contains lyrics and draft/workflow metadata but no audio, image or timed captions. 64 CPU/mock tests, focused typing/lint and production build passed; activated on port3002 and verified through the browser without rendering.

## Upstream integration validation (2026-10-08)

84 CPU/mock backend tests passed, including provider transport mocks, duplicate
requests, restart intent reconciliation, bounded partial retries, reference changes,
review holds and downstream invalidation. The browser completed a two-shot mock
plan, edited it to revision 2, approved two mock images, rendered once on CPU and
held for final review before publishing the synthetic result under
`finished/Guided Demo/`. The output passed full decode/duration/black checks:
1920x1080, 2 seconds, with audio and captions. No real provider generation ran.

```powershell
python -m pytest -q test_guided_creative.py test_audio_storage.py test_guided_flow.py test_durable_jobs.py test_create_mtv.py test_lyric_sync_validation.py -p no:cacheprovider
```
