# Durable local ComfyUI jobs

`durable_jobs.py` is an opt-in CLI beside the existing UI and render scripts. It
uses SQLite and a normal Python worker, with no chat, paid service, new package,
or AI coordinator required. Existing batches are never imported, resumed,
cancelled, or modified. No production worker was launched during implementation.

## Safety boundary

Use **one** canonical `work/durable-jobs.sqlite3` for this project. A project-wide
OS lock serializes worker ticks, while a persisted, non-expiring GPU lease holds
ownership until ComfyUI confirms a terminal result. Foreign queue entries prevent
new submissions. Uncertain POST results or disappeared history retain the lease
and stop new GPU work. An empty queue alone does not release ownership.

This is a cooperative lease, not a GPU driver lock. Old runners, other projects,
and manual Comfy clients do not honor it. Obtain the existing production GPU
handoff before launching with `--enable-submit`. Do not run competing submitters.
The old Sorry continuation batch and Biyue review holds were not adopted.

## Prepare an approved manifest

Use a unique song ID for each approved revision, e.g. `my-song-v1`. IDs allow
letters, numbers, underscores and hyphens. Supply a flattened Comfy API graph, not
a frontend workflow. No graph editing, prompt enhancement, identity substitution,
or costume substitution is performed. All file paths resolve relative to MP4MTV.

```json
{
  "id": "my-song-v1",
  "approval": {"version": "1", "reviewer": "Human name"},
  "audio": {"path": "input/song/selected.wav", "sha256": "ACTUAL_SHA256"},
  "captions": {"path": "input/song/approved.ass", "sha256": "ACTUAL_SHA256"},
  "width": 1920, "height": 1080, "fps": 24,
  "shots": [{
    "id": "shot-01-v1",
    "approval": {"version": "1", "reviewer": "Human name"},
    "workflow_version": "approved-api-v1",
    "workflow": {"REPLACE": {"class_type": "REPLACE_WITH_REAL_API_GRAPH", "inputs": {}}},
    "output_node": "REPLACE",
    "duration": 8.0,
    "trim_start": 0,
    "inputs": [{"path": "input/song/approved-frame.png", "sha256": "ACTUAL_SHA256", "comfy_name": "approved-frame.png"}],
    "kg_refs": [{"registry": "character-registry", "id": "approved-character-id", "version": "approved-version", "path": "character-registry/evidence/approval-32-v1.json", "sha256": "ACTUAL_SHA256"}]
  }]
}
```

This is a schema illustration, not a runnable generation job. Set actual SHA-256
values with `Get-FileHash -Algorithm SHA256 <path>`. Each KG reference pins a
registry evidence file plus explicit entity ID/version. Add scene-registry and
costume-registry references to each applicable shot. Registry files remain
unchanged. The worker checks file hashes, but the human input approval must verify
that each ID/version denotes the intended approved identity/outfit and that the
graph actually uses those references. Optional references are not inferred.

Stage image inputs in ComfyUI ahead of approval (existing upload workflows can be
used). Every LoadImage/LoadImageMask needs a matching `comfy_name`; the worker
compares the server input bytes against the pinned local hash before submitting.
Other external files/custom-node inputs must also be listed under `inputs` and
reviewed. This minimal connector does not automatically upload or rewrite graphs.

Captions must be an already approved timed SRT/ASS file. Existing `lyric_sync.py`
can prepare them separately. No Whisper pass is automatically treated as human
approval. Durations describe the selected shot after `trim_start`; generated
clips must match `duration + trim_start` within technical tolerance. Sum of shot
durations must match the full selected song within 0.15 seconds. Continuation
first-frame removal can be specified using `trim_start = 1 / fps`.

## Commands (PowerShell, from MP4MTV)

```powershell
python .\durable_jobs.py add .\approved-manifest.json
python .\durable_jobs.py status
# Reconcile persisted prompt IDs/tokens, collect outputs and assemble approved media;
# no GPU submissions:
python .\durable_jobs.py recover
# Independent foreground worker; polling and assembly only:
python .\durable_jobs.py run
# Only after the production GPU handoff, enable approved new submissions:
python .\durable_jobs.py run --enable-submit
```

For a worker independent of the chat/terminal, launch this explicitly after the
handoff (no scheduled task is installed automatically):

```powershell
Start-Process -FilePath 'C:\Python314\python.exe' -ArgumentList @('durable_jobs.py','run','--enable-submit') -WorkingDirectory 'C:\Users\difen\MP4MTV' -WindowStyle Hidden -RedirectStandardOutput 'work\durable-worker.log' -RedirectStandardError 'work\durable-worker-error.log'
```

After a restart, run `recover`, inspect `status`, then relaunch the same worker.
Recovery uses persisted intent tokens in Comfy queue/history even when the POST
acknowledgement was lost. WebSocket progress is advisory; queue/history decides
completion. Read failures back off and stop after three consecutive failures.
Progress is sampled with short WebSocket connections, not a complete event log.

Generated outputs enter `visual_hold` only after decode, duration, black-frame and
freeze checks pass. Inspect identity, anatomy, outfit and continuation seams,
then approve the exact output hash shown by `status`:

