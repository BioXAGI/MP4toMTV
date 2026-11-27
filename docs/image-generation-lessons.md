# Image / video generation lessons (MTV shots)

Mistakes seen in past renders and the prompt rule that fixes each. Apply when
writing `image_prompt` / `prompt` for Qwen frame_edit + director_r2v shots.

## Content
1. **Blood appears even when the prompt says "no blood".** The video model adds
   red sprays on intense moments (panting, shouting, clashes). Listing blood
   words (血迹、红色喷溅、伤口…) primes it and makes it worse (葭萌夜战 012,
   2026-10-26). Fix: describe a calm, positive action (平静深呼吸、爽朗一笑、
   脸部和盔甲干净整洁) and leave every blood/red word out of the video prompt.
2. **Anonymous people replace the named heroes.** A shot whose storyboard
   lists only crowds ("两军匿名") gets random generals or soldiers as the
   focus (葭萌夜战 021). If the moment belongs to the heroes, bind their KG
   character references and name them in the cast.
3. **Pose sketches change the action.** An on-foot duel line drawing turned a
   mounted duel into two swordsmen fighting on foot. Only use a pose reference
   whose action, horse and weapon match the shot; otherwise drop it and use an
   environment reference.

## Weapons
4. **One weapon per person, held in hand.** Free-standing, unheld weapons in
   the first frame get picked up by the wrong rider in the video, so one man
   ends up with two. State: 每人只有一件兵器、始终握在自己手中、没有无人握持的
   兵器、不交换兵器.
5. **Keep the weapon spec in every prompt.** Without it, spears shrink, turn
   into swords or staffs, or grow a second blade. Repeat the length and
   head shape, and add 兵器长度全程保持.
6. **Give paired heroes matching weapon lengths** (both about 3.5 m) unless
   the story needs a difference. Different numbers (3.7 m vs 3 m) gave
   visibly mismatched spears.
7. **Keep each weapon distinct.** Ma Chao: gilded shaft, tiger-head mouth,
   straight diamond tip. Zhang Fei: black shaft, wavy silver serpent blade.
   Otherwise the model blends or swaps them.

## Motion and continuity
8. **Circling or crossing paths swaps identities and props.** For two-rider
   standoffs, lock the screen sides (马超左/白马、张飞右/黑马) and say
   位置始终不变、不绕行、不交错.
9. **Reference leakage.** Text, watermarks, line-art style and source actors
   can carry over from reference images. Keep the clause
   不保留参考图中的任何人物、文字、标志或水印, and label pose sketches
   "only pose, not style".
10. **Historical setup must read on screen.** Gates meant to be closed came
    out open, and opening context was missing (成都门开 001 v1–v4). State the
    physical state explicitly (木门必须闭合).
11. **Extra small figures sneak in** (tiny guards on walls). Check headcount
    in every image review before approving video.
12. **Empty-scene shots invent people.** A shot planned as an empty city or
    field (no cast) whose video prompt still carries the "keep identity/
    action strong" boilerplate got unknown marching knights and a red burst
    with a bloodied soldier (葭萌夜战 041/042). Either give the heroes a
    concrete calm action, or keep the video prompt to environment motion only.

## Combat
13. **"相交/相撞" alone does not make weapons touch.** Fights came out with
    spears passing in empty air (011, 019, 024). Fix the geometry: name the
    contact point (two shafts cross in an X at the midpoint above the horses'
    heads / Ma Chao's shaft presses on the middle of Zhang Fei's shaft), and
    lock the camera at a true side view so it cannot rotate and reveal a gap.
14. **Reasonable fighting distance.** Riders drifted fist-close with no guard
    (017). State 两人相距约一个半马身（约四米）, arms can't reach, only the
    spears meet; give one rider an attack and the other a visible guard.
15. **Weapons point at the opponent.** Riding forward, both held spears
    outward (020). Say each spear is leveled toward the opponent.
16. **A character reference with an upright spear plus a scene asking for a
    diagonal spear gives two spears** (012, 019). Say the diagonal spear is
    his only weapon and nothing upright stands beside him; or keep him upright.
17. **Close-ups shorten spears** (013, 026). Frame wide enough to show the
    whole 3.5 m spear (tip above the head / beyond the horse's head).
18. **Faces warp in moving wide shots** (042). For endings, shoot backs or
    silhouettes so no face carries the shot.
19. **One held moment beats a sequence.** Clips asking for a sequence
    (thrust, withdraw, thrust again; spear raised then leveled) lost contact or
    shrank the spear (011, 024, 026), while a single held lock (019, 017) kept
    the weapons touching for the whole clip. Write the video prompt as one
    sustained state: weapons stay crossed and pressed, the spear keeps its
    first-frame position and length.
20. **Review first frames before any video.** Render images with review,
    reject failures (two weapons, no contact, faces), then render video only
    for frames that pass.

## Outside first frames (Gemini)
21. **Gemini may bake in cinema letterbox bars** (014). They survive into the
    video. Ask for a full-bleed frame and check the top/bottom rows for black
    before rendering.
22. **A split-panel (diptych) first frame makes the video model burn in
    captions** — garbled prompt text appeared as subtitles (035). Avoid
    panel/comic layouts; frame two close-ups as one shot instead.
23. **Gemini adds wounds and grime to faces** (023 came out bloodied in the
    video). Its frames need the same no-blood check as Qwen's, on the face.
24. **Gemini writes on banners** (马/张/将/蜀). Say the banners are plain
    with no characters, symbols or patterns.

27. **"相交成X形" can turn into an X-shaped weapon.** In 017 Zhang Fei's spear
    head became one cross-shaped double blade instead of two spears crossing.
    Describe the contact by parts instead ("马超的枪尖顶在张飞蛇矛的矛刃上")
    and check every spear head in review for a single blade.

28. **When rewriting prompts for another model, carry the full weapon spec.**
    The English Gemini brief for 023 dropped "配红缨" and Zhang Fei's spear lost
    its red tassel. Copy every detail: shaft color, blade shape, 红缨 below the
    blade, one blade only, about 3.5 m.

29. **The video model swaps and reshapes weapons mid-clip even from a correct
    first frame.** Zhang Fei ended up holding Ma Chao's gold tiger-head spear
    (004, 038), and his serpent blade turned into a glaive or a giant saw
    blade (025, 031). Every video prompt should say each man keeps only his
    own weapon, unchanged in shape and size, never exchanged — and hold the
    first-frame pose with a fixed camera.
30. **Review clips densely.** Sampling 6–9 frames per shot missed these;
    3 frames per second over every shot caught them. Do the dense pass on the
    final master before delivering.

## Repairing frames locally
25. **Local Qwen edit repairs a frame well** (remove an extra spear, clear
    banner text) when the frame is the only reference and the prompt names one
    defect. Use the studio's 修复选中首帧（本地） revision operation.
26. **Some seeds collapse into a noisy, over-sharpened, HDR-looking image**
    and ignore the edit (019 with seed 60; seeds 42, 7 and 536462 were clean).
    The repair seed comes from the instruction text, so if a repair looks
    noisy, reword the instruction and run it again.

## Process
- First frames can be clean while the video still goes wrong (blood, weapon
  swaps). Always review the rendered clip frame by frame (contact sheet), not
  just the still.
- Seeds are fixed per shot (spec seed + index); to change the result, change
  the prompt, not the seed.
- Use revisions (image, video or both) on only the bad shots; the original
  production and other shots stay untouched.
