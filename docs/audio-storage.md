# Song audio storage

Standalone songs live directly in `input/<song title>/`, at the same level as their matching lyric files. Final MV video outputs remain in `finished/`. Preserve A/B, English, cover and test recording variants in descriptive filenames; do not merge versions or overwrite `lyrics.txt`.

The existing bridge audio-import paths already save under input. This repository has no standalone YuE2 submission/collection runner to retarget; earlier generation was performed by task-local scripts. New local collectors should use:

```powershell
python audio_storage.py --song "Song title" --source "C:\path\Song-versionB.flac" --lyrics "C:\path\versionB-lyrics.txt"
```

This copies the completed generator output into `input/Song title/Song-versionB.flac`, copies its exact lyrics to `Song-versionB.lyrics.txt`, preserves the original generator output, and refuses overwrites. It does not submit or generate audio. `--song` alone prints the canonical output directory. Do not reuse historical task-local collectors that hard-code finished without updating their destination.

## Migration on 2026-10-08

98 standalone audio files (49 recordings in 32 song-title folders) were moved from finished to input. 49 byte-identical lyric copies were placed beside them; source lyric records, dated wrappers, audit logs and non-audio supporting assets were retained. No final MP4 was moved. Every audio destination was SHA-256 verified and fully decoded with FFmpeg on CPU.

The two ambiguous files remain in place: `finished/lyric-measure.wav` has no exact-song mapping; the Sorry `SOURCE-REFERENCE-NOT-COVER-00-30.8s.flac` is a reference excerpt, not a verified standalone recording.

`audio-relocations.json` maps original paths to new paths and unchanged hashes. Current `character-registry/index.json` and `named-character-coverage.json` received only exact audio-path substitutions. Original files are backed up. Historical source inventories, original KG evidence, integrated KG snapshots and their approval/hash records were not rewritten. Their old paths resolve through the relocation map; this is an additive location change, not a new content approval.

`python audio_storage.py --resolve "<old audio path>"` verifies bytes before returning the new path. `lyric_sync.py --audio` applies this lookup for missing mapped paths. External scripts that open old paths directly must use the resolver; no fake legacy files or links were left in finished. Existing Biyue execution sources outside this relocation were not retargeted or resumed.

Evidence and reversible move journal:
`C:/Users/difen/Documents/Codex/2026-10-08/task-2/audio-relocation/rollback-manifest.json`.

To validate a rollback without changing files:

```powershell
python C:/Users/difen/Documents/Codex/2026-10-08/task-2/audio-relocation/rollback.py
```

After separately ensuring no file users, `--apply` restores audio and backed-up inventories. Added lyric copies are moved into the rollback archive, not deleted. Any changed destination or registry blocks rollback for manual reconciliation.

The guided homepage at http://127.0.0.1:3002/ discovers the relocated files immediately. Multiple recordings and lyric versions require an explicit selection. Reviewed timed captions and approved visual media remain separate prerequisites. GPU generation is disabled and Biyue remains user-stopped.