```powershell
python .\durable_jobs.py approve-media my-song-v1 shot-01-v1 --reviewer 'Human name' --sha256 ACTUAL_OUTPUT_HASH --identity-anatomy-costume-seam-reviewed
```

All shot approvals trigger assembly on the next worker tick or `recover`.
Assemblies land in `finished/<song-id>/master.mp4`, accompanied by approved
captions and `durable-receipt.json` containing input versions, hashes, prompt IDs,
QA and review events. Audio is the full chosen song encoded as 320 kbps AAC;
original audio/video/captions are preserved. Clips are CPU-encoded to a common
size/FPS with aspect-preserving letterboxing and burned captions. No looping,
frozen padding, audio loudness processing or automatic publishing is performed.
Inspect final presentation quality separately; technical validation cannot certify
caption aesthetics, semantic alignment, anatomy or seamless motion.

## Holds, retries and backups

* `uncertain`: do not retry, clear the lease, delete the database, or submit through
  an alternate runner. Restore matching server history if available and recover.
  There is deliberately no automatic lease expiry or force-retry command.
* `failed`/`rejected`: explicit terminal failure allows a human-requested retry,
  capped at two total GPU submission attempts. Changed inputs require a new song
  version, not mutation of the approved record.
* `collection_hold`: fix local/network download errors, then retry collection;
  this never sends another GPU prompt.
* `technical_hold`/`input_hold`: correct the cause and register a newly approved
  version. There is no automatic black/freeze override.
* `assembly_hold`: fix the recorded local cause and use `retry-assembly`; existing
  output directories are always preserved.

```powershell
python .\durable_jobs.py retry my-song-v1 shot-01-v1 --reviewer 'Human name'
python .\durable_jobs.py retry-assembly my-song-v1 --reviewer 'Human name'
```

SQLite WAL + FULL synchronous transactions persist intents, state and events.
Schema version 1 is additive in a new database; unknown schemas are rejected.
Any pre-existing empty database is backed up before schema initialization. No
legacy project data is migrated. For an operational backup use SQLite's backup
API (do not copy only the .sqlite3 file while WAL writes are active):

```powershell
python -c "import sqlite3; a=sqlite3.connect('work/durable-jobs.sqlite3'); b=sqlite3.connect('work/durable-jobs-backup.sqlite3'); a.backup(b); b.close(); a.close()"
```

Use a fresh backup filename each time. Never restore an older database over newer
submission records while jobs could exist on the server. Rollback of this retrofit
is removing the four new modules/tests and reverting the README/docs addition;
keep the database and media as recovery evidence. Existing web bridge and runners
were not edited or restarted.

## Validation

```powershell
python -m pytest -q test_durable_jobs.py test_create_mtv.py test_lyric_sync_validation.py -p no:cacheprovider
```

Tests use mocks, a local mock WebSocket, SQLite restart fixtures, and tiny FFmpeg
CPU clips. No GPU generation is needed. FFmpeg/FFprobe are discovered through the
existing `lyric_sync.find_executable` helper. Strict black/freeze detectors can
hold intentional artistic darkness or stillness; human review does not silently
bypass those holds. No model/seed determinism or server-side idempotency is assumed.

## Approval ledger and adversarial checks

`approve-media` is the only supported path into media approval. The operator must
supply the exact SHA-256 reported by `status`, a nonempty reviewer name, and
`--identity-anatomy-costume-seam-reviewed` after actual inspection. The command
rechecks input/workflow hashes, reruns technical QA, then rechecks the output hash
and row state inside a transaction. It writes both `media_approved` and a
`visual_approval` event atomically. Each event records UTC epoch time, reviewer,
output SHA-256, shot/workflow manifest hash, song manifest hash, Comfy prompt ID,
submission token, and all four visual checks. The final receipt includes these
events. Merely setting a state flag cannot satisfy assembly's ledger check.

Assembly rejects missing/stale approval events, changed workflow snapshots,
changed output bytes, and changed audio/caption/KG inputs. A new approved input
revision requires a new song ID. Windows case-folded song/shot collisions,
reserved device names, path traversal, and managed-directory escapes are rejected.
Existing final directories are preserved; only a matching validated durable
receipt can complete crash recovery.

The claim transaction rechecks the selected row and attempt count after taking
the SQLite write lock. A stale claimant cannot resubmit after another worker's
fast validation rejection. Lease release matches its exact token. A missing lease
row does not permit new submissions when an active/uncertain shot still exists;
an orphan lease is held conservatively, with no time-based expiry. Queue/history
reconciliation also checks the server's stored graph and token against the
approved intent, and never releases a prompt still visible in the queue.

The test suite exercises the actual `run --once` entry point with a mocked Comfy
connector and real CPU FFmpeg files: after hash-bound visual approval it assembles
and validates `finished/<song>/master.mp4` automatically. No GPU job is involved.
These checks detect accidental changes and unsupported state edits; SQLite is
not a cryptographically signed approval service and cannot defend against someone
intentionally rewriting the database and its entire audit history. External
processes can still edit staged Comfy inputs after preflight or submit GPU work
outside this cooperative worker. Keep those inputs stable and coordinate GPU use.
