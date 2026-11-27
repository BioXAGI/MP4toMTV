# Local one-click MTV

Open **http://127.0.0.1:8795/mtv** after starting the existing `start_action_transfer.bat` launcher. The unified Studio navigation includes 一键 MTV. ComfyUI must already run locally on port 8000. Nothing downloads or starts ComfyUI automatically.

1. Put the selected recording and UTF-8 lyrics in the same `input/<song-name>/` folder. Choose the exact audio and TXT/SRT/LRC file; optional English TXT has one line per lyric cue.
2. Select approved KG references and inspect previews. Each shot supports 1–3 references with Qwen, exactly two with Klein. A character reference includes its approved outfit. Independent costume references must already have matching production approval. No KG approval is created by this page.
3. Generate the timing scaffold, inspect/edit each shot's image and video prompts, references and first-frame checkbox. The scaffold divides the recording into short consecutive shots; it is not semantic story generation or beat detection. Multiple references require a generated composite first frame; a single already composed image can be reused directly. Prompt wording is not secretly rewritten; existing Director trims boundary whitespace.
4. Click 一键生产此计划. The saved snapshot drives caption preparation, optional first-frame generation, one H3 job per shot, technical checks, trimming/concatenation, source-song soundtrack and burned captions. Identical starts return the same production. Changing the draft creates a new version, never mutates the running job.
5. Preview/download the result. Files are under `finished/<song-name>/mtv-<production-id>/master.mp4`, with `captions.ass` and `production.json`. Durable state, child requests, per-shot progress, hashes and intermediate media are under `work/mtv-studio/<production-id>/`. Existing Studio workflow/provenance artifacts remain under `work/action-transfer/jobs/<child-id>/`.

## Control and recovery

- Pause/cancel stops after the current owned operation. It does not interrupt ComfyUI or clear any queue. Cancel retains completed work; Resume continues it.
- A busy external queue is waited for. Only one MTV production is active at a time; Studio's existing single-job protection remains in force.
- Refresh reconnects to the selected saved production. Restarting Studio does **not** resume productions automatically; choose Resume. Unknown child submission outcomes are surfaced and never blindly repeated.
- Retry failed work keeps completed image/video jobs, creates a new child attempt only for failed/cancelled children, and reuses saved request IDs for recoverable connection errors.
- Input/approval/hash changes block resumption. Stopped Diaochan projects remain blocked by the existing hold configuration.

## Defaults and honest limits

- H3 native generation: 512×288, 24 fps, 20 steps, CFG 1, seed 42 + shot index. Each shot follows the existing 39/56/73/90/107/124-frame grid. This adapter sequences separate shots; it does not change Director's original page limits.
- Final output explicitly scales to 1280×720; this is not native HD generation or a latent upscaler. Final duration matches the source recording within one video frame; audio tolerance is 60 ms for codec/container rounding.
- Only the selected source recording is mapped to final audio; generated H3 audio is omitted. Chinese Microsoft YaHei 56, optional English 11; no mist or visualizer.
- SRT/LRC timing is supplied by the user. TXT uses the already installed local Whisper lyric alignment; the alignment report is retained and must be reviewed. No paid API calls, model/plugin installs, Library or YouTube uploads occur.
- Up to 400 shots / 30 minutes per submitted plan. Full-song performance and TXT/Whisper end-to-end accuracy were **not** verified in this integration test. Long runs can take considerable time.
- Technical success is not visual approval. Identity, anatomy, reference compliance, transitions and lyric timing require viewing. There is no automatic identity/semantic QA or automatic creative prompt rewrite.

## Verification, 2026-10-15

