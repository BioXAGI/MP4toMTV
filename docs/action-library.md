# Local MV action library

Open http://127.0.0.1:3002/actions or **Action library** from the guided homepage.
The existing bridge on 8788 supplies metadata. No additional service or AI API is used.

The configured TrueBones Dance572 v2 batch contains 566 compatible source motions
and 1,132 male/female compact actions. The three unsupported sources are excluded.
Dance labels are inferred from filenames; unrecognized names stay Unclassified.
Every action remains unreviewed. Numerical conversion is not visual approval.
No action-specific previews were present at integration time; general validation
images are deliberately not attached to unrelated actions. If an exact action ID
gets a same-basename MP4/WebM/PNG/JPG in its target directory, it is discoverable
as its preview. No preview rendering is triggered by browsing.

Choose an action, then explicitly choose an existing MV project and shot. Saving
writes `work/action-library/shot-references/<folder-hash>.json`, preserving earlier
assignments in history. The binding pins action/source/template/record hashes,
profile, target, QA flags, plan revision and plan hash. It is a motion reference
only, not identity, costume, location, pose or production approval. It is displayed
in the shot review panel. A changed shot plan makes the old reference stale.
This first integration does not feed a motion automatically into rendering.
Paused projects cannot receive assignments. Existing character/image approvals
and plan files are not rewritten when assigning an action.

**Open selected action in Blender** creates one new editable scene through the
existing pinned `load_action.py`, with factory startup and auto-execution disabled.
Output is under `work/action-library/opened-scenes/`; originals are preserved.
The API accepts only catalog action IDs and a request ID, never commands or paths.
Action, template, record and loader hashes are checked before launch. Repeated
requests reuse their receipt. Only one pending loader may run; no conversion batch,
GPU render, ComfyUI request or model unload is performed.

Launch receipts live under `work/action-library/launches/`. After an interrupted
queued/building/opening operation, inspect its receipt/log and actual Blender
process before manually recovering it. Pending operations are never blindly
retried after a bridge restart. Opened means the process was launched, not visual
QA completion. The browser uses one launch request per selected action per page
session; reload intentionally for a fresh editable copy after the first finishes.

Validation:
```
python -m pytest -q test_action_library.py test_guided_creative.py test_guided_plan_import.py -p no:cacheprovider
```
Blender subprocesses are mocked in tests. Actual user-triggered Blender motion
inspection is still required. All actions lack horizontal foot locking; contact,
sliding, wrist steps, elbow changes, intersections and loop seams need review.
