# Base 2.1 original-rest BVH mapping

Reusable user skill: `C:\Users\difen\.codex\skills\base21-rest-retarget\SKILL.md`.

Use `$base21-rest-retarget` to map a BVH from its original hierarchy/rest offsets onto separate male and female targets. Male is native Base 2.1; female is Female 1.2 coordinates on the full Base 2.1 rig, not Female 2.0. Both are calibrated independently at the configured heights. The underlying native joint layout is shared, not an anatomical female joint refit.

The scripts preserve original files, disable embedded Blender auto-execution, retain native editable controls and refuse existing single-proof outputs. `Hand FK.L/R` controls wrist editing: R, then insert a Rotation key. Torso horizontal travel is explicitly carried with pelvis.

TrueBones Dance572 and OctoBones DAZ are separate profiles. Unknown joint layouts fail clearly. HoldUpDrink has static finger channels; no cup or animated grip was invented. Tested clips remain proofs, with contact/sliding and interpolation limitations.

## Local batch

The authorized Dance572 batch has 569 BVH sources: 566 compatible and three unsupported. Six FBX containers overlap named BVH takes and are not added as duplicate motion jobs. Compact .blend action assets contain no meshes; open a matching reusable target template and use the skill's load_action.py to make an editable scene. Native all-frame checks and analytical quarter-frame quaternion checks remain review evidence, not production approval.

Batch index: C:\Users\difen\Documents\Codex\2026-10-09\task\truebones-dance-batch-v2\index.html

This document and the linked JSON are provenance only. They do not create an approved KG entity, change approval flags, modify the live posing app, or resume any MV/Comfy jobs.

## Tested previews and editable files

- male / 2psa1: `C:\Users\difen\Documents\Codex\2026-10-09\task\skill-validation-dance-v3\male\male-2psa1-REST-MAPPED.blend`; Library preview `libfile_f5b160d22bb48191896458c339b04a1a`.
- female / 2psa1: `C:\Users\difen\Documents\Codex\2026-10-09\task\skill-validation-dance-v3\female\female-2psa1-REST-MAPPED.blend`; Library preview `libfile_5b61ece3397c8191b0650b801b76b53d`.
- male / ____HoldUpDrink: `C:\Users\difen\Documents\Codex\2026-10-09\task\skill-validation-drink-v2\male\male-____HoldUpDrink-REST-MAPPED.blend`; Library preview `libfile_9bf53bfb9a2c8191b636f07b3ea64ddf`.
- female / ____HoldUpDrink: `C:\Users\difen\Documents\Codex\2026-10-09\task\skill-validation-drink-v2\female\female-____HoldUpDrink-REST-MAPPED.blend`; Library preview `libfile_d5a07740e770819183c35e79df77e693`.

Detailed QA, original paths/hashes and measured proportions: `C:\Users\difen\Documents\Codex\2026-10-09\task\skill-package\base21-rest-retarget\references\test-evidence.json`.

## Final batch result

1132 actions converted (566 motions × male/female), zero conversion failures. Three unsupported BVHs were excluded with reasons in the manifest. Every saved action passed structure and quarter-frame quaternion audits; no quaternion sign discontinuities. Converted does not mean visually approved.

Open `C:\Users\difen\Documents\Codex\2026-10-09\task\truebones-dance-batch-v2\Open Actions.cmd`, choose a target/motion, and open a new editable Blender scene. Do not open compact action files alone expecting a mannequin.

Final QA counts and disk usage: `C:\Users\difen\Documents\Codex\2026-10-09\task\truebones-dance-batch-v2\final-report.json`.