- 13 mocked MTV backend tests: duplicate starts, latest immutable prompts/references, version locks, invalid inputs, queue waiting, pause/cancel, failed-only retry, uncertain submission, reconnect, sequential shots, stopped projects and disconnected ComfyUI.
- Existing 43 backend regressions passed with the initial 9 new tests (52 total); final suite adds four MTV cases (56 total).
- Node frontend test: exact latest snapshot, duplicate-click guard, saved job/draft, stale song invalidation, explicit server errors.
- Live browser: invalid input rejected without generation, two reference previews, edited prompt survives refresh, repeated Start keeps one production, completed output plays through.
- One bounded real test: `e4eacfcacf9e25b313b79feb1d5fad7e`; Qwen first-frame job followed by one H3 video job, then real FFmpeg assembly. 2.000-second final, 1280×720, 48 frames, H.264 + AAC; decode and HTTP Range 206 passed. Source-audio correlation 0.999805. Chinese and English caption burn visually verified.
- Demo uses two seconds of a prior successful test's audio and synthetic QA captions, not a chosen full song. Output clearly lives under `MTV Integration Demo - TEST ONLY`.
- Visual limitation observed: the generated warrior is visible, but the requested street environment was not faithfully retained. The test proves integration, not final artistic quality.


## Semantic planning and timing follow-up

The MTV page now offers three explicitly different planning paths:

- **Song-informed semantic planning:** existing configured OpenAI Responses API, schema-constrained per-shot output, selected KG IDs/roles/descriptions and lyric text/cues as context. All prompts and reference bindings remain visible and editable. Applying the proposed plan is separate from generating the final video. The page requires explicit consent for the selected lyric/KG text transmission; it never sends audio or image pixels for planning. Model availability is checked first. Provider errors or incomplete responses stop with an explicit error; no silent rough-plan substitution, no automatic paid retry.
- **Rough local scaffold:** remains a clearly named fallback for manual planning, not semantic generation or beat detection.
- **Import LLM JSON:** validates exact slot order, current song input pins, selected KG IDs and normal production constraints. Import is labeled as externally supplied/unverified planning, not a replacement claim for the semantic integration.

Local lyric analysis can run before semantic planning. Supplied SRT/LRC is distinguished from model alignment. With cues, shot boundaries prefer lyric boundaries while covering the entire song consecutively and respecting H3's maximum shot length; this is not beat detection. TXT uses installed `tools/Release/whisper-cli.exe` and `tools/models/ggml-small.bin` (487601967 bytes). The CLI successfully loads its CPU backend. This is three-pass ASR/DTW matching, not a newly installed dedicated forced aligner. The inspected system Python has no WhisperX, faster-whisper or stable-whisper package.

If automatic alignment reports weak/proportional timing, production enters `timing_review` **before any image/video GPU job**. The page exposes cue times/text and the confidence report; only an explicit timing approval bound to the current caption hash continues. Corrected inputs require a new plan. Changes to audio, lyrics or a planned KG version invalidate stale plans; first-frame image preparation preserves the complete source using aspect-fit padding rather than stretching/cropping.

Planning requests and provider provenance are persisted in `work/mtv-planning/<id>/`. A refresh reconnects. Interrupted/uncertain remote planning is not automatically repeated. Production identity ignores planning-only provenance, so the same media/prompt/settings do not become a duplicate render merely because a planning label or response ID changes.

### Follow-up verification

- Configured `gpt-5.6-terra` model lookup returned HTTP 200, without sending lyric/reference content. This does not prove generation quota or semantic quality.
- 67 backend regression cases including 11 planning/timing cases, plus the frontend snapshot test. Full-song arithmetic tested up to 1800 seconds; lyric boundaries, rounding, no gaps/overlaps, changed image 2, source corners/full-frame padding, stale analysis, model-unavailable failure, consent gate, fallback review gate and exact semantic payload are covered with mocks.
- Browser verified model lookup, consent rejection without remote generation, local SRT analysis, rejection of unselected KG IDs during JSON import and explicit imported-plan labeling.
- No new real semantic API generation, ASR on a chosen song, full-song GPU run, downloads or uploads were performed. These require choosing the actual song/lyrics and, for remote semantics, the page's explicit data-transmission selection. Actual semantic output quality, quota, and chosen-song alignment accuracy remain unverified.
- Original smoke audit: Qwen execution 2026-10-15 02:02:02.427–02:02:21.991 UTC (19.564 s); H3 02:02:24.241–02:03:22.687 UTC (58.446 s). Both histories report success and an empty execution cache list. Native image and video are 512×288; final 1280×720 is FFmpeg assembly resizing.
