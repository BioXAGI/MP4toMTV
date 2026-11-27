# MMD dance video workflow

Use this workflow to turn a `.vmd` dance into a human-looking music video for the MTV project. It combines the Blender and ComfyUI setup already tested on this computer.

## Start a task in Codex

Open the `MP4MTV` project in Codex and send a request like:

> Use `$mtv-dance-video` to make a realistic pop-dancer video from `D:\path\to\my\dance`. Inspect all files and credits first. Find the matching PMX/PMD model, or use the bundled Aoi character to prepare the Blender motion guide. Make a 5-second ComfyUI review shot with the bundled pop-dancer reference, then show me the result before extending it to the full dance.

Replace the example folder with the folder that contains your dance. If the skill is not automatically detected, point Codex to `.agents/skills/mtv-dance-video/SKILL.md`.

## What happens

1. Codex inspects the dance folder and reads its README for required credits and use restrictions. It finds body, camera and facial VMD tracks, audio, and any PMX/PMD models.
2. Blender's MMD Tools loads the compatible model and applies the dance. Codex checks the motion and makes a fixed-camera RGB guide plus a depth guide from the Blender geometry.
3. ComfyUI Wan 2.2 Fun Control uses the depth guide for movement and a character reference for the dancer's appearance. This converts motion and appearance probabilistically; poses, face, hands and foot contact can still vary.
4. Codex renders a short review shot and compares it with the source. Only after the shot looks acceptable should it be extended, cut to the music, or assembled into a full dance video.
5. In a later finishing stage, add animated backgrounds, stage lights or other effects, then add timed lyrics and visualizer elements through the existing MTV workflow. Review the final sync, credits, safe margins and effects before publishing.

## Bundled fallback assets

The skill's `assets/` directory contains the Aoi PMX and editable Blender model, the MMD Tools add-on, and a fictional adult pop-dancer reference image. Aoi is a segmented mannequin used for motion previews and guides. It is not the realistic final character; ComfyUI creates the human appearance from the reference.

## Current tested local setup

- Blender 4.3.2 with MMD Tools 4.5.14.
- ComfyUI Desktop at `http://127.0.0.1:8000`.
- NVIDIA RTX 5060 Ti with 16 GB VRAM.
- Wan 2.2 Fun Control 5B with UMT5 FP8 and Wan 2.2 VAE already installed.

A reviewed 5-second 丽人行 shot rendered at 1024×768 and 24 fps. This proves the local pipeline works; it does not guarantee every motion/model combination is production-ready. A full song should be built from reviewed shots to limit identity drift and keep render costs manageable.

## Source credits and YouTube

Keep the original dance/music README with the work. Honor its credit format, permitted use, commercial restrictions and site-specific rules. Do not upload, publish, or claim authorship for supplied motion/music without checking those terms. An approved local render does not itself authorize publishing.

Detailed agent instructions and bundled models are in `.agents/skills/mtv-dance-video/`.
