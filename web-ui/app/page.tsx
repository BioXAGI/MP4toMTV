"use client";
import GuidedHome from "./GuidedHome";
import { useEffect, useMemo, useRef, useState } from "react";
import type { PointerEvent as ReactPointerEvent } from "react";
type Asset = { file: File; url: string };
type ReferenceAsset = Asset & { role: string };
type ClipFrame = { name: string; timestamp: number; data_url: string };
type FootageClip = { id: string; name: string; path: string; preview: string; tags: string[]; duration: number; width: number; height: number; fps: string; codec: string };
type FootageMatch = { number: number; lyric: string; desired: string[]; clip: FootageClip; range_start: number; range_duration: number };
type VideoLearningLibraryItem = { id: string; title: string; source_name: string; created: string; duration: number; frame_count: number; score?: number; summary?: string };
type VideoLearningShot = { frame_number: number; timestamp: number; shot_type: string; visible_action: string; camera: string; composition: string; lighting_color: string; location: string; facial_expression?: string; eye_line?: string; interaction_partner?: string; interaction_cue_response?: string; proximity_touch?: string; emotional_intent?: string; dramatic_beat?: string; subtext_confidence?: string; body_pose?: string; hand_gesture?: string; footwork_weight?: string; formation_spacing?: string; motion_direction?: string; transition_mechanism?: string; observation_confidence?: string; mv_use: string };
type VideoLearningRecord = VideoLearningLibraryItem & { analysis_mode?: string; transcript?: { available: boolean; sufficient: boolean; text: string; coverage?: number; message?: string; segments?: Array<{ start: number; end: number; text: string }> }; frames: Array<{ number: number; timestamp: number; name: string }>; knowledge: { summary: string; style_dna: string; palette_lighting: string; camera_lens: string; composition_blocking: string; editing_rhythm: string; locations_world: string; content_type?: string; cast_count_rules?: string; facial_expression_language?: string; relationship_arc?: string; interaction_language?: string; dramatic_subtext?: string; acting_skills_reference?: string; pose_motion_language?: string; choreography_structure?: string; formations_spacing?: string; camera_movement?: string; transition_grammar?: string; continuity_rules?: string; physics_quality_rules?: string; audio_motion_sync?: string; timecoded_video_prompt?: string; transcript_summary?: string; tutorial_procedures?: string[]; tutorial_key_terms?: string[]; tutorial_warnings?: string[]; tutorial_visual_evidence?: string[]; tutorial_chapters?: Array<{ start: number; end: number; title: string; spoken_knowledge: string; visual_evidence: string; actionable_steps: string[] }>; actions: string[]; symbols_motifs: string[]; reusable_prompt_blocks: string[]; avoid_copying: string[]; shots: VideoLearningShot[] } };
type KnowledgeNode = { id: string; type: string; label: string; summary: string; source_id?: string; timestamp?: number; asset?: string; visual_evidence?: string };
type KnowledgeEdge = { source: string; relation: string; target: string };
type KnowledgeGraph = { nodes: KnowledgeNode[]; edges: KnowledgeEdge[]; counts: { nodes: number; edges: number } };
type CharacterMovieAsset = { name: string; action: string; created: string; asset: string; poster_asset?: string; master?: string };
type ErrorPayload = { error?: string; proof_required?: boolean; proof_url?: string; proof_token?: string };
type AiStatus = { openai: boolean; apiframe: boolean };
type ImageJob = {
  status: "starting" | "running" | "generating" | "cancel_requested" | "cancelled" | "completed" | "failed" | "missing";
  completed?: number;
  total?: number;
  files?: string[];
  error?: string;
};
type RenderStatus = {
  status: "idle" | "rendering" | "review_required" | "completed" | "failed";
  video: string;
  youtube_title: string;
  youtube_description: string;
  youtube_title_text?: string;
  youtube_description_text?: string;
  size: number;
  alignment?: {
    status: "verified" | "review_required" | "unknown";
    source: string;
    review_required: boolean;
    measured_lines?: number;
    line_count?: number;
    weak_lines?: number[];
  };
};
type SubtitleCue = { start: number; end: number; text: string };
type YoutubeJob = { status: string; progress?: number; message?: string; error?: string; url?: string; video_id?: string; authorization_url?: string; playlist?: string; playlist_added?: boolean; playlist_attempts?: number; playlist_error?: string };
type YoutubeCardTarget = { id: string; title: string; privacy: string; item_count?: number };
type YoutubeCardPlanRow = {
  source_id: string; source_title: string; source_privacy: string; made_for_kids: boolean;
  duration_seconds: number; timestamp_seconds: number; target_type: "video" | "playlist" | "none";
  target_id: string; target_title: string; reason: string; eligible: boolean; studio_url: string;
};
type YoutubeCardPlan = {
  channel: { id: string; title: string };
  videos: (YoutubeCardTarget & { duration?: string; views?: number })[];
  playlists: YoutubeCardTarget[];
  plans: YoutubeCardPlanRow[];
  notice: string;
};
type YoutubePlaylistGroup = {
  key: string; title: string; description: string;
  videos: { id: string; title: string; views: number; score: number }[];
};
type YoutubePlaylistPlan = {
  channel: { id: string; title: string };
  groups: YoutubePlaylistGroup[];
  public_video_count: number;
  notice: string;
};
type YoutubeMetadataPackage = {
  title: string; alternative_titles: string[]; description: string; short_description: string; hook: string;
  hashtags: string[]; youtube_tags: string[]; thumbnail_text: string[]; seo_angle: string;
  english_title: string; series_name: string; series_name_english: string; playlist_title: string;
  cover_chinese_text: string; cover_english_text: string; description_cta: string; pinned_comment: string;
  end_screen_text: string; next_video_search: string; cover_visual_direction: string;
};
type ActiveRender = { title: string; status: string; size: number };
type Shot = {
  number: number;
  section: string;
  story: string;
  location_name_zh?: string;
  image_prompt: string;
  composition: "single_character" | "multi_character" | "scene_only" | "object_detail";
  reference_indices: number[];
  use_hand_prop: boolean;
  hand_prop: string;
  shot_dna?: string;
  knowledge_applied?: string[];
};
type VisualDNA = {
  seed: string;
  paletteProgression: string;
  cameraLens: string;
  worldDesign: string;
  editingComposition: string;
  imageTexture: string;
  locked: boolean;
};
type VisualDnaPreset = { name: string; dna: VisualDNA };
type CharacterPreset = { name: string; characterName: string; role: string; ethnicity: string; description: string };
type PosePromptPreset = { id: string; group: string; name: string; prompt: string };

const youtubeResearchTrends = [
  "chinese mythology music",
  "chinese mythology songs",
  "Chinese Mythology Music Stories",
  "chinese traditional music",
  "chinese historical songs playlist",
  "chinese historical drama ost",
  "chinese fables and folk stories",
  "traditional chinese singing female",
  "epic chinese instrumental music",
  "traditional chinese music performance",
  "traditional chinese songs with lyrics",
  "relaxing chinese instrumental music",
  "chinese music on youtube",
  "chinese folk songs collection",
  "chinese video background music",
] as const;

const RED_CLIFFS_DIRECTOR_PREMISE = `Battle of Red Cliffs ensemble war film for the song 《一江东去》. The emotional arc moves from a cold, mist-bound Yangtze and chained Cao fleet through strategy, false surrender, east-wind ignition and fleet collapse, then ends on a cold silent river where history has outlived its heroes.

FACE-LOCKED HEROES ONLY: Zhuge Liang — composed strategist in pale blue-gray robes with a feather fan; Zhou Yu — elegant young commander in dark crimson armor and cloak; Cao Cao — mature northern warlord in black-red armor, commanding then increasingly uneasy; Huang Gai — weathered veteran in bronze armor, physically burdened but determined. Supporting officers appear only when necessary. Ordinary soldiers remain anonymous and never become prominent random characters.

FACTION CONTINUITY: Cao forces use black-red armor, dense northern formations, chained tower ships and large black banners. Sun–Liu forces use dark teal and bronze armor, agile river vessels and disciplined naval archers. Never mix faction clothing, banners or ships.

Required progression: misty river before battle; chained Cao fleet; Zhuge Liang reading the wind; Zhou Yu issuing the signal; Huang Gai's apparent surrender fleet approaching; fire ships igniting; east wind driving flame across the chains; arrows and soldiers moving through smoke; Cao Cao retreating; cold river aftermath. Alternate monumental fleet wides, strategic hero actions, anonymous crowd-scale conflict and symbolic details of chain, feather fan, fire arrow, rope, sail and current. No repeated standing portraits, fantasy magic, excessive gore or modern objects.`;

const THREE_KINGDOMS_SERIES_PREMISE = `A historically grounded cinematic episode from late Han and Three Kingdoms China. Derive the exact conflict, location, featured leaders and emotional arc from this song's title and lyrics instead of automatically repeating the Battle of Red Cliffs.

SERIES CONTINUITY: select only 2–5 named heroes truly needed for this episode and keep their faces, age, hair, armor, robes, faction colors and personal objects consistent. Treat all other officers, soldiers and civilians as anonymous supporting figures. Clearly separate faction uniforms, standards, architecture, military equipment and geography.

EPISODE DESIGN: establish the place and stakes, show strategy through physical action, escalate into one memorable turning point, then end with a human or historical consequence. Alternate monumental geography, purposeful hero action, anonymous crowd scale and symbolic details. Use grounded late-Han production design, practical weather and fire, readable anatomy and distinct camera geometry. No repeated hero lineup, fantasy magic, modern objects, European armor, excessive gore, text, logos or watermarks.`;

const NORTHERN_EXPEDITION_PREMISE = `Northern Expeditions of Shu Han, interpreted as a determined campaign of agency rather than a deathbed tragedy. Zhuge Liang is the central protagonist: he knows the odds and chooses to challenge them. The dramatic direction always moves north, from Hanzhong through Qishan toward the Wei River and the distant idea of Chang'an.

CHARACTER LOCK: Zhuge Liang occupies about 70% of the sequence—a lean, resilient Chinese strategist around 48, defined cheekbones, calm unwavering eyes, tied black hair beneath a dark silk guan, deep indigo war robe, silver-gray crane cloak with restrained cloud edging, white feather fan and Shu command tally. He is never frail, elderly, sorrowful, supernatural or passive. Jiang Wei occupies about 15% as the younger inheritor in silver-gray light armor and a pale cloak. Wei Yan occupies about 10% as the aggressive vanguard in dark red lamellar armor with a long blade. Anonymous Shu soldiers occupy the remainder. Sima Yi is only distant opposing presence, silhouette, formation or watchtower geometry.

KG EXPRESSION RULES: translate resolve into planted stance, compressed lips, steady northward eye-line and wind-loaded fabric; translate inherited purpose through a reaction-before-response exchange between Zhuge Liang and Jiang Wei; translate adversity through foreground snow, broken supply carts, steep passes and opposing movement; translate hope through increasing sky space, warmer horizon light and banners rising higher. Use foreground/midground/background depth, asymmetric blocking, readable hand actions on fan, map, reins and command tally, and clear cause-response between command and army movement.

SCREEN DIRECTION AND ARC: northward progress is screen-left to screen-right throughout. The north wind and enemy pressure travel right-to-left. Begin in cold Hanzhong night, cross Qishan snow and broken supply terrain, reach the Wei River before dawn, then finish with the army still moving north beneath first light. The victory is conviction and continued advance, not a false claim that history changed. No Five Zhang Plains death scene, Red Cliffs ships, magical energy, game armor, repeated standing portrait, excessive gore, text, logos or watermarks.`;

const NORTHERN_EXPEDITION_LYRICS = `[Verse 1]
北风吹过汉中城头
战旗却朝更远的北方昂首
祁山之外还有万里关河
这一程不问天命肯不肯留
我知道前路不会平坦
也知道每一步都可能更难
可若连我们都不肯再向前
谁来把没走完的路走完
[Pre-Chorus]
有人说结局早已写好
可我偏不信这一套
[Chorus]
逆风北伐
就向北走吧
风越大 越要把战旗举得更高啊
逆风北伐
不问代价
我不是等命运给我一个回答
我要亲手
把答案写下
[Verse 2]
昨日败过又算什么
今日照样整军重新出发
城池可以失 粮道可以断
只要人心还在 就还有办法
长夜总会等到天亮
大雪之后也会看见朝阳
若前面还有一座山挡着
那就翻过去 再闯下一关
[Chorus]
逆风北伐
就向北走吧
千军万马也拦不住这一程啊
逆风北伐
山河会听到
这一生不是等命运来安排
而是一步一步
把未来改掉
[Bridge]
我不是不知道
这一条路有多远
只是有些事情
明知道很难
也总要有人去做完
[Final Chorus]
逆风北伐
战旗还在啊
只要我们还站着
就不算输掉啊
逆风北伐
直到看见它
那一座一直在远方
等待我们的城
终有一天
会在晨光里回答
[Outro]
风还在吹
我们还在向北`;

const HUANG_ZHONG_GHOST_ARMY_DNA = `SUPERNATURAL EPISODE OVERRIDE — HUANG ZHONG AND THE GHOST ARMY: Huang Zhong is a clearly recognizable deceased veteran general who manifests only at the emotional turning point. He is powerfully built despite old age, with a weathered face, gray beard, bronze-brown lamellar armor, muted ochre cloak and one massive historically grounded bow. He leads the translucent spirits of fallen Shu soldiers from earlier campaigns. The ghost army is solemn, protective and disciplined—not undead horror. Their bodies emerge from windblown snow, pale ink mist and faint warm-gold dust, with armor edges partially dissolving into calligraphic brush texture. Faces are calm and resolute, never skeletal, rotten, bloody, screaming or monstrous. Avoid saturated cyan ghosts, game-style energy, magic circles, lightning, horror fog and transparent duplicate clones.

EPIC SCALE AND OATH LOGIC: borrow only the broad cinematic idea of an oath-bound ancestral army arriving with overwhelming scale; do not copy any identifiable fantasy-film ghost design, costume, color treatment, location, shot or character. These spirits return because their promise to restore the Han remains unfinished. Stage the reveal in three readable waves: Huang Zhong alone in the foreground; several distinct veteran archers resolving behind him; then an enormous army extending through the mountain valley like an ink landscape. Their movement behaves like a single historical current rather than a chaotic swarm. Huang Zhong's bowstring is the causal trigger: wind and sound fall still, the string releases, the arrow establishes the northward vector, and every spirit begins moving on that exact beat.

ORIGINAL CHINESE MATERIAL LANGUAGE: foreground spirits retain tactile late-Han armor, cloth and dignified human faces; middle ranks become translucent rice-paper figures with bronze and ochre remnants; distant ranks dissolve into calligraphic dry-brush marks, pale mountain fog and scattered gold mineral pigment. Use moon-white, ink gray, old bronze, muted ochre and restrained warm gold. The army never pours over enemies like liquid, never resembles green spectral warriors, and never replaces the living heroes. Its purpose is to lend courage and inherited momentum, not to win the battle automatically.

AUTHORITATIVE SHOT CHANGE: preserve the 14-shot structure. Shot 8 includes veteran Zhao Yun in consistent silver-gray armor and weathered white/deep-teal robes leading a disciplined diversion through the broken supply terrain, still physically capable and riding the same white horse; he remains part of the living army. Replace shot 9 with Huang Zhong stepping out of a snow squall on a high pass, planting his bow as ranks of fallen Shu soldiers resolve behind him in layered foreground/midground/background depth. Replace shot 10 with Huang Zhong drawing one luminous but physically believable arrow; at release, the ghost army advances silently across the Wei River mist in the same left-to-right northward vector, giving the living Shu army courage rather than physically massacring enemies. Match cut the arrow direction into the command-tally handoff of shot 11. By shot 12 the spirits have dissolved into pale gold particles carried inside the living army's banners, showing inheritance rather than resurrection.`;

const CHANGBAN_WHITE_RIDER_PREMISE = `Battle of Changban, 208 CE. Zhao Yun turns against the direction of retreat and rides alone back into Cao Cao's immense army to rescue and protect the infant Liu Shan. The film is about duty rather than fame: one rider, one horse, one spear and one promise moving against ten thousand blades.

CHARACTER LOCK: Zhao Yun is the only face-locked hero—a composed Chinese man around thirty with tied hair and a silver crown, dirt-streaked white battle robe, silver-gray lamellar armor over deep teal layers, long silver spear and a powerful white horse. The infant remains secured against his chest in a deep-red swaddling cloth in every relevant shot; never omit, enlarge or expose the child to combat. Zhao Yun is focused and protective, never bloodthirsty. Cao troops remain anonymous in black, iron-gray and dark brown with restrained dark-red standards.

VISUAL LAW: everyone else retreats in one screen direction while Zhao Yun attacks in the opposite direction. Use dust, broken carts, refugees, cavalry, shield walls and torn banners to create late-Han Changban geography. Progress through decision, securing the infant, reverse charge, distinct breakthroughs, brief heartbeat check, final shield-wall escape and pale-gold dawn. No Red Cliffs ships, Zhuge Liang, fire fleet, fantasy magic, Japanese or European armor, repeated spear pose, excessive gore, modern objects, text, logos or watermarks.`;

const GUAN_YU_FIVE_GATES_LYRICS = `[Verse 1]
金印留在旧案上
锦袍不带一寸光
赤兔踏开城门霜
青龙刀映冷月长
不是富贵留不住我
是桃园一诺不能忘
两位皇嫂在车上
一路风尘一路防

[Pre-Chorus]
你给我高位与金章
我敬你知遇与宽广
可我此生认定的兄长
正在千里之外等我归乡

[Chorus]
千里走单骑
一人一马一柄刀
五关拦不住归途
六将挡不住心跳
千里走单骑
风雪压不弯脊梁
我不要天下封侯赏
只要回到桃园那碗酒旁

[English Rap]
No crown on my head, no gold in my hand,
Just a blade, one horse and a promise to a man.
Five gates ahead, every road under guard,
But the road back to honor is never too far.
I left the seal, left the fortune behind,
You can close every gate, but you can't chain my mind.
One oath in the garden, three cups in the spring,
A thousand miles alone, still following the light.

[Bridge / Climax]
东岭已过 洛阳已过
汜水已过 荥阳已过
黄河渡口就在前方
不是每一关都必须流血
不是每一个敌人都不懂信义
可若有人问我为何不回头
因为有些承诺一旦说出口
就要用一生走完
最后一关 风卷黄沙
秦琪横刀立在河涯
他说没有公文不能渡
我说忠义何须谁来批下
赤兔一跃过飞沙
黄河水向东方去
我的归途就在天涯

[Final Chorus]
千里走单骑
一诺重过万里江山
若连兄弟都能够遗忘
纵得天下又能怎样
只有桃园那年三杯酒
千年以后仍在滚烫
我从乱世荣华里转身
只向故人所在的方向`;

const WALKED_THROUGH_WINTER_LYRICS = `[Intro]

[Verse 1]
雨来得比冬天早
四点一过 天色就旧了
风穿过空枝的骨骼
停在楼道安静的尽头

门被轻轻推开
带进一点陌生的暖
桌边长出细碎笑谈
窗外忽然有了远山

[Pre-Chorus]
我只借一粒微光
走过几条寻常巷
走着走着竟忘了
自己也曾
怕过凉

[Chorus]
那场雨只是经过一场
淋湿一小段旧时光
淋过窗边
淋过树上
淋过沉默的脸庞

我曾伸手想接住光
却让影子越拉越长
等风把季节吹向远方
才发现
脚下已有光

[Interlude]

[Verse 2]
夏天把白昼拉长
风在车窗一路摇晃
歌还没唱到收场
田野已退回远方

有些下午没有名字
反而被记得很久
笑声散在路口
杯沿还留
一点温柔

[Pre-Chorus]
我也曾把偶然的光
认成只为我亮的窗
靠得太近才看见
自己的影
落得太长

[Chorus]
那场雨只是经过一场
淋湿一小段旧时光
淋过窗边
淋过树上
淋过沉默的脸庞

我曾伸手想接住光
却让影子越拉越长
等风把季节吹向远方
才发现
脚下已有光

[Bridge]
如果还能回到那天
我大概还是会走向前
还是会坐进那片晴朗
还是会听风掠过身旁

只是这一次
不问它来自何方
也不问
会不会天亮

[Final Chorus]
那场雨曾经过一场
这已经足够被珍藏
淋过冬天
淋过夜长
淋见另一个自己的模样

不必留下
不必回望
季节自有它的方向
等我终于走出那场冬凉
才发现

光没有散场

它只是
落成了土壤

[Outro]
风还在吹
路还很长

而我已经
认得方向`;

const landmarkCitySpecs = [
  { id: "shanghai", name: "Shanghai · 上海", anchors: "the Bund riverfront and historic façades facing the Pudong skyline and Oriental Pearl Tower; Huangpu ferry decks; plane-tree-lined former French Concession streets; intimate shikumen lanes; elevated-road light trails", palette: "pearl river gray, plane-tree green, warm shikumen brick, restrained ruby and Pudong blue", everyday: "ferry commuting, lane-house windows, bicycles, cafés and rain-polished sidewalks" },
  { id: "taiwan", name: "Taiwan · 台湾", anchors: "Taipei 101 seen from lived-in streets; rain-wet Taipei arcades and scooters; a local train beside green mountains; Jiufen-inspired hillside lanes; Tamsui river sunset; east-coast cliffs and turquoise Pacific water", palette: "humid jade, pale concrete, railway blue, warm tungsten, coral and Pacific turquoise", everyday: "tiled apartments, neighborhood eateries, train platforms, temple forecourts and subtropical rain" },
  { id: "hong-kong", name: "Hong Kong · 香港", anchors: "Victoria Harbour and its dense skyline; Star Ferry crossing; double-decker trams on Hong Kong Island; steep Mid-Levels streets; tiled cha chaan teng interiors; densely layered Kowloon streets without readable brand signs", palette: "harbour cyan, humid jade, tram green, tungsten amber, restrained crimson and concrete gray", everyday: "ferry decks, tram stops, footbridges, hillside stairs, compact cafés and rain-bright streets" },
  { id: "new-york", name: "New York · 纽约", anchors: "Manhattan skyline with the Empire State Building; Brooklyn Bridge and East River; brownstone stoops; recognizable subway entrances and platforms; yellow cabs; Central Park edges; Times Square light as an occasional background without readable ads", palette: "steel blue, brownstone red, taxi yellow, park green, winter silver and warm apartment amber", everyday: "subway commutes, corner diners, crosswalks, stoops, fire escapes and river promenades" },
  { id: "san-francisco", name: "San Francisco · 旧金山", anchors: "Golden Gate Bridge in coastal fog; steep residential hills; classic cable cars; Painted Ladies; Bay waterfront and ferry piers; Chinatown gates and lantern rhythm without readable signs", palette: "fog silver, Golden Gate vermilion, Pacific teal, Victorian cream, eucalyptus green and sunset apricot", everyday: "hill walking, cable-car stops, bay wind, neighborhood cafés, Victorian windows and waterfront paths" },
  { id: "seattle", name: "Seattle · 西雅图", anchors: "Space Needle above the city; Pike Place Market exterior rhythm without readable brand text; Elliott Bay ferries; waterfront piers; Lake Washington; Mount Rainier appearing beyond the skyline on a clear day", palette: "rain gray, evergreen, ferry white, Puget Sound blue, market red and warm coffee amber", everyday: "rain jackets, ferry cabins, market flowers, glassy cafés, steep streets and waterfront walks" },
  { id: "palo-alto-mountain-view", name: "Palo Alto / Mountain View · 帕洛阿尔托 / 山景城", anchors: "Stanford sandstone arcades and Hoover Tower; University Avenue; Caltrain platforms and red-striped trains; Mountain View Castro Street; Shoreline marsh and bay trails; low-rise tree-filled technology campuses without company logos", palette: "California gold, live-oak green, sandstone, clear sky blue, Caltrain silver-red and bay-marsh teal", everyday: "bicycles, café worktables, commuter platforms, leafy residential streets, campus courtyards and bay trails" },
  { id: "beijing", name: "Beijing · 北京", anchors: "Forbidden City roofs and gates; hutong lanes and gray-brick courtyard homes; Drum and Bell Towers; Temple of Heaven; broad Chang'an Avenue perspectives; the Great Wall in mountain atmosphere; modern CBD towers used sparingly", palette: "imperial vermilion, glazed-roof gold, hutong gray, winter blue, cypress green and dusty sunset", everyday: "courtyard doors, bicycles, breakfast stalls, park exercise, subway exits and long axial streets" },
] as const;

const landmarkCityShotPresets: PosePromptPreset[] = landmarkCitySpecs.map((city) => ({
  id: `landmark-${city.id}-sequence`, group: "Landmark city stories", name: `${city.name} · Landmark Story`,
  prompt: `Build a 10–12-shot cinematic story unmistakably located in ${city.name}. LOCATION PROOF RULE: distribute at least three different recognizable anchors across separate establishing or transition shots: ${city.anchors}. Also use lived-in details such as ${city.everyday}. Never put all landmarks in one frame, never make a skyline collage, and never replace story action with tourism advertising. Alternate landmark wides, medium human actions, transit movement, neighborhood life and intimate details. Preserve assigned character identities and wardrobe; vary action, lens, time, weather, camera side and shot size. Color direction: ${city.palette}. No fake hybrid landmarks, incorrect geography, repeated postcard views, flags, political messaging, readable advertisements, logos or watermarks.`
}));

const landmarkCityDnaPresets: VisualDnaPreset[] = landmarkCitySpecs.map((city) => ({
  name: `${city.name} · Landmark Cinema`,
  dna: {
    seed: `LANDMARK-${city.id.toUpperCase()}-01`,
    paletteProgression: `${city.palette}; move from grounded daylight through luminous practical evening light while keeping architecture and skin readable`,
    cameraLens: "24–35mm geography and landmark establishes; candid 50mm walking, waiting and interaction; selective 85mm hands, transit windows, street texture and facial reaction; use lateral movement and layered depth rather than centered postcard framing",
    worldDesign: `Geographically specific ${city.name} story world. Required recognizable anchors distributed across the sequence: ${city.anchors}. Lived-in connective tissue: ${city.everyday}. LOCATION PROOF RULE: show at least three different unmistakable anchors across a 10-shot MV, each in its own natural scene; never merge unrelated landmarks into one view.`,
    editingComposition: "Treat location as part of the narrative: establish, enter neighborhood scale, travel by local transit, reveal a landmark through character movement, then end on a geographically coherent wide. Change place, action, direction, lens and scale every shot; include people-focused, scene-only and tactile-detail frames.",
    imageTexture: "cinematic contemporary location realism, accurate architecture and terrain, natural people, believable local weather, subtle 35mm grain and restrained highlight bloom; no tourism-poster gloss, skyline collage, fake combined landmark, generic neon city, flags, political messaging, readable advertising, logos or watermarks",
    locked: false,
  }
}));

const posePromptPresets: PosePromptPreset[] = [
  { id: "northern-expedition-against-wind", group: "Historical war", name: "Northern Expedition · 逆风北伐", prompt: "Build exactly 14 lyric-led still tableaux using the Three Kingdoms historical-series world and the locked Northern Expedition cast. 1) Hanzhong wall at night: Zhuge Liang in near three-quarter profile while the north wind drives cloak and Shu banners backward; establish northward screen-right. 2) 85mm close reaction: steady eyes above a feather fan, compressed lips, no sadness. 3) immense 24mm Qishan geography with the army a small diagonal moving rightward against snow. 4) Zhuge Liang plants one hand on a campaign map while the other closes the fan and officers respond; command is the visible cause of army movement. 5) pre-chorus stillness: enemy watch fires far across a deep spatial gap, protagonist isolated but upright. 6) first chorus low horse-height lateral tracking composition, Shu banners lifted higher into the opposing wind. 7) Jiang Wei arrives from rear-left, receives Zhuge Liang's eye-line and turns north before the commander does—reaction before response. 8) broken supply carts and a severed road; soldiers redistribute grain while Zhuge Liang changes the route. 9) Wei Yan leads a steep diagonal climb through a narrow pass. 10) Wei River before dawn; opposing Wei formations remain distant, geometric and anonymous. 11) Zhuge Liang gives Jiang Wei the command tally; hands, eye-lines and restrained micro-expression carry the meaning. 12) final chorus wide: army crests the ridge, planted steps and banners create one northward vector as snow thins. 13) controlled push toward Zhuge Liang as first gold light reaches his face and he points the closed fan north. 14) final high wide pullback: army continues screen-left to screen-right beneath expanding dawn sky; do not depict a captured Chang'an. KG TECHNIQUES: layered foreground occlusion, unequal subject weights, readable planted feet, motivated hand business, reaction-before-response, increasing negative sky space, cold-to-warm progression and foreground-real/background-atmospheric depth. CAMERA CONTINUITY: wide establish → restrained push → lateral tracking → tactile detail → stillness comma → renewed push → final release; preserve the northward current, with no random oscillation. No frail or dying Zhuge Liang, repeated frontal portrait, magic, game effects, mixed factions, Red Cliffs ships, text, logos or watermarks." },
  ...landmarkCityShotPresets,
  { id: "walked-through-winter-sequence", group: "Taiwan stories", name: "Walked Through Winter · 淋过冬天的人", prompt: "Build exactly 10 restrained Taiwan-independent-film stills: 1) at 4 p.m. on an old rain-darkened street, the recurring woman waits at an alley entrance; 2) locked interior frame as a door opens and warm light plus only the backlit silhouette of another adult enters; 3) two cups, crossing hand gestures and table-edge laughter while the other adult's face remains fully out of frame; 4) the woman walks alone through several wet residential lanes past illuminated windows; 5) raindrops crawl down glass while her reflection briefly overlaps a warm remembered interior; 6) she reaches toward a moving bar of window light, which leaves her hand and lengthens the wall shadow; 7) summer fields retreat outside a bus or local-train window while wind moves her hair, without a posed smile; 8) an empty seat, water ring on a cup rim and dispersing people at an intersection; 9) she returns to the room, sits quietly and looks outside without searching for anyone; 10) after-rain dawn—she exits the alley but the camera does not follow, tilting instead toward wet soil illuminated by morning light. FIRST CHORUS means trying to hold the light; FINAL CHORUS means accepting light beneath her feet. SECONDARY-PERSON RULE: the brief source of warmth is never face-locked and never shown frontally—only back, shoulder, hands, sleeve, soft silhouette or reflection fragment. Alternate fixed 28–35mm environments, slow observational 50mm gestures and selective 85mm rain/cup/light details. Leave people near frame edges; hold negative space on empty chair, doorway and window. No crying performance, direct-to-camera gaze, romance-ad posing, complete second face, tourism landmarks, glossy commercial lighting, readable text, logos or watermark." },
  { id: "guan-yu-five-gates-sequence", group: "Historical war", name: "Five Gates Journey · 千里走单骑", prompt: "Build a 14-shot continuous late-Han road epic about Guan Yu sealing the gold and riding a thousand miles to rejoin Liu Bei. CHARACTER LOCK: the same Guan Yu in every frame—Chinese man about 35, tall and powerfully built, stern phoenix eyes, strong brows, dignified warm reddish complexion, high tied black hair beneath a dark-gold military crown, exceptionally long dense black beard, dark-gold dragon-patterned lamellar armor over deep blue-green robes and a restrained dark-crimson sash. PROP LOCKS: one identical massive Green Dragon Crescent Blade with engraved broad steel crescent, blackened hardwood shaft, bronze-gold fittings and dragon-head pommel; one identical muscular chestnut-red Red Hare with narrow white forehead marking and dark leather tack. SCREEN DIRECTION: Guan Yu and Red Hare always travel screen-left to screen-right; opposition approaches right-to-left. Sequence: gold seal and rich robe left untouched; respectful departure from Cao's camp; protecting the two imperial sisters' modest carriage; frost road and first pass; Dongling confrontation; Luoyang tower-and-arrow ambush; Sishui temple warning bell revealing Bian Xi's trap; Xingyang guesthouse fire; Hu Ban opening the gate; road montage through snow, rain, dust and mountains; Yellow River ferry blocked by Qin Qi; one restrained slow-motion guandao impact; Red Hare clearing the final barrier; pale-gold final wide continuing toward Liu Bei. LOCATION LABEL SEQUENCE: assign an accurate concise Chinese place name to every shot, including 许都、东岭关、洛阳城、汜水关、荥阳驿馆、黄河渡口 and the final road toward古城; each image must print its own assigned place name once at lower-left in restrained cinematic type. CAMERA ARC: monumental 24mm wide → low 35mm horse-level tracking → controlled 85mm face and hand close-up → tactile seal/blade/reins details → one 48–60fps impact → overhead route reveal → final wide hold. Every gate has different geography, weather, defense, action and camera geometry. Jade-teal appears only as reflected environmental light, metal sparks, dust refraction and brief lens flare—never aura, beam, magic circle or game effect. No changing face, beard, armor, blade or horse; no repeated guandao swing, fantasy magic, opera makeup, excessive gore, modern objects, extra text, logos or watermarks." },
  { id: "let-go-with-love-sequence", group: "Modern romance", name: "Let Go with Love · 很在乎所以成全", prompt: "Build a 12-shot modern Chinese romantic-drama sequence about selfless love and quietly letting someone go. Progress through: rehearsing unsaid words at a mirror; fingers stopping before sending a message; two adults sitting with deliberate empty space between them; the woman forcing a small reassuring smile; quietly returning a personal keepsake; stepping backward while he walks forward; watching him cross toward another adult from across the street; a reflection divided by bus or café glass; walking alone beneath early-autumn trees; hearing news from afar without contacting him; a four-season passage showing distance and acceptance; and a final peaceful morning close-up as she closes her eyes and lets the wind pass. Alternate 28–35mm environmental frames, purposeful 50mm two-shots and gestures, selective 85mm eyes, hands and meaningful objects, reflection frames and rear tracking shots. Every shot must change action, distance, composition, camera side and emotional beat. Tears may appear only once and remain held in the eyes. Preserve exact assigned identities and wardrobe. No repeated standing pose, repeated face angle, melodramatic sobbing, literal love triangle confrontation, fashion posing, neon cyberpunk, fantasy effects, readable text, logos or watermarks." },
  { id: "taiwan-island-cinema-sequence", group: "Taiwan stories", name: "Taiwan Island Journey · 台湾岛屿电影组", prompt: "Build a 12-shot contemporary Taiwan cinematic journey with a different location, action and camera geometry in every frame: humid morning beside a tiled Taipei apartment window; walking beneath rain-wet urban arcades and restrained scooter traffic; a local train moving beside green hills; waiting on a quiet platform; climbing a lantern-lit hillside lane inspired by Jiufen without readable shop signs; sharing a small table in a warm late-night eatery; riding beside the Tamsui river at golden hour; wind moving hair on an east-coast road above turquoise Pacific water; crossing a rice-field path beneath changing clouds; pausing at a neighborhood temple forecourt with respectful architectural detail; solitary blue-hour city rooftop; and a final wide coastal sunrise. Alternate 24–35mm environmental geography, candid 50mm human action, selective 85mm hands, rain, train-window and food details. Preserve exact assigned adult identities and wardrobe. Taiwan must feel lived-in, humid, subtropical and geographically varied—not a generic neon Asian city. No repeated pose or location, tourism-poster collage, political symbols, flags, readable text, logos or watermarks." },
  { id: "jingwei-sea-defiance-sequence", group: "Chinese mythology", name: "Jingwei Full-Spectrum Anime · 精卫全光谱动画", prompt: "Build a 14-shot kinetic Chinese myth sequence in bright high-end 2D fantasy animation: 1) adult Nüwa runs against a turquoise East Sea wave beneath radiant gold-orange sky light; 2) undertow catches her ankle; 3) a major underwater tableau shows her complete body pulled diagonally through a vast cyan canyon, reaching toward the sunlit surface while gold, coral, emerald, cobalt, violet and magenta light appear through refraction and bioluminescence; 4) match-cut her eye and patterned forehead ornament into Jingwei's bird eye and patterned crown; 5) Jingwei bursts through luminous aqua spray; 6) its white beak breaks one small branch from a zhe tree on Fajiu Mountain; 7) it flies low over collapsing jade-cyan waves carrying that single branch; 8) the storm throws it toward black reef; 9) red feet grip wet rock before it launches again; 10) transformed Nüwa drives a jade, dark-bronze and silver three-pronged Chinese mythic sea-fork into the seabed, releasing cyan-white water magic; 11) one magic stone multiplies into a vast organized 镇海巨石阵 of concentric boulders and rising stone pillars, an engineered breakwater foundation rather than British Stonehenge; 12) one zhe branch expands into hundreds of roots, trunks and woven timbers that interlock into a long wooden dam anchored into the stone array; show loose material near the sea-fork becoming completed structure in the distance; 13) the completed stone-and-wood system visibly splits the current while Jingwei carries one final branch through gold sparks and violet motes; 14) Jingwei flies toward a brilliant coral-and-gold horizon above the newly calmed water. The sea-fork is an active magic weapon and compositional diagonal, never a static prop or Western Poseidon trident. Jingwei remains a compact crow-sized dark bird with patterned head, white beak and red feet—not a phoenix. Use crisp expressive anime faces, clean line art, two-to-three-tone cel shading, graphic hair and fabric shapes, hand-painted layered backgrounds and motion-ready silhouettes. Change action, direction, scale and camera geometry in every frame. No photorealism, modern concrete dam or machinery, random floating rubble, dark navy dominance, muddy shadows, literal rainbow bands, static pose, sexualized costume, phoenix tail, giant bird, gore, text, logos or watermarks." },
  { id: "curtain-dream-guzheng-sequence", group: "Classical romance", name: "Curtain Dream · 一帘幽梦", prompt: "Build a restrained 10–12-shot Chinese classical dream-poem sequence led by images rather than plot: moonlit gauze curtain breathing in a light wind; an adult woman half-seen behind the curtain; fingers resting near a closed letter without readable text; dew gathering on carved window lattice; fallen blossoms crossing a quiet courtyard; her walking beside a reflective pond; a distant adult figure appearing beyond layered curtains but never fully meeting her; two silhouettes briefly aligned through translucent silk; an empty pavilion after spring has passed; final curtain settling before pale dawn. Alternate 28–35mm garden and pavilion wides, intimate 50mm human gestures, 85mm details of eyes, hands, dew, petals, silk and reflections, plus scene-only symbolic frames. Preserve exact assigned identities, hair and wardrobe. Favor subtle movement, emotional negative space and visual rhyme; no repeated standing portraits, melodramatic crying, supernatural ghosts, imperial palace spectacle, dark horror, readable writing, text, logos or watermarks." },
  { id: "three-kingdoms-episode-sequence", group: "Historical war", name: "Three Kingdoms Episode · 三国志系列", prompt: "Build a 12–16-shot cinematic episode from the song's lyrics in late Han or Three Kingdoms China. Identify the specific campaign, political conflict or personal tragedy before choosing 2–5 face-locked heroes; never inject Zhuge Liang, Zhou Yu, Cao Cao, Huang Gai, fire ships or Red Cliffs unless the song actually requires them. Give each faction consistent armor, robes, banners, architecture, geography and military equipment. Progress through location and stakes, tactical or emotional action, one decisive turning point, and a reflective consequence. Alternate 20–28mm geography and army wides, purposeful 50mm hero actions, selective 85mm tactical details, anonymous crowd-scale frames and symbolic inserts. Every character shot must use a distinct physical action and camera geometry. No repeated standing portraits, random prominent faces, mixed factions, duplicated soldiers, fantasy magic, modern objects, text, logos or watermarks." },
  { id: "changban-white-rider-sequence", group: "Historical war", name: "Changban White Rider · 长坂白袍孤骑", prompt: "Build a 14-shot Battle of Changban sequence around Zhao Yun's rescue of the infant Liu Shan: 1) refugees, broken carts and defeated troops flee through a dust storm while Zhao Yun turns his white horse back toward battle; 2) he kneels and secures the infant's deep-red swaddling cloth inside his chest armor; 3) low frontal tracking as horse and rider charge against the human current; 4) side tracking as spear shaft blocks two weapons while the horse clears a collapsed cart; 5) close detail of dirt and restrained blood on the white robe as Zhao Yun checks the infant's breathing; 6) overhead view of one white path inside a closing black army; 7) low three-quarter spear action breaking a shield gap; 8) distant Cao officers observe without becoming portrait heroes; 9) Zhao Yun turns his body and cloak to protect the infant from arrows; 10) a seven-layer visual passage through cart, spear forest, cavalry, shields, fire camp, slope and broken bridge—never seven repeated attacks; 11) the final shield wall blocks the route; 12) horse and rider vault a fallen wagon and break through; 13) warm close-up of the living infant and Zhao Yun's exhausted eyes at dawn; 14) wide rear view of the white horse departing into pale gold. Maintain screen-direction opposition: the army and refugees flow one way, Zhao Yun the other. Change action, scale, lens, camera height and side in every frame. The infant stays physically secured and safe. No Red Cliffs fleet, fantasy, gore, repeated spear swing, random hero faces, text, logos or watermarks." },
  { id: "red-cliffs-ensemble-sequence", group: "Historical war", name: "Red Cliffs Ensemble Battle · 赤壁群像战", prompt: "Build a 12–16-shot cinematic Battle of Red Cliffs sequence for a music video. Treat Zhuge Liang, Zhou Yu, Cao Cao and Huang Gai as the only face-locked hero characters; all other soldiers are anonymous faction crowds. Distinguish Cao forces through black-red armor, dense northern formations, chained tower ships and large black banners; distinguish the Sun–Liu fleet through dark teal and bronze armor, agile river vessels and disciplined naval archers. Progress from misty Yangtze anticipation, chained Cao fleet, reading the wind, command signal and Huang Gai's approach into ignited fire ships, east-wind-driven flames, arrows through smoke, Cao Cao's retreat and a cold quiet river aftermath. Alternate monumental 20–28mm fleet wides, 50mm strategic hero actions, 85mm feather-fan, chain, fire-arrow, hand and eye details, anonymous battle-scale frames and symbolic river inserts. Every character shot must contain a distinct physical action and camera geometry. Preserve historical Three Kingdoms production design and exact assigned hero references. No repeated standing portraits, random prominent faces, mixed faction uniforms, duplicated soldiers, fantasy magic, excessive gore, modern objects, text, logos or watermarks." },
  { id: "meet-again-later-sequence", group: "Rainy reunion", name: "Meet Again, Let Go Again · 后来重逢组", prompt: "Build a complete still-image MV sequence about former classmates meeting again years later, with a distinct scene and physical action in every frame: rainy winter school-corridor memory; one student lowers their gaze as the other passes; two adults unexpectedly recognize each other at a modern bus stop; a restrained smile and brief hello beneath separate umbrellas; walking side by side through the changed old street; pausing outside a café whose sign has changed; sitting across from each other while hands stop short of touching; parallel train-platform farewell; each returning alone to ordinary life; final rain-cleared street that echoes the opening. Alternate past memory, present reunion, paired action, solitary aftermath, scene-only and symbolic detail frames. Preserve exact assigned adult identities, hairstyles and wardrobe in present-day scenes; memories show younger adult versions without school uniforms unless explicitly requested. Use varied 28–35mm environments, candid 50mm two-shots and selective 85mm eyes, umbrella grip, wet window and unfinished gesture details. No repeated standing portraits, dramatic embrace, melodramatic crying, vintage decay, text, logos or watermarks." },
  { id: "breakup-fragments-sequence", group: "Late-night heartbreak", name: "Fragments of a Breakup · 失恋碎片组", prompt: "Distribute a complete contemporary breakup-memory sequence across the stills, using a different action, location, camera side and shot size every time: switch off the apartment lights while silver city rim light remains; cross a room as cold air lifts a curtain; pour a clear drink whose reflection fractures the face; study a rain-window reflection; hover over an old contact without calling; reach toward an empty opposite chair; turn a diary page in warm memory light; sit at the bedside and steady the breath; walk through a newly cleared street as reflections dissolve; close the diary and put the phone away at pale dawn. Alternate wide environments, 50mm emotional actions, 85mm hand and eye details, scene-only frames and symbolic objects. Preserve exact assigned adult identity, hairstyle and wardrobe. No repeated front-facing standing portraits, repeated crying, oppressive black frames, vintage decay, readable phone interfaces, text, logos or watermarks." },
  { id: "rain-city-sequence", group: "Rainy missed chances", name: "Rainy City Near-Miss Sequence · 雨夜错过组", prompt: "Distribute a complete rainy-city missed-chances sequence across the stills, never repeating one pose or location: solitary bus-window reflection; warm shared-umbrella memory; opposite subway platforms; convenience-store aisle near encounter; turning too late beneath an awning; crosswalk approach divided by moving umbrellas and traffic; quiet recognition across wet asphalt; separate walk-away gestures; peaceful drizzle acceptance. Alternate characters, paired memories, scene-only frames and symbolic object details. Preserve exact assigned adult identities, hairstyles and wardrobe. Every character frame needs a distinct action, body direction, camera side, lens and shot size; no repeated front-facing standing portraits." },
  { id: "rain-bus-window", group: "Rainy missed chances", name: "Bus-Window Reflection · 雨夜车窗", prompt: "A recurring adult protagonist rides a clean present-day city bus at night, seated in profile and following rain trails beyond the window while their warm face overlaps teal and amber reflections. Use an intimate 85mm layered close-up with visible hand tension and passing-light motion; preserve exact identity, hairstyle and wardrobe. No driving, static front portrait, horror darkness or readable signage." },
  { id: "rain-shared-umbrella-memory", group: "Rainy missed chances", name: "Shared-Umbrella Memory · 共伞旧忆", prompt: "A warm memory of two recurring adults walking beneath one distinctive colored umbrella, caught mid-stride as one tilts the umbrella toward the other and their shoulders nearly touch. Use a candid lateral 50mm two-shot with amber café spill, soft rain and clear unsynchronized footsteps. Preserve both exact identities and wardrobe; affectionate, fully clothed and unposed." },
  { id: "rain-subway-opposites", group: "Rainy missed chances", name: "Opposite Platforms · 隔站相望", prompt: "Two recurring adults occupy opposite platforms of a clean modern subway station, each moving toward a different exit as a train briefly reveals then hides the other. Use a wide 35mm architectural frame with strong lateral vectors, reflective floor and faces still recognizable; preserve identities and clothing. No abandoned station, vintage train or centered fashion pose." },
  { id: "rain-store-near-miss", group: "Rainy missed chances", name: "Convenience-Store Near Miss · 便利店擦肩", prompt: "Inside a bright all-night convenience store, two recurring adults move through neighboring aisles in opposite directions, separated by one shelf; one reaches for a familiar drink just after the other's hand leaves frame. Use a layered 35mm composition with cool fluorescent white and warm street reflections. Preserve identities and wardrobe; no direct posing or duplicated faces." },
  { id: "rain-awning-turn", group: "Rainy missed chances", name: "Turning Too Late · 回头已迟", prompt: "One recurring adult steps out from beneath a rain-darkened awning while the other turns back a moment too late farther down the sidewalk. Both bodies show committed opposing strides, one head completing the delayed turn, coats and umbrella edges reacting to wind. Use a 50mm depth-layered street frame with readable faces and warm storefront light." },
  { id: "rain-crosswalk-almost", group: "Rainy missed chances", name: "Crosswalk Almost Meeting · 雨中将遇", prompt: "Two recurring adults approach from opposite sides of a contemporary city crosswalk during heavy rain, separated by flowing umbrellas and one lane of passing traffic. Capture genuine walking strides and eye contact beginning through a brief opening in the crowd. Use a slightly elevated 35mm wide frame, navy wet asphalt, amber lamps and teal reflections; preserve exact identities and clothing, with no traffic danger or static lineup." },
  { id: "rain-recognition-release", group: "Rainy missed chances", name: "Recognition and Release · 相认放下", prompt: "Across the final meters of a rain-softened crossing, the two recurring adults pause at different depths, recognize each other and exchange restrained gentle smiles without embracing. One lowers an umbrella slightly while the other exhales and shifts weight toward walking on. Use an intimate 65mm diagonal two-shot with luminous skin, wet-road bokeh and emotionally clear negative space." },
  { id: "rain-separate-dawn", group: "Rainy missed chances", name: "Separate Walk into Drizzle · 各自前行", prompt: "After recognition, the two recurring adults walk away along diverging streets as rain becomes drizzle. Show each in a different phase of a calm stride, neither looking back, with pale dawn entering beyond amber lamps and a distinctive umbrella recurring in the distance. Use a spacious rear three-quarter 35mm composition; peaceful closure, no collapse or melodrama." },
  { id: "romantic-slow-dance-sequence", group: "Romantic dance", name: "Romantic Slow-Dance Sequence · 浪漫慢舞组", prompt: "Treat the complete still-image sequence as an intimate contemporary slow dance between two recurring adults, synchronized to emotional 92 BPM pop. DISTRIBUTE DIFFERENT MOVES across the shots—never copy one pose everywhere: open side-to-side sway with joined hands; cross-step approach; gentle underarm turn; close ballroom hold with offset feet; shoulder-to-shoulder pivot; back-to-back separation with hands still linked; restrained supported dip; final release and turn-away. Every move must show planted feet, clear weight transfer, torso rotation, opposing arm mechanics, moving hair or fabric and a different camera side, height and shot size. Preserve exact identities and wardrobe; fully clothed, elegant, emotionally bittersweet, no nightclub choreography, sexualized posing or static embrace." },
  { id: "dance-cross-step", group: "Romantic dance", name: "Cross-Step Approach · 交叉步靠近", prompt: "Two recurring adults move toward one another through a slow-dance cross step: each front foot crosses diagonally, hips remain offset, shoulders rotate toward the partner and their nearly joined hands form the visual pivot. Hair and fabric trail the opposing direction. Use a low 35mm three-quarter full-body frame with feet clearly visible, preserving exact identities and wardrobe; intimate but fully clothed and non-explicit." },
  { id: "dance-underarm-turn", group: "Romantic dance", name: "Underarm Turn · 牵手转身", prompt: "Two recurring adults perform a gentle underarm turn already in motion. One partner anchors a staggered stance and raises their joined hands; the other rotates beneath the arm with one foot acting as pivot, free arm balancing and clothing tracing a circular arc. Show both faces distinctly in a 40mm medium-wide diagonal composition. Preserve exact identity, hair and wardrobe; elegant contemporary slow dance, not a static fashion pose." },
  { id: "dance-close-pivot", group: "Romantic dance", name: "Close-Hold Pivot · 贴近旋转", prompt: "Two recurring adult lovers rotate through a close slow-dance hold with bodies offset rather than pressed frontally. One hand supports the upper back, the other pair of hands extends outward; their feet point along different arcs and both torsos counter-rotate through the turn. Use a 50mm side three-quarter frame with moving fabric and luminous reflections. Preserve exact identities and clothing; fully clothed, romantic and tasteful." },
  { id: "dance-supported-dip", group: "Romantic dance", name: "Restrained Dance Dip · 轻柔下腰", prompt: "Freeze a restrained supported dance dip between two recurring adults. The supporting partner holds a wide stable stance with bent front knee and one arm securely behind the other person's upper back; the dipping partner keeps one foot planted, rear leg extended and torso forming a controlled diagonal, with faces turned toward each other. Use a low 35mm full-body frame. Preserve exact identities, hairstyles and wardrobe; elegant and non-sexualized." },
  { id: "dance-linked-separation", group: "Romantic dance", name: "Linked Separation · 牵手离场", prompt: "Two recurring adult lovers move apart at the end of a slow dance while one pair of hands remains linked. Their bodies travel in opposite directions, arms forming a long diagonal; one turns back emotionally while the other continues a committed step away. Use a spacious 50mm lateral two-shot with unequal depth and generous negative space. Preserve exact identities and wardrobe; bittersweet, physically readable and not posed." },
  { id: "heartbreak-rain-window", group: "Late-night heartbreak", name: "Rain-Window Reflection · 雨窗倒影", prompt: "A recurring adult woman sits in the rear passenger seat of a safely parked contemporary car, leaning toward the rain-covered side window while one fingertip follows a droplet. Her face and rose-violet city neon overlap naturally in the glass; shoulders curve inward but her face remains clear and recognizable. Use an intimate 85mm profile close-up, warm healthy skin against luminous rain-blue reflections, exact assigned identity, hairstyle and wardrobe. No driving, horror darkness, ghost figure, text or phone UI." },
  { id: "heartbreak-unsent-message", group: "Late-night heartbreak", name: "Unsent Message · 未发讯息", prompt: "A recurring adult woman sits inside a safely parked modern car with her phone resting on her lap, thumb suspended just above the send control while her other hand grips the edge of her sleeve. Show tense shoulders, uneven hand positions and a downward eyeline in a 50mm three-quarter medium close-up. The screen is only an unreadable soft light source; rain-blue, violet and restrained rose neon illuminate her recognizable face. Preserve exact hair and clothing. No visible interface text and no phone use while driving." },
  { id: "heartbreak-empty-seat", group: "Late-night heartbreak", name: "Empty Passenger Seat · 空座余温", prompt: "Frame the recurring adult woman beside an empty passenger seat in a clean contemporary car. She reaches across the center space toward the seat edge but stops just before contact, torso rotating and weight held back by the opposite shoulder; a familiar jacket or cold drink may remain as the sole memory object. Use a layered 35mm interior composition with luminous rain reflections, clear warm skin and meaningful negative space. Preserve exact identity and wardrobe; no vintage vehicle, decay or horror styling." },
  { id: "heartbreak-diary-floor", group: "Late-night heartbreak", name: "Diary on the Floor · 日记散落", prompt: "The recurring adult woman kneels asymmetrically on a clean contemporary apartment rug, leaning over an open diary as one loose photograph slips from the pages. One hand catches her weight while the other turns a page, creating a readable diagonal through shoulders and arms. Photograph from a high side angle with a 50mm lens, gentle piano-lamp amber against rain-blue window light, refined modern furnishings and clearly recognizable face, hair and wardrobe. No readable writing, chaotic mess, abandoned room or oppressive darkness." },
  { id: "heartbreak-neon-memory", group: "Late-night heartbreak", name: "Neon Memory Walk · 霓虹回忆", prompt: "The recurring adult woman walks past a rain-polished contemporary café window in a committed lateral stride while the glass holds a warmer reflected memory of the two assigned adult lovers once walking together. Reality moves forward and the memory faces the opposing direction; keep both identities distinct and recognizable without malformed duplication. Use a 35mm side-tracking composition, blue-violet street light, rose café reflections and exact wardrobe continuity. Romantic memory, not a ghost or supernatural apparition." },
  { id: "heartbreak-almost-calling", group: "Late-night heartbreak", name: "Almost Calling · 想拨又停", prompt: "The recurring adult woman raises a phone toward her ear, pauses halfway, then begins lowering it as her torso turns toward the empty room. Capture the middle of that action arc with one elbow bent, the other arm counterbalancing and her gaze fixed beyond frame. Use a 50mm over-shoulder composition in a bright modern apartment; the phone remains an unreadable glow. Preserve exact identity, hairstyle and outfit. No legible interface, melodramatic collapse, horror shadows or invented second character." },
  { id: "heartbreak-chorus-release", group: "Late-night heartbreak", name: "Chorus Release · 副歌释放", prompt: "Beside a safely parked contemporary car after rain, the recurring adult woman takes one decisive step into the night breeze: front foot planted, rear heel lifting, torso opening and chin rising toward distant rose neon. Her coat and hair stream gently opposite the movement. Use a low 35mm three-quarter frame with luminous wet pavement, rain-blue and violet atmosphere, warm readable skin and exact character continuity. Emotional release rather than a fashion pose; no traffic danger, crushed blacks or cyberpunk armor." },
  { id: "heartbreak-dawn-acceptance", group: "Late-night heartbreak", name: "Dawn Acceptance · 黎明放下", prompt: "At pale dawn, the recurring adult woman closes her phone, places a diary into her bag and steps out of a safely parked modern car. Freeze the transition with one foot already on the pavement, one hand on the open door and her body moving toward warm morning light. Use a spacious 35mm interior-to-exterior composition where pale gold enters the remaining rain-blue cabin. Preserve exact face, hair and clothing; calm acceptance, clean present-day China, no vintage styling or dramatic despair." },
  { id: "submerged-memory-drift", group: "Dream sequence", name: "Luminous Memory Drift · 明亮梦游", prompt: "The recurring adult character walks gently through a beautiful contemporary room filled with luminous aqua daylight, creamy white curtains and soft blush-rose reflections. Capture a natural step and a quiet affectionate glance toward the other recurring adult character; fabric moves lightly in a warm breeze and both faces remain bright, healthy and clearly visible. Use a flattering 50mm off-center frame with airy negative space. Preserve exact identities and wardrobe. Romantic dream-pop, peaceful and welcoming—no darkness, fear, isolation, ghosts, silhouettes, abandoned spaces, underwater bodies or horror imagery." },
  { id: "dream-window-approach", group: "Dream sequence", name: "Moonlit Window Approach · 月阶临窗", prompt: "The recurring adult character moves slowly toward a contemporary apartment window as a silver shaft of moonlight forms a stair-like path across the floor. Capture a real step in progress, curtain and clothing responding softly to the night air, with a 35mm environmental composition and luminous readable skin; dreamlike but physically coherent, never static or horror-like." },
  { id: "dream-almost-touch", group: "Dream sequence", name: "Almost-Touching Reunion · 梦中将触", prompt: "Two recurring adult characters move toward one another inside a lucid dream, their fingertips separated by only a breath. Both bodies lean subtly into the unfinished contact, eyes connected, with a restrained 50mm two-shot, silver-lavender moonlight and warm skin; preserve emotional negative space and avoid posed symmetry or explicit intimacy." },
  { id: "dream-orbit-embrace", group: "Dream sequence", name: "Orbiting Dream Embrace · 梦中环抱", prompt: "Two recurring adult characters hold a tender fully clothed embrace while the implied camera makes a slow circular move around them. Hair and fabric trace a gentle arc, distant lights become soft bokeh, and their faces remain recognizable in a cinematic 50mm medium two-shot; tasteful, calm and emotionally intimate." },
  { id: "dream-forehead-touch", group: "Dream sequence", name: "Forehead Touch · 额头相依", prompt: "Two recurring adult lovers stand very close with their foreheads gently touching, eyes softly closed, one hand resting naturally at the other person's shoulder and the other at the waist. Their bodies lean toward the shared contact point with relaxed asymmetry. Use a close 85mm two-shot, bright sea-glass window light, warm healthy skin and creamy highlights. Preserve both exact identities, hairstyles and complete outfits; tender and fully clothed, no sexualized framing." },
  { id: "dream-slow-dance", group: "Dream sequence", name: "Intimate Slow Dance · 贴近慢舞", prompt: "Two recurring adult lovers share a close slow dance in a bright contemporary room. One leads with a planted turning foot and supportive hand at the upper back; the other follows through a gentle torso turn, joined hands extended slightly, fabric and hair tracing the rotation. Capture the affectionate eye contact in a cinematic 50mm medium-wide frame with aqua, cream and blush reflections. Preserve exact identities and wardrobe; elegant, fully clothed and non-explicit." },
  { id: "dream-shoulder-rest", group: "Dream sequence", name: "Shoulder Rest · 肩头依偎", prompt: "Two recurring adult lovers sit closely beside a luminous window, one resting their head naturally on the other's shoulder while their fingers interlace loosely between them. Show believable weight and contact: the receiving shoulder lowers slightly, bodies angle inward, knees and arms remain naturally asymmetric. Use an intimate 65mm side two-shot with airy aqua daylight and warm blush skin tones. Preserve exact identities, hair and clothing; peaceful, affectionate and fully clothed." },
  { id: "dream-back-embrace", group: "Dream sequence", name: "Gentle Back Embrace · 身后轻拥", prompt: "One recurring adult lover approaches from behind and folds both arms gently around the other person's waist as the person in front turns their face back with a quiet smile and places one hand over the embracing hands. Make the contact, weight shift and torso rotation physically clear in a 50mm three-quarter medium shot. Bright curtains and hair move in a soft breeze; preserve exact identities and wardrobe. Romantic, secure, fully clothed and non-explicit." },
  { id: "dream-chase-light", group: "Dream sequence", name: "Chasing Vanishing Light · 追逐消逝之光", prompt: "The recurring character runs through an empty modern city street at 3:30 a.m. toward a loved one's luminous silhouette that is dissolving into moonlit particles. Show a committed stride, forward body pitch, moving coat and controlled directional blur using a low 28mm tracking frame; retain a sharp recognizable face and avoid supernatural horror." },
  { id: "dream-eyes-match", group: "Dream sequence", name: "Eyes Open / Closed Match · 睁眼别离", prompt: "Build a visual match-cut tableau: the recurring character lies or sits in the same restrained composition while a translucent trace of the loved one appears only in the reflected or dream layer. Emphasize eyelids opening into absence and closing into reunion through clean reflections and double exposure, with no duplicated malformed faces." },
  { id: "dream-dawn-farewell", group: "Dream sequence", name: "Dawn Dissolve Farewell · 黎明消散", prompt: "At pale dawn, one recurring adult character reaches gently toward the other as the loved one recedes into bright morning haze beside a window. Use a spacious 35mm composition, pearl-gray and soft peach light, restrained posture and a visible but unfinished gesture; hopeful melancholy, no dramatic collapse or dark silhouette." },
  { id: "hesitation-to-contact", group: "Romance / duet", name: "Hesitation to Contact · 欲言又止", prompt: "Two clearly adult characters stand beneath a late-summer tree one uncertain step apart. Capture a real transitional gesture rather than a pose: one begins to approach with weight moving onto the front foot while the other turns toward them, one hand half-raised and words visibly held back. Their moonlit shadows touch before their bodies do; a light jacket, hair and leaves move in the cooling breeze. Use a restrained 50mm three-quarter two-shot with warm readable faces, emotional negative space and tasteful all-ages romantic tension. For the climax, progress naturally into a spontaneous medium-wide embrace and brief cinematic kiss in silhouette—no explicit contact, provocative posing or staged front-facing stance." },
  { id: "walk-cross", group: "Everyday motion", name: "Committed walking stride", prompt: "Capture the character mid-stride crossing the frame, front foot planted and rear heel lifted, hips and shoulders counter-rotated, one arm swinging forward and the other back, clothing and hair trailing opposite the travel direction; use a low three-quarter tracking angle and leave visible space ahead of the movement." },
  { id: "turn-look", group: "Everyday motion", name: "Turn after hearing something", prompt: "Capture the instant of a fast turn already in progress: weight anchored on one foot, torso twisting before the hips, head completing the turn, hair and outer garment still sweeping through the previous direction; use an off-axis three-quarter camera with a foreground layer crossing the lens." },
  { id: "wind-balance", group: "Everyday motion", name: "Bracing into strong wind", prompt: "The character leans diagonally into a strong crosswind with knees flexed and feet staggered, one hand securing clothing while the other reaches outward for balance; hair, fabric, dust or spray stream sharply downwind; frame from a low wide angle with a tilted environmental line." },
  { id: "run-urgent", group: "Everyday motion", name: "Urgent run toward camera", prompt: "Show a full committed running stride toward and slightly past the camera, one knee driving up, opposite arm forward, rear foot airborne, torso pitched into acceleration, face sharply resolved while limbs and background carry controlled directional blur; use a low 24–28mm tracking perspective." },
  { id: "reach-connect", group: "Romance / duet", name: "Reaching hands before contact", prompt: "Two adults move toward one another with hands reaching but not yet touching, each body carrying weight onto the leading foot, shoulders angled on opposing diagonals, expressions focused on the approaching hand; use a side-on medium-wide composition with clear negative space between fingertips." },
  { id: "dance-turn", group: "Romance / duet", name: "Gentle dance turn", prompt: "Two adults perform a gentle turning step already in motion: joined hands form the pivot, one character steps around the other while fabric and hair describe a circular arc, feet remain clearly separated and weight-bearing; use a three-quarter 35mm view with an implied orbit and respectful all-ages body language." },
  { id: "walk-pair", group: "Romance / duet", name: "Walking together, unsynchronized", prompt: "Two adults walk side by side in slightly different phases of the stride, one half a step ahead and glancing back while the other catches up; joined or nearly joined hands create the emotional link, clothing reacts to forward motion; use a candid lateral tracking frame rather than a posed front view." },
  { id: "summer-tipsy-approach", group: "Romance / duet", name: "Tipsy summer approach · 微醺靠近", prompt: "Two clearly adult characters share a playful summer moment, caught as one leans closer while the other turns into the gesture with a spontaneous smile; shoulders and faces form opposing diagonals, hands remain naturally occupied with a small sparkling fruit drink or resting at their sides, hair and lightweight fabric move in a warm breeze; frame as a candid 50mm medium two-shot with sunlit backlight, lively chemistry and tasteful all-ages intimacy—no kissing close-up, bedroom context, exposed clothing or sexualized posing." },
  { id: "moonlit-shoreline-sway", group: "Romance / duet", name: "Moonlit shoreline sway · 月下摇摆", prompt: "Two clearly adult characters dance slowly at the waterline, caught midway through a gentle weight shift: joined hands extend between them, one foot traces a curve in wet sand, shoulders turn toward each other and lightweight clothing follows the sea breeze; use a fluid 35mm three-quarter two-shot with silver surf reflections, warm faces and visible footprints, preserving tasteful affectionate body language with no explicit contact, provocative pose or staged front-facing stance." },
  { id: "separate-cross", group: "Drama", name: "Passing in opposite directions", prompt: "The characters pass each other in opposite directions at different depths, both caught mid-step; one turns back while the other continues forward, creating opposing body vectors and emotional tension; use a layered 50mm composition with neither person centered." },
  { id: "drop-kneel", group: "Drama", name: "Drop to one knee", prompt: "Capture the end of a sudden drop to one knee: front foot planted, rear knee contacting the ground, torso folded forward from momentum, one hand catching balance against the surface and the other gripping clothing or an assigned prop; use a low close three-quarter angle with displaced dust, rain or leaves." },
  { id: "wuxia-launch", group: "Wuxia action", name: "Explosive wuxia launch", prompt: "Show the fighter launching from a planted rear leg, front knee driving through space, torso rotated, weapon arm or empty striking arm leading, free arm counterbalancing, robes and hair snapping behind the acceleration; include a disturbed surface and use a low diagonal 24mm action angle—never an idle stance." },
  { id: "wuxia-evade", group: "Wuxia action", name: "Low evasive sweep", prompt: "Capture a low evasive movement beneath an incoming attack: one hand or weapon guards above, torso folded and rotated, supporting leg deeply bent, free leg sweeping laterally, gaze locked on the opponent; use a ground-level wide lens with the incoming threat crossing the foreground." },
  { id: "wuxia-impact", group: "Wuxia action", name: "Two-person impact clash", prompt: "Freeze the instant two opposing attacks meet: both fighters have different readable silhouettes, bent weight-bearing legs and counter-rotated torsos; sleeves, hair, sparks, rain or debris burst outward from the impact point; use a side three-quarter wide composition that clearly shows force direction and spatial separation." },
  { id: "wuxia-land", group: "Wuxia action", name: "Hard landing aftermath", prompt: "Show the fighter immediately after a hard landing, one foot and one hand absorbing impact, rear leg extended, torso still pitched forward, face lifting toward the next threat; dust, water or broken leaves radiate from the contact point; use a very low wide camera and preserve a sharp face amid peripheral motion." },
];

function withPosePrompt(currentPrompt: string, posePrompt: string): string {
  const withoutEarlierPreset = currentPrompt
    .replace(/\s*ACTION \/ POSE PRESET:.*?(?=(?:\s+[A-Z][A-Z /-]{5,}:)|$)/s, "")
    .trim();
  return `${withoutEarlierPreset} ACTION / POSE PRESET: ${posePrompt}`.trim();
}
type SavedProject = {
  id: string;
  title: string;
  lyrics: string;
  genre: string;
  mood: string;
  voice: string;
  tempo: number;
  details: string;
  effect: string;
  cameraPreset?: string;
  audio: File | null;
  images: File[];
  reference?: File | null;
  references?: File[];
  referenceRoles?: string[];
  visualBible?: string;
  storyTreatment?: string;
  storyMode?: string;
  storyPremise?: string;
  visualIdentityId?: string;
  visualDNA?: VisualDNA | null;
  secondaryVisualIdentityId?: string;
  secondaryDnaPresetName?: string;
  fusionRatio?: number;
  fusionFocus?: string;
  ethnicCommunity?: string;
  artDirector?: string;
  storyboard?: Shot[];
  imageModel?: string;
  shotCount?: number;
  makeCover?: boolean;
  promoDescription?: string;
  englishTitle?: string;
  coverPromotion?: string;
  printLyrics?: boolean;
  englishLyrics?: string;
  lyricAuthor?: string;
  coverArtPrompt?: string;
  mainCharacter?: string;
  ethnicity?: string;
  additionalVisualPrompt?: string;
  allowHandProps?: boolean;
  compareShotIndex?: number;
  updated: number;
};
type MotionShot = {
  intent: string;
  zoom_start: number;
  zoom_end: number;
  x_start: number;
  x_end: number;
  y_start: number;
  y_end: number;
  hold_seconds: number;
  move_seconds: number;
  move_ratio: number;
  camera_move?: number;
};
type MotionPlan = {
  version: number;
  preset: string;
  customized?: boolean;
  direction: string;
  shots: MotionShot[];
};
type SavedCharacter = {
  id: string;
  name: string;
  role: string;
  ethnicity: string;
  description: string;
  wardrobe?: string;
  hairstyle?: string;
  file: File;
  updated: number;
};

const characterRoleKinds = ["Male lead", "Female lead", "Supporting character", "Child character"] as const;
function isCharacterReferenceRole(role: string) {
  return role === "Duo leads" || role.startsWith("Duo leads — ") ||
    characterRoleKinds.some((kind) => role === kind || role.startsWith(`${kind} — `));
}
function namedCharacterRole(role: string, name: string) {
  const cleanName = name.trim();
  return cleanName ? `${role} — ${cleanName}` : role;
}

const wardrobePresets = [
  ["", "Use character preset wardrobe"],
  ["keep-original", "Keep Original Clothing — from character identity"],
  ["wardrobe-reference", "Use Selected Wardrobe Reference Image"],
  ["warm-earth", "Warm Earth — ivory, camel, rust brown"],
  ["jiangnan-light", "Jiangnan Light — ivory, celadon, pale apricot"],
  ["summer-bright", "Summer Bright — white, coral, sunflower yellow"],
  ["forest-natural", "Forest Natural — cream, moss green, tobacco brown"],
  ["monochrome", "Elegant Monochrome — cream, charcoal, black"],
  ["burgundy-gold", "Burgundy & Gold — wine red, cream, muted gold"],
  ["lavender-rose", "Lavender & Rose — soft lilac, dusty rose, pearl"],
] as const;

const wardrobeDirections: Record<string, string> = {
  "keep-original": "preserve the exact original clothing visible in the selected character identity reference, including garment silhouette, layering, fabric, pattern and dominant colors; do not replace it with a palette preset or a separate wardrobe reference",
  "wardrobe-reference": "use the selected wardrobe reference image as the authoritative clothing design; reproduce its garment silhouette, neckline, sleeves, layering, fabric, pattern, trim and dominant colors while preserving the character identity photo's face, hair, age and body proportions",
  "warm-earth": "ivory linen top, camel outer layer and rust-brown trousers or skirt; no blue, teal, indigo, cyan or navy",
  "jiangnan-light": "ivory and pale-celadon layered linen with a restrained pale-apricot accent; airy, elegant, no dark blue",
  "summer-bright": "clean white top with coral and sunflower-yellow accents; youthful contemporary summer styling; no blue clothing",
  "forest-natural": "cream shirt, moss-green outer layer and tobacco-brown lower garment; tactile natural fibers; no blue clothing",
  monochrome: "cream, charcoal and black tailored separates with subtle texture; no colored blue accents",
  "burgundy-gold": "deep burgundy outer layer, warm cream inner layer and restrained muted-gold detail; no blue clothing",
  "lavender-rose": "soft lavender, dusty rose and pearl-white clothing in matte fabric; no blue, teal or cyan",
};

const hairstylePresets = [
  ["", "Use identity photo / character preset"],
  ["straight-shoulder", "Straight shoulder-length — no braids"],
  ["long-loose", "Long loose hair — no braids"],
  ["low-ponytail", "Simple low ponytail — no braids"],
  ["clean-bun", "Clean low bun — no braided strands"],
  ["short-natural", "Short natural hair"],
  ["short-crop", "Short textured crop"],
] as const;

const hairstyleDirections: Record<string, string> = {
  "straight-shoulder": "straight black shoulder-length hair with a clean natural part; completely loose and unbraided",
  "long-loose": "long loose natural hair with a simple part; completely unbraided",
  "low-ponytail": "one simple smooth low ponytail; no braided, plaited or decorative side strands",
  "clean-bun": "one clean low bun with a smooth silhouette; no braids, plaits or decorative hair strands",
  "short-natural": "short natural hair with a simple clean silhouette",
  "short-crop": "short textured crop with clean sides and no tied or braided sections",
};
type FolderProject = { title: string; updated: number; has_lyrics: boolean; audio_count: number; image_count: number };
type AudioDnaResult = {
  source: string;
  duration: number;
  sample_rate: number;
  channels: number;
  codec: string;
  clip_seconds: number;
  output: string;
  saved_path: string;
  output_duration: number;
  vocal_reduction_requested?: boolean;
  vocal_reduction_applied?: boolean;
  vocal_reduction_note?: string;
  pieces: { start: number; end: number; energy: number; character: string; file: string }[];
};

const ethnicCommunities = [
  "Miao villages in Guizhou",
  "Tibetan communities on the plateau",
  "Mongolian grasslands in Inner Mongolia",
  "Uyghur neighborhoods and oases in Xinjiang",
  "Zhuang communities in Guangxi",
  "Yi communities in Yunnan or Sichuan",
  "Dong villages and drum towers in Guizhou",
];

const builtInCharacterPresets: CharacterPreset[] = [
  { name: "Three Kingdoms · Zhao Yun · 三国志赵云", characterName: "Zhao Yun · 赵云", role: "Male lead", ethnicity: "Chinese", description: "Face-locked live-action Zhao Yun in the established Three Kingdoms cinema universe: young adult Chinese cavalry hero with a disciplined angular face, long black hair tied by a blue ribbon, silver-gray late-Han lamellar armor over deep navy layers, dirt-marked white scarf and windblown pale cloak, carrying one long silver spear. Calm, loyal and fearless rather than boastful. Preserve the exact face, hairline, blue ribbon, armor construction, cloak, colors, body proportions and spear in every shot; no fantasy aura, game armor or actor substitution." },
  { name: "Three Kingdoms · Guan Yu · 三国志关羽", characterName: "Guan Yu · 关羽", role: "Male lead", ethnicity: "Chinese", description: "Face-locked live-action Guan Yu in the established Three Kingdoms cinema universe: tall mature Chinese warrior with a weathered reddish complexion, strong dignified features, very long flowing black beard, dark-green headcloth and layered dark-green robes beneath bronze-black late-Han lamellar armor, carrying one guandao. Righteous, restrained and authoritative. Preserve the exact face, beard length, headcloth, green palette, armor, proportions and guandao across every shot; never turn him into a monster, cartoon or generic bearded soldier." },
  { name: "Three Kingdoms · Zhang Fei · 三国志张飞", characterName: "Zhang Fei · 张飞", role: "Male lead", ethnicity: "Chinese", description: "Face-locked live-action Zhang Fei in the established Three Kingdoms cinema universe: powerfully built mature Chinese warrior with broad rugged face, intense round eyes, dense short beard and tied black hair; charcoal and oxblood late-Han lamellar armor, rough dark-red cloak and one long serpent-style spear. Fierce, explosive and fearless but fully human. Preserve the exact face, beard, build, armor, colors and spear; no monster anatomy, obesity, comedy styling or fantasy game exaggeration." },
  { name: "Three Kingdoms · Zhang Liao · 三国志张辽", characterName: "Zhang Liao · 张辽", role: "Male lead", ethnicity: "Chinese", description: "Face-locked live-action Zhang Liao in the established Three Kingdoms cinema universe: lean athletic northern cavalry commander in his late 30s, sharp controlled face, trimmed mustache and short beard, tied hair beneath a dark iron Han war crown, gunmetal and deep-teal lamellar armor with restrained bronze fittings, dark-teal cloak, long cavalry spear and sheathed straight sword. Preserve exact identity, facial hair, crown, armor, teal palette, weapons and proportions; tactical and formidable, never a generic infantryman." },
  { name: "Three Kingdoms · Lü Bu · 三国志吕布", characterName: "Lü Bu · 吕布", role: "Male lead", ethnicity: "Chinese", description: "Face-locked live-action Lü Bu in the established Three Kingdoms cinema universe: exceptionally tall athletic young Chinese warrior with a striking dangerous face, long black hair beneath an ornate red-plumed Han war crown, blackened steel and dark-crimson lamellar armor, blood-red cloak and one fangtian ji halberd with crescent side blades. Magnetic, proud and menacing. Preserve exact face, hair, crown, plume, armor, cloak, proportions and halberd; no glowing magic, oversized mobile-game armor or modern celebrity likeness." },
  { name: "Three Kingdoms · Diao Chan · 三国志貂蝉", characterName: "Diao Chan · 貂蝉", role: "Female lead", ethnicity: "Chinese", description: "Face-locked live-action Diao Chan in the established Three Kingdoms cinema universe: exceptionally attractive young adult Chinese woman, about 22, with a slender oval face, softly pointed chin, slightly upturned almond eyes, delicate brows, refined nose, rose lips and a confident enigmatic half-smile. Elaborate glossy black Han court hairstyle with gold ornaments and a small purple-pink flower; regal plum, violet, muted rose and pale-lavender layered silk robes with restrained gold trim and flowing sleeves. Preserve exact face geometry, hairstyle, ornaments, full covered wardrobe, colors and graceful proportions; alluring, intelligent and politically poised, never childlike, plastic, sexualized or anime-like." },
  { name: "Rainy Reunion Woman · 雨夜重逢女主", characterName: "Yuning", role: "Female lead", ethnicity: "Chinese", description: "Chinese woman in her early 30s, refined oval face, observant dark-brown eyes, softly layered shoulder-length black hair with no braids, natural slender build; contemporary camel wool coat over a cream knit top, charcoal straight trousers, small dark leather shoulder bag; poised, intelligent and quietly nostalgic. Keep face, age, hairstyle, proportions, complete outfit and colors identical across every present-day shot; express emotion through gaze, hands and movement rather than repeated crying." },
  { name: "Rainy Reunion Man · 雨夜重逢男主", characterName: "Mingyuan", role: "Male lead", ethnicity: "Chinese", description: "Chinese man in his mid-30s, lean build, composed angular-oval face, warm dark-brown eyes, short naturally textured black hair, clean-shaven; contemporary charcoal overcoat over a muted navy knit and dark tailored trousers, simple black umbrella and understated watch; reserved warmth and mature calm. Keep face, age, hairstyle, proportions, complete outfit and colors identical across every present-day shot; no vintage styling or fashion-model posing." },
  { name: "Modern Chinese Heroine", characterName: "Lin", role: "Female lead", ethnicity: "Chinese", description: "Chinese woman in her mid-20s, softly angular oval face, expressive dark-brown almond eyes, straight black shoulder-length hair with wispy bangs, slender natural build; ivory blouse, muted teal skirt, small silver pendant; calm intelligence and restrained warmth; keep face, hair, age, proportions, wardrobe and colors identical in every shot." },
  { name: "Modern Chinese Hero", characterName: "Jian", role: "Male lead", ethnicity: "Chinese", description: "Chinese man in his late 20s, lean build, defined oval face, warm dark-brown eyes, short textured black hair, clean-shaven; pale blue shirt, charcoal trousers, weathered brown watch; thoughtful and quietly confident; keep face, hair, age, proportions, wardrobe and colors identical in every shot." },
  { name: "Jiangnan Young Woman", characterName: "Yun", role: "Female lead", ethnicity: "Chinese", description: "Young Chinese woman from Jiangnan, mid-20s, delicate oval face, clear dark eyes, long black hair in a low loose bun with one simple pale-jade hairpin; slim build; celadon cross-collar blouse and ivory ankle-length skirt in understated linen; poetic, composed presence; historically neutral styling with no fantasy ornament; lock all facial and costume details." },
  { name: "Jiangnan Young Man", characterName: "Shen", role: "Male lead", ethnicity: "Chinese", description: "Young Chinese man from Jiangnan, late 20s, refined straight brows, dark attentive eyes, lean build, long black hair tied neatly at the nape; mist-gray linen jacket over an ivory inner shirt and dark slate trousers; gentle reserved presence; historically neutral styling with no fantasy armor; lock all facial and costume details." },
  { name: "Contemporary Folk Singer — Woman", characterName: "A-Mei", role: "Female lead", ethnicity: "Chinese", description: "Chinese woman in her late 20s with a warm sun-touched complexion, round-oval face, bright dark eyes, straight black shoulder-length hair worn loose and completely unbraided, healthy natural build; regionally adaptable indigo woven jacket over a plain cream top and dark practical skirt; authentic contemporary rural styling, minimal jewelry, never a generic costume; lock identity while adapting only culturally specific details selected elsewhere." },
  { name: "Contemporary Folk Singer — Man", characterName: "A-Liang", role: "Male lead", ethnicity: "Chinese", description: "Chinese man in his early 30s with a warm sun-touched complexion, broad gentle face, dark eyes, short natural black hair, sturdy lean build; regionally adaptable deep-blue woven jacket, cream shirt and dark practical trousers; authentic contemporary rural styling, never a generic costume; lock identity while adapting only culturally specific details selected elsewhere." },
];

const builtInCharacterFilePresets: Record<string, string> = {
  "three-kingdoms-zhao-yun.png": "Three Kingdoms · Zhao Yun · 三国志赵云",
  "three-kingdoms-guan-yu.png": "Three Kingdoms · Guan Yu · 三国志关羽",
  "three-kingdoms-zhang-fei.png": "Three Kingdoms · Zhang Fei · 三国志张飞",
  "three-kingdoms-zhang-liao.png": "Three Kingdoms · Zhang Liao · 三国志张辽",
  "three-kingdoms-lu-bu.png": "Three Kingdoms · Lü Bu · 三国志吕布",
  "three-kingdoms-diao-chan.png": "Three Kingdoms · Diao Chan · 三国志貂蝉",
};

function detectEthnicCommunity(text: string) {
  const rules: [RegExp, string][] = [
    [/(苗族|苗寨|miao|guizhou.*miao)/i, ethnicCommunities[0]],
    [/(藏族|西藏|高原|tibet|tibetan|plateau)/i, ethnicCommunities[1]],
    [/(蒙古族|内蒙古|草原|mongol|inner mongolia|grassland)/i, ethnicCommunities[2]],
    [/(维吾尔|新疆|喀什|吐鲁番|uyghur|xinjiang|kashgar|oasis)/i, ethnicCommunities[3]],
    [/(壮族|广西|zhuang|guangxi)/i, ethnicCommunities[4]],
    [/(彝族|凉山|楚雄|yi people|yunnan.*yi|sichuan.*yi)/i, ethnicCommunities[5]],
    [/(侗族|侗寨|鼓楼|风雨桥|dong village|drum tower)/i, ethnicCommunities[6]],
  ];
  return rules.find(([pattern]) => pattern.test(text))?.[1] || "";
}

function songTitleFromFilename(filename: string) {
  const title = filename.replace(/\.[^.]+$/, "").trim();
  return title || "Untitled Song";
}

const visualDnaPools = {
  paletteProgression: [
    "burnished gold and burgundy → rain-washed steel blue → quiet apricot dawn",
    "chalky pastels → saturated electric primaries → near-monochrome silver",
    "forest green and tobacco brown → bruised violet twilight → clean winter white",
    "high-key cream and coral → sodium-vapor amber → deep cobalt with one warm practical",
    "black, emerald and brass → desaturated concrete gray → pale cyan and soft rose",
    "sun-bleached earth tones → storm-green shadows → luminous honey and dusty blue",
  ],
  cameraLens: [
    "observational handheld 35mm; intimate 85mm close-ups; finish on a patient locked 24mm wide",
    "precise dolly and symmetrical 40mm frames; rare 18mm distortion only at emotional breaks",
    "long-lens 135mm compression through foreground layers; restrained slow push-ins",
    "wide 28mm proximity, low camera height and drifting lateral moves; no aerial establishing shots",
    "static medium-format formality with shallow-focus 65mm portraits and deliberate rack focus",
    "energetic shoulder-mounted 32mm early, stabilizing into centered 50mm tableaux by the ending",
  ],
  worldDesign: [
    "contemporary port city; humid summer night → hard rain → clearing seaside morning; glass, brass and worn wood",
    "late-1980s industrial suburb in dry winter; fluorescent offices, tiled passages and faded domestic interiors",
    "near-future mountain town during persistent fog; analog machinery, handmade signage and mineral surfaces",
    "mid-century coastal resort off-season; strong wind, empty ballrooms, salt-stained concrete and linen",
    "present-day river district in autumn drizzle; bookshops, ferries, modest kitchens and weathered brick",
    "timeless rural highland after snowfall; dark timber, wool, paper lanterns and sparse utilitarian rooms",
  ],
  editingComposition: [
    "dense overlapping frames and brisk inserts gradually open into long, spacious single-subject compositions",
    "measured eight-second tableaux interrupted by short rhythmic detail clusters at each chorus",
    "elliptical match cuts across time; subjects begin edge-framed and move toward calm central symmetry",
    "fast lateral movement in verses, abrupt stillness at hooks, then increasingly generous negative space",
    "repeated architectural frames evolve through blocking; cuts land on gestures rather than lyric keywords",
    "fragmented close details become complete wide scenes; final act uses fewer cuts and longer visual breaths",
  ],
  imageTexture: [
    "restrained 35mm grain, gentle halation, imperfect gate weave and softly rolled highlights",
    "clean large-format digital detail with subtle diffusion, deep color separation and no artificial grain",
    "layered paper collage, torn fibers, printed ink misregistration and selective photographic fragments",
    "matte gouache illustration with dry-brush edges, visible paper tooth and controlled color blocking",
    "silver-rich monochrome photography with hand-tinted color accents and tactile darkroom texture",
    "handcrafted animation texture: clay, felt, painted card, miniature practical light and shallow depth",
  ],
};

const builtInVisualDnaPresets: VisualDnaPreset[] = [
  {"name": "南中烈焰 · 真人玄幻电影版", "dna": {"seed": "NANZHONG-LIVE-ACTION-FANTASY-01", "paletteProgression": "保留本镜原定时段、天气和光源，火夜仍为夜景，不以统一日光替换。真实成年演员保持自然肤色。祝融沿用原设计的朱红、孔雀青绿与古金；白毛领保留毛丝与高光细节。藤甲和手持藤编圆盾以蜂蜜棕编织为底，虎面彩绘采用用户盾牌参考中的红、黄、深绿近黑，不把彩绘变成金属盾；士兵以克制的暗红或靛蓝布料作辅色。岩石保留冷蓝灰，植被保留深绿；以明暗层次、冷暖和材质差异分离人物与背景。火光只局部染暖邻近面部、盔甲和藤条，远景保持场景自身光色。禁止全画面泛黄褐、过饱和与白色高光溢出。场景之间按既定昼夜与剧情变化，不用统一滤镜覆盖全片。", "cameraLens": "保留各镜已定义的摄影、构图、轴线与景别；不套用其他歌曲的镜头分配。", "worldDesign": "保留南中山口、山路、军营与人物动作；藤编与虎面彩绘参考仅控制盾牌材质和纹样，不控制演员、服装或字幕。", "editingComposition": "沿用48镜179.96秒时间表；人驱动叙事，景物与道具服务人物；首帧单一静止状态，视频单一可行动作过程。", "imageTexture": "真人中国玄幻史诗电影风格：真实成年演员面部与皮肤、自然人体结构、华丽但可触的金属与织物、戏剧性电影光线。祝融保留原插画的火焰羽冠、白毛领、金肩甲及青绿红金服装设计；不用普通藤甲替换主角服装。士兵另穿编织藤甲。非卡通、非动漫、非塑料游戏渲染。 空气通透，无全屏白雾；军用烽火仅有光源附近的局部烟柱。", "locked": true}},
  { name: "Northern Expedition · Against the Wind", dna: { seed: "THREE-KINGDOMS-NORTHERN-EXPEDITION-01", paletteProgression: "Hanzhong midnight ink-blue, iron gray and muted Shu crimson → Qishan snow white, cold slate and weathered bronze → Wei River predawn cyan → restrained banner red and first-light pale gold; faces remain naturally warm and readable, with victory expressed through increasing light rather than fantasy color", cameraLens: "inherit the Three Kingdoms series grammar: 20–28mm fortress, pass and army geography; purposeful 35mm horse-height and soldier-height lateral tracking compositions; controlled 50mm command and handoff actions; selective 85mm eyes, feather fan, map, command tally, reins and torn supply details. Preserve one dominant northward screen current and reserve the final pullback for release", worldDesign: "historically grounded Shu Han Northern Expeditions: Hanzhong walls, timber command hall, Qishan snow ridges, steep plank and mountain roads, damaged supply carts, disciplined Shu camps, Wei River flats and distant northern fortification silhouettes. Tactile rammed earth, timber, bronze, lacquer, silk standards and lamellar armor. Zhuge Liang remains face-locked in indigo and silver-gray; Jiang Wei in silver-gray light armor; Wei Yan in dark red; enemy Wei formations stay distant and anonymous", editingComposition: "14-beat resolve arc informed by the KG: establish adversity, isolate decision, show command as physical cause, let army response become effect, insert a stillness comma before each chorus surge, pass intention from Zhuge Liang to Jiang Wei through reaction-before-response, use Wei Yan as a sharp diagonal action accent, then increase banner height, horizon visibility and negative sky space until the final northward release. Alternate geography, character action, tactile evidence and crowd consequence; never repeat a static hero portrait", imageTexture: "inherit large-format Three Kingdoms historical cinema: physically believable skin, fabric, metal, snow, dust and wind; restrained 35mm grain, practical torchlight, dawn backlight, volumetric weather and crisp anatomical action. No magical aura, blue energy, mobile-game armor, glossy fantasy rendering, frail deathbed imagery, duplicated soldiers, excessive gore, text, logos or watermarks", locked: false } },
  ...landmarkCityDnaPresets,
  { name: "Taiwan Winter Rain · 淋过冬天的人", dna: { seed: "TAIWAN-WINTER-RAIN-01", paletteProgression: "winter soft overcast gray-blue, damp brown and old-stairwell tungsten → summer faded leaf green, washed cream and pale gold → ending rain-dark deep green, wet earth brown and warm clean morning light; natural readable skin throughout", cameraLens: "mostly locked 28–35mm environments and patient 50mm follow shots; selective 85mm inserts of raindrops, cup rim, hands, curtain, empty chair and moving light; lead near frame edges with generous negative space; never a row of centered portraits", worldDesign: "lived-in contemporary Taiwan without tourist spectacle: modest tiled stairwell, rain-dark residential alley, bus or local-train window, convenience-store spill light, ordinary small room, street corner, receding fields and wet soil after rain. Wind moves bare branches, curtain and clothing edges. The secondary adult exists only as back, shoulder, hands, sleeve, silhouette or fragmented reflection, never a complete face", editingComposition: "10-beat seasonal memory arc: early winter rain, a door admitting warmth, partial shared table memory, solitary wet lanes, rain-glass overlap, failed attempt to catch light, extended summer travel, unnamed empty afternoon, peaceful return without searching, then camera releases the woman and settles on sunlit wet earth. First chorus reaches for light; final chorus lets light remain underfoot", imageTexture: "honest Taiwanese independent-film realism, gentle 35mm grain, soft cloudy latitude, practical stairwell and convenience-store light, restrained halation, unretouched natural skin and fabric, quiet observational imperfection; never glossy advertising, beauty retouching, teal-orange blockbuster grading, melodrama or nostalgic sepia", locked: false } },
  { name: "Guan Yu · Bronze, Jade and Winter", dna: { seed: "GUAN-YU-CRESCENT-BLADE-01", paletteProgression: "peach-blossom pink, warm wine amber and spring green for the oath → bronze-gold, deep Han red, smoke black and steel gray for battle → restrained jade-teal, dark blue-green cloth and sunset copper for the journey → winter blue, ash gray and fading crimson near Maicheng → pale gold and quiet peach blossom in remembrance", cameraLens: "24–28mm anamorphic battlefield, fortified-pass and cavalry geography; low 35mm tracking beside Red Hare; controlled 50mm hero actions; 65–85mm phoenix eyes, beard, reins, hands, gold seal, letter and blade engravings; one overhead route view; slow motion reserved for one decisive impact", worldDesign: "historically grounded late-Han road epic with Cao camp, fortified passes, rammed-earth walls, mountain roads, temple courtyard, burning guesthouse, winter fields and Yellow River ferry. Face-locked Guan Yu is about 35, tall and powerful, with stern phoenix eyes, long dense black beard, dark-gold dragon lamellar armor over deep blue-green robes. Lock one Green Dragon Crescent Blade and one chestnut-red Red Hare with narrow white forehead marking. The two imperial sisters travel respectfully in a modest protected carriage", editingComposition: "forward-moving journey governed by screen direction: Guan Yu travels left-to-right while obstacles oppose right-to-left. Each gate uses different geography, weather, defensive tactic and dramatic action. Alternate monumental road geography, horse-level movement, controlled hero action, human pauses and tactile oath objects; build from departure through five distinct barriers to an open-river final release", imageTexture: "ultra-realistic large-format historical cinema, physically based metal, leather, horsehair and layered fabric, natural skin, volumetric dust and smoke, restrained 35mm grain and anamorphic bloom. Jade-teal is only blade reflection, impact spark, dust refraction or brief lens flare; no solid aura, energy beam, magic circle, glossy game armor, opera makeup, repeated pose, text, logos or watermarks", locked: false } },
  { name: "Quiet Farewell · Amber Autumn Restraint", dna: { seed: "QUIET-FAREWELL-AMBER-01", paletteProgression: "warm amber sunset, ivory and muted camel intimacy → misty blue-gray emotional distance with restrained dark-wine accents → pale gold morning acceptance; bittersweet, warm and readable, never bleak or neon", cameraLens: "28–35mm early-autumn city, café, station, riverbank and street geography; purposeful 50mm paired profiles, walking and release gestures; selective 85mm eyes, hands, unsent message, returned keepsake and reflections; use glass, doorways and negative space to express separation", worldDesign: "contemporary Chinese city in early autumn with a quiet apartment and piano, understated café, tree-lined street, transit platform or station exit, riverbank and soft morning neighborhood. Female lead wears an ivory knit, light camel coat and mist-blue skirt; male lead wears a charcoal coat and white shirt. A new adult partner appears only as a distant or softly obscured silhouette and never replaces the emotional point of view", editingComposition: "12 lyric-led tableaux moving from private rehearsal and restrained closeness to release, distance, four-season passage and peaceful acceptance. Increase negative space as the relationship separates; use visual rhymes between hands that almost meet, divided reflections, receding backs and changing leaves. Change action, scale, direction, camera side and spatial relationship in every frame", imageTexture: "cinematic modern Chinese romantic realism with natural skin, gentle window light, soft highlight halation, shallow depth of field, subtle fine film grain and elegant uncluttered composition. Quiet emotion lives in gaze, breath, hands and movement; no glossy fashion shoot, repeated crying, plastic skin, neon cyberpunk, fantasy effects, text, logos or watermarks", locked: false } },
  { name: "Taiwan · Rain, Rail and Pacific Light", dna: { seed: "TAIWAN-ISLAND-CINEMA-01", paletteProgression: "humid jade and pale concrete morning → rain-polished teal, warm tungsten and muted coral city night → rice green and railway blue → Pacific turquoise, cloud white and apricot coastal sunrise", cameraLens: "24–35mm environmental views for Taipei arcades, local rail, hillside lanes, river and coast; candid 50mm walking, eating, waiting and riding actions; selective 85mm rain trails, hands, train-window reflections, ceramic bowls and wind-touched fabric; natural eye-level and moving lateral compositions", worldDesign: "lived-in contemporary Taiwan: tiled apartments, covered urban arcades, restrained scooter traffic, local railway platforms and carriages, green mountain edges, Jiufen-inspired hillside lanes without copied signage, warm neighborhood eateries, Tamsui riverside, east-coast cliffs and turquoise Pacific water, rice fields, respectful temple forecourts and dense blue-hour rooftops. Humid subtropical air, layered infrastructure and human-scale detail; never a generic neon metropolis", editingComposition: "12 lyric-responsive scenes that travel from private city morning through rain, rail and hillside memory toward open river and Pacific release. Alternate human action, paired interaction, solitary transition, moving transport, scene-only geography and symbolic detail. Change location, time, scale, camera side, movement direction and focal distance every shot; use train windows, rain glass and water as visual rhymes", imageTexture: "cinematic contemporary Taiwanese drama realism, natural East Asian skin, soft overcast daylight, warm practical lamps, gentle highlight bloom, subtle 35mm grain, moist air and tactile lived-in surfaces. Restrained romance and quiet observation; no tourism-ad gloss, exaggerated cyberpunk, political imagery, flags, stereotyped costumes, repeated portraits, readable text, logos or watermarks", locked: false } },
  { name: "Jingwei · Sea Defiance Cinema", dna: { seed: "JINGWEI-FULL-SPECTRUM-ANIME", paletteProgression: "radiant gold-orange and coral sky light → turquoise, jade-cyan and emerald surf → cobalt and ultramarine depth → restrained violet and magenta bioluminescent accents → luminous white spray with vermilion ribbons and Jingwei's red feet; use the full spectrum as natural refraction and atmospheric light while keeping cyan dominant, never dark or muddy", cameraLens: "18–24mm extreme bright coastal, underwater and mythic-engineering wides; 24mm low heroic sea-fork actions that reveal the growing stone array and wood dam; 35mm wave-level and underwater tracking; 50mm physical struggle, transformation, spell casting, launch and release actions; selective 85–100mm anime eye, patterned crown, white beak, red talon, fork engraving, branch, stone and water-impact details", worldDesign: "a luminous Chinese mythic world from the Classic of Mountains and Seas: Fajiu Mountain with zhe trees, jade-cyan East Sea, black rock towers, enormous waves, radiant cloud fields and a vast underwater canyon with arches, drifting branches, stones, silver fish, delicate fantasy sea plants, refracted sunlight and restrained bioluminescence. Nüwa is the young adult daughter of the Flame Emperor in a modest turquoise, ivory and vermilion ancient outfit. Her magic weapon is one elegant Chinese three-pronged sea-fork of pale jade, dark bronze and silver with wave-scroll engravings and vermilion bindings. Its water magic transforms stones into an organized 镇海巨石阵 breakwater foundation and branches into an interlocking wooden dam; both structures must look physically coherent and redirect the current. Jingwei stays compact and crow-sized with patterned head, white beak and red feet, never a phoenix", editingComposition: "14 escalating narrative tableaux: bright coastal journey, physical drowning, full-body underwater descent, eye-match transformation, first flight, repeated branch-and-stone journeys, violent setbacks, sea-fork awakening, magic stone multiplying into an ordered stone array, branch expanding into a wooden dam, visible current diversion and a brilliant unresolved return. Show transformation stages from one object near the weapon to a completed structure in the distance. Alternate immense environment wides, kinetic cel-animation action, intimate closeups and symbolic inserts; change scale, direction, height and camera side on every shot", imageTexture: "premium theatrical 2D Chinese fantasy animation: crisp expressive anime faces, clean intentional outlines, simplified cel-shaded skin, graphic hair locks, flowing ribbon arcs, two-to-three-tone fabric shadows and richly hand-painted layered environments. Use volumetric sunlight, stylized water caustics, bubbles, spray, cyan-white magic ribbons, gold energy veins and restrained violet particles with clean animation color separation. No photoreal skin, 3D render, modern concrete dam, British Stonehenge, machinery, random floating rubble, dark navy dominance, muddy shadows, literal rainbow bands, sexualized costume, phoenix design, giant magical bird, text, logos or watermarks", locked: false } },
  { name: "Curtain Dream · Guzheng Romance", dna: { seed: "CURTAIN-DREAM-GUZHENG-MOON-DEW", paletteProgression: "pearl ivory, celadon and soft moon-blue → restrained blossom pink and warm candle amber at the emotional center → pale lavender-gray and dawn silver; luminous and airy, never muddy or horror-dark", cameraLens: "poetic 28–35mm pavilion and Jiangnan garden frames, intimate 50mm side profiles and paired silhouettes, selective 85mm details of eyes, hands, silk curtain, dew, petals and water reflections; layered foreground gauze creates gentle reveals", worldDesign: "timeless refined Jiangnan garden and scholar's residence: moon window, carved lattice, translucent silk curtains, quiet pavilion, pond, stone path, flowering branches and modest classical furnishings; elegant adult wardrobe in ivory, celadon and dusty rose with restrained embroidery; no imperial throne room, fantasy palace, modern objects or visual clutter", editingComposition: "10–12 lyric-led still tableaux using curtain, window, reflection, falling blossom and seasonal change as visual rhymes; imply longing and possible reunion through distance, occlusion and aligned silhouettes rather than complicated plot; every shot changes scale, direction, foreground layer and gesture", imageTexture: "luminous cinematic Chinese romantic realism with fine silk, mist, moonlit skin, soft halation, delicate film grain and restrained ink-wash atmosphere; graceful but photographic, no plastic donghua faces, gothic horror, heavy black shadows, static fashion lineup, text, logos or watermarks", locked: false } },
  { name: "Three Kingdoms · Historical Series Cinema", dna: { seed: "THREE-KINGDOMS-SERIES-LATE-HAN", paletteProgression: "episode-led natural color: restrained ink-blue, earth, lacquer black, muted faction colors and bronze → controlled fire, banner or imperial accents at the turning point → smoke-softened or dawn-toned aftermath; preserve readable faces and practical light", cameraLens: "20–28mm geography, army, river, fortress and court wides; purposeful 50mm strategy and conflict actions; selective 85mm details of eyes, hands, seals, maps, weapons, reins, armor and meaningful episode objects; camera direction follows the episode rather than repeating hero portraits", worldDesign: "historically grounded late Han and Three Kingdoms China with episode-appropriate rivers, passes, walled cities, camps, courts, villages, ships and roads; tactile timber, rammed earth, silk standards, lacquer, bronze and lamellar armor; each faction receives consistent but episode-specific visual coding; no modern objects, European armor, fantasy magic or generic game costumes", editingComposition: "12–16 distinct lyric-led tableaux that establish place and stakes, develop strategy or relationships, reach one decisive action and show its human consequence; select only 2–5 named face-locked heroes required by the lyrics, with all other figures anonymous; alternate hero action, crowd scale, geography and symbolic detail while changing action, scale, camera side and spatial vector", imageTexture: "large-format historical cinema, tactile fabric, wood, metal, weather, smoke and terrain, restrained fine grain, practical motivated lighting and crisp anatomical action; dignified historical realism, no static lineup, duplicated troops, excessive gore, glossy mobile-game finish, text, logos or watermarks", locked: false } },
  { name: "Changban · White Rider Rescue", dna: { seed: "CHANGBAN-WHITE-RIDER-208", paletteProgression: "cold Jingzhou gray, dry earth and retreat dust → lacquer black, iron gray and restrained dark-red Cao pressure → silver armor and dirty white robe cutting through the formation → deep-red swaddling with a small warm-gold life accent → pale blue and hopeful gold dawn; keep Zhao Yun and the infant readable, never drown the frame in fire-red", cameraLens: "24mm low battlefield geography and reverse-charge wides; 35mm horse-level lateral tracking through carts, cavalry and shield gaps; purposeful 50mm protection and breakthrough actions; selective 85mm details of focused eyes, spear grip, scratched armor, reins, swaddling cloth and breathing infant; one overhead black-army/white-path composition and restrained long-lens compression of overwhelming numbers", worldDesign: "historically grounded Changban in late Han China, 208 CE: dusty open slopes, dry grass, refugee columns, broken wooden carts, torn Han standards, anonymous Cao infantry, cavalry and shield formations, distant camp smoke and restrained Jingzhou fortification silhouettes; Zhao Yun wears dirt-streaked white battle robes with silver-gray lamellar armor over deep teal, carries a long silver spear, rides one strong white horse and keeps infant Liu Shan secured in a deep-red swaddle; no ships, palace spectacle, fantasy, Japanese or European armor", editingComposition: "14 escalating lyric-led tableaux governed by reverse flow: refugees and Cao forces travel one direction while Zhao Yun repeatedly advances against them. Move through the decision to turn back, securing the infant, reverse charge, distinct cart/spear/cavalry/shield breakthroughs, a brief breathing check, overhead isolation, final vault and dawn escape. Alternate geography, committed full-body horse action, protective gestures, anonymous army scale and symbolic details; never repeat the same spear swing, centered portrait or camera side", imageTexture: "large-format historical war cinema with tactile dust, scratched silver metal, leather tack, horsehair, sweat, layered cloth and restrained blood staining; practical sun shafts through smoke, controlled highlights, fine film grain and ink-like dust separation. Crisp physical contact and weight, dignified heroism without glossy mobile-game polish, fantasy aura, excessive gore, duplicated soldiers, text, logos or watermarks", locked: false } },
  { name: "Red Cliffs · Ensemble War Cinema", dna: { seed: "RED-CLIFFS-ENSEMBLE-208", paletteProgression: "cold ink-blue river mist and desaturated steel before battle → black-red military tension under torchlight → copper, vermilion and ember-gold fire climax → pale smoke-gray and quiet steel-blue aftermath; keep faces readable and fire physically motivated", cameraLens: "monumental 20–28mm Yangtze and fleet wides, low tracking beside advancing fire ships, disciplined 50mm command actions, 85mm tactical details of feather fan, chain, rope, fire arrow, eyes and gripping hands, rare overhead geography shots, foreground banners or smoke creating motivated transitions", worldDesign: "historically grounded late Han China at Red Cliffs: broad Yangtze water, rocky banks, chained northern tower ships, agile southern vessels, wooden command decks, lamellar armor, lacquered shields, silk standards, bronze fittings, oil, rope and fire arrows; Cao army uses black-red visual coding and dense formations, Sun–Liu forces use dark teal and bronze with naval mobility; no modern objects, European armor, fantasy magic or generic game costumes", editingComposition: "12–16 distinct lyric-led tableaux progressing through anticipation, strategy, false surrender, ignition, east-wind escalation, fleet collapse, retreat and silence; alternate hero action, anonymous crowd scale, environmental geography and symbolic detail; only Zhuge Liang, Zhou Yu, Cao Cao and Huang Gai receive face prominence; every shot changes action, scale, camera side and spatial vector", imageTexture: "large-format historical war cinema with tactile wood, silk, smoke, wet armor and river reflections, restrained fine grain, practical firelight, volumetric mist and crisp anatomical action; anonymous crowd faces remain subordinate and non-duplicated; no static hero lineup, excessive gore, glossy mobile-game finish, text, logos or watermarks", locked: false } },
  { name: "Rain Returned, Time Moved On · 雨归人已远", dna: { seed: "MEET-AGAIN-LATER-18", paletteProgression: "warm muted amber, faded cream and soft winter brown in youthful memories → luminous rain navy, wet asphalt blue and streetlamp gold at the adult reunion → quieter pearl gray and pale apricot after the second farewell; skin remains warm and readable throughout", cameraLens: "28–35mm environmental views of school corridor memory, bus stop, changed old street, café and train platform; candid 50mm adult two-shots with unequal depth and emotional negative space; selective 85mm details of recognizing eyes, umbrella hands, café glass, stopped fingertips and departing reflections; never repeat camera side, distance or pose", worldDesign: "present-day East Asian city layered with restrained late-1990s or early-2000s memory cues: clean contemporary bus stop, renovated old commercial street, intimate modern café and active railway platform, with rain as the visual bridge between periods; mature contemporary coats and current infrastructure in present time; no abandoned spaces, decayed vehicles or costume-drama nostalgia", editingComposition: "proven nine-beat still-MV structure: cover image, rainy youth memory, unexpected adult recognition, shared walk, changed street, quiet café conversation, double-time memory reflection, platform farewell and solitary walk-away; repeat rain, umbrellas and an old melody as motifs while alternating paired scenes, individual reactions, location wides and object details", imageTexture: "cinematic 35mm-inspired realism with restrained grain, realistic rainfall, warm tungsten reflections, soft highlight bloom and gentle memory diffusion; past is warmer and slightly softer, reunion is vivid and rain-luminous, ending is calm and clean; no heavy noir, cyberpunk saturation, excessive haze, repeated crying, text, logos or watermarks", locked: false } },
  { name: "After Midnight, Still Loving · 深夜未断", dna: { seed: "MIDNIGHT-STILL-LOVE-27", paletteProgression: "luminous ice blue, silver gray and transparent glass highlights in the solitary opening → warm amber and faded rose inside memory fragments → pearl gray and pale apricot at dawn; nocturnal and heartbroken but faces remain warm and readable, never predominantly black", cameraLens: "spacious 35mm views of the empty modern room and rain-cleared street; off-center 50mm solitary environmental portraits; selective 85mm details of eyes, fingers, glass reflections, diary pages and a phone being put away; use reflections and foreground objects while changing camera side, height and distance between shots", worldDesign: "present-day China: a clean contemporary apartment, rain-covered window, refined late-night lounge or dining corner, empty chair, modern city street and pale dawn rooftop; current wardrobe, glassware, phone and furniture with well-maintained surfaces; no vintage train, retro décor, distressed room, decay or historical styling", editingComposition: "simple lyric-led emotional fragments rather than a complicated plot: darkness after the lights go out, cold air and clear glass, fractured reflections, an unsent call, the empty chair, a diary memory, restrained bedside grief, then a rain-cleared walk and dawn release; alternate human action, empty space, reflection and object detail so consecutive images never repeat the same pose or composition", imageTexture: "refined modern digital cinema with fine restrained 35mm grain, soft halation, natural warm skin, realistic wet glass, transparent highlights and gentle optical diffusion; memory fragments are warmer and softer while the present is crisp and cool—no oppressive darkness, horror, excessive crying, static fashion posing, text, logos or watermarks", locked: false } },
  { name: "Right Person, Wrong Timing · 雨夜错过", dna: { seed: "RAIN-CITY-NEAR-MISS-37", paletteProgression: "cold luminous navy, charcoal and wet-asphalt blue in solitary opening frames → warm amber, muted peach and soft cream in shared memories → saturated teal reflections and controlled rose accents at the crosswalk climax → softened blue-gray drizzle and pale apricot dawn at acceptance; faces remain warm and readable throughout", cameraLens: "layered 35mm bus, subway, convenience-store and crosswalk environments; candid 50mm memory two-shots; selective 85mm details of rain trails, breath, umbrella grip, eyes and wired earphones; alternate lateral tracking geometry, opposing depths, reflections, foreground umbrellas and one elevated crosswalk wide, never repeating the same camera side or portrait scale", worldDesign: "present-day East Asian city during one heavy rainy night: clean public bus, modern subway platforms, bright all-night convenience store, intimate café awning and broad pedestrian crossing with wet reflective asphalt; contemporary wardrobe and one distinctive colored umbrella or wired-earphone motif connect past and present; no vintage vehicles, decay, abandoned streets or futuristic cyberpunk clutter", editingComposition: "simple lyric-led near-miss structure: lonely transit opening, three warm shared memories, alternating same-city parallel actions, subway and shop near encounters, turning too late, crosswalk almost-meeting, quiet recognition without reunion, then diverging walk-away and drizzle acceptance; vary character A, character B, paired memory, scene-only and object-detail images so consecutive shots never share the same pose, location, lens or blocking", imageTexture: "polished cinematic 35mm realism with fine restrained grain, realistic rain streaks, wet-road reflections, soft neon bokeh, subtle halation and gentle optical diffusion; memory is warmer and slightly softer while present time is crisp and cool, with natural anatomy and skin—no horror blacks, melodramatic crying, static fashion poses, excessive lens flare, text, logos or watermarks", locked: false } },
  { name: "Neon Heartline · 霓虹心线", dna: { seed: "NEON-HEARTLINE-92", paletteProgression: "luminous rain blue, soft violet and warm natural skin in restrained verses → rose-pink neon, café amber and brighter facial light through each chorus → pale gold and clean pearl-blue at dawn; bittersweet and nocturnal but never underexposed, horror-dark or dominated by black", cameraLens: "35mm views of present-day city roads, cafés, parked-car interiors and apartments; expressive off-center 50mm character frames and selective 85mm details of eyes, fingertips, rain, phone glow and diary pages; gentle lateral motion in verses, closer rhythmic cuts in choruses and wider breathing space at the ending", worldDesign: "present-day China with clean contemporary parked cars, modern ergonomic interiors, rain-lit elevated roads, refined cafés, luminous apartment windows and polished wet streets; current phones and wardrobe, well-maintained surfaces and tasteful urban production design; no vintage cars, worn furniture, abandoned rooms, decay or historical styling", editingComposition: "a concise lyric-led heartbreak montage: rain-window isolation, an unsent message, meaningful empty passenger seat, diary memory, café-window reflections, an almost-made call, decisive chorus release and a dawn exit; repeat visual motifs of rain droplets, paired versus single seats and signal-like reflections while varying wide, medium, close-up and object detail coverage", imageTexture: "polished modern Mandopop digital cinema with gentle optical diffusion, subtle fine grain, realistic wet-glass reflections, restrained synth-like light trails, smooth highlight bloom, natural skin and strong stereo-like visual layering; no full-screen interfaces, excessive holograms, dark cyberpunk, ghost imagery, distorted faces, text, logos or watermarks", locked: false } },
  { name: "Submerged Unlived Memory · 沉水未竟回忆", dna: { seed: "SUBMERGED-MEMORY-0330", paletteProgression: "bright sea-glass aqua, powder blue, creamy white and warm natural skin → blush rose, soft coral and champagne highlights during reunion → luminous pearl and pale peach at dawn; high-key, airy and romantic in every phase, never petroleum-dark, murky, gray-green or underexposed", cameraLens: "graceful 35mm views of elegant lived-in rooms and clean glowing city windows, flattering off-center 50mm portraits and 85mm details of eyes, fingertips, fabric and reflected light; slow lateral drift and gentle push-ins with both characters clearly illuminated and emotionally approachable", worldDesign: "present-day stylish apartment, glass conservatory, softly lit café window and clean riverside promenade; translucent ivory curtains, polished glass, fresh flowers, pale wood and sunlit water-like reflections create dreaminess without literal submersion; spaces feel inhabited, safe and beautiful; preserve assigned faces, hairstyles and exact clothing", editingComposition: "elliptical romantic dream-pop memories: warm shared glances, almost-touching hands, walking through curtains, a gentle embrace, reflections connecting two places, waking beside an open sunlit window and a hopeful peach dawn; express longing through distance and repetition without empty abandoned rooms, disappearing bodies, threatening pursuit or ghostlike figures", imageTexture: "luminous velvety dream-pop cinema with soft optical diffusion, delicate 35mm grain, creamy highlight bloom, clean glass reflections and subtle pastel light ripples; fresh, intimate and tender, explicitly avoiding horror, suspense, gothic contrast, sickly skin, deep shadows, fog figures, distorted faces, text, logos or watermarks", locked: false } },
  { name: "Dream Debt · 梦里偿还", dna: { seed: "0330-SILVER-RETURN", paletteProgression: "luminous indigo night, moon-silver and soft lavender with warm natural skin → a restrained pale-gold bloom whenever the lovers reunite in dreams → pearl gray and light peach at dawn; nocturnal but never crushed, horror-dark or dominated by cold blue", cameraLens: "35mm environmental views of windows and empty 3:30 a.m. streets, intimate 50mm adult two-shots and selective 85mm details of eyes, fingertips, curtains and reflections; slow approaches and gentle orbiting frames in sung sections, then purposeful lateral tracking and match cuts during the English rap", worldDesign: "present-day East Asian city at 3:30 a.m.; clean contemporary apartment, moonlit window, translucent curtains, quiet modern street and realistic bedroom or sitting area; dream space transforms moonlight into a subtle silver stairway and uses reflections rather than fantasy architecture; preserve assigned faces, hairstyles and exact clothing through reality and dream", editingComposition: "a simple lyric-led reality/dream alternation: wake alone, follow moonlight toward the window, reunite at almost-touching distance, hold a brief dream embrace, chase vanishing light through the rap, match open eyes to an empty room and closed eyes to reunion, then dissolve the loved one into dawn; choruses draw closer while waking shots restore negative space", imageTexture: "polished cinematic realism with restrained fine 35mm grain, soft highlight diffusion, clean glass reflections, delicate double exposure and subtle moonlit halation; emotionally lucid and romantic, avoiding heavy fog, gothic styling, surreal facial distortion, excessive particles, static fashion poses, text, logos or watermarks", locked: false } },
  { name: "Moonlit Amber Farewell · 月下琥珀离歌", dna: { seed: "LATE-SUMMER-AMBER-28", paletteProgression: "warm apricot sunset, dry grass gold and gentle leaf green → luminous blue-green moonlight with warm natural skin → silver-gray approaching-rain tension during the rap → a brief amber bloom at the embrace → pale pearl-blue and faded peach dawn; romantic and legible, never crushed black", cameraLens: "quiet 35mm environmental frames beneath trees, restrained 50mm adult two-shots with emotional negative space, selective 85mm details of eyes, hesitant hands, lips about to speak, moving leaves and touching shadows; slow lateral observation in verses, tighter alternating angles through the rap and one suspended medium-wide climax", worldDesign: "present-day China at the edge of summer and autumn: a clean tree-lined neighborhood path, mature shade trees, scattered late-summer leaves, distant apartment lights and a subtle transition from moonlit evening through possible rain to dawn; contemporary lightweight jacket and simple modern clothes preserved consistently; no vintage railway, nightclub, fantasy world, school uniform or period styling", editingComposition: "a concise memory sequence rather than a complicated plot: distance beneath the tree, interrupted approach, swallowed words, parallel shadows, quickening rap fragments, the woman closing the final step, a spontaneous embrace, the world seeming still, dawn separation and an empty-tree memory image; verses breathe for six to eight seconds, rap cuts shorten, climax nearly freezes and outro dissolves slowly", imageTexture: "luminous contemporary memory cinema with realistic skin, restrained 35mm grain, soft halation, shallow depth, delicate breeze movement, gentle highlight bloom and a slight remembered haze; tender and bittersweet without heavy darkness, exaggerated crying, static fashion poses, explicit sensuality, text, logos or watermarks", locked: false } },
  { name: "Moonlit Rosé Tide · 月下微醺潮汐", dna: { seed: "MOONLIT-ROSE-TIDE-33", paletteProgression: "deep but luminous marine blue, pearl moonlight and warm natural skin → rosé coral, soft magenta reflections and champagne-gold highlights during the chorus → lavender cloud, pale cyan water and apricot sunrise; romantic night color with faces always readable, never crushed black", cameraLens: "flowing 28–35mm shoreline movement, intimate 50mm adult two-shots, selective 85mm details of eyes, joined hands, footprints, wind-moved fabric and reflected lights, low cameras beside the tide and gentle orbiting angles around each dance phrase; motion remains legible rather than blurred away", worldDesign: "present-day clean beach beside a tasteful coastal city, open wet sand, rolling surf, distant modern skyline glow, sparse boardwalk lights and a clear transition from moonlit night to sunrise; contemporary lightweight summer clothing with full coverage in ivory, coral and warm sand tones; no bedroom, nightclub, swimwear focus, intoxication, crowded party or vintage resort", editingComposition: "a lyric-led nocturnal dance montage: approaching along the tide, footprints crossing, hands joining, slow shoreline sway, turning under the moon, a warm embrace shown in medium-wide silhouette, reflected city light in the eyes, waves erasing words in sand, then walking together toward sunrise; verses breathe in six-to-eight-second tableaux and choruses alternate movement with intimate reaction frames", imageTexture: "polished romantic digital cinema with restrained 35mm grain, silver water reflections, clean skin texture, soft halation, subtle anamorphic glow and delicate motion energy; affectionate and dreamy without explicit sensuality, literal alcohol emphasis, melodrama, text, logos or watermarks", locked: false } },
  { name: "Tipsy Summer Spark · 盛夏微醺", dna: { seed: "TIPSY-SUMMER-SPARK-21", paletteProgression: "bright citrus yellow, peach, watermelon pink and clean sky blue in late-afternoon sun → sparkling coral, rosé and warm skin tones at the hook → soft lilac-blue and honey-gold summer twilight; luminous, fresh and playful, never dark red or nightclub-heavy", cameraLens: "buoyant 35mm walking and terrace frames, flattering 50mm adult two-shots, brief 85mm details of smiles, condensation, fruit, hands and wind-moved hair, gentle handheld proximity and small orbiting moves; candid chemistry instead of static front-facing portraits", worldDesign: "present-day summer city with a bright rooftop garden, open-air café, riverside promenade, fruit stand and breezy evening terrace; clean contemporary furniture, sparkling fruit drinks, citrus slices and light modern clothing in ivory, coral and apricot; no bedroom, nightclub, lingerie, intoxication, vintage decay or literal lips as the main image", editingComposition: "simple pop tableaux built around approach and response: spotting one another across sunlight, passing a cold drink, laughing into the breeze, walking shoulder to shoulder, a playful near-whisper, hands almost meeting and a shared twilight look; verses use airy environmental frames, hooks tighten into expressive two-shots, and each image contains a readable gesture rather than a pose", imageTexture: "polished bright summer-pop cinema with clean natural skin, soft diffusion, sparkling highlights, restrained 35mm grain, translucent color and subtle lens flare; romantic and lightly tipsy in mood through color and rhythm only, never explicit, provocative, heavily intoxicated, text, logos or watermarks", locked: false } },
  { name: "Moonlight Tide · 月光潮汐", dna: { seed: "MOONLIGHT-TIDE-27", paletteProgression: "pearl-blue moonlight, silver-white surf and warm luminous skin with restrained coral accents → honey highlights and soft rose reflections during the embrace → peach-gold and clear pale-blue dawn; keep faces bright and dimensional, never predominantly black or cold navy", cameraLens: "fluid 35mm two-person environmental frames along the tide line, intimate 50mm medium shots, expressive 85mm eyes, hands, wet footprints and wind-moved hair details, slow close orbiting movement, low angles beside the surf and selective natural motion blur around clearly resolved faces", worldDesign: "present-day quiet clean coastal bay at night with open sand, wet reflective shoreline, gentle waves, sparse palm silhouettes and distant tasteful resort lights, transitioning naturally into dawn; lightweight modern ivory, pale coral and sea-salt-blue summer clothing; no crowded tourists, performance stage, urban neon, storm, wedding styling or vintage production design", editingComposition: "simple lyric-led romantic tableaux driven by visible movement: walking barefoot beside the tide, approaching step by step, shoulder-to-shoulder swaying, turning while holding hands, feet meeting the surf, wind moving hair and fabric, a natural close embrace, then walking into dawn; verses breathe for six to eight seconds while choruses use three-to-five-second motion-linked frames", imageTexture: "bright cinematic 35mm realism with fine restrained grain, gentle moonlight halation, clean wet-sand reflections, delicate skin tones, soft highlight bloom and subtle movement energy; emotionally warm and elegant, never static posing, dark cyberpunk, explicit sensuality, exaggerated melodrama, text, logos or watermarks", locked: false } },
  { name: "Wuxia Kinetic Action · 武侠动势", dna: { seed: "WUXIA-KINETIC-ACTION-38", paletteProgression: "cold moon-silver and ink-blue anticipation → hard jade-green and steel highlights during pursuit → vermilion, ember-gold and controlled crimson at impact → pale smoke-gray and warm dawn after the clash; strong subject separation and readable faces even in dark scenes", cameraLens: "dynamic 20–28mm low-angle action wides, diagonal horizon lines, close tracking beside a running fighter, 50mm two-person combat geometry, 85mm weapon-grip and eye details, foreground objects crossing the lens, selective directional motion blur around a sharply resolved face, and rare overhead frames to clarify spatial conflict", worldDesign: "cinematic Chinese wuxia environments designed for physical interaction: tiled roofs, bamboo forest, mountain stairs, suspended bridges, riverside courtyards and storm-broken halls; wind drives robes, hair, leaves, rain, dust and banners; weapons strike architecture and terrain; preserve assigned character identity and clothing exactly, with no generic game armor or static ceremonial posing", editingComposition: "build repeating five-shot action phrases—anticipation, launch, evasive movement, impact, aftermath—then vary the scale and direction; every frame shows an action already occurring with clear force, obstacle, opponent or consequence; alternate wide spatial choreography with tactile details and reaction shots; choruses escalate into airborne clashes and environmental disruption while verses retain purposeful movement", imageTexture: "premium cinematic wuxia photography or high-end donghua according to the selected Visual ID, crisp anatomical body mechanics, convincing weight and balance, fabric and hair trailing with momentum, displaced particles and restrained speed accents; no mannequin stance, fashion pose, symmetrical lineup, idle standing, front-facing portrait, frozen feet, weightless limbs, text, logos or watermarks", locked: false } },
  { name: "Nine Heavens · Undying Covenant · 九霄不灭之约", dna: { seed: "JIUXIAO-UNDYING-COVENANT-27", paletteProgression: "frost white, moon silver and deep ink-blue beneath a broken moon → cold violet, black-water cyan and pale ghost light at the Forgetting River → vermilion heart-fire, molten gold and controlled crimson at the chorus climax → pearl-gray dawn with a final warm ember; epic contrast without crushing facial detail into darkness", cameraLens: "majestic 20–24mm celestial and mountain wides, elegant 50mm two-character frames, intense 85mm eye, hand, flame and red-thread details, sweeping vertical movement through clouds and ravines, restrained orbiting compositions at vows, and centered iconic silhouettes during each chorus", worldDesign: "mythic ancient Chinese xianxia cosmology across the Nine Heavens, shattered moon peaks, storm-lashed pine valleys, the icy Forgetting River, monumental celestial courts, suspended stone bridges and a final quiet dawn above a sea of clouds; refined immortal robes and controlled divine architecture; no modern objects, European medieval motifs, game-interface graphics or indiscriminate fantasy clutter", editingComposition: "simple lyric-led mythic tableaux rather than a dense plot: solitary passage through frost, two figures glimpsed across reincarnations, opposing black-and-white celestial pages, a single heart-flame carried through the Forgetting River, reunion vows framed by collapsing mountains, and a quiet final close-up; verses use patient vertical depth, choruses expand into vast elemental scale, and recurring visual rhymes preserve emotional continuity", imageTexture: "premium cinematic Chinese donghua with mature elegant anatomy, hand-painted shan-shui atmosphere, precise silk and hair detail, restrained mineral pigments, luminous volumetric cloud, delicate ink edges, controlled particles and feature-film compositing; avoid plastic 3D faces, generic mobile-game art, excessive armor, text, logos and watermarks", locked: false } },
  { name: "Contemporary China · High-Speed Journey", dna: { seed: "CHINA-HSR-JOURNEY-36", paletteProgression: "bright architectural white, clean silver and clear sky blue → warm natural skin tones with restrained coral and leaf-green travel accents → deep clean carriage-night blue with modern amber practical lights → luminous apricot sunrise; polished and contemporary, never faded or distressed", cameraLens: "crisp 28mm architectural station wides, natural 50mm traveler portraits, 85mm details of tickets, luggage and clean seat materials, smooth lateral movement beside platforms, and controlled train-window reflections without vintage haze", worldDesign: "Present-day China, modern high-speed rail stations and clean contemporary train interiors, ergonomic new seats, bright glass-and-metal architecture, well-maintained surfaces; no vintage trains, old carriages, worn chairs, retro furniture, decay or historical styling", editingComposition: "clear standalone travel tableaux linked by departure boards, streamlined train geometry, rolling luggage, window landscapes and station transitions; energetic forward movement at choruses and calm spacious reflection during verses; finish with an optimistic modern-city or sunrise arrival", imageTexture: "clean large-format digital cinema, subtle diffusion, realistic contemporary materials, crisp color separation, gentle highlight bloom and minimal fine grain; no sepia, heavy film damage, distressed postcard texture or artificial aging", locked: false } },
  { name: "Youth Backpack · Endless Stations", dna: { seed: "YOUTH-BACKPACK-RAIL-29", paletteProgression: "sun-washed sky blue, canvas beige and youthful leaf green → warm railway amber with dusty coral accents → quiet indigo night inside the carriage → clear apricot-and-gold daybreak; nostalgic but never gloomy or heavily desaturated", cameraLens: "traveling 35mm views beside the young wanderer, intimate 50mm portraits through train-window reflections, tactile 85mm details of backpack seams, passport stamps and old tickets, and patient 24mm station and open-road wides", worldDesign: "a timeless contemporary journey across modest Chinese railway platforms, older green trains, long-distance coaches, windy country roads, coastal stretches and unfamiliar small towns; one weathered canvas backpack accumulates tickets, postcards, sand and traces of each encounter", editingComposition: "self-contained lyric tableaux connected by the backpack, receding tracks, passing window scenery and repeated arrivals; energetic forward motion in choruses, reflective object details in verses, then longer hopeful frames as night turns to dawn; avoid a complicated literal plot", imageTexture: "luminous cinematic still photography with gentle 35mm grain, soft halation, sun flare, slightly faded travel-postcard color, tactile canvas and paper detail, natural faces and clean rolled highlights", locked: false } },
  { name: "Summer Lead Pop", dna: { seed: "SUMMER-LEAD-POP-08", paletteProgression: "sunflower yellow, pool blue, coral pink and clean white → saturated midday color → glossy golden-hour warmth", cameraLens: "fashion-editorial wides, confident low angles, energetic close-ups and occasional playful wide-angle distortion", worldDesign: "contemporary summer city; poolside, colorful shopping street, rooftop café, convenience store and beach promenade", editingComposition: "bold standalone poses alternating with environmental frames and crisp object details; upbeat graphic rhythm", imageTexture: "polished 2D characters in dimensional 3D environments, subtle halftone accents and clean animation-film finish", locked: false } },
  { name: "Heartwave Signal · 心电讯息", dna: { seed: "HEARTWAVE-SIGNAL-24", paletteProgression: "pearl-gray rain and translucent blue uncertainty → restrained neon pink and warm café amber connection → peach-orange courage and clear sky-blue resolution; faces remain luminous and gentle, never predominantly dark", cameraLens: "intimate 50mm portraits, expressive 85mm eye, hand, phone and rain-detail close-ups, clean 35mm café and city context, subtle push-ins when a message arrives, and stable centered resonance compositions at each chorus", worldDesign: "present-day East Asian city with a bright contemporary apartment, rain-covered windows, clean modern café, luminous street corner, pedestrian bridge and tasteful nighttime neon; current smartphones, modern clothing and interiors; no old telephones, retro cafés, distressed furniture, spaceships or heavy cyberpunk design", editingComposition: "quiet solitary verse tableaux evolve into rhythmic matched compositions suggesting two people resonating across distance; connect rain drops, phone light, coffee ripples, circled calendar dates, city reflections and delicate heartbeat motifs; choruses feel brighter and more centered, ending with stopped rain and clearing skies", imageTexture: "polished large-format digital cinema with realistic glass reflections, shallow depth of field, gentle highlight bloom, clean skin tones, restrained fine grain and very subtle signal-like light traces; no full-screen UI overlays or excessive holographic graphics", locked: false } },
  { name: "Summer Rain, Faded Goodbye · 夏雨渐远", dna: { seed: "SUMMER-RAIN-GOODBYE-26", paletteProgression: "cream white, pale leaf green, clear summer blue and warm gold for early memories → rain gray, restrained blue-green and clean warm-white interiors as the relationship fades → calm apricot morning light at acceptance; progressively quieter rather than darker", cameraLens: "close 35mm two-person memory frames, natural 50mm gestures and shared walks, tactile hand and rain details, then more distant 85mm present-day observations through glass and compositions that preserve the empty space once occupied by the former partner; avoid repetitive face close-ups", worldDesign: "present-day Chinese city street corner, modern office exit, convenience store, bus stop, rain-wet pavement, clean apartment and ordinary contemporary café; modern clothing, smartphones, vehicles and furniture; no vintage railway stations, old wooden houses, distressed rooms or period styling", editingComposition: "a concise sequence of self-contained emotional tableaux: first greeting, walking after work, taking the longer way home, coat placed over shoulders in summer rain, phone calls shortening, a rainy-night memory, messages stopping, an old song triggering stillness, and final acceptance; echo the same location as two people in the past and one person in the present", imageTexture: "bright realistic digital cinema blended with delicate 35mm grain, gentle highlight bloom, natural skin tones, subtle rain diffusion and honest depth of field; memories are slightly warmer and the present is cleaner and more neutral, without heavy vintage filters", locked: false } },
  { name: "Jiangnan Moonlit Longing", dna: { seed: "JIANGNAN-LOVESICK-MOON-27", paletteProgression: "spring jade green and peach-pink memory → cool indigo separation → silver moonlight with solitary amber lamplight", cameraLens: "graceful wides, intimate profile close-ups, water reflections and layered foregrounds through willow branches and curtains", worldDesign: "timeless Jiangnan water town; willow riverbank, wooden boat, flower courtyard, lattice-window chamber and misty mountains", editingComposition: "warm paired tableaux echo into spacious solitary frames; match cuts connect memory and present through moon, water and falling petals", imageTexture: "refined 2D donghua with delicate ink-and-color backgrounds, soft painted light and restrained drifting mist", locked: false } },
  { name: "Jiangnan Mist · Unfinished Painting", dna: { seed: "JIANGNAN-MIST-CANVAS-18", paletteProgression: "luminous rice-paper white, pale willow green and soft apricot memory → misty celadon, rain-washed blue-gray and light tea brown → pearl-white morning with a gentle peach-gold glow; keep every phase airy and high-key, never predominantly dark", cameraLens: "airy 35mm canal and lane compositions, intimate soft 50mm portraits, layered views through willow branches and wooden windows, water reflections and delicate paper-detail close-ups", worldDesign: "timeless contemporary Jiangnan water town with whitewashed walls, dark-tile roofs, stone bridges, narrow canals, covered corridors, riverside studio, light rain, drifting mist and restrained new-Chinese interiors", editingComposition: "poetic standalone tableaux connected by water, rain, blank paper and unfinished lines; warm memories alternate with spacious solitary frames; generous negative space without oppressive darkness", imageTexture: "delicate ink-and-color painting blended with luminous cinematic illustration, translucent mineral pigments, visible rice-paper fibers, soft watercolor edges, subtle film grain and gently diffused highlights", locked: false } },
  { name: "Lyrical Folk Farewell", dna: { seed: "FOLK-FAREWELL-DAWN-14", paletteProgression: "bonfire amber and moonlit blue → cool pre-dawn gray → gentle apricot sunrise", cameraLens: "observational 35mm community wides, intimate 85mm farewells and patient landscape frames", worldDesign: "truthful contemporary mountain village, lived-in homes, communal fire, rural station and open highland road", editingComposition: "communal group images gradually simplify into single figures and generous farewell landscapes", imageTexture: "tactile 35mm realism, natural faces, restrained grain and softly rolled highlights", locked: false } },
  { name: "Graphic Manga Energy", dna: { seed: "MANGA-PULSE-31", paletteProgression: "black and paper white punctuated by acid yellow → explosive red accents → clean high-key finish", cameraLens: "extreme foreshortening, diagonal close-ups, speed-line perspectives and sharp graphic silhouettes", worldDesign: "stylized contemporary city reduced to bold architecture, signage shapes and kinetic negative space", editingComposition: "panel-like compositions, punchy inserts, freeze-frame hooks and asymmetric page-turn rhythm", imageTexture: "graphic manga ink, halftone dots, dry brush, screen-tone shadows and selective saturated color", locked: false } },
  { name: "Surreal Stillness", dna: { seed: "SURREAL-STILL-22", paletteProgression: "muted stone and fog → one impossible saturated color → pale luminous quiet", cameraLens: "locked symmetrical wides, distant subjects, precise 50mm geometry and rare unsettling close details", worldDesign: "familiar rooms and landscapes altered by one dreamlike physical impossibility; windless weather and sparse objects", editingComposition: "long self-contained tableaux linked by recurring scale shifts, reflections and visual paradoxes", imageTexture: "clean fine-art photography with matte surfaces, soft diffusion and nearly invisible grain", locked: false } },
  { name: "Neo Art Deco Night", dna: { seed: "DECO-MIDNIGHT-19", paletteProgression: "black, emerald and brass → ruby and champagne highlights → pale cyan dawn", cameraLens: "formal symmetrical 40mm frames, elegant dolly geometry and sculpted 85mm portraits", worldDesign: "neo Art Deco hotel, brass elevators, lacquered ballroom, geometric terraces and rain-polished streets", editingComposition: "architectural repetition, centered entrances, mirrored gestures and measured luxury-advertising rhythm", imageTexture: "glossy cinematic illustration, metallic inlay, etched geometry and controlled bloom", locked: false } },
  { name: "Analog Poetcore", dna: { seed: "ANALOG-POET-11", paletteProgression: "faded cream, tobacco and dusty rose → blue-hour cyan → warm overexposed memory", cameraLens: "handheld 35mm fragments, soft 50mm portraits, imperfect focus and intimate domestic inserts", worldDesign: "bookshops, old apartments, buses, riverside walks, handwritten notes and ordinary weathered objects", editingComposition: "elliptical diary fragments, recurring empty spaces and visual rhymes instead of literal plot", imageTexture: "Super 8 grain, light leaks, halation, dust, faded print color and tactile paper overlays", locked: false } },
  { name: "Tactile Stop-Motion", dna: { seed: "TACTILE-MINIATURE-17", paletteProgression: "felt primaries and warm craft-paper neutrals → deep miniature night → honey-lit ending", cameraLens: "macro close-ups, shallow miniature depth, locked tabletop wides and gentle incremental camera moves", worldDesign: "hand-built miniature sets made from clay, felt, painted card, thread, wood and practical bulbs", editingComposition: "clear handmade tableaux, rhythmic object transformations and charming pose-to-pose continuity", imageTexture: "visible fingerprints, fabric fibers, paper edges, tiny practical shadows and stop-motion imperfections", locked: false } },
];

function characterLibraryKind(path: string): "character" | "pose" | "visualstyle" {
  const folder = path.replace(/\\/g, "/").split("/")[0].toLowerCase();
  if (folder === "pose") return "pose";
  if (folder === "visualstyle") return "visualstyle";
  return "character";
}

function characterLibraryLabel(path: string) {
  const kind = characterLibraryKind(path);
  return kind === "pose" ? "POSE / ACTION ONLY" : kind === "visualstyle" ? "VISUAL STYLE" : "CHARACTER IDENTITY";
}

function characterLibraryBasename(path: string) {
  return path.replace(/\\/g, "/").split("/").pop() || path;
}

function isSingleshotCharacter(path: string) {
  const parts = path.replace(/\\/g, "/").split("/").filter(Boolean);
  return parts.length === 2 && parts[0].toLowerCase() === "singleshot";
}

function visualDnaPrompt(dna: VisualDNA | null, ethnicCommunity = "") {
  if (!dna) return "";
  return [
    `PROJECT VISUAL DNA — seed ${dna.seed}. Keep this project-specific language consistent across all shots.`,
    `Color and lighting progression: ${dna.paletteProgression}.`,
    `Camera and lens language: ${dna.cameraLens}.`,
    `Locations, era, weather and production design: ${dna.worldDesign}.`,
    `Editing rhythm and shot composition: ${dna.editingComposition}.`,
    `Image texture: ${dna.imageTexture}.`,
    ethnicCommunity ? `Cultural setting: ${ethnicCommunity}. Represent its contemporary lived culture accurately; use regionally appropriate architecture, clothing, instruments, crafts and landscape, and never mix unrelated ethnic traditions.` : "",
    "Avoid generic neon rooftops, rain and sunsets unless explicitly required by this DNA or the story.",
  ].filter(Boolean).join(" ");
}
async function readJson<T>(response: Response): Promise<T> {
  const raw = await response.text();
  let data: T & ErrorPayload;
  try {
    data = JSON.parse(raw) as T & ErrorPayload;
  } catch {
    throw new Error(response.status === 413
      ? "The audio file exceeded the local web upload limit. Restart the updated web UI and try again."
      : raw || `Request failed (${response.status}).`);
  }
  if (!response.ok) {
    throw new Error(data.error || `Request failed (${response.status}).`);
  }
  return data;
}
function imageGenerationError(error: unknown, fallback: string) {
  if (error instanceof TypeError && error.message === "Failed to fetch") {
    return "Cannot reach the local MP4MTV bridge at 127.0.0.1:8788. Restart the Web UI/bridge, then click Generate Shots again. This failed request did not start an image job.";
  }
  return error instanceof Error ? error.message : fallback;
}
const delay = (milliseconds: number) =>
  new Promise<void>((resolve) => window.setTimeout(resolve, milliseconds));
// Keep browser traffic on the Web UI origin. Codex's in-app browser blocks
// direct navigation/fetches to the bridge port (8788), while the Next route
// below can reach it safely from the local server process.
const BRIDGE_URL = "/api/bridge";
async function requireBridge() {
  let lastError: unknown;
  for (let attempt = 0; attempt < 4; attempt += 1) {
    try {
      const response = await fetch(`${BRIDGE_URL}/health`, { cache: "no-store" });
      if (response.ok) return;
      lastError = new Error(`Bridge health check failed (${response.status}).`);
    } catch (error) {
      lastError = error;
    }
    await delay(500 * (attempt + 1));
  }
  throw lastError instanceof Error ? lastError : new TypeError("Failed to fetch");
}
async function fetchBridgeStatus(url: string) {
  let lastError: unknown;
  for (let attempt = 0; attempt < 3; attempt += 1) {
    try {
      return await fetch(url, { cache: "no-store" });
    } catch (error) {
      lastError = error;
      await delay(700 * (attempt + 1));
    }
  }
  throw lastError instanceof Error ? lastError : new TypeError("Failed to fetch");
}
const openProjects = () =>
  new Promise<IDBDatabase>((resolve, reject) => {
    const request = indexedDB.open("mp4tomtv-projects", 2);
    request.onupgradeneeded = () => {
      if (!request.result.objectStoreNames.contains("projects")) request.result.createObjectStore("projects", { keyPath: "id" });
      if (!request.result.objectStoreNames.contains("characters")) request.result.createObjectStore("characters", { keyPath: "id" });
    };
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
async function putProject(project: SavedProject) {
  const db = await openProjects();
  return new Promise<void>((resolve, reject) => {
    const tx = db.transaction("projects", "readwrite");
    tx.objectStore("projects").put(project);
    tx.oncomplete = () => resolve();
    tx.onerror = () => reject(tx.error);
  });
}
const projectTitleKey = (title: string) => title.trim().normalize("NFKC").toLocaleLowerCase();
async function getProjects() {
  const db = await openProjects();
  return new Promise<SavedProject[]>((resolve, reject) => {
    const request = db.transaction("projects").objectStore("projects").getAll();
    request.onsuccess = () => {
      const newestFirst = request.result.sort((a, b) => b.updated - a.updated);
      const seen = new Set<string>();
      resolve(newestFirst.filter((project) => {
        const key = projectTitleKey(project.title);
        if (seen.has(key)) return false;
        seen.add(key);
        return true;
      }));
    };
    request.onerror = () => reject(request.error);
  });
}
async function putCharacter(character: SavedCharacter) {
  const db = await openProjects();
  return new Promise<void>((resolve, reject) => {
    const tx = db.transaction("characters", "readwrite");
    tx.objectStore("characters").put(character);
    tx.oncomplete = () => resolve();
    tx.onerror = () => reject(tx.error);
  });
}
async function getCharacters() {
  const db = await openProjects();
  return new Promise<SavedCharacter[]>((resolve, reject) => {
    const request = db.transaction("characters").objectStore("characters").getAll();
    request.onsuccess = () => resolve(request.result.sort((a, b) => b.updated - a.updated));
    request.onerror = () => reject(request.error);
  });
}
const effects = [
  ["neon-particles", "Neon particles", "Sparks + translucent spectrum"],
  ["neon-blocks", "Neon blocks", "Crisp cyan-violet columns"],
  ["mirror-bars", "Mirror bars", "Reflective audio symmetry"],
  ["dots", "Pulse dots", "Minimal rhythmic field"],
];
const moods = [
  "Melancholic",
  "Dreamy",
  "Hopeful",
  "Romantic",
  "Dark",
  "Euphoric",
];
const genres = [
  "Cinematic Pop",
  "Indie Pop",
  "R&B",
  "Mandopop",
  "Acoustic",
  "Synthwave",
];
const imageModels = [
  ["gpt-image-2", "GPT Image 2", "Default · strongest instruction following"],
  ["gpt-image-2.5-flare", "GPT Image 2.5 Flare", "Fast · high-quality everyday generation"],
  ["flux-2-dev", "Flux 2 Dev", "16:9 · multi-reference consistency"],
  ["wan-image-2.7", "Wan Image 2.7", "16:9 · cinematic thinking mode"],
  [
    "ideogram-character",
    "Ideogram Character",
    "16:9 · character identity focus",
  ],
];
const visualIdentities = [
  {"id": "nanzhong-live-action-fantasy", "name": "南中烈焰 · 真人玄幻电影版", "image": "/_next/static/visual-identities/chinese-ink-fantasy.png", "description": "Project-specific adult live-action fantasy cinema; preview icon is illustrative only.", "prompt": "真人中国玄幻史诗电影风格：真实成年演员面部与皮肤、自然人体结构、华丽但可触的金属与织物、戏剧性电影光线。祝融保留原插画的火焰羽冠、白毛领、金肩甲及青绿红金服装设计；不用普通藤甲替换主角服装。士兵另穿编织藤甲。非卡通、非动漫、非塑料游戏渲染。 每镜以真人参与的动作叙事为核心：藤甲兵持盾握枪列阵，守烽火的士兵点燃并传递军情，祝融自然拔出飞刀或双手持枪主动守山口。无全屏白雾；角色锚点须另行选择，不从动作或盾牌参考复制演员身份。"},
  { id: "northern-expedition-zhuge-liang", name: "Northern Expedition · 逆风北伐", image: "/_next/static/visual-identities/chinese-ink-fantasy.png", description: "Zhuge Liang challenges fate and leads Shu north through wind, snow and dawn", prompt: "Premium live-action Three Kingdoms historical cinema centered on a face-locked Zhuge Liang around 48: lean and resilient rather than frail, defined cheekbones, calm unwavering eyes, tied black hair beneath a dark silk guan, deep indigo war robe, silver-gray crane cloak, white feather fan and Shu command tally. Wind loads his cloak and banners backward while his gaze, planted stance and every army vector advance north. Jiang Wei is a younger silver-gray armored inheritor; Wei Yan is a dark-red armored vanguard; all other troops remain anonymous. Grounded Hanzhong, Qishan and Wei River geography, tactile late-Han materials, practical torchlight, snow, dust and expanding dawn sky. Determined and victorious in spirit without rewriting history; no sickly elder, deathbed tragedy, magic, game armor, static lineup, text, logos or watermarks." },
  { id: "taiwan-winter-rain-recovery", name: "Taiwan Winter Rain · 淋过冬天的人", image: "/_next/static/visual-identities/nostalgic-home-movie.png", description: "A brief warmth in winter rain, followed by a quiet return to oneself", prompt: "Restrained contemporary Taiwanese independent-film drama centered on one face-locked East Asian woman around 28, shoulder-length straight black hair, natural unretouched face and quiet inward expression. In winter she wears one consistent deep-gray wool coat and beige scarf; in summer one consistent pale simple shirt. She rarely looks into camera and never performs grief. The brief adult who brings warmth must remain deliberately unknowable: show only back, shoulder, hands, sleeve, partial silhouette or reflection fragment, never a complete face. Use ordinary lived-in Taiwan spaces—tiled stairwell, rain-dark alley entrance, bus or local-train window, convenience-store practical light, modest room, intersection, receding summer fields and wet earth after rain. Three recurring motifs govern the film: raindrops moving down glass; light landing on floors and soil rather than being possessed in her hand; wind moving bare branches, curtains, hair and coat hems. Fixed observational framing, slow follow shots, off-center people, empty-chair and doorway holds, soft gray overcast latitude, practical warm interiors, faded summer green and final deep-green morning release. Natural anatomy, honest skin and gentle film grain; no glossy advertising, beauty retouching, crying scene, complete view of the second adult's face, tourism imagery, readable text, logos or watermark." },
  { id: "quiet-farewell-amber", name: "Quiet Farewell · 默默成全", image: "/_next/static/visual-identities/rainy-neon-romance.png", description: "Warm, restrained modern romance about loving someone enough to let them go", prompt: "Cinematic modern Chinese romantic drama about quiet selfless love and dignified letting go. Follow one face-locked Chinese woman age 25–30 with natural beauty, shoulder-length black hair, ivory knit, light camel coat and mist-blue skirt; and one face-locked Chinese man age 28–32 in a charcoal coat and white shirt. Set the story in an early-autumn city moving from an intimate apartment and piano, to a restrained café conversation, a tree-lined street, station or riverbank farewell, divided reflections through glass, and a peaceful morning after acceptance. Use warm amber sunset against soft blue-gray shadow, ivory, camel and a restrained dark-wine accent. Express emotion through negative space, gaze, hands, walking direction and distance rather than repeated tears. A new adult partner may appear only as a distant or softly obscured silhouette so the woman’s choice remains the center. Natural cinematic skin, gentle window light, shallow depth of field, fine film grain and elegant realistic composition. No melodramatic confrontation, repeated crying, static fashion posing, neon cyberpunk, fantasy imagery, readable text, logos or watermarks." },
  { id: "guan-yu-historical-epic", name: "Guan Yu Historical Epic · 关羽忠义史诗", image: "/_next/static/visual-identities/chinese-ink-fantasy.png", description: "Face-locked Guan Yu, Red Hare and Crescent Blade in a grounded late-Han road epic", prompt: "Premium live-action Three Kingdoms historical epic centered on Guan Yu's loyalty and thousand-mile return. ABSOLUTE CHARACTER LOCK: the same Chinese man about 35 in every frame, tall and powerfully built, stern phoenix-shaped eyes, strong straight eyebrows, dignified warm reddish complexion, high tied black hair beneath a dark-gold military crown and one exceptionally long dense black beard reaching his upper abdomen. WARDROBE LOCK: identical dark-gold dragon-patterned late-Han lamellar armor over deep blue-green robes with restrained dark-crimson sash. WEAPON LOCK: one identical massive Green Dragon Crescent Blade with broad engraved steel crescent, long blackened hardwood shaft, bronze-gold fittings and dragon-head pommel. HORSE LOCK: one identical muscular chestnut-red Red Hare with narrow white forehead marking, dark mane, dark tail and historically grounded tack. Use Cao camp, fortified passes, mountain roads, temple, guesthouse fire, winter fields and Yellow River ferry with tactile late-Han production design. Natural anatomy, practical light, realistic weapon weight and coherent movement. Jade-teal exists only as environmental blade reflection, impact sparks, dust refraction and brief optical flare. No face, beard, armor, blade or horse changes; no game rendering, fantasy aura, opera makeup, European or Japanese armor, excessive gore, text, logos or watermarks." },
  { id: "taiwan-island-cinema", name: "Taiwan Island Cinema · 台湾岛屿电影", image: "/_next/static/visual-identities/rainy-neon-romance.png", description: "Humid city rain, local rail, mountain lanes and luminous Pacific coast", prompt: "Cinematic contemporary Taiwan story world with lived-in human-scale realism: tiled Taipei apartments, rain-wet covered arcades, restrained scooter traffic, local trains and quiet platforms, green mountain edges, Jiufen-inspired hillside lanes without readable signs, warm neighborhood eateries, Tamsui riverside, east-coast cliffs, turquoise Pacific water, rice fields and respectful temple forecourts. Humid subtropical air, overcast jade daylight, teal rain reflections, warm tungsten interiors and apricot coastal sunrise. Use natural East Asian adult performances, purposeful walking, waiting, eating, riding and looking-out gestures; 24–35mm geography, candid 50mm interaction and selective 85mm tactile details. Preserve exact assigned faces, hair, bodies and wardrobe. Taiwan must be geographically specific and lived-in, not a generic neon Asian city or tourism poster. No political symbols, flags, stereotyped costume, repeated fashion poses, readable text, logos or watermarks." },
  { id: "jingwei-mythic-defiance", name: "Jingwei Luminous Anime · 精卫幻彩动画", image: "/_next/static/visual-identities/ink-wash-anime.png", description: "Bright full-spectrum Chinese fantasy animation with turquoise seas and golden light", prompt: "Premium theatrical 2D Chinese fantasy animation based on Jingwei Filling the Sea and the original Classic of Mountains and Seas. Build a luminous world of jade-cyan ocean, turquoise spray, cobalt depth, emerald reflections, radiant white clouds, golden-orange sunlight, coral glow, vermilion motion accents and restrained violet-magenta bioluminescence. Use crisp expressive anime faces, clean intentional line art, two-to-three-tone cel shading, graphic hair and fabric shapes, layered hand-painted environments and strong motion-ready silhouettes. In human form Nüwa is the adult daughter of the Flame Emperor in modest turquoise, ivory and vermilion ancient clothing. Include major above-water and underwater action: struggling through surf, full-body diagonal descent through a colorful underwater canyon, reaching toward the glowing surface, eye-match transformation and explosive return as Jingwei. Jingwei is compact and crow-sized with dark charcoal body, patterned head, white beak and red feet—not a phoenix—and carries one branch or stone per journey. Every image must show movement, resistance or transformation. No photorealism, 3D rendering, dark muddy palette, literal rainbow stripes, static flying-dancer pose, sexualized costume, phoenix tail, giant bird, text, logo or watermark." },
  { id: "three-kingdoms-historical-series", name: "Three Kingdoms Historical Series · 三国志系列", image: "/_next/static/visual-identities/chinese-ink-fantasy.png", description: "Reusable grounded late-Han world for battles, strategy and character tragedy", prompt: "Cinematic historical realism for late Han and Three Kingdoms China. Let each song determine its own campaign, landscape, faction palette, heroes and emotional center: Yangtze fleets, mountain passes, walled cities, courts, camps, villages or long roads as historically appropriate. Use grounded lamellar armor, lacquered shields, silk standards, bronze fittings, timber and rammed-earth architecture, natural anatomy, physical weight, practical light and tactile weather. Named heroes remain distinct and reference-locked while ordinary soldiers and civilians remain anonymous. Balance monumental 20–28mm geography with purposeful 50mm action and selective 85mm tactical or emotional detail. Grand, human and historically credible rather than fantasy spectacle; no automatic Red Cliffs imagery, magic, modern objects, European armor, generic game costumes, duplicated crowds, excessive gore, text, logos or watermarks." },
  { id: "changban-white-rider", name: "Changban White Rider · 长坂白袍孤骑", image: "/_next/static/visual-identities/chinese-ink-fantasy.png", description: "Zhao Yun's reverse charge through Changban to protect the infant Liu Shan", prompt: "Epic cinematic Three Kingdoms historical war drama depicting Zhao Yun at the Battle of Changban, 208 CE. One composed Chinese cavalry hero around thirty rides a powerful white horse against a vast anonymous dark army, wearing a dirt-streaked white battle robe and silver-gray late-Han lamellar armor over deep teal, wielding a long silver spear while protecting infant Liu Shan securely inside a deep-red swaddling cloth against his chest. The entire visual grammar is reverse flow: refugees and Cao formations move one screen direction while Zhao Yun attacks the opposite direction. Use dusty Jingzhou slopes, broken wooden carts, dry grass, torn silk standards, shield walls, cavalry, camp smoke and pale-gold dawn. Monumental low 24mm battlefield geography, horse-level 35mm tracking, purposeful 50mm protection actions, selective 85mm eyes, hands, armor, reins and infant details, plus one overhead white path through a black army. Tactile large-format historical realism, practical light, restrained blood and crisp physical weight. No Red Cliffs ships, fantasy magic, Japanese or European armor, glossy game costumes, repeated spear poses, excessive gore, modern objects, text, logos or watermarks." },
  { id: "classical-curtain-dream", name: "Luminous Jiangnan Curtain Dream · 江南帘梦", image: "/_next/static/visual-identities/ink-wash-anime.png", description: "Moonlit gauze, dew and blossoms for restrained classical longing", prompt: "Luminous Chinese classical romantic cinema in a timeless Jiangnan garden and refined scholar's residence: translucent gauze curtains, carved moon windows, dew on latticework, quiet pond reflections, falling blossoms, soft mist and restrained adult longing. Pearl ivory, celadon, pale moon-blue, blossom pink and warm candle amber keep faces radiant and readable. Use layered foreground silk, poetic negative space, natural adult anatomy, subtle hand and eyeline gestures, delicate fabric and photographic realism softened by an ink-wash atmosphere. Elegant modest hanfu-inspired wardrobe with restrained embroidery; emotional and dreamlike but never supernatural or gloomy. No imperial spectacle, gothic horror, opaque darkness, plastic animation faces, modern objects, repeated standing portraits, text, logos or watermarks." },
  { id: "red-cliffs-historical-epic", name: "Red Cliffs Historical Epic · 赤壁史诗", image: "/_next/static/visual-identities/chinese-ink-fantasy.png", description: "Episode add-on: historically grounded Red Cliffs naval warfare", prompt: "Cinematic historical realism for the Battle of Red Cliffs in late Han China: immense Yangtze River geography, chained northern tower ships, agile southern war vessels, historically grounded lamellar armor, lacquered shields, silk banners, bronze fittings, fire arrows, river mist, hard east wind, smoke and reflected flame. Hero faces remain distinct and reference-locked while ordinary soldiers form anonymous disciplined crowds. Use monumental 20–28mm river and fleet wides, purposeful 50mm command actions, selective 85mm tactical details, natural human anatomy, physical weight, practical firelight and tactile weathered materials. Palette moves from cold ink-blue dawn and river gray through black-red military tension into copper, vermilion and ember gold, ending in pale smoke and steel-blue silence. Grand and tragic rather than fantasy spectacle; no magic, modern objects, European armor, generic game costumes, duplicated troops, excessive gore, text, logos or watermarks." },
  { id: "later-we-meet-again", name: "Later We Meet Again · 后来又遇见你", image: "/_next/static/visual-identities/hong-kong-90s.png", description: "A mature rainy reunion that becomes a second, peaceful farewell", prompt: "Cinematic East Asian urban romance about former classmates who unexpectedly meet again years later and discover that reunion does not guarantee a new ending. Use winter rain, a recognizable umbrella, wet bus-stop glass, a changed old street, a quiet café and an active train platform as recurring emotional anchors. Intercut warm, softly diffused youthful memories with crisp present-day adult encounters. Preserve the exact assigned adult faces, hairstyles, body identities and complete contemporary wardrobe; younger-memory versions must remain recognizably related without becoming children. Show restrained truthful actions—recognizing across rain, lowering an umbrella, walking side by side, pausing before an old storefront, hands almost meeting across a table, then departing in opposite directions. Use layered 35mm environments, candid 50mm two-shots and selective 85mm gesture details; amber streetlamps against rain navy, natural warm skin, fine grain and soft halation. End with acceptance and a quiet memory of the younger self. No dramatic reunion kiss, repeated standing portraits, excessive crying, abandoned city, decayed vintage styling, cyberpunk spectacle, text, logos or watermarks." },
  { id: "glass-of-broken-light", name: "Glass of Broken Light · 碎光夜饮", image: "/_next/static/visual-identities/nostalgic-home-movie.png", description: "Clear glass, rain-window reflections and a quiet dawn release", prompt: "Contemporary East Asian heartbreak cinema built from refined fragments rather than melodrama. A recurring clearly adult character moves through a clean present-day apartment, rain-window corner, late-night lounge or dining space, empty chair, modern wet street and pale dawn rooftop. Use transparent glass, fractured reflections, an old diary, an unsent call and the empty opposite seat as restrained motifs. Progress from luminous ice blue and silver gray through warm amber and faded rose memories into pearl-gray and pale-apricot dawn. Preserve the exact assigned face, hairstyle, body identity and clothing. Vary every image through 35mm environments, off-center 50mm actions and selective 85mm hand, eye and object details: switching off a light, crossing the room, pouring a clear drink, hovering over a contact, turning a diary page, steadying the breath, walking outside and finally putting the phone away. Natural warm skin, fine grain, soft halation and readable shadows. No oppressive darkness, horror, vintage decay, repeated crying or standing poses, readable phone interfaces, text, logos or watermarks." },
  { id: "rainy-city-missed-chances", name: "Rainy City Missed Chances · 雨夜错过", image: "/_next/static/visual-identities/hong-kong-90s.png", description: "Right person, wrong timing across a luminous contemporary city", prompt: "Contemporary East Asian romantic rainy-night cinema about unspoken love, right person wrong timing and quiet acceptance. Two recurring adults move separately through the same present-day city, revisiting a clean subway station, all-night convenience store, café awning, bus window and broad pedestrian crossing. Rain distorts neon into soft bokeh; deep navy, charcoal and wet-asphalt tones are balanced by rich amber lamps, restrained teal reflections and warm readable skin. Warm softly focused memories of a shared umbrella contrast with cooler present-time near encounters. Preserve exact assigned faces, hairstyles, body identities and wardrobe. Use layered 35mm environments, candid 50mm two-shots and selective 85mm rain, hand and eye details, with different actions and camera geometry in every image. End in gentle drizzle and pale dawn as both recognize one another, smile quietly and continue forward. No dramatic reunion, repeated standing poses, oppressive darkness, cyberpunk spectacle, vintage period styling, ghosts, text, logos or watermarks." },
  { id: "submerged-silver-dream-pop", name: "Submerged Silver Dream Pop · 沉水银梦", image: "/_next/static/visual-identities/nostalgic-home-movie.png", description: "Bright sea-glass light, blush warmth and tender dream-pop memory", prompt: "Original luminous dream-pop cinema for a contemporary East Asian romance. Beautiful lived-in rooms, glowing windows, a glass conservatory and clean riverside promenade are washed in bright sea-glass aqua, powder blue, creamy white, blush rose and champagne light. The recurring adult characters remain visibly alive, warmly lit and emotionally connected through natural gestures: exchanging a glance through glass, walking toward each other, fingertips nearly meeting and a gentle fully clothed embrace. Preserve their exact assigned faces, healthy warm skin, hairstyles, body identities and clothing. Use elegant 35mm environments, flattering off-center 50mm portraits, selective 85mm details, shallow focus, creamy optical diffusion, delicate grain and soft halation. Airy, romantic, safe and wistful—not frightening. Absolutely no horror, suspense, gothic styling, abandoned rooms, empty night streets, ghostlike silhouettes, disappearing bodies, sickly cyan skin, deep black shadows, fog figures, distorted faces, typography, logos or watermarks." },
  { id: "silver-moon-dream-cinema", name: "Silver Moon Dream Cinema · 银月梦境电影", image: "/_next/static/visual-identities/surreal-dream.png", description: "A lucid 3:30 a.m. reunion suspended between waking and dawn", prompt: "Luminous contemporary East Asian romantic dream cinema set at 3:30 a.m., where a clean modern apartment, moonlit window and silent city street flow into a lucid shared dream. Silver moonlight forms subtle stair-like paths, translucent curtains and glass reflections connect reality to memory, and two clearly adult recurring characters approach, almost touch, embrace and separate through restrained physical gestures. Preserve the exact assigned faces, hairstyles, body identities and clothing in both dream and reality. Use polished 35mm environmental frames, intimate 50mm two-shots, selective 85mm details, indigo, moon silver, soft lavender, warm skin and a pearl-gray-to-peach dawn transition, with fine grain, gentle halation and controlled double exposure. Dreamlike but emotionally and anatomically realistic; no gothic horror, oppressive darkness, fantasy costumes, distorted faces, static fashion posing, text, logos or watermarks." },
  { id: "late-summer-memory-cinema", name: "Late-Summer Memory Cinema · 夏末回忆电影", image: "/_next/static/visual-identities/nostalgic-home-movie.png", description: "Moonlit hesitation, cooling summer air and a dawn farewell", prompt: "Luminous contemporary East Asian late-summer memory cinema featuring two clearly adult characters beneath a tree as warm evening gives way to blue-green moonlight and pale dawn. Build the romance through restrained visible actions: watching from a short distance, beginning then stopping an approach, half-raised hands, words held back, shadows touching, one person finally stepping closer, a spontaneous medium-wide embrace and brief tasteful cinematic kiss, followed by quiet separation at sunrise. Use present-day clothing including a light jacket, natural 35mm environmental frames, intimate 50mm two-shots, selective 85mm gesture details, warm readable skin, apricot, leaf green, moon silver and soft amber, subtle grain and memory haze. Emotionally tender and bittersweet, never oppressive, static, melodramatic, vintage-period, explicit, text, logo or watermark." },
  { id: "neon-tide-slow-dance", name: "Neon Tide Slow Dance · 霓虹潮汐慢舞", image: "/_next/static/visual-identities/retro-futurist-neon.png", description: "Moonlit beach movement, coastal glow and lingering summer romance", prompt: "Luminous contemporary East Asian coastal romance featuring two clearly adult characters moving naturally together along a clean moonlit shoreline: approaching through sea breeze, joined hands, gentle slow dancing, turning, walking through shallow surf and a warm medium-wide embrace. Pearl moonlight and deep marine blue combine with restrained rosé coral, champagne-gold coastal lights and wet-sand reflections, gradually clearing into apricot sunrise. Use fluid 28–35mm environmental frames, flattering 50mm two-shots, readable body movement, wind-responsive clothing and hair, polished cinematic realism, soft halation and restrained grain. Romantic and emotionally intimate but tasteful and all-ages; no explicit contact, provocative posing, bedroom setting, intoxication, swimwear emphasis, text, logos or watermarks." },
  { id: "tipsy-summer-pop", name: "Tipsy Summer Pop · 盛夏微醺", image: "/_next/static/visual-identities/nostalgic-home-movie.png", description: "Citrus color, warm breeze and playful adult chemistry", prompt: "Bright contemporary East Asian summer-pop cinema with two clearly adult characters, playful romantic chemistry expressed through spontaneous smiles, leaning closer, walking, turning, passing a sparkling fruit drink and almost-touching hands; citrus yellow, peach, watermelon coral and clean sky blue evolving into honey-gold twilight, warm luminous skin, breezy lightweight modern clothing, rooftop gardens, open-air cafés and riverside promenades, polished 35mm realism, candid 35mm and flattering 50mm compositions, subtle grain, soft diffusion and sparkling highlights. Convey the lyric's lightly tipsy sweetness metaphorically through color, rhythm and expression; tasteful all-ages romance only, no explicit sensuality, provocative posing, bedroom context, intoxication, text, logos or watermarks." },
  { id: "moonlit-coastal-romance", name: "Moonlit Coastal Romance · 月夜海岸", image: "/_next/static/visual-identities/nostalgic-home-movie.png", description: "Bright moonlit intimacy, sea breeze and movement into dawn", prompt: "Bright contemporary moonlit coastal romance, an adult couple moving naturally along a quiet clean beach, affectionate chemistry expressed through walking, turning, swaying and embracing beside the tide, wind moving hair and lightweight summer clothing, pearl-blue moonlight, silver surf, warm luminous skin, coral and honey highlights, wet-sand reflections, cinematic 35mm realism, intimate 50mm and 85mm portraits, fluid body movement, gentle film grain and highlight bloom, gradually transitioning toward peach-gold dawn; emotionally warm and elegant, never dark, static, staged, cyberpunk, explicit, melodramatic, text, logo or watermark." },
  { id: "gritty-urban-documentary", name: "Gritty Urban Documentary", image: "/_next/static/visual-identities/gritty-urban-documentary.png", description: "Raw city realism, available light, tactile grain", prompt: "Gritty urban documentary photography, raw observational realism, handheld immediacy, available city light, muted concrete palette, tactile film grain, imperfect lived-in locations, honest unposed emotion." },
  { id: "golden-age-cinema", name: "Elegant Golden-Age Cinema", image: "/_next/static/visual-identities/golden-age-cinema.png", description: "Polished classic drama, luminous highlights", prompt: "Elegant golden-age cinema, classical studio-era composition, luminous highlights, graceful blocking, sophisticated production design, warm restrained color, polished 35mm film texture." },
  { id: "chinese-ink-fantasy", name: "Chinese Ink-Painting Fantasy", image: "/_next/static/visual-identities/chinese-ink-fantasy.png", description: "Expressive ink, mist, poetic negative space", prompt: "Chinese ink-painting fantasy, expressive brush textures, layered mist, poetic negative space, restrained mineral colors, cinematic depth translated through shan shui composition, dreamlike but emotionally legible." },
  { id: "hong-kong-90s", name: "1990s Hong Kong Film", image: "/_next/static/visual-identities/hong-kong-90s.png", description: "Neon streets, humid air, analog romance", prompt: "1990s Hong Kong film aesthetic, humid neon streets, saturated practical lights, analog 35mm grain, expressive wide-angle framing, romantic urban melancholy, energetic candid composition." },
  { id: "minimalist-arthouse", name: "Minimalist Arthouse", image: "/_next/static/visual-identities/minimalist-arthouse.png", description: "Quiet geometry, restraint, spacious frames", prompt: "Minimalist arthouse cinema, rigorous geometric framing, spacious negative space, restrained neutral palette, quiet natural light, sparse production design, subtle human gesture, contemplative visual rhythm." },
  { id: "surreal-dream", name: "Surreal Dream Photography", image: "/_next/static/visual-identities/surreal-dream.png", description: "Impossible details, poetic dream logic", prompt: "Surreal dream photography, poetic impossible details, uncanny scale and reflections, soft atmospheric light, refined editorial realism, symbolic visual logic, cinematic rather than psychedelic." },
  { id: "nostalgic-home-movie", name: "Warm Nostalgic Home Movie", image: "/_next/static/visual-identities/nostalgic-home-movie.png", description: "Sun-faded warmth, intimate remembered moments", prompt: "Warm nostalgic home-movie aesthetic, intimate candid moments, sun-faded colors, gentle overexposure, soft vintage lens, subtle 8mm texture, affectionate imperfection, memory-like naturalism." },
  { id: "contemporary-memory-cinema", name: "Contemporary Memory Cinema", image: "/_next/static/visual-identities/nostalgic-home-movie.png", description: "Warm everyday memories contrasted with a calm present", prompt: "Contemporary East Asian memory cinema, emotionally restrained urban realism, natural adult performances, intimate everyday gestures, clean present-day streets and apartments, soft summer daylight, rain-window reflections, warm remembered moments contrasted with quiet neutral present time, delicate 35mm texture, gentle highlight bloom and honest human emotion. Avoid melodrama, vintage period styling, oppressive darkness, fantasy symbolism, excessive crying, text, logos and watermarks." },
  { id: "high-contrast-noir", name: "High-Contrast Noir", image: "/_next/static/visual-identities/high-contrast-noir.png", description: "Deep shadow, sharp light, moral tension", prompt: "High-contrast film noir, sculpted hard light, deep black shadows, wet reflective streets, graphic silhouettes, tense off-center composition, monochrome or severely restrained color, moral ambiguity." },
  { id: "retro-futurist-neon", name: "Retro-Futurist Neon", image: "/_next/static/visual-identities/retro-futurist-neon.png", description: "Electric color, sleek nostalgic futures", prompt: "Retro-futurist neon cinema, electric cyan-magenta-amber palette, sleek nostalgic technology, glowing atmospheric haze, bold graphic architecture, cinematic anamorphic light, human emotion inside a designed future." },
  { id: "romantic-digital-pop", name: "Romantic Digital Pop · 浪漫数码流行", image: "/_next/static/visual-identities/retro-futurist-neon.png", description: "Bright urban romance, rain reflections and subtle heartwave signals", prompt: "Bright contemporary East Asian romantic digital-pop cinema, polished present-day city realism, intimate expressive adult portraits, rain-covered glass and luminous street reflections, pearl gray and translucent blue evolving into restrained neon pink, peach-orange warmth and clear-sky blue. Visualize emotional connection through subtle heartbeat-shaped reflections, delicate signal-like light trails, coffee ripples, rain patterns and matched compositions, never literal full-screen interfaces. Modern wardrobe, phones, clean car interiors, cafés and apartments; soft bloom, healthy readable skin, clean cinematic 16:9 framing and bittersweet emotional clarity; no dark cyberpunk, horror, ghost figures, vintage objects, distressed locations, excessive technology graphics, text, logos or watermarks." },
  { id: "pastoral-realism", name: "Natural Pastoral Realism", image: "/_next/static/visual-identities/pastoral-realism.png", description: "Open landscapes, honest daylight, calm texture", prompt: "Natural pastoral realism, expansive lived-in landscapes, honest daylight, earth and vegetation palette, gentle weather, tactile rural textures, unforced performances, calm cinematic composition." },
  { id: "cinematic-anime-realism", name: "Cinematic Anime Realism", image: "/_next/static/visual-identities/cinematic-anime-realism.png", description: "Theatrical detail, believable light, restrained emotion", prompt: "Cinematic anime realism, finely painted environments, believable adult anatomy, restrained expressive acting, natural atmospheric perspective, premium theatrical animation finish, blue-hour light with warm practical highlights." },
  { id: "1990s-cel-anime", name: "1990s Cel Anime", image: "/_next/static/visual-identities/1990s-cel-anime.png", description: "Hand-painted backgrounds, bold ink, analog grain", prompt: "Authentic 1990s hand-painted cel anime, mature character proportions, confident ink outlines, limited cel shading, detailed painted backgrounds, saturated dusk color, subtle analog film grain and registration texture." },
  { id: "donghua-fantasy", name: "Donghua Fantasy", image: "/_next/static/visual-identities/donghua-fantasy.png", description: "Elegant Chinese fantasy, luminous mountain worlds", prompt: "Premium Chinese donghua fantasy, elegant mature character design, flowing fabric, ornate but controlled ancient architecture, layered mountain atmosphere, luminous violet dusk and warm lantern glow, majestic cinematic scale." },
  { id: "mythic-xianxia-donghua", name: "Mythic Xianxia Donghua · 仙侠神魔史诗", image: "/_next/static/visual-identities/donghua-fantasy.png", description: "Nine-Heavens scale, reincarnation, heart-fire and immortal vows", prompt: "Premium mythic Chinese xianxia donghua, mature elegant immortal characters, emotionally restrained divine romance, immense Nine-Heavens scale, shattered moon mountains, storm-driven pine valleys, icy Forgetting River, vermilion heart-fire, red-gold fate thread, black-and-white celestial pages, refined flowing robes, hand-painted shan-shui atmosphere, luminous volumetric clouds and feature-film compositing. Epic but visually controlled; no plastic 3D faces, generic mobile-game armor, Western medieval design, text, logos or watermarks." },
  { id: "ink-wash-anime", name: "Ink-Wash Anime", image: "/_next/static/visual-identities/ink-wash-anime.png", description: "Anime figures within expressive Chinese ink landscapes", prompt: "Anime character design integrated with expressive Chinese ink-wash painting, visible brush texture, poetic negative space, restrained mineral pigments, misty shan shui depth, pale dusk wash with one warm horizon accent." },
  { id: "cyberpunk-anime", name: "Cyberpunk Anime", image: "/_next/static/visual-identities/cyberpunk-anime.png", description: "Rain-soaked megacities and electric cel color", prompt: "High-end cyberpunk anime, crisp expressive adult character silhouette, intricate futuristic city design, rain haze, luminous transit lines, electric cyan magenta and amber against deep indigo, subtle analog cel texture." },
  { id: "shojo-romance", name: "Shōjo Romance", image: "/_next/static/visual-identities/shojo-romance.png", description: "Delicate linework, watercolor light, tender yearning", prompt: "Refined shōjo romance anime, elegant mature character design, delicate graceful linework, luminous atmospheric backgrounds, subtle floral light motifs, soft watercolor textures, rose lavender and warm-gold dusk, tender yearning without kitsch." },
  { id: "2d-3d-hybrid", name: "2D–3D Hybrid", image: "/_next/static/visual-identities/2d-3d-hybrid.png", description: "Hand-drawn characters in dimensional worlds", prompt: "Bold 2D hand-drawn adult character with graphic cel shading integrated seamlessly into a tactile dimensional 3D environment, painterly textures, expressive silhouette, cinematic depth and parallax, cohesive cobalt-dusk and amber-window lighting." },
  { id: "graphic-manga", name: "Graphic Manga", image: "/_next/static/visual-identities/graphic-manga.png", description: "Ink, halftone and selective red", prompt: "Premium graphic manga illustration, black-and-white ink, varied confident line weight, large areas of black, halftone screentone, selective deep-red accents, dynamic mature seinen composition without panel borders." },
  { id: "surreal-stillness", name: "Surreal Stillness", image: "/_next/static/visual-identities/surreal-stillness.png", description: "Quiet realism with one impossible element", prompt: "Refined cinematic surrealism with quiet photographic stillness, restrained realistic environments interrupted by one impossible monumental element, spacious composition, uncanny calm, cool blue-gray palette with a pale warm horizon." },
  { id: "neo-art-deco", name: "Neo Art Deco", image: "/_next/static/visual-identities/neo-art-deco.png", description: "Black, gold and emerald geometric opulence", prompt: "Neo Art Deco cinematic illustration, streamlined symmetry, stepped monumental towers, polished black stone, brushed gold, emerald glass, fan and sunburst geometry, glamorous contemporary refinement, opulent twilight." },
  { id: "analog-poetcore", name: "Analog Poetcore", image: "/_next/static/visual-identities/analog-poetcore.png", description: "Faded film and literary melancholy", prompt: "Analog poetcore, intimate 35mm editorial photography, faded warm film, candlelight, worn paper, journals, wool and dark wood textures, literary melancholy, tactile human imperfection, tobacco brown, dusty blue, parchment and amber." },
  { id: "tactile-stop-motion", name: "Tactile Stop-Motion", image: "/_next/static/visual-identities/tactile-stop-motion.png", description: "Clay, felt and handcrafted miniature worlds", prompt: "Handcrafted tactile stop-motion miniature, expressive adult puppet, wool-felt clothing, clay face, paper-and-card environments, visible fingerprints and handmade seams, practical miniature lighting, shallow depth of field, premium feature-film craft." },
  { id: "lyrical-folk-cinema", name: "Lyrical Folk Cinema", image: "/_next/static/visual-identities/lyrical-folk-cinema.png", description: "Communal warmth, mountain landscapes and truthful farewells", prompt: "Lyrical contemporary folk cinema, emotionally truthful communal life, expansive mountain landscapes, intimate friendship, natural faces and unforced movement, warm bonfire light against moonlit blue night, restrained contemporary regional clothing without invented ceremonial costumes, tactile instruments and lived-in locations, poetic dawn atmosphere, observational 35mm cinematography, quiet human realism, no fantasy, tourism-advertising gloss, exoticism, or generic music-video glamour." },
];

function visualDnaPreviewImage(name: string) {
  const value = name.toLowerCase();
  if (/(wuxia|nine heavens|xianxia)/.test(value)) return "/_next/static/visual-identities/donghua-fantasy.png";
  if (/(jiangnan|ink)/.test(value)) return "/_next/static/visual-identities/chinese-ink-fantasy.png";
  if (value.includes("graphic manga")) return "/_next/static/visual-identities/graphic-manga.png";
  if (value.includes("surreal")) return "/_next/static/visual-identities/surreal-stillness.png";
  if (value.includes("art deco")) return "/_next/static/visual-identities/neo-art-deco.png";
  if (value.includes("analog")) return "/_next/static/visual-identities/analog-poetcore.png";
  if (value.includes("stop-motion")) return "/_next/static/visual-identities/tactile-stop-motion.png";
  if (/(folk|backpack|high-speed)/.test(value)) return "/_next/static/visual-identities/pastoral-realism.png";
  if (/(moonlight|heartwave|rosé|neon)/.test(value)) return "/_next/static/visual-identities/retro-futurist-neon.png";
  return "/_next/static/visual-identities/nostalgic-home-movie.png";
}
const styleLibrary = [
  {
    name: "Cinematic Heartbreak",
    genre: "Cinematic Pop",
    mood: "Melancholic",
    voice: "Female vocal",
    tempo: 78,
    details:
      "intimate piano opening, aching strings, restrained verse, enormous emotional final chorus, polished cinematic mix",
  },
  {
    name: "Mandopop Power Ballad",
    genre: "Mandopop",
    mood: "Romantic",
    voice: "Male vocal",
    tempo: 72,
    details:
      "warm piano, live drums, expressive guitar, emotional vocal lift, dramatic key-change finale",
  },
  {
    name: "Rainy Night Indie",
    genre: "Indie Pop",
    mood: "Dreamy",
    voice: "Female vocal",
    tempo: 92,
    details:
      "muted electric guitar, soft room drums, hazy synth texture, close whispered verse, bittersweet chorus",
  },
  {
    name: "Midnight R&B",
    genre: "R&B",
    mood: "Dark",
    voice: "Duet",
    tempo: 68,
    details:
      "deep sub bass, sparse keys, breathy call-and-response vocals, nocturnal atmosphere, silky modern production",
  },
  {
    name: "Acoustic Confession",
    genre: "Acoustic",
    mood: "Hopeful",
    voice: "Male vocal",
    tempo: 84,
    details:
      "fingerpicked acoustic guitar, natural room sound, vulnerable vocal, subtle cello, uplifting final harmony",
  },
  {
    name: "Neon Drive",
    genre: "Synthwave",
    mood: "Euphoric",
    voice: "Female vocal",
    tempo: 118,
    details:
      "analog arpeggios, gated drums, wide retro synths, urgent pre-chorus, explosive neon hook",
  },
  {
    name: "Dream Pop Memory",
    genre: "Indie Pop",
    mood: "Dreamy",
    voice: "Duet",
    tempo: 96,
    details:
      "washed guitars, floating pads, soft duet harmonies, nostalgic tape color, slow-building wall of sound",
  },
  {
    name: "Dark Trailer Anthem",
    genre: "Cinematic Pop",
    mood: "Dark",
    voice: "Male vocal",
    tempo: 104,
    details:
      "low brass, pulsing percussion, tense strings, gravelly lead vocal, colossal trailer-style climax",
  },
];
const longMvBackgroundDnaPresets = [
  { id: "jiangnan-spring", name: "Jiangnan Spring Mist · 江南春雾", prompt: "Luminous Jiangnan water town in spring, pale willow green, peach blossoms, white walls and dark-tile roofs, narrow canal, stone bridge, drifting morning mist, soft apricot sunrise, delicate ink-wash atmosphere, calm open foreground, elegant and airy rather than dark." },
  { id: "lotus-summer", name: "Lotus Summer · 荷塘盛夏", prompt: "Warm Chinese summer garden beside a broad lotus lake, layered emerald leaves and pale pink blossoms, distant pavilion, golden late-afternoon light, soft breeze visible on water, refined jade and coral palette, generous foreground stage area." },
  { id: "maple-autumn", name: "Maple Mountain Autumn · 枫林秋山", prompt: "Cinematic Chinese mountain valley in autumn, vermilion maples, amber grasses, distant tiled pavilion and winding river, translucent morning haze, warm copper and muted gold palette, poetic depth, no decay or gloomy darkness." },
  { id: "silver-winter", name: "Silver Winter Lake · 银雪冬湖", prompt: "Dreamlike winter lake beneath snow-covered Chinese mountains, silver-blue ice, frost-laden plum branches, subtle warm lantern glow, pearl lavender sky, gentle falling snow, luminous high-key fantasy realism, serene rather than bleak." },
  { id: "xianxia-cloud-realm", name: "Xianxia Cloud Realm · 仙侠云境", prompt: "Epic Asian xianxia cloud realm with floating jade mountains, luminous waterfalls descending into cloud seas, distant celestial pavilions, peach-blossom petals, pale cyan and warm gold heavenly light, majestic scale with a clear foreground performance terrace." },
  { id: "moon-palace", name: "Moon Palace Dream · 月宫幻境", prompt: "Elegant Chinese moon-palace fantasy above a sea of clouds, enormous pearl moon, translucent white stone terraces, silver osmanthus trees, silk-like mist, moonlit blue, ivory and restrained gold, romantic celestial stillness and spacious composition." },
  { id: "dunhuang-gold", name: "Dunhuang Golden Dream · 敦煌金梦", prompt: "Dunhuang-inspired desert fantasy at sunset, monumental sandstone cliffs, flowing silk-ribbon shapes, mineral pigment turquoise, cinnabar and antique gold, distant grotto architecture, luminous windswept dust, culturally respectful cinematic illustration, uncluttered foreground." },
  { id: "bamboo-rain", name: "Bamboo Rain Sanctuary · 竹雨幽境", prompt: "Contemporary cinematic bamboo sanctuary in gentle rain, fresh jade bamboo, wet dark stone path, clean wooden pavilion, fine silver rain and soft mist, reflected warm interior light, soothing natural textures, open space for a musician." },
];
function ProfessionalHome() {
  const [step, setStep] = useState(1),
    [title, setTitle] = useState(""),
    [workingProjectPath, setWorkingProjectPath] = useState(""),
    [workingImportBusy, setWorkingImportBusy] = useState(false),
    [lyrics, setLyrics] = useState(""),
    [genre, setGenre] = useState("Cinematic Pop"),
    [mood, setMood] = useState("Melancholic"),
    [voice, setVoice] = useState("Female vocal"),
    [tempo, setTempo] = useState(92),
    [details, setDetails] = useState(
      "warm piano, distant strings, intimate verse, soaring final chorus",
    ),
    [audio, setAudio] = useState<File | null>(null),
    [systemCaptureBusy, setSystemCaptureBusy] = useState(false),
    [systemCaptureRecording, setSystemCaptureRecording] = useState(false),
    [systemCaptureMessage, setSystemCaptureMessage] = useState(""),
    [dnaAudio, setDnaAudio] = useState<File | null>(null),
    [audioDnaBusy, setAudioDnaBusy] = useState(false),
    [audioDnaResult, setAudioDnaResult] = useState<AudioDnaResult | null>(null),
    [audioDnaMessage, setAudioDnaMessage] = useState(""),
    [lyricLanguage, setLyricLanguage] = useState("auto"),
    [lyricLlmReview, setLyricLlmReview] = useState(true),
    [uncertainLyricLines, setUncertainLyricLines] = useState<string[]>([]),
    [lyricExtractBusy, setLyricExtractBusy] = useState(false),
    [extractedLyrics, setExtractedLyrics] = useState(""),
    [extractedLyricsPath, setExtractedLyricsPath] = useState(""),
    [dnaClipSeconds, setDnaClipSeconds] = useState(6),
    [dnaPieceCount, setDnaPieceCount] = useState(3),
    [dnaReduceVocals, setDnaReduceVocals] = useState(false),
    [images, setImages] = useState<Asset[]>([]),
    [effect, setEffect] = useState("neon-particles"),
    [cameraPreset, setCameraPreset] = useState("nine-shot-cinematic"),
    [rendering, setRendering] = useState(false),
    [cameraProofUrl, setCameraProofUrl] = useState(""),
    [cameraProofToken, setCameraProofToken] = useState(""),
    [cameraProofApproved, setCameraProofApproved] = useState(false),
    [motionPlan, setMotionPlan] = useState<MotionPlan | null>(null),
    [motionPlanBusy, setMotionPlanBusy] = useState(false),
    [activeRenders, setActiveRenders] = useState<ActiveRender[]>([]),
    [message, setMessage] = useState(""),
    [youtubeConnected, setYoutubeConnected] = useState(false),
    [youtubeClientConfigured, setYoutubeClientConfigured] = useState(false),
    [youtubeBusy, setYoutubeBusy] = useState(false),
    [youtubeStatus, setYoutubeStatus] = useState(""),
    [youtubeUrl, setYoutubeUrl] = useState(""),
    [youtubeAuthorizationUrl, setYoutubeAuthorizationUrl] = useState(""),
    [youtubeTitle, setYoutubeTitle] = useState(""),
    [youtubeDescription, setYoutubeDescription] = useState(""),
    [youtubeTags, setYoutubeTags] = useState<string[]>([]),
    [youtubePlaylist, setYoutubePlaylist] = useState("2026流行歌曲 城市民谣"),
    [youtubeMetadataBusy, setYoutubeMetadataBusy] = useState(false),
    [youtubeTargetAudience, setYoutubeTargetAudience] = useState("Chinese-speaking listeners age 20–45 who like emotional music and cinematic MVs"),
    [youtubeTrendKeywords, setYoutubeTrendKeywords] = useState<string[]>([...youtubeResearchTrends]),
    [youtubeMetadataDetails, setYoutubeMetadataDetails] = useState<YoutubeMetadataPackage | null>(null),
    [youtubeCardPlan, setYoutubeCardPlan] = useState<YoutubeCardPlan | null>(null),
    [youtubeCardBusy, setYoutubeCardBusy] = useState(false),
    [youtubePlaylistPlan, setYoutubePlaylistPlan] = useState<YoutubePlaylistPlan | null>(null),
    [youtubePlaylistBusy, setYoutubePlaylistBusy] = useState(false),
    [youtubePlaylistSelection, setYoutubePlaylistSelection] = useState<string[]>([]),
    [youtubeNewPlaylistPrivacy, setYoutubeNewPlaylistPrivacy] = useState("private"),
    [youtubePrivacy, setYoutubePrivacy] = useState("private"),
    [autoUploadYoutube, setAutoUploadYoutube] = useState(false),
    [subtitleCues, setSubtitleCues] = useState<SubtitleCue[]>([]),
    [subtitleCuesDirty, setSubtitleCuesDirty] = useState(false),
    [subtitleSceneStarts, setSubtitleSceneStarts] = useState<number[]>([]),
    [subtitleReviewOpen, setSubtitleReviewOpen] = useState(false),
    [subtitleReviewBusy, setSubtitleReviewBusy] = useState(false),
    [subtitleLoadStatus, setSubtitleLoadStatus] = useState(""),
    [alignmentReviewRequired, setAlignmentReviewRequired] = useState(false),
    [reviewPlayhead, setReviewPlayhead] = useState(0),
    [hasExistingVideo, setHasExistingVideo] = useState(false),
    [savedAt, setSavedAt] = useState<number | null>(null),
    [projects, setProjects] = useState<SavedProject[]>([]),
    [folderProjects, setFolderProjects] = useState<FolderProject[]>([]),
    [draggedImage, setDraggedImage] = useState<number | null>(null),
    [libraryStyle, setLibraryStyle] = useState(styleLibrary[0].name),
    [storyboard, setStoryboard] = useState<Shot[]>([]),
    [visualBible, setVisualBible] = useState(""),
    [storyTreatment, setStoryTreatment] = useState(""),
    [storyMode, setStoryMode] = useState("Still Image Lyric Montage"),
    [storyPremise, setStoryPremise] = useState(""),
    [visualIdentityId, setVisualIdentityId] = useState(""),
    [visualDNA, setVisualDNA] = useState<VisualDNA | null>(null),
    [secondaryVisualIdentityId, setSecondaryVisualIdentityId] = useState(""),
    [secondaryDnaPresetName, setSecondaryDnaPresetName] = useState(""),
    [fusionRatio, setFusionRatio] = useState(30),
    [fusionFocus, setFusionFocus] = useState("balanced"),
    [dnaSuggestions, setDnaSuggestions] = useState<VisualDNA[]>([]),
    [customDnaPresets, setCustomDnaPresets] = useState<VisualDnaPreset[]>([]),
    [dnaPresetName, setDnaPresetName] = useState(""),
    [dnaTransferText, setDnaTransferText] = useState(""),
    [ethnicCommunity, setEthnicCommunity] = useState(""),
    [artDirector, setArtDirector] = useState("openai"),
    [shotCount, setShotCount] = useState(10),
    [imageModel, setImageModel] = useState("gpt-image-2"),
    [makeCover, setMakeCover] = useState(true),
    [promoDescription, setPromoDescription] = useState(
      "Official music video · A cinematic story in music",
    ),
    [englishTitle, setEnglishTitle] = useState(""),
    [coverPromotion, setCoverPromotion] = useState(""),
    [printLyrics, setPrintLyrics] = useState(true),
    [englishLyrics, setEnglishLyrics] = useState(""),
    [lyricAuthor, setLyricAuthor] = useState(""),
    [coverArtPrompt, setCoverArtPrompt] = useState(""),
    [coverPromptBusy, setCoverPromptBusy] = useState(false),
    [coverConcept, setCoverConcept] = useState(""),
    [mainCharacter, setMainCharacter] = useState("Both"),
    [ethnicity, setEthnicity] = useState("Unspecified"),
    [additionalVisualPrompt, setAdditionalVisualPrompt] = useState(""),
    [allowHandProps, setAllowHandProps] = useState(false),
    [compareShotIndex, setCompareShotIndex] = useState(0),
    [selectedShots, setSelectedShots] = useState<number[]>([]),
    [regeneratingShots, setRegeneratingShots] = useState<number[]>([]),
    [shotDnaBusy, setShotDnaBusy] = useState<number | null>(null),
    [quickCharacterFile, setQuickCharacterFile] = useState(""),
    [quickSecondCharacterFile, setQuickSecondCharacterFile] = useState(""),
    [quickCharacterChanged, setQuickCharacterChanged] = useState(false),
    [quickShotDnaId, setQuickShotDnaId] = useState("auto"),
    [replaceImageIndex, setReplaceImageIndex] = useState<number | null>(null),
    [zoomedImageIndex, setZoomedImageIndex] = useState<number | null>(null),
    [zoomedReferenceIndex, setZoomedReferenceIndex] = useState<number | null>(null),
    [testImageReady, setTestImageReady] = useState(false),
    [references, setReferences] = useState<ReferenceAsset[]>([]),
    [aiBusy, setAiBusy] = useState(false),
    [activeImageJob, setActiveImageJob] = useState(""),
    [stoppingImageJob, setStoppingImageJob] = useState(false),
    [aiMessage, setAiMessage] = useState(""),
    [showAiSetup, setShowAiSetup] = useState(false),
    [openaiKey, setOpenaiKey] = useState(""),
    [apiframeKey, setApiframeKey] = useState(""),
    [aiReady, setAiReady] = useState({ openai: false, apiframe: false });
  const [characterName, setCharacterName] = useState("Lead");
  const [characterWorkspace, setCharacterWorkspace] = useState<"cast" | "studio">("cast");
  const [characterRole, setCharacterRole] = useState("Female lead");
  const [characterDescription, setCharacterDescription] = useState("");
  const [characterWardrobe, setCharacterWardrobe] = useState("");
  const [characterHairstyle, setCharacterHairstyle] = useState("");
  const [characterSource, setCharacterSource] = useState<Asset | null>(null);
  const [wardrobeSource, setWardrobeSource] = useState<Asset | null>(null);
  const [coupleMaleSource, setCoupleMaleSource] = useState<Asset | null>(null);
  const [coupleFemaleSource, setCoupleFemaleSource] = useState<Asset | null>(null);
  const [coupleResult, setCoupleResult] = useState<Asset | null>(null);
  const [coupleName, setCoupleName] = useState("Lead Couple");
  const [savedCharacters, setSavedCharacters] = useState<SavedCharacter[]>([]);
  const [wardrobeLibrary, setWardrobeLibrary] = useState<string[]>([]);
  const [characterFileLibrary, setCharacterFileLibrary] = useState<string[]>([]);
  const [supportLibrary, setSupportLibrary] = useState<string[]>([]);
  const [supportRole, setSupportRole] = useState("Location");
  const [clipFrames, setClipFrames] = useState<ClipFrame[]>([]);
  const [selectedClipFrames, setSelectedClipFrames] = useState<number[]>([]);
  const [clipFrameRole, setClipFrameRole] = useState("Visual style");
  const [clipBusy, setClipBusy] = useState(false);
  const [videoLearningFile, setVideoLearningFile] = useState<File | null>(null);
  const [videoLearningTitle, setVideoLearningTitle] = useState("");
  const [videoLearningFrameCount, setVideoLearningFrameCount] = useState(18);
  const [videoLearningMode, setVideoLearningMode] = useState("auto");
  const [videoLearningBusy, setVideoLearningBusy] = useState(false);
  const [videoLearningStatus, setVideoLearningStatus] = useState("Choose a reference video to learn its reusable visual language.");
  const [videoLearningLibrary, setVideoLearningLibrary] = useState<VideoLearningLibraryItem[]>([]);
  const [videoLearningRecord, setVideoLearningRecord] = useState<VideoLearningRecord | null>(null);
  const [videoLearningQuery, setVideoLearningQuery] = useState("");
  const [commentsUrl, setCommentsUrl] = useState("");
  const [commentsRows, setCommentsRows] = useState<Array<{ id: string; author: string; text: string; published_at: string; likes: number; reply_count: number }>>([]);
  const [commentsNext, setCommentsNext] = useState("");
  const [commentsSource, setCommentsSource] = useState("");
  const [commentsStatus, setCommentsStatus] = useState("");
  const [commentsBusy, setCommentsBusy] = useState(false);

  const [knowledgeGraph, setKnowledgeGraph] = useState<KnowledgeGraph>({ nodes: [], edges: [], counts: { nodes: 0, edges: 0 } });
  const [knowledgeGraphQuery, setKnowledgeGraphQuery] = useState("");
  const [knowledgeGraphType, setKnowledgeGraphType] = useState("all");
  const [selectedKnowledgeNode, setSelectedKnowledgeNode] = useState<KnowledgeNode | null>(null);
  const [selectedKnowledgeIds, setSelectedKnowledgeIds] = useState<string[]>([]);
  const [knowledgeObjective, setKnowledgeObjective] = useState("");
  const [compiledKnowledgeBrief, setCompiledKnowledgeBrief] = useState("");
  const [knowledgeNodePositions, setKnowledgeNodePositions] = useState<Record<string, { x: number; y: number }>>({});
  const [draggedKnowledgeNode, setDraggedKnowledgeNode] = useState<string | null>(null);
  const [knowledgeGraphFullscreen, setKnowledgeGraphFullscreen] = useState(false);
  const [knowledgeGraphZoom, setKnowledgeGraphZoom] = useState(1);
  const knowledgeSvgRef = useRef<SVGSVGElement | null>(null);
  const [footageFolder, setFootageFolder] = useState("D:\\4K治愈人物情感视频-横屏\\4K治愈人物情感视频-横屏");
  const [footageJob, setFootageJob] = useState("");
  const [footageStatus, setFootageStatus] = useState("Not scanned");
  const [footageLibraryId, setFootageLibraryId] = useState("");
  const [footageCount, setFootageCount] = useState(0);
  const [footageMatches, setFootageMatches] = useState<FootageMatch[]>([]);
  const [footageBusy, setFootageBusy] = useState(false);
  const [footageCharacterFile, setFootageCharacterFile] = useState("");
  const [openrouterLastFrameFile, setOpenrouterLastFrameFile] = useState("");
  const [footageFramePrompt, setFootageFramePrompt] = useState("");
  const [footageFrameBusy, setFootageFrameBusy] = useState<number | null>(null);
  const [footageGeneratedFrames, setFootageGeneratedFrames] = useState<Record<number, string>>({});
  const [greenScreenClip, setGreenScreenClip] = useState<File | null>(null);
  const [characterMovies, setCharacterMovies] = useState<CharacterMovieAsset[]>([]);
  const [characterMovieAsset, setCharacterMovieAsset] = useState("");
  const [characterMovieName, setCharacterMovieName] = useState("Lead walk");
  const [characterMovieAction, setCharacterMovieAction] = useState("walking-right");
  const [characterMovieBusy, setCharacterMovieBusy] = useState(false);
  const [openrouterVideoModel, setOpenrouterVideoModel] = useState("x-ai/grok-imagine-video");
  const [openrouterMotionType, setOpenrouterMotionType] = useState("walk");
  const [openrouterImageMode, setOpenrouterImageMode] = useState("first_frame");
  const [openrouterVideoPrompt, setOpenrouterVideoPrompt] = useState("Use the exact adult character identities, faces, hairstyles, body proportions and original clothing from the selected reference image. Preserve both distinct people. They are an established loving couple, not two separate models in a lineup. NON-NEGOTIABLE MOTION: both people continuously walk in place for the entire five seconds as if on an invisible treadmill. Show at least four clear alternating left-right steps per person: knees bend, each foot lifts fully from the floor, swings forward, lands, then the opposite foot repeats. Arms counter-swing naturally. Never stop, settle into a pose, stand still, sway, or merely lean. Keep them very close shoulder-to-shoulder with almost no gap and hold inside hands throughout; express intimacy through close spacing, relaxed smiles, and synchronized cadence without interrupting the walk. Do not turn toward each other or pause for a glance. Keep their pelvis and body center fixed in screen coordinates: no forward, backward, or sideways travel across the frame. Complete bodies and feet visible throughout. Locked camera and fixed framing. End on the same walking phase as the opening frame for a seamless cyclic repeat; no cuts, zoom, camera movement, slow motion, or freeze frame. Perfectly flat evenly lit pure chroma-green studio background edge to edge, no props, scenery, floor seam, text, or background shadows. Designed for clean chroma-key compositing and continuous looping.");
  const [openrouterVideoBusy, setOpenrouterVideoBusy] = useState(false);
  const [chromaBusy, setChromaBusy] = useState<number | null>(null);
  const [chromaPosition, setChromaPosition] = useState("center");
  const [chromaScale, setChromaScale] = useState(0.78);
  const [footageCompositeVideos, setFootageCompositeVideos] = useState<Record<number, string>>({});
  const [longMvTitle, setLongMvTitle] = useState("中国传统音乐精选");
  const [longMvTracks, setLongMvTracks] = useState<File[]>([]);
  const [longMvBackgrounds, setLongMvBackgrounds] = useState<File[]>([]);
  const [longMvBackgroundAssets, setLongMvBackgroundAssets] = useState<string[]>([]);
  const [longMvBackgroundVideos, setLongMvBackgroundVideos] = useState<Array<{ id: string; name: string; duration: number }>>([]);
  const [longMvBackgroundDna, setLongMvBackgroundDna] = useState(longMvBackgroundDnaPresets[0].id);
  const [longMvCharacter, setLongMvCharacter] = useState("");
  const [longMvPosition, setLongMvPosition] = useState("right");
  const [longMvScale, setLongMvScale] = useState(0.72);
  const [longMvEffect, setLongMvEffect] = useState("validated-neon-mist");
  const [longMvEffectStrength, setLongMvEffectStrength] = useState(0.24);
  const [longMvTrackCards, setLongMvTrackCards] = useState(true);
  const [longMvTrackCardDuration, setLongMvTrackCardDuration] = useState(5);
  const [longMvTrackEnglishTitles, setLongMvTrackEnglishTitles] = useState<string[]>([]);
  const [longMvPlaylist, setLongMvPlaylist] = useState("中国传统音乐 · 古筝治愈音乐");
  const [longMvUploadedVideoId, setLongMvUploadedVideoId] = useState("");
  const [longMvPrivacy, setLongMvPrivacy] = useState("private");
  const [longMvBusy, setLongMvBusy] = useState(false);
  const [longMvStatus, setLongMvStatus] = useState("");
  const [longMvResult, setLongMvResult] = useState<{ title: string; output: string; duration: number; chapters: string; metadata: { title: string; description: string; tags: string[]; playlist: string } } | null>(null);
  const [longMvProjects, setLongMvProjects] = useState<Array<{ title: string; safe_title: string; created: string; duration: number; track_count: number; output_exists: boolean }>>([]);
  const [longMvSavedProject, setLongMvSavedProject] = useState("");
  const imageInput = useRef<HTMLInputElement>(null),
    replaceImageInput = useRef<HTMLInputElement>(null),
    audioInput = useRef<HTMLInputElement>(null),
    dnaAudioInput = useRef<HTMLInputElement>(null),
    referenceInput = useRef<HTMLInputElement>(null),
    characterSourceInput = useRef<HTMLInputElement>(null),
    wardrobeSourceInput = useRef<HTMLInputElement>(null),
    coupleMaleInput = useRef<HTMLInputElement>(null),
    coupleFemaleInput = useRef<HTMLInputElement>(null),
    supportSourceInput = useRef<HTMLInputElement>(null),
    clipInput = useRef<HTMLInputElement>(null),
    videoLearningInput = useRef<HTMLInputElement>(null),
    subtitleInput = useRef<HTMLInputElement>(null),
    greenScreenInput = useRef<HTMLInputElement>(null),
    reviewAudio = useRef<HTMLAudioElement>(null);
  const extractAfterAudioSelect = useRef(false);
  const projectId = useRef("");
  const urlProjectLoaded = useRef(false);
  const prompt = useMemo(
    () =>
      `${mood.toLowerCase()} ${genre.toLowerCase()}, ${voice.toLowerCase()}, ${tempo} BPM, ${details}`,
    [mood, genre, voice, tempo, details],
  );
  const visualIdentity = visualIdentities.find((item) => item.id === visualIdentityId);
  const secondaryVisualIdentity = visualIdentities.find((item) => item.id === secondaryVisualIdentityId);
  const secondaryDnaPreset = [...builtInVisualDnaPresets, ...customDnaPresets].find((item) => item.name === secondaryDnaPresetName);
  const detectedCommunity = useMemo(
    () => detectEthnicCommunity(`${title}\n${lyrics}\n${storyPremise}\n${additionalVisualPrompt}`),
    [title, lyrics, storyPremise, additionalVisualPrompt],
  );
  const dnaPrompt = visualDnaPrompt(visualDNA, ethnicCommunity || detectedCommunity);
  const fusionActive = Boolean(secondaryVisualIdentity || secondaryDnaPreset);
  const baseRatio = 100 - fusionRatio;
  const fusionRule = fusionActive
    ? `DNA FUSION CONTRACT: preserve the base direction at ${baseRatio}% and incorporate the secondary direction at ${fusionRatio}%. Fusion priority is ${fusionFocus}. Resolve conflicts in favor of the base direction. Never split the frame into two styles, make a collage, or alternate unrelated art styles.`
    : "";
  const resolvedVisualIdentityPrompt = [
    visualIdentity?.prompt || "",
    secondaryVisualIdentity ? `${fusionRule} SECONDARY VISUAL ID: ${secondaryVisualIdentity.prompt}` : "",
  ].filter(Boolean).join("\n");
  const resolvedDnaPrompt = [
    dnaPrompt,
    secondaryDnaPreset ? `${fusionRule} SECONDARY STYLE DNA: ${visualDnaPrompt(secondaryDnaPreset.dna, ethnicCommunity || detectedCommunity)}` : "",
  ].filter(Boolean).join("\n");
  function composeGenerationVisualBible(includeCharacterSettings = true) {
    return [
    visualBible,
    coverArtPrompt.trim() ? `AUTHORITATIVE SHARED COVER + VIDEO VISUAL DIRECTION: ${coverArtPrompt.trim()} Apply its subject, setting, wardrobe, palette, lighting, era, camera and mood consistently to scene images. For scene images, ignore any request for title placement, typography, promotional copy, logos or other cover-only text.` : "",
    includeCharacterSettings && characterDescription.trim() ? `FINAL CURRENT CHARACTER: ${characterName || "Lead"}, ${characterRole}. ${characterDescription.trim()}` : "",
    includeCharacterSettings ? `FINAL HAIRSTYLE: ${characterHairstyle ? hairstyleDirections[characterHairstyle] : (characterSource ? "match the selected identity reference exactly" : "follow the current character description")}. Never invent braids or copy hair from a wardrobe/location/style reference.` : "",
    includeCharacterSettings && characterWardrobe ? `FINAL WARDROBE RULE: ${wardrobeDirections[characterWardrobe]}.` : "",
  ].filter(Boolean).join(" ");
  }
  const generationVisualBible = composeGenerationVisualBible(true);
  function promptForCurrentReferences(shot: Shot, referenceIndices: number[], referenceSet: ReferenceAsset[] = references) {
    const activeRoles = referenceIndices.map((number) => referenceSet[number - 1]?.role || "");
    const hasControllingReference = activeRoles.some((role) =>
      isCharacterReferenceRole(role) || ["Wardrobe reference — mandatory clothing only", "Location", "Visual style"].includes(role)
    );
    if (!hasControllingReference) return shot.image_prompt;
    return [
      "REBUILD THIS FRAME FROM THE CURRENT ATTACHED REFERENCES; DO NOT REUSE APPEARANCE, CLOTHING, HAIRSTYLE, ERA, FURNITURE, VEHICLE OR RENDERING-STYLE DETAILS FROM THE OLD STORYBOARD PROMPT.",
      `Lyric section: ${shot.section}.`,
      `Narrative intent: ${shot.story}.`,
      `Composition: ${shot.composition}; cinematic 16:9 still image.`,
      shot.location_name_zh
        ? `《千里单骑》 location label: print exactly “${shot.location_name_zh}” once at the lower-left in restrained cinematic Chinese typography with a subtle dark backing or shadow for legibility. No other text, captions, logos or watermark.`
        : "No text, captions, location names, logos or watermark.",
      "Use the current project Visual ID and DNA, and obey the final reference contracts.",
    ].join(" ");
  }
  function prepareShotForGeneration(shot: Shot, includeAllReferences = false, referenceSet: ReferenceAsset[] = references): Shot {
    const automaticallyIncluded = referenceSet.map((item, index) => {
      if (includeAllReferences) return index + 1;
      if (item.role === "Visual style" || item.role === "Location") return index + 1;
      if (["single_character", "multi_character"].includes(shot.composition) && (isCharacterReferenceRole(item.role) || item.role === "Wardrobe reference — mandatory clothing only")) return index + 1;
      return 0;
    }).filter(Boolean);
    const referenceIndices = Array.from(new Set([...(shot.reference_indices || []), ...automaticallyIncluded]));
    return { ...shot, reference_indices: referenceIndices, image_prompt: promptForCurrentReferences(shot, referenceIndices, referenceSet) };
  }
  function buildVisualDNA(previous: VisualDNA | null = null, field?: keyof typeof visualDnaPools) {
    const seed = crypto.randomUUID().slice(0, 8).toUpperCase();
    const keys = Object.keys(visualDnaPools) as (keyof typeof visualDnaPools)[];
    const next = { ...(previous || {}), seed, locked: false } as VisualDNA;
    keys.forEach((key) => {
      if (field && key !== field && previous) return;
      const pool = visualDnaPools[key];
      const choices = pool.filter((value) => value !== previous?.[key]);
      next[key] = choices[crypto.getRandomValues(new Uint32Array(1))[0] % choices.length];
    });
    return next;
  }
  function suggestVisualDNA() {
    if (visualDNA?.locked) {
      setAiMessage("Visual DNA is locked. Unlock it before requesting new directions.");
      return;
    }
    setDnaSuggestions([
      buildVisualDNA(visualDNA),
      buildVisualDNA(visualDNA),
      buildVisualDNA(visualDNA),
    ]);
    setAiMessage("Three Visual DNA directions are ready. Choose one to apply to this project.");
  }
  function createVisualDNA(field?: keyof typeof visualDnaPools) {
    if (visualDNA?.locked) {
      setAiMessage("Visual DNA is locked. Unlock it before remixing.");
      return;
    }
    const next = buildVisualDNA(visualDNA, field);
    setVisualDNA(next);
    setDnaSuggestions([]);
    if (storyboard.length) setAiMessage(`Visual DNA ${field ? `${field} ` : ""}remixed. Rebuild the storyboard to apply it.`);
    else setAiMessage(`Visual DNA ${next.seed} created. It will guide the storyboard and every generated image.`);
  }
  function parseVisualDNA(value: string): VisualDNA {
    const parsed = JSON.parse(value) as Partial<VisualDNA>;
    const keys: (keyof typeof visualDnaPools)[] = ["paletteProgression", "cameraLens", "worldDesign", "editingComposition", "imageTexture"];
    if (!keys.every((key) => typeof parsed[key] === "string" && parsed[key]!.trim())) throw new Error("Visual DNA JSON is missing one or more required dimensions.");
    return { seed: typeof parsed.seed === "string" && parsed.seed ? parsed.seed : crypto.randomUUID().slice(0, 8).toUpperCase(), paletteProgression: parsed.paletteProgression!, cameraLens: parsed.cameraLens!, worldDesign: parsed.worldDesign!, editingComposition: parsed.editingComposition!, imageTexture: parsed.imageTexture!, locked: false };
  }
  function applyDnaPreset(name: string) {
    const preset = [...builtInVisualDnaPresets, ...customDnaPresets].find((item) => item.name === name);
    if (!preset) return;
    setVisualDNA({ ...preset.dna, locked: false });
    setDnaSuggestions([]);
    setAiMessage(`Visual DNA preset “${preset.name}” applied. Rebuild the storyboard to use it.`);
  }
  function applyJingweiActionSet() {
    const preset = builtInVisualDnaPresets.find((item) => item.name === "Jingwei · Sea Defiance Cinema");
    setVisualIdentityId("jingwei-mythic-defiance");
    if (preset) setVisualDNA({ ...preset.dna, locked: false });
    setQuickShotDnaId("jingwei-sea-defiance-sequence");
    setStoryMode("narrative");
    setAdditionalVisualPrompt("HIGH-ACTION MYTHIC CINEMA. Every consecutive frame must advance the physical story with a visibly different action, body or flight direction, camera height, lens distance and environmental force. Prioritize undertow, impact, transformation, diving, climbing, gripping, carrying, launching and wave resistance. In the final third, transformed Nüwa actively wields one jade-bronze-silver three-pronged Chinese sea-fork: cyan-white magic makes one stone multiply into a physically ordered 镇海巨石阵 breakwater foundation and one zhe branch expand into an interlocking wooden dam that visibly redirects the sea. Show the construction in progressive stages; do not repeat the completed structure in every frame. At least one third of frames must be immense environment or action-scale shots, not portraits. Never repeat a standing pose, centered beauty portrait, decorative flying pose or static bird profile.");
    setCoverArtPrompt("Premium theatrical 2D Chinese fantasy animation in bright turquoise, jade-cyan, cobalt, radiant white, gold-orange and vermilion. A decisive action instant, not a character lineup: tiny Jingwei banks hard above a towering luminous East Sea wave while gripping one wet zhe branch; sun rays, aqua spray, coral-gold cloud glow and clean animated particles cross the frame. Patterned head, white beak and red feet remain readable. Strong diagonal composition, crisp anime line art, two-to-three-tone cel shading, hand-painted fantasy background and clean negative space reserved for title; no dark muddy palette, photorealism or static pose.");
    setStoryboard([]);
    setStoryTreatment("");
    setVisualBible("");
    setQuickCharacterChanged(true);
    setAiMessage("✓ Jingwei Action Cinema applied. It replaces static ancient-art posing with a 12-beat struggle, transformation and return sequence. Generate the cover and all images to rebuild the project.");
  }
  function applyWalkedThroughWinterSet() {
    const preset = builtInVisualDnaPresets.find((item) => item.name === "Taiwan Winter Rain · 淋过冬天的人");
    setTitle("淋过冬天的人");
    setLyrics(WALKED_THROUGH_WINTER_LYRICS);
    setGenre("Indie Pop");
    setMood("Melancholic");
    setVoice("Female vocal");
    setTempo(78);
    setDetails("restrained Taiwan indie-film ballad, intimate natural female vocal, felt piano, muted acoustic guitar, soft brushed drums, warm electric bass, sparse strings, rain-room ambience, patient verses, gently opening chorus, bittersweet seasonal lift, quiet cinematic ending");
    setVisualIdentityId("taiwan-winter-rain-recovery");
    if (preset) setVisualDNA({ ...preset.dna, locked: true });
    setQuickShotDnaId("walked-through-winter-sequence");
    setSecondaryVisualIdentityId("");
    setSecondaryDnaPresetName("");
    setStoryMode("narrative");
    setMainCharacter("Woman");
    setEthnicity("East Asian");
    setCharacterName("The Woman Who Walked Through Winter · 淋过冬天的人");
    setCharacterRole("Female lead");
    setCharacterDescription("FACE-LOCKED East Asian woman around 28 with shoulder-length straight black hair, natural unretouched face, quiet observant eyes and restrained body language. Winter wardrobe is one consistent deep-gray wool coat with beige scarf; summer wardrobe is one consistent pale simple shirt. She rarely looks into camera and does not cry. The secondary adult is never a face-locked co-lead: show only back, shoulder, hands, sleeve, silhouette or fragmented reflection, never a complete face.");
    setStoryPremise("One winter rain, one person who briefly brings warmth, and a woman gradually finding her own direction again. The warmth is real but temporary. The first chorus shows her trying to catch light; the final chorus reveals that the light has settled into the wet earth beneath her feet. The ending resolves through image and gesture rather than reunion or explanatory text.");
    setAdditionalVisualPrompt("TAIWAN INDIE REALISM: ordinary tiled stairwell, residential alleys, rain glass, convenience-store practical light, modest interior, bus or local-train window and summer fields. Repeat three motifs with progression: rain sliding down glass; light falling on floor or soil rather than remaining in her hand; wind moving branches, curtains, hair and clothing hems. Use fixed camera and slow follow shots, edge framing and patient negative space. Never show the brief companion's complete face. No tourism landmarks, glossy commercial styling, crying scene or romantic reunion.");
    setCoverArtPrompt("A restrained Taiwanese independent-film poster at blue-gray winter dusk: the face-locked 28-year-old East Asian woman in deep-gray coat and beige scarf stands off-center beneath a rain-dark alley arcade, seen in quiet three-quarter profile, while a warm doorway behind her contains only the partial backlit shoulder silhouette of another adult. Raindrops track down foreground glass, wind lifts one coat edge, and a narrow strip of warm light falls past her hand onto wet pavement. Natural skin, practical light, soft gray latitude, subtle 35mm grain and generous negative space. No crying, no complete second face, no romance-poster embrace, no tourism landmark, no glossy advertising look.");
    setEnglishTitle("The One Who Walked Through Winter");
    setCoverPromotion("Some light is not meant to be held—it teaches us where to walk.");
    setPromoDescription("A restrained Taiwanese indie-film music story about winter rain, a brief human warmth, and finding the light beneath your own feet.");
    setShotCount(10);
    setQuickCharacterFile("");
    setQuickSecondCharacterFile("");
    setStoryboard([]);
    setStoryTreatment("");
    setVisualBible("");
    setQuickCharacterChanged(true);
    setAiMessage("✓ 《淋过冬天的人》 preset applied: full lyrics, face-locked female lead direction, Taiwan indie Visual ID, seasonal Style DNA and the 10-shot light-and-rain arc are active.");
  }
  function applyGuanYuFiveGatesSet() {
    const preset = builtInVisualDnaPresets.find((item) => item.name === "Guan Yu · Bronze, Jade and Winter");
    setTitle("千里单骑");
    setLyrics(GUAN_YU_FIVE_GATES_LYRICS);
    setGenre("Cinematic Pop");
    setMood("Dark");
    setVoice("Male vocal");
    setTempo(88);
    setDetails("cinematic Three Kingdoms guofeng road-war anthem, mature low male vocal, deep male choir, war drums, horse-hoof percussion, guqin, pipa, xiao, erhu, low brass, sweeping strings, restrained suona, dignified loyalty, galloping momentum, tragic historical scale");
    setVisualIdentityId("guan-yu-historical-epic");
    if (preset) setVisualDNA({ ...preset.dna, locked: true });
    setQuickShotDnaId("guan-yu-five-gates-sequence");
    setSecondaryVisualIdentityId("");
    setSecondaryDnaPresetName("");
    setStoryMode("narrative");
    setMainCharacter("Man");
    setEthnicity("Chinese");
    setCharacterName("Guan Yu · 关羽");
    setCharacterRole("Male lead");
    setCharacterDescription("FACE-LOCKED Guan Yu, Chinese man approximately 35 years old, 190 cm tall and powerfully built, stern phoenix-shaped eyes, strong straight eyebrows, dignified warm reddish complexion, high tied black hair beneath a dark-gold military crown, exceptionally long dense black beard reaching the upper abdomen. Identical dark-gold dragon-patterned late-Han lamellar armor over deep blue-green robes with restrained dark-crimson sash. One identical massive Green Dragon Crescent Blade with broad engraved steel crescent, blackened hardwood shaft, bronze-gold fittings and dragon-head pommel. One identical muscular chestnut-red Red Hare with narrow white forehead marking, dark mane and historically grounded tack. Never change face, beard, armor, blade or horse.");
    setStoryPremise("Guan Yu respectfully leaves Cao Cao's rewards, protects the two imperial sisters, and rides a thousand miles through five distinct fortified passes to rejoin Liu Bei. Each gate presents a different geography, weather, defense and moral test. Guan Yu travels screen-left to screen-right throughout; the journey is about keeping the Peach Garden oath, not collecting victories.");
    setAdditionalVisualPrompt("LOCKED CONTINUITY: Guan Yu, Green Dragon Crescent Blade and Red Hare remain identical. Forward screen direction is left-to-right. Every gate must differ in terrain, weather, defense, action and camera language. Use wide → horse-level tracking → close-up → tactile detail → one restrained slow-motion impact → overhead route reveal → final wide. Jade-teal appears only as physical blade reflection, impact sparks, dust refraction or lens flare; no game-style aura or energy wave.");
    setCoverArtPrompt("Premium live-action Three Kingdoms film poster. Face-locked Guan Yu rides chestnut-red Red Hare from left to right through windblown dust, long black beard and deep blue-green robes trailing naturally, identical dark-gold dragon lamellar armor and massive engraved Green Dragon Crescent Blade clearly readable. Five fortified gates recede as layered silhouettes toward the Yellow River under bronze sunset and restrained jade atmospheric light. Strong diagonal movement and clean negative space for Chinese title 千里单骑 and English title A THOUSAND MILES ALONE. No collage, static lineup, fantasy aura, game rendering, logos or watermark.");
    setEnglishTitle("A Thousand Miles Alone");
    setCoverPromotion("Five gates. One oath. No turning back.");
    setPromoDescription("A cinematic Three Kingdoms road epic about Guan Yu crossing five passes to keep the Peach Garden oath.");
    setStoryboard([]);
    setStoryTreatment("");
    setVisualBible("");
    setQuickCharacterChanged(true);
    setQuickCharacterFile("three-kingdoms-guan-yu.png");
    void loadQuickCharacterImage("three-kingdoms-guan-yu.png", 1);
    setAiMessage("✓ 千里单骑 preset applied: lyrics, Guan Yu Character ID, locked Visual DNA, Five Gates Shot DNA and the prepared Guan Yu reference are active. Generate the cover and all images to build the new sequence.");
  }
  function saveDnaPreset() {
    if (!visualDNA || !dnaPresetName.trim()) {
      setAiMessage("Create Visual DNA and enter a preset name first.");
      return;
    }
    const next = [...customDnaPresets.filter((item) => item.name !== dnaPresetName.trim()), { name: dnaPresetName.trim(), dna: { ...visualDNA, locked: false } }];
    setCustomDnaPresets(next);
    localStorage.setItem("mp4mtv-visual-dna-presets", JSON.stringify(next));
    setAiMessage(`Visual DNA preset “${dnaPresetName.trim()}” saved locally.`);
  }
  async function copyVisualDNA() {
    if (!visualDNA) return;
    const text = JSON.stringify({ ...visualDNA, locked: false }, null, 2);
    setDnaTransferText(text);
    try { await navigator.clipboard.writeText(text); setAiMessage("Visual DNA copied to the clipboard and export box."); }
    catch { setAiMessage("Visual DNA placed in the export box. Select the text and copy it manually."); }
  }
  async function pasteVisualDNA() {
    try {
      const clipboard = await navigator.clipboard.readText();
      const text = clipboard.trim() || dnaTransferText.trim();
      const parsed = parseVisualDNA(text);
      setDnaTransferText(text);
      setVisualDNA(parsed);
      setAiMessage(`Pasted Visual DNA ${parsed.seed}. Rebuild the storyboard to apply it.`);
    } catch (error) {
      setAiMessage(error instanceof Error ? error.message : "Could not paste Visual DNA. Paste JSON into the box and click Import JSON.");
    }
  }
  function importVisualDNA() {
    try {
      const parsed = parseVisualDNA(dnaTransferText);
      setVisualDNA(parsed);
      setAiMessage(`Imported Visual DNA ${parsed.seed}. Rebuild the storyboard to apply it.`);
    } catch (error) { setAiMessage(error instanceof Error ? error.message : "Invalid Visual DNA JSON."); }
  }
  useEffect(() => {
    getProjects()
      .then(setProjects)
      .catch(() => {});
    getCharacters()
      .then(setSavedCharacters)
      .catch(() => {});
    fetch(`${BRIDGE_URL}/wardrobe-library`, { cache: "no-store" })
      .then((response) => readJson<{ images: string[] }>(response))
      .then((data) => setWardrobeLibrary(data.images))
      .catch(() => {});
    fetch(`${BRIDGE_URL}/character-library`, { cache: "no-store" })
      .then((response) => readJson<{ images: string[] }>(response))
      .then((data) => setCharacterFileLibrary(data.images))
      .catch(() => {});
    fetch(`${BRIDGE_URL}/support-library`, { cache: "no-store" })
      .then((response) => readJson<{ images: string[] }>(response))
      .then((data) => setSupportLibrary(data.images))
      .catch(() => {});
    fetch(`${BRIDGE_URL}/folder-projects`, { cache: "no-store" })
      .then((response) => readJson<{ projects: FolderProject[] }>(response))
      .then((data) => setFolderProjects(data.projects))
      .catch(() => {});
    fetch(`${BRIDGE_URL}/youtube-connection`, { cache: "no-store" })
      .then((response) => readJson<{ connected: boolean; client_configured: boolean; reconnect_required?: boolean; connection_error?: string }>(response))
      .then((data) => {
        setYoutubeConnected(data.connected);
        setYoutubeClientConfigured(data.client_configured);
        if (data.reconnect_required) {
          setYoutubeStatus(data.connection_error || "YouTube authorization expired. Click CONNECT YOUTUBE.");
        }
      })
      .catch(() => {});
  }, []);
  useEffect(() => {
    let cancelled = false;
    async function refreshActiveRenders() {
      try {
        const response = await fetch(`${BRIDGE_URL}/active-renders`, { cache: "no-store" });
        const data = await readJson<{ renders: ActiveRender[] }>(response);
        if (!cancelled) setActiveRenders(data.renders || []);
      } catch { /* Bridge may be restarting. */ }
    }
    void refreshActiveRenders();
    const timer = window.setInterval(refreshActiveRenders, 3000);
    return () => { cancelled = true; window.clearInterval(timer); };
  }, []);
  useEffect(() => {
    try {
      const stored = JSON.parse(localStorage.getItem("mp4mtv-visual-dna-presets") || "[]") as VisualDnaPreset[];
      if (Array.isArray(stored)) setCustomDnaPresets(stored);
    } catch { /* Ignore damaged local preset storage. */ }
  }, []);
  useEffect(() => {
    if (urlProjectLoaded.current || !folderProjects.length) return;
    const requestedTitle = new URLSearchParams(window.location.search).get("project")?.trim();
    if (!requestedTitle) {
      urlProjectLoaded.current = true;
      return;
    }
    const matchingProject = folderProjects.find((project) => project.title === requestedTitle);
    urlProjectLoaded.current = true;
    if (matchingProject) {
      void loadFolderProject(matchingProject.title);
    } else {
      setMessage(`Project “${requestedTitle}” was not found in the input folder.`);
    }
  }, [folderProjects]);
  useEffect(() => {
    if (!characterSource) return;
    setReferences((current) => current.map((item) =>
      item.file.name === characterSource.file.name ? { ...item, role: namedCharacterRole(characterRole, characterName) } : item
    ));
  }, [characterName, characterRole, characterSource]);
  useEffect(() => {
    if (!subtitleReviewOpen || !subtitleCuesDirty || !title.trim() || !subtitleCues.length) return;
    const backupKey = `mp4mtv-subtitle-draft:${title.trim()}`;
    localStorage.setItem(backupKey, JSON.stringify({ updated: Date.now(), cues: subtitleCues }));
    const timer = window.setTimeout(async () => {
      try {
        const response = await fetch(`${BRIDGE_URL}/save-subtitle-review`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ title: title.trim(), cues: subtitleCues }),
        });
        const saved = await readJson<{ version?: string }>(response);
        setSubtitleCuesDirty(false);
        const versionName = saved.version?.split(/[\\/]/).pop();
        setSubtitleLoadStatus(`✓ Auto-saved ${subtitleCues.length} reviewed cues${versionName ? ` as ${versionName}` : ""}.`);
      } catch (error) {
        setSubtitleLoadStatus(error instanceof Error ? `Timing auto-save failed: ${error.message}` : "Timing auto-save failed.");
      }
    }, 800);
    return () => window.clearTimeout(timer);
  }, [subtitleCues, subtitleCuesDirty, subtitleReviewOpen, title]);
  useEffect(() => {
    let cancelled = false;
    async function refreshAiStatus() {
      try {
        const response = await fetch("http://127.0.0.1:8788/ai-status", {
          cache: "no-store",
        });
        const status = await readJson<AiStatus>(response);
        if (!cancelled) setAiReady(status);
      } catch {
        // The bridge may be starting; the next focus or interval retries.
      }
    }
    void refreshAiStatus();
    const timer = window.setInterval(refreshAiStatus, 5000);
    window.addEventListener("focus", refreshAiStatus);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
      window.removeEventListener("focus", refreshAiStatus);
    };
  }, []);
  useEffect(() => {
    let cancelled = false;
    const checkedTitle = title.trim();
    async function checkExistingVideo() {
      if (!checkedTitle) {
        if (!cancelled) setHasExistingVideo(false);
        return;
      }
      try {
        const response = await fetch(
          `http://127.0.0.1:8788/status?title=${encodeURIComponent(checkedTitle)}`,
        );
        const data = await readJson<RenderStatus>(response);
        if (cancelled) return;
        setHasExistingVideo(data.status === "completed");
        setAlignmentReviewRequired(Boolean(data.alignment?.review_required));
        if (data.status === "completed") {
          setYoutubeTitle(data.youtube_title_text || `${checkedTitle} | Official Lyric Music Video`);
          setYoutubeDescription(data.youtube_description_text || "");
          const alignmentNote = data.alignment?.review_required
            ? `\nLyric timing: REVIEW REQUIRED (${data.alignment.source}; ${data.alignment.measured_lines || 0}/${data.alignment.line_count || 0} measured)`
            : data.alignment
              ? `\nLyric timing: VERIFIED (${data.alignment.source})`
              : "";
          setMessage(
            `✓ COMPLETED — ${data.video} (${(data.size / 1048576).toFixed(1)} MB)${alignmentNote}\nYouTube title: ${data.youtube_title}\nYouTube description + tags: ${data.youtube_description}`,
          );
        }
      } catch {
        if (!cancelled) setHasExistingVideo(false);
      }
    }
    void checkExistingVideo();
    return () => {
      cancelled = true;
    };
  }, [title]);
  useEffect(() => {
    if (!title.trim()) return;
    const timer = setTimeout(async () => {
      if (!projectId.current) projectId.current = crypto.randomUUID();
      const updated = Date.now();
      const project = {
        id: projectId.current,
        title: title.trim(),
        lyrics,
        genre,
        mood,
        voice,
        tempo,
        details,
        effect,
        cameraPreset,
        audio,
        images: images.map((x) => x.file),
        reference: references[0]?.file || null,
        references: references.map((x) => x.file),
        referenceRoles: references.map((x) => x.role),
        visualBible,
        storyTreatment,
        storyMode,
        storyPremise,
        visualIdentityId,
        visualDNA,
        secondaryVisualIdentityId,
        secondaryDnaPresetName,
        fusionRatio,
        fusionFocus,
        ethnicCommunity,
        artDirector,
        storyboard,
        imageModel,
        shotCount,
        makeCover,
        promoDescription,
        englishTitle,
        coverPromotion,
        printLyrics,
        englishLyrics,
        lyricAuthor,
        coverArtPrompt,
        mainCharacter,
        ethnicity,
        additionalVisualPrompt,
        allowHandProps,
        compareShotIndex,
        updated,
      };
      try {
        await putProject(project);
        setSavedAt(updated);
        setProjects(await getProjects());
      } catch (error) {
        setSavedAt(null);
        setMessage(error instanceof Error ? `Auto-save failed: ${error.message}` : "Auto-save failed. Browser storage may be unavailable.");
      }
    }, 700);
    return () => clearTimeout(timer);
  }, [
    title,
    lyrics,
    genre,
    mood,
    voice,
    tempo,
    details,
    effect,
    cameraPreset,
    audio,
    images,
    references,
    visualBible,
    storyTreatment,
    storyMode,
    storyPremise,
    visualIdentityId,
    visualDNA,
    secondaryVisualIdentityId,
    secondaryDnaPresetName,
    fusionRatio,
    fusionFocus,
    ethnicCommunity,
    artDirector,
    storyboard,
    imageModel,
    shotCount,
    makeCover,
    promoDescription,
    englishTitle,
    coverPromotion,
    printLyrics,
    englishLyrics,
    lyricAuthor,
    coverArtPrompt,
    mainCharacter,
    ethnicity,
    additionalVisualPrompt,
    allowHandProps,
    compareShotIndex,
  ]);
  function loadProject(project: SavedProject) {
    projectId.current = project.id;
    setTitle(project.title);
    setLyrics(project.lyrics);
    setGenre(project.genre);
    setMood(project.mood);
    setVoice(project.voice);
    setTempo(project.tempo);
    setDetails(project.details);
    setEffect(project.effect);
    setCameraPreset(project.cameraPreset || "nine-shot-cinematic");
    setAudio(project.audio);
    setImages(
      project.images.map((file) => ({ file, url: URL.createObjectURL(file) })),
    );
    const savedReferences = project.references?.length
      ? project.references
      : project.reference
        ? [project.reference]
        : [];
    setReferences(
      savedReferences.map((file, index) => ({
        file,
        url: URL.createObjectURL(file),
        role: project.referenceRoles?.[index] || "Visual style",
      })),
    );
    setVisualBible(project.visualBible || "");
    setStoryTreatment(project.storyTreatment || "");
    setStoryMode(project.storyMode || "Still Image Lyric Montage");
    setStoryPremise(project.storyPremise || "");
    setVisualIdentityId(project.visualIdentityId || "");
    setVisualDNA(project.visualDNA || null);
    setSecondaryVisualIdentityId(project.secondaryVisualIdentityId || "");
    setSecondaryDnaPresetName(project.secondaryDnaPresetName || "");
    setFusionRatio(project.fusionRatio ?? 30);
    setFusionFocus(project.fusionFocus || "balanced");
    setEthnicCommunity(project.ethnicCommunity || "");
    setArtDirector(project.artDirector || "openai");
    setStoryboard(project.storyboard || []);
    setImageModel(project.imageModel || "gpt-image-2");
    setShotCount(project.shotCount || 10);
    setMakeCover(project.makeCover ?? true);
    setPromoDescription(
      project.promoDescription ||
        "Official music video · A cinematic story in music",
    );
    setEnglishTitle(project.englishTitle || "");
    setCoverPromotion(project.coverPromotion || "");
    setPrintLyrics(project.printLyrics ?? true);
    setEnglishLyrics(project.englishLyrics || "");
    setLyricAuthor(project.lyricAuthor || "");
    setCoverArtPrompt(project.coverArtPrompt || "");
    setMainCharacter(project.mainCharacter || "Both");
    setEthnicity(project.ethnicity || "Unspecified");
    setAdditionalVisualPrompt(project.additionalVisualPrompt || "");
    setAllowHandProps(project.allowHandProps ?? false);
    setCompareShotIndex(
      Math.min(project.compareShotIndex || 0, (project.storyboard?.length || 1) - 1),
    );
    setSavedAt(project.updated);
    setStep(2);
  }
  async function loadFolderProject(folderTitle: string) {
    if (!folderTitle) return;
    try {
      const response = await fetch(`${BRIDGE_URL}/folder-project?title=${encodeURIComponent(folderTitle)}`, { cache: "no-store" });
      const data = await readJson<{ title: string; lyrics: string; style: string; audio: string[]; images: string[]; characters?: string[]; state?: Partial<SavedProject> }>(response);
      const loadFile = async (name: string) => {
        const asset = await fetch(`${BRIDGE_URL}/asset?title=${encodeURIComponent(data.title)}&name=${encodeURIComponent(name)}`);
        if (!asset.ok) throw new Error(`Could not load ${name}.`);
        return new File([await asset.blob()], name, { type: asset.headers.get("Content-Type") || "application/octet-stream" });
      };
      // The local bridge serves one request at a time. Loading a full project with
      // Promise.all can overflow its small connection queue and make every image
      // disappear behind a generic "Failed to fetch" message. Keep restoration
      // deliberately sequential; these are local files, so the added latency is
      // negligible and large saved projects remain reliable.
      const loadedImages: File[] = [];
      for (const name of data.images) loadedImages.push(await loadFile(name));
      const loadedCharacters: File[] = [];
      for (const name of data.characters || []) loadedCharacters.push(await loadFile(name));
      let loadedAudio: File | null = null;
      let audioRestoreError = "";
      if (data.audio[0]) {
        try {
          loadedAudio = await loadFile(data.audio[0]);
        } catch (error) {
          audioRestoreError = error instanceof Error ? error.message : "Audio could not be restored.";
        }
      }
      const existingProject = (await getProjects()).find(
        (project) => projectTitleKey(project.title) === projectTitleKey(data.title),
      );
      projectId.current = existingProject?.id || crypto.randomUUID();
      setTitle(data.title);
      setLyrics(data.lyrics);
      setAudio(loadedAudio);
      setImages(loadedImages.map((file) => ({ file, url: URL.createObjectURL(file) })));
      if (loadedCharacters.length) setReferences(loadedCharacters.map((file) => ({ file, url: URL.createObjectURL(file), role: /character-male-/i.test(file.name) ? "Male lead" : "Female lead" })));
      setEffect(data.style || "neon-particles");
      setCameraPreset(data.state?.cameraPreset || "nine-shot-cinematic");
      if (data.state && Object.keys(data.state).length > 0) {
        setStoryboard(data.state.storyboard || []);
        setVisualBible(data.state.visualBible || "");
        setStoryTreatment(data.state.storyTreatment || "");
        setStoryMode(data.state.storyMode || "Still Image Lyric Montage");
        setStoryPremise(data.state.storyPremise || "");
        setMainCharacter(data.state.mainCharacter || "Both");
        setEthnicity(data.state.ethnicity || "Unspecified");
        setAdditionalVisualPrompt(data.state.additionalVisualPrompt || "");
        setVisualIdentityId(data.state.visualIdentityId || "");
        setVisualDNA(data.state.visualDNA || null);
        setSecondaryVisualIdentityId(data.state.secondaryVisualIdentityId || "");
        setSecondaryDnaPresetName(data.state.secondaryDnaPresetName || "");
        setFusionRatio(data.state.fusionRatio ?? 30);
        setFusionFocus(data.state.fusionFocus || "balanced");
        setArtDirector(data.state.artDirector || "openai");
        setShotCount(data.state.shotCount || 10);
        setEnglishTitle(data.state.englishTitle || "");
        setCoverPromotion(data.state.coverPromotion || "");
        setPrintLyrics(data.state.printLyrics ?? true);
        setEnglishLyrics(data.state.englishLyrics || "");
        setLyricAuthor(data.state.lyricAuthor || "");
      }
      setStep(step === 4 ? 4 : 2);
      setMessage(`Loaded ${data.title} from disk · ${loadedImages.length} image(s)${loadedAudio ? " · audio loaded" : audioRestoreError ? ` · images ready; audio retry available (${audioRestoreError})` : ""}.`);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Could not load the song folder.");
    }
  }
  async function saveQuickAudio(file: File) {
    const projectTitle = title.trim() || songTitleFromFilename(file.name);
    if (!title.trim()) setTitle(projectTitle);
    setMessage(`Saving ${file.name} to the “${projectTitle}” project folder…`);
    try {
      await requireBridge();
      const form = new FormData();
      form.append("title", projectTitle);
      form.append("lyrics", lyrics);
      form.append("audio", file);
      const response = await fetch(`${BRIDGE_URL}/quick-project-media`, { method: "POST", body: form });
      const result = await readJson<{ audio: string; path: string }>(response);
      setMessage(`✓ Finished song saved and loaded: ${result.audio}. It will survive refresh and can be restored from Past Song Folders.`);
      const projectsResponse = await fetch(`${BRIDGE_URL}/folder-projects`, { cache: "no-store" });
      if (projectsResponse.ok) setFolderProjects((await projectsResponse.json()).projects || []);
    } catch (error) {
      setMessage(imageGenerationError(error, "Could not save the finished song."));
    }
  }
  async function recoverQuickProjectMedia() {
    const projectTitle = title.trim();
    if (!projectTitle) {
      setMessage("Enter or load a song title first.");
      return;
    }
    setMessage(`Restoring audio and generated images for “${projectTitle}”…`);
    try {
      const response = await fetch(`${BRIDGE_URL}/folder-project?title=${encodeURIComponent(projectTitle)}`, { cache: "no-store" });
      const disk = await readJson<{ lyrics: string; audio: string[]; images: string[] }>(response);
      const loadDiskFile = async (name: string) => {
        const asset = await fetch(`${BRIDGE_URL}/asset?title=${encodeURIComponent(projectTitle)}&name=${encodeURIComponent(name)}`, { cache: "no-store" });
        if (!asset.ok) throw new Error(`Could not restore ${name}.`);
        return new File([await asset.blob()], name, { type: asset.headers.get("Content-Type") || "application/octet-stream" });
      };
      const restoredImages: File[] = [];
      for (const name of disk.images) restoredImages.push(await loadDiskFile(name));
      let restoredAudio: File | null = null;
      let audioRestoreError = "";
      if (disk.audio[0]) {
        try {
          restoredAudio = await loadDiskFile(disk.audio[0]);
        } catch (error) {
          audioRestoreError = error instanceof Error ? error.message : "Audio could not be restored.";
        }
      }
      if (restoredAudio) setAudio(restoredAudio);
      setImages(restoredImages.map((file) => ({ file, url: URL.createObjectURL(file) })));
      if (!lyrics.trim() && disk.lyrics) setLyrics(disk.lyrics);
      setMessage(`✓ Restored ${restoredImages.length} generated image(s)${restoredAudio ? ` · ${restoredAudio.name}` : audioRestoreError ? ` · audio retry available (${audioRestoreError})` : " · no saved audio"}.`);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Could not restore the saved project media.");
    }
  }
  async function startSystemAudioRecording() {
    if (!title.trim()) {
      setSystemCaptureMessage("Enter the song title first. The WAV will be saved in that project folder.");
      return;
    }
    setSystemCaptureBusy(true);
    setSystemCaptureMessage("Starting high-resolution Windows loopback recording…");
    try {
      const response = await fetch(`${BRIDGE_URL}/system-audio-start`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ title: title.trim() }),
      });
      const data = await readJson<{ output: string; device?: string }>(response);
      setSystemCaptureRecording(true);
      setSystemCaptureMessage(`● RECORDING ${data.device ? `from ${data.device}` : "system audio"} — play the authorized song now. It will save to ${data.output}`);
    } catch (error) {
      setSystemCaptureMessage(imageGenerationError(error, "Could not start system-audio recording."));
    } finally {
      setSystemCaptureBusy(false);
    }
  }
  async function stopSystemAudioRecording() {
    setSystemCaptureBusy(true);
    setSystemCaptureMessage("Stopping capture and creating a 48 kHz stereo 24-bit WAV with FFmpeg…");
    try {
      const response = await fetch(`${BRIDGE_URL}/system-audio-stop`, { method: "POST" });
      const data = await readJson<{ title: string; name: string; duration_seconds: number; output: string; format?: string }>(response);
      const asset = await fetch(`${BRIDGE_URL}/asset?title=${encodeURIComponent(data.title)}&name=${encodeURIComponent(data.name)}`, { cache: "no-store" });
      if (!asset.ok) throw new Error("The WAV was saved, but the browser could not load it.");
      const recordedAudio = new File([await asset.blob()], data.name, { type: asset.headers.get("Content-Type") || "audio/wav" });
      setAudio(recordedAudio);
      setSystemCaptureRecording(false);
      setSystemCaptureMessage(`✓ Saved and loaded ${data.name} · ${data.format || "48 kHz stereo PCM24 WAV"} · approximately ${data.duration_seconds}s · ${data.output}`);
    } catch (error) {
      setSystemCaptureMessage(imageGenerationError(error, "Could not stop or export the system-audio recording."));
    } finally {
      setSystemCaptureBusy(false);
    }
  }
  function addImages(files: FileList | null) {
    if (!files) return;
    setImages((v) => [
      ...v,
      ...Array.from(files)
        .filter((f) => f.type.startsWith("image/"))
        .map((file) => ({ file, url: URL.createObjectURL(file) })),
    ]);
  }
  function addReferences(files: FileList | null) {
    const accepted = Array.from(files || []).filter((file) => file.type.startsWith("image/"));
    setReferences((current) => [
      ...current,
      ...accepted.map((file, index) => ({
        file,
        url: URL.createObjectURL(file),
        role: mainCharacter === "Man" ? "Male lead" : mainCharacter === "Woman" ? "Female lead" :
          current.some((item) => item.role === "Male lead") || index > 0 ? "Female lead" : "Male lead",
      })),
    ].slice(0, 8));
    setAiMessage("References loaded. Assign every role, then develop the storyboard.");
  }
  async function extractClipFrames(file: File) {
    setClipBusy(true);
    setSelectedClipFrames([]);
    setClipFrames([]);
    setAiMessage(`Extracting reference frames from ${file.name}…`);
    try {
      const form = new FormData();
      form.append("video", file);
      form.append("count", "8");
      const data = await readJson<{ frames: ClipFrame[]; duration: number }>(await fetch(`${BRIDGE_URL}/extract-video-frames`, { method: "POST", body: form }));
      setClipFrames(data.frames);
      setAiMessage(`✓ Extracted ${data.frames.length} frames across ${data.duration.toFixed(1)} seconds. Select the useful frames, choose a role, then save.`);
    } catch (error) {
      setAiMessage(error instanceof Error ? error.message : "Movie-frame extraction failed.");
    } finally {
      setClipBusy(false);
    }
  }
  async function saveSelectedClipFrames() {
    const availableSlots = Math.max(0, 8 - references.length);
    const chosen = clipFrames.filter((_, index) => selectedClipFrames.includes(index)).slice(0, availableSlots);
    if (!chosen.length) {
      setAiMessage("Select at least one movie frame first.");
      return;
    }
    setClipBusy(true);
    try {
      const added: ReferenceAsset[] = [];
      for (const frame of chosen) {
        const blob = await (await fetch(frame.data_url)).blob();
        const file = new File([blob], frame.name, { type: "image/jpeg" });
        const form = new FormData();
        form.append("image", file);
        form.append("role", clipFrameRole);
        await readJson(await fetch(`${BRIDGE_URL}/save-reference-image`, { method: "POST", body: form }));
        added.push({ file, url: frame.data_url, role: clipFrameRole });
      }
      setReferences((current) => [...current, ...added].slice(0, 8));
      await Promise.all([refreshCharacterFileLibrary(), refreshWardrobeLibrary(), refreshSupportLibrary()]);
      setAiMessage(`✓ Saved ${chosen.length} movie frame${chosen.length === 1 ? "" : "s"} as ${clipFrameRole} and added them to generation references.`);
    } catch (error) {
      setAiMessage(error instanceof Error ? error.message : "Could not save the selected movie frames.");
    } finally {
      setClipBusy(false);
    }
  }
  function moveImage(from: number, to: number) {
    setImages((current) => {
      if (to < 0 || to >= current.length || from === to) return current;
      const next = [...current];
      const [item] = next.splice(from, 1);
      next.splice(to, 0, item);
      return next;
    });
  }
  function replaceImage(file: File | undefined) {
    if (!file || replaceImageIndex === null || !file.type.startsWith("image/")) return;
    setImages((current) => current.map((item, index) => index === replaceImageIndex
      ? { file, url: URL.createObjectURL(file) }
      : item));
    setAiMessage(`✓ Image ${replaceImageIndex + 1} replaced. Project autosave will preserve it.`);
    setReplaceImageIndex(null);
    if (replaceImageInput.current) replaceImageInput.current.value = "";
  }
  function loadLibraryStyle() {
    const style = styleLibrary.find((item) => item.name === libraryStyle);
    if (!style) return;
    setGenre(style.genre);
    setMood(style.mood);
    setVoice(style.voice);
    setTempo(style.tempo);
    setDetails(style.details);
    setMessage(`Loaded ${style.name}.`);
  }
  async function copyPrompt() {
    try {
      await navigator.clipboard.writeText(prompt);
      setMessage("Style prompt copied to the clipboard.");
    } catch {
      setMessage("Clipboard access was blocked. Select and copy the prompt manually.");
    }
  }
  async function saveAiKeys() {
    try {
      const res = await fetch("http://127.0.0.1:8788/configure-ai", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ openai: openaiKey, apiframe: apiframeKey }),
      });
      const data = await readJson<AiStatus>(res);
      setAiReady({ openai: data.openai, apiframe: data.apiframe });
      setOpenaiKey("");
      setApiframeKey("");
      setShowAiSetup(false);
      setAiMessage("AI services configured on this computer.");
    } catch (error) {
      setAiMessage(
        error instanceof Error ? error.message : "Could not save AI settings.",
      );
    }
  }
  async function createStoryboard(ignoreExistingTreatment = false, referenceOverride?: ReferenceAsset[]) {
    const activeReferences = referenceOverride || references;
    const includeCharacterSettings = referenceOverride === undefined || activeReferences.some((item) => isCharacterReferenceRole(item.role));
    if (!title.trim() || !lyrics.trim()) {
      setAiMessage("Add a song title and lyrics first.");
      return null;
    }
    setAiBusy(true);
    setAiMessage(
      activeReferences.length
        ? "The director is developing the visual story from your references…"
        : "The director is creating and locking original characters and the visual story…",
    );
    try {
      const knowledgeObjective = [
        `Song: ${title}`,
        lyrics,
        storyPremise,
        storyTreatment,
        resolvedVisualIdentityPrompt,
        resolvedDnaPrompt,
        additionalVisualPrompt,
      ].filter(Boolean).join("\n\n");
      setAiMessage("Scanning universal Core tutorial knowledge before prompt creation…");
      const knowledgeScan = await readJson<{ brief: string; selected_nodes: Array<{ id: string }>; scan_completed: boolean }>(
        await fetch(`${BRIDGE_URL}/video-knowledge-compile`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ objective: knowledgeObjective }),
        }),
      );
      if (!knowledgeScan.scan_completed) throw new Error("The universal Core knowledge scan did not complete.");
      const appliedKnowledgeIds = (knowledgeScan.selected_nodes || []).map((node) => node.id);
      const res = await fetch("http://127.0.0.1:8788/storyboard", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          title,
          lyrics,
          style: prompt,
          count: shotCount,
          main_character: mainCharacter,
          ethnicity,
          additional_prompt: [
            knowledgeScan.brief,
            `KNOWLEDGE PROVENANCE RULE: Before writing each final image prompt, select the relevant IDs from this scan and return them in that shot as knowledge_applied. Do not force irrelevant techniques. Available reviewed IDs: ${appliedKnowledgeIds.join(", ") || "none"}.`,
            additionalVisualPrompt,
            quickShotDnaId === "guan-yu-five-gates-sequence" ? "SPECIAL LOCATION-CARD RULE FOR 《千里单骑》 ONLY: assign every storyboard shot one concise historically appropriate Chinese location_name_zh and reserve a clean lower-left safe area for printing it. Use the route vocabulary 许都、东岭关、洛阳城、汜水关、荥阳驿馆、黄河渡口、古城方向 as appropriate to the actual beat; do not apply this treatment to unrelated projects." : "Set location_name_zh to an empty string. This project does not print location names inside scene images.",
            coverArtPrompt.trim() ? `SHARED COVER + VIDEO VISUAL DIRECTION: ${coverArtPrompt.trim()} Use this direction throughout the storyboard and scene prompts, but do not place cover titles or promotional text inside scene images.` : "",
            includeCharacterSettings && characterDescription.trim() ? `LOCKED DEFAULT CHARACTER (${characterName || "Lead"}, ${characterRole}): ${characterDescription.trim()}` : "",
            includeCharacterSettings && characterWardrobe ? (characterWardrobe === "keep-original" ? `AUTHORITATIVE WARDROBE LOCK: ${wardrobeDirections[characterWardrobe]}.` : `AUTHORITATIVE WARDROBE OVERRIDE: ${wardrobeDirections[characterWardrobe]}. Replace any clothing colors stated in the character preset with this wardrobe.`) : "",
            includeCharacterSettings ? `AUTHORITATIVE HAIRSTYLE LOCK: ${characterHairstyle ? hairstyleDirections[characterHairstyle] : "preserve the identity photo hairstyle when supplied; otherwise use the exact hairstyle in the character description"}. Never copy hair from a wardrobe reference. No small braids, side braids, plaits, pigtails or decorative braided strands unless the selected hairstyle explicitly requests them.` : "NO CHARACTER REFERENCE IS LOADED. Create any people required by the lyrics and selected Visual ID/DNA as new original identities; do not reuse a character, hairstyle or wardrobe from a previous project.",
          ].filter(Boolean).join("\n"),
          visual_identity: resolvedVisualIdentityPrompt,
          visual_dna: resolvedDnaPrompt,
          art_director: artDirector,
          story_mode: storyMode,
          story_premise: storyPremise,
          story_treatment: ignoreExistingTreatment ? "" : storyTreatment,
          english_title: englishTitle.trim(),
          cover_promotion: coverPromotion.trim(),
          print_lyrics: printLyrics,
          english_lyrics: englishLyrics,
          lyric_author: lyricAuthor.trim(),
          reference_roles: activeReferences.map((item) => item.role),
        }),
      });
      const data = await readJson<{
        visual_bible: string;
        story_treatment: string;
        shots: Shot[];
      }>(res);
      setVisualBible(data.visual_bible);
      setStoryTreatment(data.story_treatment);
      const normalizedShots = data.shots.map((shot: Shot) => ({
        ...shot,
        composition: shot.composition || "scene_only",
        reference_indices: shot.reference_indices || [],
        use_hand_prop: shot.use_hand_prop ?? false,
        hand_prop: shot.hand_prop || "",
        knowledge_applied: Array.isArray(shot.knowledge_applied) ? shot.knowledge_applied : appliedKnowledgeIds,
      }));
      setStoryboard(normalizedShots);
      setCompareShotIndex(0);
      setTestImageReady(false);
      setAiMessage(
        `${data.shots.length}-shot storyboard ready after Core KG scan · ${appliedKnowledgeIds.length} learned technique(s) available. Review every shot before generating.`,
      );
      return normalizedShots;
    } catch (error) {
      const reason =
        error instanceof Error ? error.message : "Storyboard generation failed.";
      if (/invalid_api_key|rejected this API key|incorrect API key/i.test(reason)) {
        setShowAiSetup(true);
        setAiReady((current) => ({ ...current, openai: false }));
        setAiMessage("OpenAI rejected the saved API key. Replace it in AI SETUP, then rebuild again.");
      } else {
        setAiMessage(reason);
      }
      return null;
    } finally {
      setAiBusy(false);
    }
  }
  async function generateStoryboardImages(shotOverride?: Shot[], forceCover = false, modelOverride?: string, referenceOverride?: ReferenceAsset[], selective = false, preserveExisting = false) {
    const activeShots = Array.isArray(shotOverride) ? shotOverride : storyboard;
    const activeReferences = referenceOverride || references;
    const activeModel = modelOverride || imageModel;
    const includeCover = forceCover || makeCover;
    const activeGenerationVisualBible = referenceOverride !== undefined && !activeReferences.some((item) => isCharacterReferenceRole(item.role))
      ? `${composeGenerationVisualBible(false)} NO CHARACTER REFERENCE IS LOADED. Do not reuse any previous project's face, hairstyle or wardrobe.`.trim()
      : generationVisualBible;
    if (!title.trim()) {
      setAiMessage("Add a song title first.");
      return;
    }
    if (!activeShots.length) {
      setAiMessage("Create the storyboard first.");
      return;
    }
    setAiBusy(true);
    setAiMessage("Starting consistent scene generation…");
    try {
      await requireBridge();
      const form = new FormData();
      form.append("title", title);
      form.append("model", activeModel);
      form.append("main_character", mainCharacter);
      form.append("ethnicity", ethnicity);
      form.append("make_cover", String(includeCover));
      form.append("selective", String(selective));
      form.append("promo_description", promoDescription);
      form.append("allow_hand_props", String(allowHandProps));
      form.append(
        "storyboard",
        JSON.stringify({
          visual_bible: activeGenerationVisualBible,
          story_premise: storyPremise,
          visual_identity: resolvedVisualIdentityPrompt,
          visual_dna: resolvedDnaPrompt,
          english_title: englishTitle.trim(),
          cover_promotion: coverPromotion.trim(),
          cover_art_prompt: coverArtPrompt.trim(),
          shots: activeShots.map((shot) => prepareShotForGeneration(shot, false, activeReferences)),
        }),
      );
      activeReferences.forEach((item) => form.append("reference", item.file));
      form.append("reference_roles", JSON.stringify(activeReferences.map((item) => item.role)));
      const res = await fetch(`${BRIDGE_URL}/generate-scenes`, {
        method: "POST",
        body: form,
      });
      const data = await readJson<{ job: string }>(res);
      const files = await waitForImageJob(
        data.job,
        "Generating artwork",
        activeShots.length + (includeCover ? 1 : 0),
      );
      const generated = await loadGeneratedAssets(files);
      if (preserveExisting) {
        const generatedNames = new Set(generated.map((item) => item.file.name.toLowerCase()));
        const merged = [...images.filter((item) => !generatedNames.has(item.file.name.toLowerCase())), ...generated]
          .sort((a, b) => {
            if (/cover/i.test(a.file.name)) return -1;
            if (/cover/i.test(b.file.name)) return 1;
            return a.file.name.localeCompare(b.file.name, undefined, { numeric: true });
          });
        setImages(merged);
      } else {
        setImages(generated);
      }
      const expectedImages = activeShots.length + (includeCover ? 1 : 0);
      setAiMessage(generated.length < expectedImages
        ? `⚠ ${generated.length}/${expectedImages} images were generated and are now displayed${includeCover ? "; YouTube cover is first" : ""}. The remaining ${expectedImages - generated.length} image${expectedImages - generated.length === 1 ? "" : "s"} failed; regenerate only the missing storyboard shots.`
        : `✓ ${generated.length} images added in video order${includeCover ? "; YouTube cover is first" : ""}.`,
      );
      return generated;
    } catch (error) {
      setAiMessage(imageGenerationError(error, "Image generation failed."));
      return null;
    } finally {
      setAiBusy(false);
    }
  }
  async function enhanceCoverArtPrompt() {
    if (!title.trim() || !lyrics.trim()) {
      setAiMessage("Add the song title and lyrics before enhancing the cover prompt.");
      return;
    }
    setCoverPromptBusy(true);
    setAiMessage("Art-directing a detailed cover prompt from the full project…");
    try {
      await requireBridge();
      const response = await fetch(`${BRIDGE_URL}/cover-art-direction`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          title, lyrics, music_style: prompt,
          story: [storyPremise, storyTreatment].filter(Boolean).join("\n\n"),
          visual_identity: resolvedVisualIdentityPrompt || "Custom",
          visual_dna: resolvedDnaPrompt,
          character_text: characterDescription,
          reference_roles: references.map((item) => item.role),
          english_title: englishTitle.trim(),
          cover_promotion: coverPromotion.trim(),
          current_prompt: coverArtPrompt,
        }),
      });
      const data = await readJson<{ cover_prompt: string; concept: string }>(response);
      setCoverArtPrompt(data.cover_prompt);
      setCoverConcept(data.concept);
      setAiMessage("✓ Detailed cover direction ready. Review or edit it, then generate the cover.");
    } catch (error) {
      setAiMessage(imageGenerationError(error, "Could not enhance the cover prompt."));
    } finally {
      setCoverPromptBusy(false);
    }
  }
  async function regenerateCoverArt(referenceOverride?: ReferenceAsset[], modelOverride?: string, packageOverride?: { englishTitle: string; promotion: string; direction: string }) {
    const activeReferences = referenceOverride || references;
    const activeGenerationVisualBible = referenceOverride !== undefined && !activeReferences.some((item) => isCharacterReferenceRole(item.role))
      ? `${composeGenerationVisualBible(false)} NO CHARACTER REFERENCE IS LOADED. Do not reuse any previous project's face, hairstyle or wardrobe.`.trim()
      : generationVisualBible;
    if (!title.trim()) {
      setAiMessage("Add a song title before generating cover art.");
      return;
    }
    setAiBusy(true);
    setAiMessage("Regenerating cover art only… Scene images will be kept.");
    if (packageOverride) setYoutubeStatus("Generating a fresh bilingual cover from the new AI package…");
    try {
      await requireBridge();
      const form = new FormData();
      form.append("title", title);
      form.append("model", modelOverride || (imageModel === "compare-all" ? "gpt-image-2" : imageModel));
      form.append("main_character", mainCharacter);
      form.append("ethnicity", ethnicity);
      form.append("make_cover", "true");
      form.append("promo_description", promoDescription);
      form.append("allow_hand_props", "false");
      form.append("storyboard", JSON.stringify({
        visual_bible: activeGenerationVisualBible,
        story_premise: storyPremise,
        visual_identity: resolvedVisualIdentityPrompt,
        visual_dna: resolvedDnaPrompt,
        english_title: packageOverride?.englishTitle.trim() || englishTitle.trim(),
        cover_promotion: packageOverride?.promotion.trim() || coverPromotion.trim(),
        cover_art_prompt: packageOverride?.direction.trim() || coverArtPrompt.trim(),
        fresh_cover: Boolean(packageOverride),
        cover_variation: packageOverride ? `${Date.now()}-${Math.floor(Math.random() * 100000)}` : "",
        shots: [],
      }));
      activeReferences.forEach((item) => form.append("reference", item.file));
      form.append("reference_roles", JSON.stringify(activeReferences.map((item) => item.role)));
      const response = await fetch(`${BRIDGE_URL}/generate-scenes`, { method: "POST", body: form });
      const data = await readJson<{ job: string }>(response);
      const files = await waitForImageJob(data.job, "Regenerating cover art", 1);
      const [cover] = await loadGeneratedAssets(files);
      setImages((current) => {
        const next = [...current];
        const existingCover = next.findIndex((item) => /cover/i.test(item.file.name));
        if (existingCover >= 0) next[existingCover] = cover;
        else next.unshift(cover);
        return next;
      });
      setMakeCover(true);
      setAiMessage("✓ Cover art regenerated and replaced. All scene images were kept unchanged.");
      if (packageOverride) setYoutubeStatus("✓ New bilingual YouTube cover generated from the AI package. Existing scene images were kept.");
    } catch (error) {
      setAiMessage(imageGenerationError(error, "Cover-art regeneration failed."));
      if (packageOverride) setYoutubeStatus(imageGenerationError(error, "Bilingual cover generation failed."));
    } finally {
      setAiBusy(false);
    }
  }
  async function regenerateSelectedShots(requestedShots: number[] = selectedShots, requestedModel: string = imageModel, shotOverrides?: Shot[]) {
    if (!title.trim() || !storyboard.length || !requestedShots.length) {
      setAiMessage("Select at least one storyboard shot to regenerate.");
      return;
    }
    setAiBusy(true);
    setRegeneratingShots(requestedShots);
    const modelToUse = requestedModel === "compare-all" ? "gpt-image-2" : requestedModel;
    setAiMessage(`Regenerating ${requestedShots.length} selected shot${requestedShots.length === 1 ? "" : "s"} with ${imageModels.find(([id]) => id === modelToUse)?.[1] || modelToUse}…`);
    try {
      await requireBridge();
      const selected = shotOverrides || storyboard.filter((_, index) => requestedShots.includes(index));
      const form = new FormData();
      form.append("title", title);
      form.append("model", modelToUse);
      form.append("main_character", mainCharacter);
      form.append("ethnicity", ethnicity);
      form.append("make_cover", "false");
      form.append("selective", "true");
      form.append("allow_hand_props", String(allowHandProps));
      form.append("storyboard", JSON.stringify({
        visual_bible: generationVisualBible,
        story_premise: storyPremise,
        visual_identity: resolvedVisualIdentityPrompt,
        visual_dna: resolvedDnaPrompt,
          shots: selected.map((shot) => prepareShotForGeneration(shot)),
      }));
      references.forEach((item) => form.append("reference", item.file));
      form.append("reference_roles", JSON.stringify(references.map((item) => item.role)));
      const response = await fetch("http://127.0.0.1:8788/generate-scenes", { method: "POST", body: form });
      const data = await readJson<{ job: string }>(response);
      const files = await waitForImageJob(data.job, "Regenerating selected shots", selected.length);
      const regenerated = await loadGeneratedAssets(files);
      setImages((current) => {
        const next = [...current];
        const hasCover = /cover/i.test(next[0]?.file.name || "");
        regenerated.forEach((asset) => {
          const match = asset.file.name.match(/ai-(\d+)\.png$/i);
          if (!match) return;
          const position = Number(match[1]) + (hasCover ? 1 : 0);
          if (position < next.length) next[position] = asset;
          else next[position] = asset;
        });
        return next.filter(Boolean);
      });
      setSelectedShots([]);
      setAiMessage(`✓ Replaced ${regenerated.length} selected scene image${regenerated.length === 1 ? "" : "s"}; all other images were kept.`);
    } catch (error) {
      setAiMessage(imageGenerationError(error, "Selective image regeneration failed."));
    } finally {
      setRegeneratingShots([]);
      setAiBusy(false);
    }
  }
  async function buildShotDna(shotIndex: number) {
    const current = storyboard[shotIndex];
    if (!current || shotDnaBusy !== null) return;
    setShotDnaBusy(shotIndex);
    setAiMessage(`Analyzing the existing prompt for shot ${shotIndex + 1} with the economical Shot DNA model…`);
    try {
      await requireBridge();
      const response = await fetch(`${BRIDGE_URL}/shot-dna`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ shot: current }),
      });
      const data = await readJson<{ name: string; shot_dna: string }>(response);
      setStoryboard((shots) => shots.map((shot, index) => index === shotIndex
        ? { ...shot, shot_dna: data.shot_dna }
        : shot));
      setAiMessage(`✓ Shot DNA “${data.name}” created from the existing prompt. Review it, then regenerate this image.`);
    } catch (error) {
      setAiMessage(imageGenerationError(error, "Shot DNA generation failed."));
    } finally {
      setShotDnaBusy(null);
    }
  }
  async function buildAllShotDna() {
    if (!storyboard.length || shotDnaBusy !== null) return;
    const eligible = storyboard.filter((shot) => shot.composition === "single_character" || shot.composition === "multi_character").length;
    if (!eligible) {
      setAiMessage("No character shots need Shot DNA. Scene-only and object-detail shots are skipped.");
      return;
    }
    setShotDnaBusy(-1);
    setAiMessage(`Creating varied Shot DNA for ${eligible} character shots in one economical model request…`);
    try {
      await requireBridge();
      const response = await fetch(`${BRIDGE_URL}/shot-dna-batch`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ shots: storyboard }),
      });
      const data = await readJson<{ items: { number: number; name: string; shot_dna: string }[] }>(response);
      const byNumber = new Map(data.items.map((item) => [item.number, item.shot_dna]));
      setStoryboard((shots) => shots.map((shot) => byNumber.has(shot.number)
        ? { ...shot, shot_dna: byNumber.get(shot.number) || shot.shot_dna }
        : shot));
      setAiMessage(`✓ Added varied Shot DNA to ${data.items.length} shots in one call. Scene/object shots were left unchanged. You can now generate all images without reviewing each item.`);
    } catch (error) {
      setAiMessage(imageGenerationError(error, "Bulk Shot DNA generation failed."));
    } finally {
      setShotDnaBusy(null);
    }
  }
  function currentQuickReferences(): ReferenceAsset[] | null {
    const selectedSlots = [
      { filename: quickCharacterFile, role: "Female lead — Quick MV Lead 1" },
      { filename: quickSecondCharacterFile, role: "Male lead — Quick MV Lead 2" },
    ].filter((slot) => Boolean(slot.filename));
    const selectedCharacters = selectedSlots.map(({ filename, role }) => {
      const basename = characterLibraryBasename(filename).toLowerCase();
      const asset = [...references].reverse().find((item) => item.file.name.toLowerCase() === basename);
      if (!asset) return undefined;
      const isDuo = /(?:^|[-_\s])duo(?:[-_\s.]|$)/i.test(basename) || asset.role.startsWith("Duo leads");
      return { ...asset, role: isDuo ? "Duo leads — Couple" : role };
    }).filter(Boolean) as ReferenceAsset[];
    // An empty Quick MV cast is intentional. Never let character references from
    // an older/restored project leak into no-character generation.
    if (selectedCharacters.length !== selectedSlots.length) return null;
    const selectedCast = selectedCharacters;
    const selectedNames = new Set(selectedCast.map((item) => item.file.name));
    return [
      ...selectedCast,
      ...references.filter((item) => !isCharacterReferenceRole(item.role) && !selectedNames.has(item.file.name)),
    ].slice(0, 8);
  }

  async function loadQuickCharacterImage(filename: string, slot: 1 | 2) {
    if (!filename) return;
    const otherFilename = slot === 1 ? quickSecondCharacterFile : quickCharacterFile;
    if (filename === otherFilename) {
      setAiMessage("Choose two different character images for the two Quick MV cast slots.");
      return;
    }
    try {
      const response = await fetch(`${BRIDGE_URL}/character-library-asset?name=${encodeURIComponent(filename)}`, { cache: "no-store" });
      if (!response.ok) throw new Error(`Could not load ${filename}.`);
      const blob = await response.blob();
      const basename = characterLibraryBasename(filename);
      const file = new File([blob], basename, { type: blob.type || "image/png" });
      const role = slot === 1 ? "Female lead — Quick MV Lead 1" : "Male lead — Quick MV Lead 2";
      const replacedFilename = characterLibraryBasename(slot === 1 ? quickCharacterFile : quickSecondCharacterFile);
      const asset = { file, url: URL.createObjectURL(file), role };
      setReferences((current) => [
        ...current.filter((item) => !(
          item.file.name === file.name ||
          (replacedFilename && item.file.name === replacedFilename) ||
          item.role === role
        )),
        asset,
      ].slice(-8));
      setMainCharacter("Both");
      setQuickCharacterChanged(true);
      setStoryboard([]);
      setStoryTreatment("");
      setVisualBible("");
      setAiMessage(`✓ Quick MV ${slot === 1 ? "female lead" : "male lead"} loaded: ${basename}. Generate all images to rebuild the project with the current two-person cast.`);
    } catch (error) {
      setAiMessage(error instanceof Error ? error.message : "Could not load the Quick MV character image.");
    }
  }
  async function quickGenerateCoverOnly() {
    const quickReferences = currentQuickReferences();
    const missing = [
      !title.trim() && "song title",
      !lyrics.trim() && "lyrics",
      !quickReferences && "selected character could not be loaded",
      !visualIdentity && "Visual ID",
      !visualDNA && "Style DNA",
    ].filter(Boolean);
    if (missing.length) {
      setAiMessage(`Quick cover needs: ${missing.join(", ")}.`);
      return;
    }
    setReferences(quickReferences as ReferenceAsset[]);
    setMakeCover(true);
    setImageModel("gpt-image-2");
    setAiMessage((quickReferences as ReferenceAsset[]).length ? "Quick MV: generating one cover-art image with the selected character and visual settings…" : "Quick MV: generating one cover-art image without a loaded character…");
    await regenerateCoverArt(quickReferences as ReferenceAsset[], "gpt-image-2");
  }
  async function quickCompareOpenAiCovers() {
    const quickReferences = currentQuickReferences();
    const missing = [
      !title.trim() && "song title",
      !lyrics.trim() && "lyrics",
      !quickReferences && "selected character could not be loaded",
      !visualIdentity && "Visual ID",
      !visualDNA && "Style DNA",
    ].filter(Boolean);
    if (missing.length) {
      setAiMessage(`Cover comparison needs: ${missing.join(", ")}.`);
      return;
    }
    setAiBusy(true);
    setReferences(quickReferences as ReferenceAsset[]);
    setMakeCover(true);
    try {
      await requireBridge();
      const results: Asset[] = [];
      for (const model of ["gpt-image-2", "gpt-image-2.5-flare"]) {
        const label = imageModels.find(([id]) => id === model)?.[1] || model;
        setAiMessage(`Cover comparison: generating the identical brief with ${label}…`);
        const form = new FormData();
        form.append("title", title);
        form.append("model", model);
        form.append("main_character", mainCharacter);
        form.append("ethnicity", ethnicity);
        form.append("make_cover", "true");
        form.append("promo_description", promoDescription);
        form.append("allow_hand_props", "false");
        form.append("storyboard", JSON.stringify({
          visual_bible: (quickReferences as ReferenceAsset[]).length ? generationVisualBible : `${composeGenerationVisualBible(false)} NO CHARACTER REFERENCE IS LOADED. Do not reuse any previous project's face, hairstyle or wardrobe.`.trim(),
          story_premise: storyPremise,
          visual_identity: resolvedVisualIdentityPrompt,
          visual_dna: resolvedDnaPrompt,
          english_title: englishTitle.trim(),
          cover_promotion: coverPromotion.trim(),
          cover_art_prompt: coverArtPrompt.trim(),
          cover_filename: `compare-cover-${model}.png`,
          shots: [],
        }));
        (quickReferences as ReferenceAsset[]).forEach((item) => form.append("reference", item.file));
        form.append("reference_roles", JSON.stringify((quickReferences as ReferenceAsset[]).map((item) => item.role)));
        const response = await fetch(`${BRIDGE_URL}/generate-scenes`, { method: "POST", body: form });
        const data = await readJson<{ job: string }>(response);
        const files = await waitForImageJob(data.job, `Comparing cover with ${label}`, 1);
        results.push(...await loadGeneratedAssets(files));
      }
      setImages((current) => [
        ...current.filter((item) => !/^compare-cover-gpt-image-2(?:\.5-flare)?\.png$/i.test(item.file.name)),
        ...results,
      ]);
      setAiMessage("✓ Cover comparison complete: GPT Image 2 and GPT Image 2.5 Flare were generated from the same prompt and references.");
    } catch (error) {
      setAiMessage(imageGenerationError(error, "Two-model cover comparison failed."));
    } finally {
      setAiBusy(false);
    }
  }
  async function quickGenerateAllImages() {
    const quickReferences = currentQuickReferences();
    const missing = [
      !title.trim() && "song title",
      !lyrics.trim() && "lyrics",
      !audio && "finished song",
      !quickReferences && "selected character could not be loaded",
      !visualIdentity && "Visual ID",
      !visualDNA && "Style DNA",
    ].filter(Boolean);
    if (missing.length) {
      setAiMessage(`Quick MV needs: ${missing.join(", ")}.`);
      return;
    }
    // Quick MV has one authoritative cast selection. Historical character references
    // must never leak into a new generation, but style/pose/location references remain useful.
    setReferences(quickReferences as ReferenceAsset[]);
    setMakeCover(true);
    setImageModel("gpt-image-2");
    // Persist the latest audio and edited lyrics before any paid generation.
    // This makes the Quick MV project recoverable even if the page reloads.
    await saveQuickAudio(audio as File);
    setAiMessage((quickReferences as ReferenceAsset[]).length ? "Quick MV: rebuilding the shot plan from the selected character, lyrics, Visual ID and DNA…" : "Quick MV: building the shot plan without a loaded character; original people will be directed from the lyrics, Visual ID and DNA…");
    const plan = await createStoryboard(true, quickReferences as ReferenceAsset[]) || [];
    if (!plan.length) return;
    let prepared = plan;
    const selectedShotFamily = quickShotDnaId === "auto" ? "" : (posePromptPresets.find((item) => item.id === quickShotDnaId)?.prompt || "");
    setShotDnaBusy(-1);
    setAiMessage(selectedShotFamily
      ? "Quick MV: adapting the selected Shot DNA into a different pose and camera setup for every scene…"
      : "Quick MV: creating varied Shot DNA for the complete sequence in one economical request…");
    try {
      const response = await fetch(`${BRIDGE_URL}/shot-dna-batch`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ shots: plan, shot_dna_family: selectedShotFamily }),
      });
      const data = await readJson<{ items: { number: number; shot_dna: string }[] }>(response);
      const byNumber = new Map(data.items.map((item) => [item.number, item.shot_dna]));
      prepared = plan.map((shot) => byNumber.has(shot.number) ? { ...shot, shot_dna: byNumber.get(shot.number) } : shot);
    } catch (error) {
      setAiMessage(imageGenerationError(error, "Quick Shot DNA generation failed."));
      setShotDnaBusy(null);
      return;
    }
    setShotDnaBusy(null);
    setStoryboard(prepared);
    setAiMessage("Quick MV: generating the cover and all scene images with GPT Image…");
    const generated = await generateStoryboardImages(prepared, true, "gpt-image-2", quickReferences as ReferenceAsset[]);
    if (generated?.length) setQuickCharacterChanged(false);
  }
  async function quickGenerateMissingImages() {
    const existingNames = new Set(images.map((item) => item.file.name.toLowerCase()));
    const missingShots = storyboard.filter((shot, index) => {
      const shotIndex = Math.max(0, Number(shot.number || index + 1) - 1);
      return !existingNames.has(`ai-${String(shotIndex).padStart(2, "0")}.png`);
    });
    if (!missingShots.length) {
      setAiMessage("✓ All planned storyboard images are already loaded.");
      return;
    }
    const quickReferences = currentQuickReferences();
    if (!quickReferences) {
      setAiMessage("The selected Quick MV character could not be loaded. Refresh the singleshot folder or clear the character selection, then try again.");
      return;
    }
    setAiMessage(`Generating only ${missingShots.length} missing storyboard image${missingShots.length === 1 ? "" : "s"}; the existing ${images.length} files will be preserved…`);
    await generateStoryboardImages(missingShots, false, "gpt-image-2", quickReferences, true, true);
  }
  async function rewritePromptAndRegenerate(shotIndex: number) {
    const current = storyboard[shotIndex];
    if (!current || aiBusy) return;
    setAiBusy(true);
    setRegeneratingShots([shotIndex]);
    setAiMessage(`Rewriting shot ${shotIndex + 1} with the ${artDirector === "openai" ? "OpenAI" : artDirector} Art Director…`);
    try {
      await requireBridge();
      const response = await fetch("http://127.0.0.1:8788/rewrite-shot", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          title, lyrics, shot: current, visual_bible: generationVisualBible,
          visual_identity: resolvedVisualIdentityPrompt, visual_dna: resolvedDnaPrompt,
          reference_roles: references.map((item) => item.role), art_director: artDirector,
        }),
      });
      const data = await readJson<{ shot: Omit<Shot, "number" | "section"> }>(response);
      const rewritten: Shot = { ...current, ...data.shot, number: current.number, section: current.section };
      setStoryboard((shots) => shots.map((shot, index) => index === shotIndex ? rewritten : shot));
      setAiBusy(false);
      setRegeneratingShots([]);
      await regenerateSelectedShots([shotIndex], "gpt-image-2", [rewritten]);
    } catch (error) {
      setAiMessage(imageGenerationError(error, "Prompt rewrite and image regeneration failed."));
      setRegeneratingShots([]);
      setAiBusy(false);
    }
  }
  async function generateCharacterSet() {
    if (!title.trim() || (!characterDescription.trim() && !characterSource)) {
      setAiMessage("Add a project title, then upload a character photo or enter a locked appearance.");
      return;
    }
    if (characterWardrobe === "wardrobe-reference" && !wardrobeSource) {
      setAiMessage("Choose a Wardrobe Reference image first, or change Wardrobe Palette to Keep Original Clothing.");
      return;
    }
    setAiBusy(true);
    setAiMessage(`Generating the ${characterName || "character"} multi-view reference sheet…`);
    try {
      await requireBridge();
      const safeCharacter = (characterName || "lead").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "lead";
      const roleSlug = characterRole.startsWith("Male") ? "male" : characterRole.startsWith("Female") ? "female" : "supporting";
      const outputFilename = `character-${roleSlug}-${safeCharacter}-${crypto.randomUUID().slice(0, 8)}.png`;
      const requestedCharacterModel = imageModel === "compare-all" ? "gpt-image-2" : imageModel;
      const characterSetModel = wardrobeSource && ["wan-image-2.7", "ideogram-character"].includes(requestedCharacterModel) ? "gpt-image-2" : requestedCharacterModel;
      const identityReferenceNumber = characterSource ? 1 : 0;
      const wardrobeReferenceNumber = wardrobeSource ? (characterSource ? 2 : 1) : 0;
      const sheetPrompt = `Professional character turnaround reference sheet for ${characterName || "the lead"}, role: ${characterRole}. ${identityReferenceNumber ? `Use reference image ${identityReferenceNumber} as the authoritative facial and personal identity; preserve recognizable face geometry, skin tone, age, hair and body proportions.` : ""} ${wardrobeReferenceNumber ? `Use reference image ${wardrobeReferenceNumber} only as the authoritative clothing design, material, silhouette and color reference; do not copy its person's face, hair, age, body or identity.` : ""} ${characterDescription}. AUTHORITATIVE HAIRSTYLE LOCK: ${characterHairstyle ? hairstyleDirections[characterHairstyle] : (characterSource ? "preserve the exact hairstyle visible in the identity photo, including length, part, hairline, texture and silhouette" : "use the exact hairstyle stated in the character description")}. Never copy hairstyle from the wardrobe image or infer braids from cultural styling. No small braids, side braids, plaits, pigtails or decorative braided strands unless explicitly selected. ${characterWardrobe ? (characterWardrobe === "keep-original" ? `AUTHORITATIVE ORIGINAL-CLOTHING LOCK: reference image ${identityReferenceNumber || 1} controls the complete outfit. ${wardrobeDirections[characterWardrobe]}. Ignore and replace every conflicting clothing or color statement elsewhere in this prompt. Do not redesign, simplify, modernize, recolor, modestly restyle, or substitute the outfit.` : characterWardrobe === "wardrobe-reference" ? `AUTHORITATIVE WARDROBE-IMAGE LOCK: reference image ${wardrobeReferenceNumber || 2} controls the complete outfit. ${wardrobeDirections[characterWardrobe]}. Ignore and replace every conflicting clothing statement, palette preset, and clothing visible in the identity photo. The generated result is incorrect unless the character visibly wears the referenced outfit.` : `AUTHORITATIVE WARDROBE OVERRIDE: ${wardrobeDirections[characterWardrobe]}. Replace any conflicting wardrobe in the description or identity photo.`) : ""} Show the exact same person and exact same wardrobe in four clearly separated views: front portrait, three-quarter portrait, clean side profile, and full-body standing view. Neutral relaxed expression and natural empty hands. Consistent face geometry, hair, age, body proportions, costume details, and colors in every panel. Simple light neutral studio background, even soft lighting, no dramatic scene, no props, no text, no labels, no logo. ${resolvedVisualIdentityPrompt} ${resolvedDnaPrompt}`;
      const form = new FormData();
      form.append("title", title);
      form.append("model", characterSetModel);
      form.append("main_character", characterRole.startsWith("Male") ? "Man" : characterRole.startsWith("Female") ? "Woman" : mainCharacter);
      form.append("ethnicity", ethnicity);
      form.append("make_cover", "false");
      form.append("character_set", "true");
      if (characterSource) {
        form.append("reference", characterSource.file);
      }
      if (wardrobeSource) form.append("reference", wardrobeSource.file);
      form.append("reference_roles", JSON.stringify([...(characterSource ? [namedCharacterRole(characterRole, characterName)] : []), ...(wardrobeSource ? ["Wardrobe reference — mandatory clothing only"] : [])]));
      form.append("storyboard", JSON.stringify({ visual_bible: visualBible, visual_identity: resolvedVisualIdentityPrompt, visual_dna: resolvedDnaPrompt, shots: [{ number: 1, image_prompt: sheetPrompt, output_filename: outputFilename, reference_indices: [identityReferenceNumber, wardrobeReferenceNumber].filter(Boolean), use_hand_prop: false }] }));
      const response = await fetch("http://127.0.0.1:8788/generate-scenes", { method: "POST", body: form });
      const data = await readJson<{ job: string }>(response);
      const files = await waitForImageJob(data.job, "Generating character views", 1);
      const [asset] = await loadGeneratedAssets(files);
      const castRole = namedCharacterRole(characterRole, characterName);
      const replacesDraft = references.some((item) => item.file.name === characterSource?.file.name || item.file.name === asset.file.name);
      const addedToActiveCast = references.length < 8 || replacesDraft;
      setReferences((current) => {
        const withoutDraft = current.filter((item) => item.file.name !== asset.file.name && item.file.name !== characterSource?.file.name);
        if (withoutDraft.length >= 8) return withoutDraft;
        return [...withoutDraft, { ...asset, role: castRole }];
      });
      const savedCharacter: SavedCharacter = {
        id: `${(characterName || "character").trim().toLowerCase()}::${characterRole.toLowerCase()}`,
        name: characterName || "Character",
        role: characterRole,
        ethnicity,
        description: characterDescription,
        wardrobe: characterWardrobe,
        hairstyle: characterHairstyle,
        file: asset.file,
        updated: Date.now(),
      };
      await putCharacter(savedCharacter);
      setSavedCharacters(await getCharacters());
      const libraryResponse = await fetch(`${BRIDGE_URL}/character-library`, { cache: "no-store" });
      if (libraryResponse.ok) setCharacterFileLibrary((await libraryResponse.json() as { images: string[] }).images);
      setAiMessage(addedToActiveCast
        ? `✓ ${characterName || "Character"} generated as ${asset.file.name}, saved to the reusable disk library, and added to the active MV cast.`
        : `✓ ${characterName || "Character"} generated as ${asset.file.name} and saved to the reusable disk library. The active project already has 8 references; remove one, then load this character from MV Cast.`);
    } catch (error) {
      setAiMessage(imageGenerationError(error, "Character-set generation failed."));
    } finally {
      setAiBusy(false);
    }
  }
  async function loadCoupleLibraryImage(filename: string, member: "male" | "female") {
    if (!filename) return;
    try {
      const response = await fetch(`${BRIDGE_URL}/character-library-asset?name=${encodeURIComponent(filename)}`, { cache: "no-store" });
      if (!response.ok) throw new Error(`Could not load ${filename}.`);
      const blob = await response.blob();
      const basename = characterLibraryBasename(filename);
      const file = new File([blob], basename, { type: blob.type || "image/png" });
      const asset = { file, url: URL.createObjectURL(file) };
      if (member === "male") setCoupleMaleSource(asset);
      else setCoupleFemaleSource(asset);
      setAiMessage(`✓ ${member === "male" ? "Male" : "Female"} couple identity selected: ${basename}`);
    } catch (error) {
      setAiMessage(error instanceof Error ? error.message : "Could not load the couple identity image.");
    }
  }
  async function generateCoupleSet() {
    if (!coupleMaleSource || !coupleFemaleSource) {
      setAiMessage("Choose both a male identity image and a female identity image first.");
      return;
    }
    const coupleProjectTitle = title.trim() || "Character Studio";
    setAiBusy(true);
    setAiMessage(`Creating ${coupleName || "Lead Couple"} from two separately locked identities…`);
    try {
      await requireBridge();
      if (coupleMaleSource.file === coupleFemaleSource.file || (coupleMaleSource.file.name === coupleFemaleSource.file.name && coupleMaleSource.file.size === coupleFemaleSource.file.size)) {
        throw new Error("The male and female identity inputs appear to be the same image. Select two different identity images.");
      }
      const safeName = (coupleName || "lead-couple").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "lead-couple";
      const outputFilename = `character-duo-${safeName}-${crypto.randomUUID().slice(0, 8)}.png`;
      const couplePrompt = `Professional reusable two-person couple identity sheet. Reference image 1 is the authoritative MALE LEAD only. Reference image 2 is the authoritative FEMALE LEAD only. Create one cohesive image containing exactly these same two clearly adult people as a romantic couple. Preserve each person's recognizable face geometry, apparent age, skin tone, body proportions, exact hairstyle, hair length, hairline, part, texture, glasses or other identity-defining accessories, and the complete original outfit visible in that person's own reference. Never blend or swap their faces, hair, body features, clothing, colors, or accessories. Do not copy the woman into the man or the man into the woman. Show three clean, clearly separated couple views in one landscape sheet: full-body standing side by side, waist-up three-quarter view with warm natural eye contact, and walking together holding hands. Gentle affectionate chemistry, respectful fully clothed posing, natural empty hands except holding each other's hand. Neutral light studio background, even flattering light, consistent scale and identity in every panel. No kissing, no dramatic scene, no props, no extra people, no text, no labels, no logo, no watermark.`;
      const form = new FormData();
      form.append("title", coupleProjectTitle);
      // Couple merging requires a model that accepts multiple identity images.
      // WAN/Ideogram paths use only one character reference, so never inherit
      // the general Image Model selector here.
      form.append("model", "gpt-image-2");
      form.append("main_character", "Both");
      form.append("ethnicity", ethnicity);
      form.append("make_cover", "false");
      form.append("character_set", "true");
      form.append("reference", coupleMaleSource.file);
      form.append("reference", coupleFemaleSource.file);
      form.append("reference_roles", JSON.stringify(["Male lead — couple identity", "Female lead — couple identity"]));
      form.append("storyboard", JSON.stringify({ visual_bible: "", visual_identity: "", visual_dna: "", shots: [{ number: 1, image_prompt: couplePrompt, output_filename: outputFilename, reference_indices: [1, 2], use_hand_prop: false }] }));
      const response = await fetch(`${BRIDGE_URL}/generate-scenes`, { method: "POST", body: form });
      const data = await readJson<{ job: string }>(response);
      const files = await waitForImageJob(data.job, "Creating reusable couple", 1);
      if (files.length !== 1 || files[0] !== outputFilename) throw new Error("Couple generation completed without the expected reusable identity sheet.");
      const [asset] = await loadGeneratedAssets(files, coupleProjectTitle);
      const duoRole = `Duo leads — ${coupleName || "Lead Couple"}`;
      setReferences((current) => [...current.filter((item) => !isCharacterReferenceRole(item.role)), { ...asset, role: duoRole }].slice(0, 8));
      setCharacterSource(asset);
      setCharacterName(coupleName || "Lead Couple");
      setMainCharacter("Both");
      setCharacterDescription("AUTHORITATIVE TWO-PERSON COUPLE IDENTITY. Preserve the two distinct adult leads from this sheet, including each face, exact hairstyle, body proportions, original outfit and identity-defining accessories. Never merge them or exchange their clothing.");
      setCharacterWardrobe("keep-original");
      const savedLibraryName = `singleshot/${asset.file.name}`;
      const libraryResponse = await fetch(`${BRIDGE_URL}/character-library`, { cache: "no-store" });
      if (!libraryResponse.ok) throw new Error("The couple image was generated, but the character library could not be refreshed.");
      const libraryImages = (await libraryResponse.json() as { images: string[] }).images;
      if (!libraryImages.includes(savedLibraryName)) throw new Error(`The couple image was generated but was not verified in CHARACTER · SINGLESHOT FOLDER as ${savedLibraryName}.`);
      setCharacterFileLibrary(libraryImages);
      setQuickCharacterFile(savedLibraryName);
      setCoupleResult(asset);
      setAiMessage(`✓ Couple created with GPT Image 2, verified in CHARACTER · SINGLESHOT FOLDER, previewed below, and loaded as the active Quick MV two-person cast.`);
    } catch (error) {
      setAiMessage(imageGenerationError(error, "Couple generation failed."));
    } finally {
      setAiBusy(false);
    }
  }
  function applyCharacterPreset(presetName: string) {
    const preset = builtInCharacterPresets.find((item) => item.name === presetName);
    if (!preset) return;
    setCharacterName(preset.characterName);
    setCharacterRole(preset.role);
    setEthnicity(preset.ethnicity);
    setCharacterDescription(preset.description);
    setAiMessage(`✓ Loaded default character: ${preset.name}. It will guide theme and shot generation; generate a character set when you need stronger visual continuity.`);
  }
  function beginNewCharacter() {
    setCharacterName("");
    setCharacterRole("Supporting character");
    setCharacterDescription("");
    setCharacterWardrobe("");
    setCharacterHairstyle("");
    setCharacterSource(null);
    setWardrobeSource(null);
    setReferences((current) => current.filter((item) => item.role !== "Wardrobe reference — mandatory clothing only"));
    setAiMessage("New character editor ready. Existing cast members remain active below; choose a preset or identity image for the next person.");
  }
  function loadSavedCharacter(characterId: string, usePreparedAppearance = false) {
    const character = savedCharacters.find((item) => item.id === characterId);
    if (!character) return;
    const asset = { file: character.file, url: URL.createObjectURL(character.file) };
    setCharacterName(character.name);
    setCharacterRole(character.role);
    setEthnicity(character.ethnicity);
    setCharacterDescription(character.description);
    const wardrobe = usePreparedAppearance ? "keep-original" : (character.wardrobe || "keep-original");
    setCharacterWardrobe(wardrobe);
    if (wardrobe === "keep-original") {
      setWardrobeSource(null);
      setReferences((current) => current.filter((item) => item.role !== "Wardrobe reference — mandatory clothing only"));
    }
    setCharacterHairstyle(character.hairstyle || "");
    setCharacterSource(asset);
    const castRole = namedCharacterRole(character.role, character.name);
    setReferences((current) => [...current.filter((item) => item.file.name !== character.file.name), { ...asset, role: castRole }].slice(0, 8));
    setAiMessage(`✓ Added ${character.name} (${character.role}) to the active cast. Its visible face, hair and clothing are locked from the prepared character sheet.`);
  }
  async function refreshWardrobeLibrary() {
    try {
      const response = await fetch(`${BRIDGE_URL}/wardrobe-library`, { cache: "no-store" });
      const data = await readJson<{ images: string[] }>(response);
      setWardrobeLibrary(data.images);
      setAiMessage(`✓ Found ${data.images.length} clothing-style image${data.images.length === 1 ? "" : "s"}.`);
    } catch (error) {
      setAiMessage(imageGenerationError(error, "Could not read the clothes folder."));
    }
  }
  async function loadWardrobeImage(filename: string) {
    if (!filename) return;
    try {
      const response = await fetch(`${BRIDGE_URL}/wardrobe-asset?name=${encodeURIComponent(filename)}`, { cache: "no-store" });
      if (!response.ok) throw new Error(`Could not load ${filename}.`);
      const blob = await response.blob();
      const file = new File([blob], filename, { type: blob.type || "image/png" });
      const asset = { file, url: URL.createObjectURL(file) };
      setWardrobeSource(asset);
      setCharacterWardrobe("wardrobe-reference");
      setReferences((current) => [
        ...current.filter((item) => item.role !== "Wardrobe reference — mandatory clothing only"),
        { ...asset, role: "Wardrobe reference — mandatory clothing only" },
      ].slice(0, 8));
      setAiMessage(`✓ Wardrobe Reference mode activated: ${filename}. It overrides clothing from the identity photo while preserving face and hair.`);
    } catch (error) {
      setAiMessage(error instanceof Error ? error.message : "Could not load the clothing-style image.");
    }
  }
  async function refreshCharacterFileLibrary() {
    try {
      const response = await fetch(`${BRIDGE_URL}/character-library`, { cache: "no-store" });
      const data = await readJson<{ images: string[] }>(response);
      setCharacterFileLibrary(data.images);
      const singleshotCount = data.images.filter(isSingleshotCharacter).length;
      setAiMessage(`✓ Found ${singleshotCount} image${singleshotCount === 1 ? "" : "s"} in the singleshot folder.`);
    } catch (error) {
      setAiMessage(imageGenerationError(error, "Could not read the character folder."));
    }
  }
  function loadCharacterTextForImage(filename: string): { name: string; role: string } | null {
    const normalized = filename.trim().toLowerCase();
    const normalizedBasename = normalized.split(/[\\/]/).pop() || normalized;
    const builtInPresetName = builtInCharacterFilePresets[normalizedBasename];
    const builtInPreset = builtInCharacterPresets.find((item) => item.name === builtInPresetName);
    if (builtInPreset) {
      setCharacterName(builtInPreset.characterName);
      setCharacterRole(builtInPreset.role);
      setEthnicity(builtInPreset.ethnicity);
      setCharacterDescription(builtInPreset.description);
      setCharacterWardrobe("keep-original");
      setWardrobeSource(null);
      setReferences((current) => current.filter((item) => item.role !== "Wardrobe reference — mandatory clothing only"));
      setCharacterHairstyle("");
      return { name: builtInPreset.characterName, role: builtInPreset.role };
    }
    const saved = savedCharacters.find((item) => item.file.name.trim().toLowerCase() === normalized);
    if (saved) {
      setCharacterName(saved.name);
      setCharacterRole(saved.role);
      setEthnicity(saved.ethnicity);
      setCharacterDescription(saved.description || `Use ${saved.name} from the selected reference image as the authoritative identity. Match the same face, age, body proportions and hairstyle in every shot.`);
      const savedWardrobe = saved.wardrobe || "keep-original";
      setCharacterWardrobe(savedWardrobe);
      if (savedWardrobe === "keep-original") {
        setWardrobeSource(null);
        setReferences((current) => current.filter((item) => item.role !== "Wardrobe reference — mandatory clothing only"));
      }
      setCharacterHairstyle(saved.hairstyle || "");
      return saved;
    }
    const inferredName = filename.replace(/\.[^.]+$/, "").replace(/^character[-_ ]*/i, "").replace(/[-_]+/g, " ").trim() || "Lead";
    setCharacterName(inferredName);
    setCharacterDescription("Use the selected character reference image as the authoritative identity. Match the same face geometry, age, skin tone, body proportions, hair length, hairline, part, texture and silhouette in every shot. Do not invent braids or change the hairstyle. Preserve the exact clothing visible in this identity image, including garment type, silhouette, neckline, sleeves, fabric, pattern, layers and dominant colors.");
    setCharacterWardrobe("keep-original");
    setWardrobeSource(null);
    setReferences((current) => current.filter((item) => item.role !== "Wardrobe reference — mandatory clothing only"));
    setCharacterHairstyle("");
    return null;
  }
  async function loadCharacterLibraryImage(filename: string) {
    if (!filename) return;
    try {
      const response = await fetch(`${BRIDGE_URL}/character-library-asset?name=${encodeURIComponent(filename)}`, { cache: "no-store" });
      if (!response.ok) throw new Error(`Could not load ${filename}.`);
      const blob = await response.blob();
      const kind = characterLibraryKind(filename);
      const basename = characterLibraryBasename(filename);
      const localName = kind === "character" ? basename : `${kind}--${basename}`;
      const file = new File([blob], localName, { type: blob.type || "image/png" });
      const asset = { file, url: URL.createObjectURL(file) };
      if (kind === "pose" || kind === "visualstyle") {
        const role = kind === "pose" ? "Pose / action only" : "Visual style";
        setReferences((current) => [...current.filter((item) => item.file.name !== file.name), { ...asset, role }].slice(-8));
        setAiMessage(`✓ ${characterLibraryLabel(filename)} reference added: ${basename}. Rebuild the storyboard so it is assigned only to relevant shots.`);
        return;
      }
      const saved = loadCharacterTextForImage(basename);
      const isDuo = /(?:^|[-_\s])duo(?:[-_\s.]|$)/i.test(basename);
      if (isDuo) {
        setMainCharacter("Both");
        setCharacterDescription("AUTHORITATIVE TWO-PERSON CAST SHEET. The woman on the left and the man on the right are two distinct recurring adult leads. Preserve both recognizable faces, body proportions, exact hairstyles and complete original outfits. Woman: blue-gray off-shoulder long-sleeve top, dark short skirt and dark flats. Man: black glasses, gray rolled-sleeve shirt, white tailored shorts and white sneakers. In a one-person shot use only the requested matching lead; in a two-person shot show both. Never merge their identities, exchange their clothes, remove the man's glasses, recolor either outfit or replace either person.");
      }
      if (characterWorkspace === "cast") {
        setCharacterWardrobe("keep-original");
        setWardrobeSource(null);
        setReferences((current) => current.filter((item) => item.role !== "Wardrobe reference — mandatory clothing only"));
      }
      setCharacterSource(asset);
      const role = isDuo
        ? `Duo leads — ${saved?.name || "Summer Duo"}`
        : namedCharacterRole(saved?.role || characterRole, saved?.name || characterName);
      setReferences((current) => {
        const retained = step === 4
          ? current.filter((item) => !isCharacterReferenceRole(item.role))
          : current.filter((item) => item.file.name !== file.name);
        return [...retained, { ...asset, role }].slice(0, 8);
      });
      const loadedMessage = saved ? `✓ Character identity and saved character text added to the active cast: ${basename}.` : `✓ Character identity added to the active cast: ${basename}. A reference-locked character text was added automatically; edit it if needed.`;
      setAiMessage(step === 4
        ? `⚠ Character changed to ${basename}. The previous storyboard and images are no longer current. Click GENERATE ALL IMAGES + COVER to rebuild the shots and artwork with this character.`
        : loadedMessage);
    } catch (error) {
      setAiMessage(error instanceof Error ? error.message : "Could not load the character image.");
    }
  }
  async function refreshSupportLibrary() {
    try {
      const response = await fetch(`${BRIDGE_URL}/support-library`, { cache: "no-store" });
      const data = await readJson<{ images: string[] }>(response);
      setSupportLibrary(data.images);
      setAiMessage(`✓ Found ${data.images.length} support-element image${data.images.length === 1 ? "" : "s"}.`);
    } catch (error) {
      setAiMessage(imageGenerationError(error, "Could not read the support-elements folder."));
    }
  }
  async function loadSupportImage(filename: string) {
    if (!filename) return;
    if (references.length >= 8) {
      setAiMessage("The project already has the maximum of 8 active references. Remove one before loading a support element.");
      return;
    }
    try {
      const response = await fetch(`${BRIDGE_URL}/support-library-asset?name=${encodeURIComponent(filename)}`, { cache: "no-store" });
      if (!response.ok) throw new Error(`Could not load ${filename}.`);
      const blob = await response.blob();
      const file = new File([blob], filename, { type: blob.type || "image/png" });
      const asset = { file, url: URL.createObjectURL(file), role: supportRole };
      setReferences((current) => [...current.filter((item) => item.file.name !== filename), asset].slice(0, 8));
      setAiMessage(`✓ Support element loaded as ${supportRole}: ${filename}. Rebuild the storyboard so it is assigned only to relevant shots.`);
    } catch (error) {
      setAiMessage(error instanceof Error ? error.message : "Could not load the support-element image.");
    }
  }
  async function compareImageModels() {
    if (!storyboard.length) {
      setAiMessage("Create the storyboard first.");
      return;
    }
    setAiBusy(true);
    setAiMessage(`Generating one test image with ${imageModels.find(([id]) => id === imageModel)?.[1] || imageModel}…`);
    try {
      await requireBridge();
      const form = new FormData();
      form.append("title", title);
      form.append("model", imageModel);
      form.append("main_character", mainCharacter);
      form.append("ethnicity", ethnicity);
      form.append("make_cover", "false");
      form.append("test_only", "true");
      form.append("allow_hand_props", String(allowHandProps));
      form.append(
        "storyboard",
        JSON.stringify({
          visual_bible: generationVisualBible,
          story_premise: storyPremise,
          visual_identity: resolvedVisualIdentityPrompt,
          visual_dna: resolvedDnaPrompt,
          shots: [prepareShotForGeneration(storyboard[compareShotIndex] || storyboard[0], true)],
        }),
      );
      references.forEach((item) => form.append("reference", item.file));
      form.append("reference_roles", JSON.stringify(references.map((item) => item.role)));
      const res = await fetch("http://127.0.0.1:8788/generate-scenes", {
        method: "POST",
        body: form,
      });
      const data = await readJson<{ job: string }>(res);
      const files = await waitForImageJob(data.job, "Generating test image", 1);
      const comparisons = await loadGeneratedAssets(files);
      setImages(comparisons);
      setTestImageReady(true);
      setAiMessage("✓ Test image ready. Review it below; if the look is right, click Continue — Generate All Shots.");
    } catch (error) {
      setAiMessage(imageGenerationError(error, "Test image generation failed."));
    } finally {
      setAiBusy(false);
    }
  }
  async function waitForImageJob(job: string, label: string, fallbackTotal: number) {
    setActiveImageJob(job);
    try {
      for (let attempt = 0; attempt < 450; attempt += 1) {
        await delay(1000);
        const response = await fetchBridgeStatus(
          `http://127.0.0.1:8788/image-generation-status?job=${encodeURIComponent(job)}`,
        );
        const status = await readJson<ImageJob>(response);
        if (status.status === "cancel_requested") {
          setAiMessage("Stopping generation after the current image request…");
          continue;
        }
        if (status.status === "cancelled") throw new Error("Generation stopped. Completed image files were preserved.");
        if (status.status === "failed") {
          const completedFiles = (status.files || []).filter((name): name is string => typeof name === "string" && Boolean(name));
          if (completedFiles.length) {
            setAiMessage(`⚠ Generation stopped after ${completedFiles.length}/${status.total || fallbackTotal} images. Loading the completed images now; they remain saved on disk.`);
            return completedFiles;
          }
          throw new Error(status.error || "Image generation job was lost.");
        }
        if (status.status === "missing") throw new Error(status.error || "Image generation job was lost.");
        if (status.status === "completed") return status.files || [];
        setAiMessage(`${label} ${status.completed || 0}/${status.total || fallbackTotal}…`);
      }
      throw new Error("Image generation timed out. Check the local renderer log.");
    } finally {
      setActiveImageJob((current) => current === job ? "" : current);
      setStoppingImageJob(false);
    }
  }
  async function stopImageGeneration() {
    if (!activeImageJob || stoppingImageJob) return;
    setStoppingImageJob(true);
    setAiMessage("Stopping generation after the current image request…");
    try {
      const response = await fetch(`${BRIDGE_URL}/cancel-image-generation`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ job: activeImageJob }),
      });
      await readJson<{ status: string }>(response);
    } catch (error) {
      setStoppingImageJob(false);
      setAiMessage(error instanceof Error ? error.message : "Could not stop image generation.");
    }
  }
  async function loadGeneratedAssets(files: string[], assetTitle = title) {
    if (!files.length) throw new Error("Generation finished without any image files.");
    return Promise.all(
      files.map(async (name) => {
        const response = await fetch(
          `http://127.0.0.1:8788/asset?title=${encodeURIComponent(assetTitle)}&name=${encodeURIComponent(name)}`,
          { cache: "no-store" },
        );
        if (!response.ok) throw new Error(`Could not load generated image ${name}.`);
        const blob = await response.blob();
        const file = new File([blob], name, { type: blob.type || "image/png" });
        return { file, url: URL.createObjectURL(file) };
      }),
    );
  }
  async function openFolder() {
    try {
      const res = await fetch(
        `http://127.0.0.1:8788/open-folder?title=${encodeURIComponent(title.trim())}`,
      );
      const data = await readJson<{ folder: string }>(res);
      setMessage(`Opened ${data.folder}`);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Could not open the project folder.");
    }
  }
  async function importWorkingProject() {
    if (!workingProjectPath.trim()) {
      setMessage("Enter the absolute path of the prepared working folder.");
      return;
    }
    setWorkingImportBusy(true);
    setMessage("Transferring the working project, locking audio and creating the editable SRT…");
    try {
      const response = await fetch(`${BRIDGE_URL}/import-working-project`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ source: workingProjectPath.trim(), title: title.trim() }),
      });
      const data = await readJson<{
        title: string;
        destination: string;
        image_count: number;
        cue_count: number;
        duration: number;
        subtitle_mode: string;
        editor_url: string;
      }>(response);
      setTitle(data.title);
      setMessage(`✓ Imported ${data.image_count} images and locked ${data.duration.toFixed(1)}s audio; ${data.subtitle_mode} with ${data.cue_count} cues.`);
      window.open(data.editor_url, "mp4mtv-subtitle-editor");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Could not import the working project.");
    } finally {
      setWorkingImportBusy(false);
    }
  }
  async function waitForYoutubeJob(job: string, authorization = false, approvalWindow: Window | null = null) {
    let approvalOpened = false;
    for (let attempt = 0; attempt < 1200; attempt += 1) {
      const response = await fetch(`${BRIDGE_URL}/youtube-status?job=${encodeURIComponent(job)}`, { cache: "no-store" });
      const data = await readJson<YoutubeJob>(response);
      setYoutubeStatus(data.message || (data.progress != null ? `Uploading… ${data.progress}%` : data.status));
      if (data.authorization_url) {
        setYoutubeAuthorizationUrl(data.authorization_url);
        if (approvalWindow && !approvalWindow.closed && !approvalOpened) {
          approvalWindow.location.href = data.authorization_url;
          approvalOpened = true;
        }
      }
      if (data.status === "completed") {
        setYoutubeBusy(false);
        if (authorization) setYoutubeConnected(true);
        if (data.url) setYoutubeUrl(data.url);
        return data;
      }
      if (data.status === "failed" || data.status === "missing") {
        setYoutubeBusy(false);
        throw new Error(data.error || "YouTube operation failed.");
      }
      await new Promise((resolve) => window.setTimeout(resolve, 1500));
    }
    setYoutubeBusy(false);
    throw new Error("YouTube operation timed out.");
  }
  async function connectYoutube() {
    // Create the tab synchronously from the user's click. Navigating a new tab
    // later from an async polling callback is otherwise blocked as a popup.
    const approvalWindow = window.open("about:blank", "mp4mtv-youtube-approval");
    setYoutubeBusy(true);
    setYoutubeAuthorizationUrl("");
    setYoutubeStatus("Opening Google authorization…");
    try {
      const response = await fetch(`${BRIDGE_URL}/youtube-authorize`, { method: "POST" });
      const data = await readJson<{ job: string }>(response);
      await waitForYoutubeJob(data.job, true, approvalWindow);
      setYoutubeStatus("✓ YouTube connected. Upload permission is stored locally.");
    } catch (error) {
      if (approvalWindow && !approvalWindow.closed) approvalWindow.close();
      setYoutubeBusy(false);
      setYoutubeStatus(error instanceof Error ? error.message : "Could not connect YouTube.");
    }
  }
  async function publishYoutube(metadata?: { title?: string; description?: string }) {
    const uploadTitle = (metadata?.title || youtubeTitle || `${title.trim()} | Official Lyric Music Video`).trim();
    const uploadDescription = metadata?.description ?? youtubeDescription;
    if (!title.trim()) {
      setYoutubeStatus("Load a rendered project first.");
      return;
    }
    if (!youtubeConnected) {
      setYoutubeStatus("YouTube is not connected. Click CONNECT YOUTUBE, approve Google access, then upload again.");
      return;
    }
    if (!hasExistingVideo) {
      setYoutubeStatus(`Finished video not detected. Render or load ${title.trim()}-with-lyrics.mp4 first.`);
      return;
    }
    if (!uploadTitle) {
      setYoutubeStatus("Enter a YouTube title before uploading.");
      return;
    }
    setYoutubeBusy(true);
    setYoutubeUrl("");
    setYoutubeStatus(`Starting ${youtubePrivacy} YouTube upload…`);
    try {
      const response = await fetch(`${BRIDGE_URL}/youtube-upload`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ title: title.trim(), youtube_title: uploadTitle, description: uploadDescription, tags: youtubeTags, playlist: youtubePlaylist.trim(), privacy: youtubePrivacy }),
      });
      const data = await readJson<{ job: string }>(response);
      const result = await waitForYoutubeJob(data.job);
      const thumbnailNote = result.thumbnail_uploaded
        ? " Generated cover art was applied as the custom thumbnail."
        : result.thumbnail_error
          ? ` Video uploaded, but the custom thumbnail was not applied: ${result.thumbnail_error}`
          : " No generated cover art was found for the thumbnail.";
      setYoutubeStatus(`✓ Uploaded to YouTube as ${youtubePrivacy}.${thumbnailNote}`);
      if (result.url) setYoutubeUrl(result.url);
    } catch (error) {
      setYoutubeBusy(false);
      const message = error instanceof Error ? error.message : "YouTube upload failed.";
      if (/invalid_grant|expired or revoked|reconnect youtube/i.test(message)) {
        setYoutubeConnected(false);
        setYoutubeStatus("YouTube authorization expired or was revoked. Click CONNECT YOUTUBE, approve access again, then retry the upload.");
      } else {
        setYoutubeStatus(message);
      }
    }
  }
  async function buildYoutubeMetadata(generateCoverAfter = false) {
    if (!title.trim() || !lyrics.trim()) {
      setYoutubeStatus("Add or extract the song title and lyrics first.");
      return;
    }
    setYoutubeMetadataBusy(true);
    setYoutubeStatus("Building concise YouTube metadata with the LLM…");
    try {
      const response = await fetch(`${BRIDGE_URL}/youtube-metadata`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          title: title.trim(), lyrics, music_style: [genre, mood, voice, `${tempo} BPM`, details].filter(Boolean).join(" · "),
          mv_theme: [storyPremise, storyTreatment, visualBible].filter(Boolean).join("\n\n"),
          target_audience: youtubeTargetAudience, language: lyricLanguage === "auto" ? "Detect from lyrics" : lyricLanguage,
          english_title: englishTitle.trim(), cover_promotion: coverPromotion.trim(),
          lyric_author: lyricAuthor.trim(),
          trend_keywords: youtubeTrendKeywords,
        }),
      });
      const data = await readJson<YoutubeMetadataPackage>(response);
      setYoutubeTitle(data.title);
      setYoutubeDescription([data.description, data.description_cta].filter(Boolean).join("\n\n"));
      setYoutubeTags(data.youtube_tags);
      if (data.english_title) setEnglishTitle(data.english_title);
      if (data.playlist_title) setYoutubePlaylist(data.playlist_title);
      if (data.cover_chinese_text || data.cover_english_text) setCoverPromotion([data.cover_chinese_text, data.cover_english_text].filter(Boolean).join(" · "));
      setMakeCover(true);
      setYoutubeMetadataDetails(data);
      if (generateCoverAfter) {
        setYoutubeStatus("✓ New Suggested Video package ready. Starting bilingual cover generation…");
        await regenerateCoverArt(undefined, undefined, {
          englishTitle: data.english_title,
          promotion: [data.cover_chinese_text, data.cover_english_text].filter(Boolean).join(" · "),
          direction: data.cover_visual_direction,
        });
      } else {
        setYoutubeStatus(`✓ Suggested Video package ready · bilingual cover copy applied · ${data.youtube_tags.length} upload tags · #SUNO included.`);
      }
    } catch (error) {
      setYoutubeStatus(error instanceof Error ? error.message : "Could not build YouTube metadata.");
    } finally {
      setYoutubeMetadataBusy(false);
    }
  }
  async function scanYoutubeCardPlan() {
    if (!youtubeConnected) {
      setYoutubeStatus("Connect YouTube before scanning the channel.");
      return;
    }
    setYoutubeCardBusy(true);
    setYoutubeStatus("Scanning channel videos and building related-card suggestions…");
    try {
      const response = await fetch(`${BRIDGE_URL}/youtube-card-plan`, { method: "POST" });
      const data = await readJson<YoutubeCardPlan>(response);
      setYoutubeCardPlan(data);
      const eligible = data.plans.filter((row) => row.eligible && row.target_id).length;
      setYoutubeStatus(`✓ Card plan ready for ${eligible} of ${data.plans.length} channel videos. Review each row before opening Studio.`);
    } catch (error) {
      setYoutubeStatus(error instanceof Error ? error.message : "Could not scan the YouTube channel.");
    } finally {
      setYoutubeCardBusy(false);
    }
  }
  async function scanYoutubePlaylistPlan() {
    if (!youtubeConnected) {
      setYoutubeStatus("Connect YouTube before scanning playlists.");
      return;
    }
    setYoutubePlaylistBusy(true);
    setYoutubeStatus("Scanning public songs and grouping similar music…");
    try {
      const response = await fetch(`${BRIDGE_URL}/youtube-playlist-plan`, { method: "POST" });
      const data = await readJson<YoutubePlaylistPlan>(response);
      setYoutubePlaylistPlan(data);
      setYoutubePlaylistSelection(data.groups.filter((group) => group.videos.length > 0).map((group) => group.key));
      setYoutubeStatus(`✓ Playlist preview ready · ${data.public_video_count} public videos · nothing changed on YouTube.`);
    } catch (error) {
      setYoutubeStatus(error instanceof Error ? error.message : "Could not build the playlist preview.");
    } finally {
      setYoutubePlaylistBusy(false);
    }
  }
  async function applyYoutubePlaylistPlan() {
    if (!youtubePlaylistPlan || !youtubePlaylistSelection.length) {
      setYoutubeStatus("Select at least one playlist group first.");
      return;
    }
    if (!window.confirm(`Apply ${youtubePlaylistSelection.length} selected playlist groups to the connected YouTube channel? Existing content will not be deleted.`)) return;
    setYoutubePlaylistBusy(true);
    setYoutubeStatus("Creating/reusing selected playlists and adding missing public videos…");
    try {
      const groups = youtubePlaylistPlan.groups
        .filter((group) => youtubePlaylistSelection.includes(group.key) && group.videos.length)
        .map((group) => ({
          title: group.title, description: group.description,
          video_ids: group.videos.map((video) => video.id), privacy: youtubeNewPlaylistPrivacy,
        }));
      const response = await fetch(`${BRIDGE_URL}/youtube-playlist-organize`, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ groups }),
      });
      const data = await readJson<{ results: { title: string; added: number; already_present: number; created: boolean; privacy: string; privacy_updated: boolean; item_count: number }[] }>(response);
      const added = data.results.reduce((total, item) => total + item.added, 0);
      const created = data.results.filter((item) => item.created).length;
      const visibilityChanged = data.results.filter((item) => item.privacy_updated).length;
      const details = data.results.map((item) => `${item.title}: ${item.item_count} videos (${item.privacy})`).join(" · ");
      setYoutubeStatus(`✓ Playlist organization complete · ${created} created · ${visibilityChanged} visibility updated · ${added} memberships added · ${details}`);
    } catch (error) {
      setYoutubeStatus(error instanceof Error ? error.message : "Could not apply the playlist organization.");
    } finally {
      setYoutubePlaylistBusy(false);
    }
  }
  function updateYoutubeCardRow(index: number, patch: Partial<YoutubeCardPlanRow>) {
    setYoutubeCardPlan((current) => current ? {
      ...current,
      plans: current.plans.map((row, rowIndex) => rowIndex === index ? { ...row, ...patch } : row),
    } : current);
  }
  async function pollStatus(renderTitle: string) {
    const timer = window.setInterval(async () => {
      try {
        const res = await fetch(
          `http://127.0.0.1:8788/status?title=${encodeURIComponent(renderTitle)}`,
        );
        const data = await readJson<RenderStatus>(res);
        if (data.status === "rendering")
          setMessage("Rendering your synchronized 1080p lyric video…");
        if (data.status === "completed") {
          window.clearInterval(timer);
          setRendering(false);
          setHasExistingVideo(true);
          const alignment = data.alignment;
          setAlignmentReviewRequired(Boolean(alignment?.review_required));
          const preparedTitle = data.youtube_title_text || `${renderTitle} | Official Lyric Music Video`;
          const preparedDescription = data.youtube_description_text || "";
          setYoutubeTitle(preparedTitle);
          setYoutubeDescription(preparedDescription);
          const alignmentNote = alignment?.review_required
            ? ` · ⚠ LYRIC TIMING NEEDS REVIEW (${alignment.source}; ${alignment.measured_lines || 0}/${alignment.line_count || 0} measured lines${alignment.weak_lines?.length ? `; weak lines: ${alignment.weak_lines.join(", ")}` : ""})`
            : alignment
              ? ` · ✓ LYRIC TIMING VERIFIED (${alignment.source})`
              : " · lyric alignment report unavailable";
          setMessage(
            `✓ COMPLETED — ${data.video} (${(data.size / 1048576).toFixed(1)} MB)${alignmentNote}`,
          );
          if (autoUploadYoutube && youtubeConnected) void publishYoutube({ title: preparedTitle, description: preparedDescription });
        }
        if (data.status === "review_required") {
          window.clearInterval(timer);
          setRendering(false);
          setHasExistingVideo(false);
          setAlignmentReviewRequired(true);
          setStep(4);
          setMessage(`Lyric timing is ready for manual review — ${data.alignment?.measured_lines || 0}/${data.alignment?.line_count || 0} lines measured. Adjust START / END, save, then re-render without Whisper.`);
          void loadSubtitleReview();
        }
        if (data.status === "failed") {
          window.clearInterval(timer);
          setRendering(false);
          setHasExistingVideo(false);
          setMessage(`Render failed for ${renderTitle}. Check batch-output.log for details.`);
        }
      } catch {
        window.clearInterval(timer);
        setRendering(false);
        setMessage("Lost connection to the local renderer.");
      }
    }, 3000);
  }
  async function openFinished() {
    try {
      const response = await fetch("http://127.0.0.1:8788/open-finished");
      const data = await readJson<{ folder: string }>(response);
      setMessage(`Opened ${data.folder}`);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Could not open the finished folder.");
    }
  }
  async function loadSubtitleReview() {
    if (!title.trim()) return;
    setSubtitleReviewBusy(true);
    try {
      const response = await fetch(`${BRIDGE_URL}/subtitle-review?title=${encodeURIComponent(title.trim())}`, { cache: "no-store" });
      const data = await readJson<{ cues: SubtitleCue[]; scene_starts?: number[]; subtitle_file?: string; subtitle_modified?: string }>(response);
      setSubtitleCues(data.cues);
      setSubtitleCuesDirty(false);
      setSubtitleSceneStarts(data.scene_starts || []);
      setSubtitleReviewOpen(true);
      setMessage(`Loaded ${data.cues.length} lyric cues from ${data.subtitle_file || "the active SRT"}${data.subtitle_modified ? ` (${new Date(data.subtitle_modified).toLocaleString()})` : ""}. Adjust seconds, then save and re-render.`);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Could not load subtitle review.");
    } finally {
      setSubtitleReviewBusy(false);
    }
  }
  async function loadSavedLyricsIntoMedia() {
    if (!title.trim()) {
      const text = "No project is selected. Load a project or enter its exact song title first.";
      setSubtitleLoadStatus(text);
      setMessage(text);
      return;
    }
    setSubtitleReviewBusy(true);
    setSubtitleLoadStatus(`Loading saved lyric timing for “${title.trim()}”…`);
    try {
      const response = await fetch(`${BRIDGE_URL}/subtitle-review?title=${encodeURIComponent(title.trim())}`, { cache: "no-store" });
      const data = await readJson<{ cues: SubtitleCue[]; scene_starts?: number[]; subtitle_file?: string; subtitle_modified?: string }>(response);
      setSubtitleCues(data.cues);
      setSubtitleCuesDirty(false);
      setSubtitleSceneStarts(data.scene_starts || []);
      const text = `✓ Loaded ${data.cues.length} lyric cues from ${data.subtitle_file || "the active SRT"}${data.subtitle_modified ? `, saved ${new Date(data.subtitle_modified).toLocaleString()}` : ""}, and mapped them to ${images.length} images.`;
      setSubtitleLoadStatus(text);
      setMessage(text);
    } catch (error) {
      const detail = error instanceof Error ? error.message : "Could not load saved lyric timing.";
      const text = `${detail} Use IMPORT SRT to select the subtitle file manually.`;
      setSubtitleLoadStatus(text);
      setMessage(text);
    } finally {
      setSubtitleReviewBusy(false);
    }
  }
  async function importSubtitleFile(file: File) {
    if (!title.trim()) {
      setMessage("Load or name a project first.");
      return;
    }
    setSubtitleReviewBusy(true);
    setSubtitleLoadStatus(`Importing “${file.name}”…`);
    try {
      const form = new FormData();
      form.append("title", title.trim());
      form.append("subtitle", file);
      const response = await fetch(`${BRIDGE_URL}/import-subtitles`, { method: "POST", body: form });
      const data = await readJson<{ cues: SubtitleCue[]; scene_starts?: number[]; saved: string }>(response);
      setSubtitleCues(data.cues);
      setSubtitleCuesDirty(false);
      setSubtitleSceneStarts(data.scene_starts || []);
      setAlignmentReviewRequired(true);
      const text = `✓ Imported and auto-saved ${data.cues.length} SRT lyric cues. They are now mapped to the image sequence.`;
      setSubtitleLoadStatus(text);
      setMessage(text);
    } catch (error) {
      const text = error instanceof Error ? error.message : "Could not import the SRT file.";
      setSubtitleLoadStatus(text);
      setMessage(text);
    } finally {
      setSubtitleReviewBusy(false);
    }
  }
  function updateSubtitleCue(index: number, field: keyof SubtitleCue, value: string) {
    setSubtitleCuesDirty(true);
    setSubtitleCues((current) => current.map((cue, cueIndex) => cueIndex === index
      ? { ...cue, [field]: field === "text" ? value : Number(value) }
      : cue));
  }
  function deleteSubtitleCue(index: number) {
    setSubtitleCuesDirty(true);
    setSubtitleCues((current) => current.filter((_, cueIndex) => cueIndex !== index));
  }
  function seekReviewAudio(seconds: number, play = false) {
    if (!reviewAudio.current) return;
    reviewAudio.current.currentTime = Math.max(0, seconds);
    setReviewPlayhead(reviewAudio.current.currentTime);
    if (play) void reviewAudio.current.play();
  }
  function captureReviewTime(index: number, field: "start" | "end") {
    const current = Number((reviewAudio.current?.currentTime || 0).toFixed(3));
    setSubtitleCuesDirty(true);
    setSubtitleCues((cues) => cues.map((cue, cueIndex) => {
      if (cueIndex !== index) return cue;
      if (field === "start") return { ...cue, start: current, end: Math.max(cue.end, current + .5) };
      return { ...cue, end: Math.max(current, cue.start + .5) };
    }));
  }
  function lyricsForImage(imageIndex: number) {
    if (!subtitleCues.length || !images.length) return [] as SubtitleCue[];
    const duration = Math.max(...subtitleCues.map((cue) => cue.end), 1);
    const starts = subtitleSceneStarts.length === images.length
      ? subtitleSceneStarts
      : images.map((_, index) => duration * index / images.length);
    const sceneStart = starts[imageIndex] || 0;
    const sceneEnd = imageIndex + 1 < starts.length ? starts[imageIndex + 1] : duration + 1;
    return subtitleCues.filter((cue) => cue.end > sceneStart && cue.start < sceneEnd);
  }
  async function saveSubtitleReview() {
    setSubtitleReviewBusy(true);
    try {
      const response = await fetch(`${BRIDGE_URL}/save-subtitle-review`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ title: title.trim(), cues: subtitleCues }),
      });
      const saved = await readJson<{ version?: string }>(response);
      setSubtitleCuesDirty(false);
      setAlignmentReviewRequired(false);
      const versionName = saved.version?.split(/[\\/]/).pop();
      setMessage(`✓ Reviewed lyric timings saved${versionName ? ` as ${versionName}` : ""}. Click RE-RENDER REVIEWED LYRICS to update the video without Whisper.`);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Could not save reviewed subtitles.");
    } finally {
      setSubtitleReviewBusy(false);
    }
  }
  async function prepareDraftSubtitles() {
    if (!title.trim() || !lyrics.trim() || !audio) {
      setMessage("Choose the song, enter the title and lyrics, then prepare the editable SRT.");
      return;
    }
    setSubtitleReviewBusy(true);
    setMessage("Preparing an editable lyric-timing draft without rendering video…");
    try {
      const form = new FormData();
      form.append("title", title.trim());
      form.append("lyrics", lyrics);
      form.append("audio", audio);
      const response = await fetch(`${BRIDGE_URL}/prepare-draft-subtitles`, { method: "POST", body: form });
      const data = await readJson<{ cues: SubtitleCue[]; duration: number }>(response);
      setSubtitleCues(data.cues);
      setSubtitleCuesDirty(false);
      setSubtitleReviewOpen(true);
      setAlignmentReviewRequired(true);
      setMessage(`✓ Editable SRT prepared (${data.cues.length} cues, ${data.duration.toFixed(1)}s). Play the song and set each START / END, then save.`);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Could not prepare the draft SRT.");
    } finally {
      setSubtitleReviewBusy(false);
    }
  }
  async function rerenderReviewedSubtitles() {
    if (!title.trim()) {
      setMessage("No project is loaded. Open the song folder before re-rendering subtitles.");
      return;
    }
    if (!subtitleCues.length) {
      setMessage("No reviewed lyric cues are loaded. Click LOAD SAVED SRT or import an SRT first.");
      return;
    }
    setSubtitleReviewBusy(true);
    try {
      const response = await fetch(`${BRIDGE_URL}/rerender-reviewed-subtitles`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ title: title.trim(), cues: subtitleCues }),
      });
      if (!response.ok) {
        const detail = await response.json() as ErrorPayload;
        if (detail.proof_required && detail.proof_url && detail.proof_token) {
          setCameraProofUrl(detail.proof_url);
          setCameraProofToken(detail.proof_token);
          setCameraProofApproved(false);
        }
        throw new Error(detail.error || `Re-render request failed (${response.status}).`);
      }
      const result = await readJson<{ cue_count?: number; version?: string }>(response);
      setSubtitleCuesDirty(false);
      setRendering(true);
      setAlignmentReviewRequired(false);
      const versionName = result.version?.split(/[\\/]/).pop();
      setMessage(`Saved and locked ${result.cue_count || subtitleCues.length} cues${versionName ? ` as ${versionName}` : ""}. Re-rendering that exact SRT; Whisper will not run again…`);
      pollStatus(title.trim());
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Could not re-render reviewed subtitles.");
    } finally {
      setSubtitleReviewBusy(false);
    }
  }
  async function render() {
    let renderAudio = audio;
    let renderImages = images;
    if (title.trim() && (!renderAudio || !renderImages.length)) {
      try {
        const response = await fetch(`${BRIDGE_URL}/folder-project?title=${encodeURIComponent(title.trim())}`, { cache: "no-store" });
        if (response.ok) {
          const disk = await readJson<{ audio: string[]; images: string[] }>(response);
          const loadDiskFile = async (name: string) => {
            const asset = await fetch(`${BRIDGE_URL}/asset?title=${encodeURIComponent(title.trim())}&name=${encodeURIComponent(name)}`);
            if (!asset.ok) throw new Error(`Could not recover ${name}.`);
            return new File([await asset.blob()], name, { type: asset.headers.get("Content-Type") || "application/octet-stream" });
          };
          if (!renderAudio && disk.audio[0]) {
            renderAudio = await loadDiskFile(disk.audio[0]);
            setAudio(renderAudio);
          }
          if (!renderImages.length && disk.images.length) {
            const recovered = await Promise.all(disk.images.map(loadDiskFile));
            renderImages = recovered.map((file) => ({ file, url: URL.createObjectURL(file) }));
            setImages(renderImages);
          }
        }
      } catch {
        // The detailed missing-assets message below remains actionable.
      }
    }
    const missing = [
      !title.trim() && "title",
      !lyrics.trim() && "lyrics / visual guide",
      !renderAudio && "finished full song",
      !renderImages.length && "at least one image",
    ].filter(Boolean);
    if (missing.length) {
      setMessage(`Cannot render yet — missing: ${missing.join(", ")}. Generated images are automatically recovered from the song folder.`);
      return;
    }
    setRendering(true);
    setMessage("Checking the mandatory camera-only proof. If the motion recipe changed, the faithful full-duration proof is generated before rendering can begin…");
    try {
      const form = new FormData();
      form.append("title", title);
      form.append("lyrics", lyrics);
      form.append("print_lyrics", String(printLyrics));
      form.append("english_lyrics", englishLyrics);
      form.append("lyric_author", lyricAuthor);
      form.append("style", effect);
      form.append("camera_preset", cameraPreset);
      form.append("genre", genre);
      form.append("mood", mood);
      form.append("style_prompt", prompt);
      form.append("promo_description", promoDescription);
      form.append("preserve_audio", "false");
      form.append("audio", renderAudio!);
      renderImages.forEach((x) => form.append("images", x.file));
      const res = await fetch("http://127.0.0.1:8788/render", {
        method: "POST",
        body: form,
      });
      if (!res.ok) {
        const contentType = res.headers.get("content-type") || "";
        let reason = "";
        if (contentType.includes("application/json")) {
          const detail = (await res.json()) as ErrorPayload;
          reason = detail.error || "";
          if (detail.proof_required && detail.proof_url && detail.proof_token) {
            setCameraProofUrl(detail.proof_url);
            setCameraProofToken(detail.proof_token);
            setCameraProofApproved(false);
          }
        } else reason = await res.text();
        throw new Error(reason || `Render request failed (${res.status}).`);
      }
      setMessage(step === 4
        ? "Render started — analyzing the complete song and automatically boosting it only if it is quiet…"
        : "Render started — analyzing loudness, isolating vocals and running multi-pass Whisper alignment…");
      pollStatus(title.trim());
    } catch (error) {
      setRendering(false);
      setMessage(error instanceof Error ? error.message : "Could not start the render.");
    }
  }
  async function approveCameraProof() {
    try {
      const response = await fetch(`${BRIDGE_URL}/approve-camera-proof`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ title: title.trim(), token: cameraProofToken }),
      });
      await readJson(response);
      setCameraProofApproved(true);
      setMessage("✓ Camera-only proof approved. Full MV rendering is now unlocked for this exact image order and motion plan.");
    } catch (error) {
      setCameraProofApproved(false);
      setMessage(error instanceof Error ? error.message : "Could not approve camera proof.");
    }
  }
  async function loadMotionPlan() {
    if (!title.trim()) {
      setMessage("Choose or save a project before editing camera motion.");
      return;
    }
    setMotionPlanBusy(true);
    try {
      const response = await fetch(`${BRIDGE_URL}/motion-plan?title=${encodeURIComponent(title.trim())}`, { cache: "no-store" });
      const result = await readJson<{ plan: MotionPlan; token: string; approved: boolean }>(response);
      setMotionPlan(result.plan);
      setCameraProofToken(result.token);
      setCameraProofApproved(result.approved);
      setMessage(`Loaded ${result.plan.shots.length} validated camera moves.`);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Could not load the motion plan.");
    } finally {
      setMotionPlanBusy(false);
    }
  }
  function updateMotionShot(index: number, key: keyof MotionShot, value: string | number) {
    setMotionPlan((current) => current ? {
      ...current,
      shots: current.shots.map((shot, shotIndex) => shotIndex === index ? { ...shot, [key]: value } : shot),
    } : current);
    setCameraProofApproved(false);
  }
  async function saveMotionPlan() {
    if (!motionPlan || !title.trim()) return;
    setMotionPlanBusy(true);
    try {
      const response = await fetch(`${BRIDGE_URL}/motion-plan`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ title: title.trim(), plan: motionPlan }),
      });
      const result = await readJson<{ plan: MotionPlan; token: string; message: string }>(response);
      setMotionPlan(result.plan);
      setCameraProofToken(result.token);
      setCameraProofApproved(false);
      setCameraProofUrl("");
      setMessage(`✓ ${result.message} Click MAKE/RECREATE MTV to build the new proof.`);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Could not save the motion plan.");
    } finally {
      setMotionPlanBusy(false);
    }
  }
  async function analyzeAudioDna() {
    const sourceAudio = dnaAudio || audio;
    const hasSavedProjectAudio = folderProjects.some((project) => project.title === title.trim() && project.audio_count > 0);
    if (!sourceAudio && !hasSavedProjectAudio) {
      setAudioDnaMessage("Import a WAV or MP3 file first.");
      return;
    }
    setAudioDnaBusy(true);
    setAudioDnaResult(null);
    setAudioDnaMessage("Analyzing the waveform and selecting representative patterns…");
    try {
      await requireBridge();
      let response: Response;
      if (dnaAudio || (audio && !hasSavedProjectAudio)) {
        const form = new FormData();
        form.append("audio", (dnaAudio || audio) as File);
        form.append("clip_seconds", String(dnaClipSeconds));
        form.append("piece_count", String(dnaPieceCount));
        form.append("reduce_vocals", String(dnaReduceVocals));
        response = await fetch(`${BRIDGE_URL}/analyze-audio-dna`, { method: "POST", body: form });
      } else {
        response = await fetch(`${BRIDGE_URL}/analyze-project-audio-dna`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ title: title.trim(), clip_seconds: dnaClipSeconds, piece_count: dnaPieceCount, reduce_vocals: dnaReduceVocals }),
        });
      }
      const result = await readJson<AudioDnaResult>(response);
      setAudioDnaResult(result);
      setAudioDnaMessage(`✓ Music DNA created and automatically saved: ${result.saved_path}`);
      window.setTimeout(() => document.getElementById("music-dna-pieces")?.scrollIntoView({ behavior: "smooth", block: "center" }), 80);
    } catch (error) {
      setAudioDnaMessage(imageGenerationError(error, "Audio DNA analysis failed."));
    } finally {
      setAudioDnaBusy(false);
    }
  }
  async function loadPreviousAudioDna(sourceOverride = "", silent = false) {
    const sourceName = sourceOverride || dnaAudio?.name || audio?.name || "";
    if (!sourceName) {
      setAudioDnaMessage("Load or choose a song first, then load its saved Music DNA pieces.");
      return;
    }
    if (!silent) {
      setAudioDnaBusy(true);
      setAudioDnaMessage(`Loading saved Music DNA pieces for ${sourceName}…`);
    }
    try {
      const response = await fetch(`${BRIDGE_URL}/audio-dna-latest?source=${encodeURIComponent(sourceName)}`, { cache: "no-store" });
      const result = await readJson<AudioDnaResult>(response);
      setAudioDnaResult(result);
      setAudioDnaMessage(`✓ Loaded ${result.pieces.length} saved playable piece${result.pieces.length === 1 ? "" : "s"}.`);
      if (!silent) window.setTimeout(() => document.getElementById("music-dna-pieces")?.scrollIntoView({ behavior: "smooth", block: "center" }), 80);
    } catch (error) {
      if (!silent) {
        setAudioDnaResult(null);
        setAudioDnaMessage(imageGenerationError(error, "Could not load saved Music DNA pieces."));
      }
    } finally {
      if (!silent) setAudioDnaBusy(false);
    }
  }
  async function deleteAudioDnaPiece(fragment: string) {
    if (!audioDnaResult || audioDnaBusy) return;
    setAudioDnaBusy(true);
    setAudioDnaMessage(`Deleting ${fragment} and rebuilding the Music DNA sample…`);
    try {
      const response = await fetch(`${BRIDGE_URL}/delete-audio-dna-fragment`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ output: audioDnaResult.output, fragment }),
      });
      const data = await readJson<{ deleted: string; result: AudioDnaResult | null }>(response);
      setAudioDnaResult(data.result);
      setAudioDnaMessage(data.result
        ? `✓ Fragment deleted. Music DNA rebuilt with ${data.result.pieces.length} remaining pattern${data.result.pieces.length === 1 ? "" : "s"}.`
        : "✓ Last fragment deleted. The empty Music DNA sample was removed from disk.");
    } catch (error) {
      setAudioDnaMessage(imageGenerationError(error, "Could not delete the Music DNA fragment."));
    } finally {
      setAudioDnaBusy(false);
    }
  }
  async function extractFullLyrics(selectedAudio: File | null = audio) {
    // Lyrics and the project title must come from the complete finished song,
    // never from the short optional Music DNA reference.
    if (!selectedAudio) {
      setAudioDnaMessage("Add the finished full song first. Music DNA is only a short style reference.");
      return;
    }
    const inferredTitle = songTitleFromFilename(selectedAudio.name);
    const songTitle = /^recorded-\d{8}-\d{6}/i.test(selectedAudio.name) && title.trim()
      ? title.trim()
      : inferredTitle;
    setLyricExtractBusy(true);
    setTitle(songTitle);
    setAudioDnaMessage(`Using “${songTitle}” as the title and extracting complete lyrics locally with Whisper…`);
    try {
      await requireBridge();
      const form = new FormData();
      form.append("audio", selectedAudio);
      form.append("language", lyricLanguage);
      form.append("llm_review", String(lyricLlmReview));
      const response = await fetch(`${BRIDGE_URL}/extract-lyrics`, { method: "POST", body: form });
      const result = await readJson<{ lyrics: string; saved_path: string; raw_saved_path?: string; extraction_method?: string; uncertain_lines?: string[]; review_status?: string; review_message?: string }>(response);
      setLyrics(result.lyrics);
      setExtractedLyrics(result.lyrics);
      setExtractedLyricsPath(result.saved_path);
      setUncertainLyricLines(result.uncertain_lines || []);
      const reviewNote = result.review_status === "completed" ? ` LLM proofreading completed${result.uncertain_lines?.length ? `; ${result.uncertain_lines.length} uncertain line(s) need review` : "; no uncertain lines flagged"}.` : ` ${result.review_message || "LLM review was not completed."}`;
      setAudioDnaMessage(`✓ Title set to “${songTitle}”. Lyrics extracted${result.extraction_method ? ` using ${result.extraction_method}` : ""} and automatically saved.${reviewNote} ${result.saved_path}`);
    } catch (error) {
      setAudioDnaMessage(imageGenerationError(error, "Lyric extraction failed."));
    } finally {
      setLyricExtractBusy(false);
    }
  }
  const selectedQuickVisual = visualIdentities.find((identity) => identity.id === visualIdentityId);
  const selectedQuickDna = [...builtInVisualDnaPresets, ...customDnaPresets].find((preset) => preset.dna.seed === visualDNA?.seed);
  const selectedQuickShotDna = posePromptPresets.find((preset) => preset.id === quickShotDnaId);
  useEffect(() => {
    if (!audio?.name) {
      setAudioDnaResult(null);
      return;
    }
    void loadPreviousAudioDna(audio.name, true);
  }, [audio?.name]);
  async function scanFootageLibrary() {
    setFootageBusy(true); setFootageMatches([]); setFootageStatus("Starting scan…");
    try {
      const response = await fetch(`${BRIDGE_URL}/footage-scan`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ folder: footageFolder }) });
      const data = await readJson<{ job: string }>(response); setFootageJob(data.job);
    } catch (error) { setFootageBusy(false); setFootageStatus(error instanceof Error ? error.message : "Could not start footage scan."); }
  }

  useEffect(() => {
    if (!footageJob) return;
    let stopped = false;
    const poll = async () => {
      try {
        const data = await readJson<{ status: string; completed?: number; total?: number; count?: number; library_id?: string; error?: string }>(await fetch(`${BRIDGE_URL}/footage-status?job=${encodeURIComponent(footageJob)}`, { cache: "no-store" }));
        if (stopped) return;
        if (data.status === "completed") { setFootageBusy(false); setFootageCount(data.count || 0); setFootageLibraryId(data.library_id || ""); setFootageStatus(`✓ Indexed ${data.count || 0} clips`); return; }
        if (data.status === "failed" || data.status === "missing") { setFootageBusy(false); setFootageStatus(data.error || "Footage scan failed."); return; }
        setFootageStatus(`Scanning ${data.completed || 0} / ${data.total || "…"} clips…`); window.setTimeout(poll, 1200);
      } catch (error) { if (!stopped) { setFootageBusy(false); setFootageStatus(error instanceof Error ? error.message : "Could not read scan status."); } }
    };
    void poll(); return () => { stopped = true; };
  }, [footageJob]);

  async function autoMatchFootage() {
    setFootageBusy(true); setFootageStatus("Matching lyric mood to non-repeating clips…");
    try {
      const data = await readJson<{ library_id: string; matches: FootageMatch[] }>(await fetch(`${BRIDGE_URL}/footage-match`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ title, lyrics, count: shotCount }) }));
      setFootageLibraryId(data.library_id); setFootageMatches(data.matches); setFootageStatus(`✓ Prepared ${data.matches.length} automatic clip choices`);
    } catch (error) { setFootageStatus(error instanceof Error ? error.message : "Could not match footage."); }
    finally { setFootageBusy(false); }
  }

  async function generateFootageCharacterFrame(match: FootageMatch) {
    if (!footageCharacterFile) { setFootageStatus("Choose a character from the Singleshot folder first."); return; }
    if (!title.trim()) { setFootageStatus("Enter or load the song title first."); return; }
    setFootageFrameBusy(match.number);
    setFootageStatus(`Generating shot ${match.number} with ${characterLibraryBasename(footageCharacterFile)}…`);
    try {
      const characterResponse = await fetch(`${BRIDGE_URL}/character-library-asset?name=${encodeURIComponent(footageCharacterFile)}`, { cache: "no-store" });
      if (!characterResponse.ok) throw new Error("The selected character image could not be loaded.");
      const characterBlob = await characterResponse.blob();
      const form = new FormData();
      form.append("title", title); form.append("library", footageLibraryId); form.append("preview", match.clip.preview);
      form.append("shot", String(match.number)); form.append("lyric", match.lyric); form.append("prompt", footageFramePrompt);
      form.append("model", imageModel === "compare-all" ? "gpt-image-2" : imageModel);
      form.append("character", new File([characterBlob], characterLibraryBasename(footageCharacterFile), { type: characterBlob.type || "image/png" }));
      const data = await readJson<{ name: string; path: string }>(await fetch(`${BRIDGE_URL}/footage-character-frame`, { method: "POST", body: form }));
      const filename = data.name.split("/").pop() || data.name;
      setFootageGeneratedFrames((current) => ({ ...current, [match.number]: `${BRIDGE_URL}/footage-character-output?title=${encodeURIComponent(title)}&name=${encodeURIComponent(filename)}&v=${Date.now()}` }));
      setFootageStatus(`✓ Shot ${match.number} generated and saved: ${data.path}`);
    } catch (error) { setFootageStatus(imageGenerationError(error, `Could not generate shot ${match.number}.`)); }
    finally { setFootageFrameBusy(null); }
  }

  async function renderGreenScreenCharacter(match: FootageMatch) {
    if (!greenScreenClip && !characterMovieAsset) { setFootageStatus("Choose a Character Movie Library asset or upload a green-screen clip first."); return; }
    if (!title.trim()) { setFootageStatus("Enter or load the song title first."); return; }
    setChromaBusy(match.number); setFootageStatus(`Compositing character motion over shot ${match.number}…`);
    try {
      const form = new FormData();
      form.append("title", title); form.append("library", footageLibraryId); form.append("clip_id", match.clip.id);
      form.append("shot", String(match.number)); form.append("start", String(match.range_start)); form.append("duration", String(match.range_duration));
      form.append("position", chromaPosition); form.append("scale", String(chromaScale)); form.append("similarity", "0.22");
      if (characterMovieAsset) form.append("library_asset", characterMovieAsset);
      else if (greenScreenClip) form.append("character_clip", greenScreenClip);
      const data = await readJson<{ name: string; path: string }>(await fetch(`${BRIDGE_URL}/footage-chroma-render`, { method: "POST", body: form }));
      setFootageCompositeVideos((current) => ({ ...current, [match.number]: `${BRIDGE_URL}/footage-composite-output?title=${encodeURIComponent(title)}&name=${encodeURIComponent(data.name)}&v=${Date.now()}` }));
      setFootageStatus(`✓ Character movie composited and saved: ${data.path}`);
    } catch (error) { setFootageStatus(error instanceof Error ? error.message : "Green-screen composition failed."); }
    finally { setChromaBusy(null); }
  }

  async function refreshCharacterMovies(selectAsset = "") {
    try {
      const data = await readJson<{ assets: CharacterMovieAsset[] }>(await fetch(`${BRIDGE_URL}/character-movie-library`, { cache: "no-store" }));
      const assets = data.assets || [];
      setCharacterMovies(assets);
      if (selectAsset) setCharacterMovieAsset(selectAsset);
      const recommended = assets.find((asset) => asset.action.toLowerCase().includes("instrument") || asset.action.toLowerCase().includes("guzheng")) || assets[0];
      if (recommended) setLongMvCharacter((current) => current || recommended.asset);
    } catch (error) { setFootageStatus(error instanceof Error ? error.message : "Could not load Character Movie Library."); }
  }

  async function saveTransparentCharacterMovie() {
    if (!greenScreenClip) { setFootageStatus("Choose a green-screen character clip first."); return; }
    setCharacterMovieBusy(true); setFootageStatus("Removing green background and creating reusable transparent masters…");
    try {
      const form = new FormData();
      form.append("name", characterMovieName); form.append("action", characterMovieAction); form.append("similarity", "0.22"); form.append("character_clip", greenScreenClip);
      const data = await readJson<{ asset: string; folder: string }>(await fetch(`${BRIDGE_URL}/character-movie-create`, { method: "POST", body: form }));
      await refreshCharacterMovies(data.asset); setGreenScreenClip(null);
      setFootageStatus(`✓ Transparent character movie saved for reuse: ${data.folder}`);
    } catch (error) { setFootageStatus(error instanceof Error ? error.message : "Could not create transparent character movie."); }
    finally { setCharacterMovieBusy(false); }
  }

  async function generateOpenrouterCharacterMovie() {
    if (!footageCharacterFile) { setFootageStatus("Choose your character or couple from the Singleshot folder first."); return; }
    if (openrouterVideoModel === "minimax/hailuo-3-max") { setFootageStatus("MiniMax H3 Max cannot use character references. Choose MiniMax H3 or Grok Imagine Video."); return; }
    setOpenrouterVideoBusy(true); setFootageStatus("Submitting character movie to OpenRouter…");
    try {
      const characterResponse = await fetch(`${BRIDGE_URL}/character-library-asset?name=${encodeURIComponent(footageCharacterFile)}`, { cache: "no-store" });
      if (!characterResponse.ok) throw new Error("The selected character reference could not be loaded.");
      const characterBlob = await characterResponse.blob();
      const form = new FormData(); form.append("model", openrouterVideoModel); form.append("prompt", openrouterVideoPrompt); form.append("duration", "5"); form.append("motion_type", openrouterMotionType); form.append("image_mode", openrouterImageMode);
      form.append("character", new File([characterBlob], characterLibraryBasename(footageCharacterFile), { type: characterBlob.type || "image/png" }));
      if (openrouterImageMode === "frame_to_frame") {
        if (!openrouterLastFrameFile) throw new Error("Choose a last-frame image.");
        if (openrouterLastFrameFile === footageCharacterFile) throw new Error("Choose a different last-frame image.");
        const lastResponse = await fetch(`${BRIDGE_URL}/character-library-asset?name=${encodeURIComponent(openrouterLastFrameFile)}`, { cache: "no-store" });
        if (!lastResponse.ok) throw new Error("The selected last-frame image could not be loaded.");
        const lastBlob = await lastResponse.blob();
        form.append("last_frame", new File([lastBlob], characterLibraryBasename(openrouterLastFrameFile), { type: lastBlob.type || "image/png" }));
      }
      const created = await readJson<{ job: string }>(await fetch(`${BRIDGE_URL}/openrouter-character-video`, { method: "POST", body: form }));
      const poll = async (): Promise<void> => {
        const state = await readJson<{ status: string; path?: string; asset?: string; cost?: number; error?: string }>(await fetch(`${BRIDGE_URL}/openrouter-video-status?job=${encodeURIComponent(created.job)}`, { cache: "no-store" }));
        if (state.status === "completed") { setOpenrouterVideoBusy(false); await refreshCharacterMovies(state.asset || ""); setFootageStatus(`✓ Character movie generated, background removed, and saved to the reusable library: ${state.path}${state.cost != null ? ` · cost $${state.cost}` : ""}`); return; }
        if (state.status === "failed" || state.status === "missing") { setOpenrouterVideoBusy(false); setFootageStatus(state.error || "OpenRouter video generation failed."); return; }
        setFootageStatus(`OpenRouter ${state.status}…`); window.setTimeout(() => void poll(), 5000);
      };
      await poll();
    } catch (error) { setOpenrouterVideoBusy(false); setFootageStatus(error instanceof Error ? error.message : "Could not start OpenRouter generation."); }
  }

  function moveLongMvTrack(index: number, direction: number) {
    setLongMvTracks((current) => {
      const target = index + direction;
      if (target < 0 || target >= current.length) return current;
      const next = [...current]; [next[index], next[target]] = [next[target], next[index]]; return next;
    });
  }

  async function refreshLongMvBackgrounds() {
    try {
      const data = await readJson<{ items: Array<{ id: string; name: string; duration: number }> }>(await fetch(`${BRIDGE_URL}/quick-long-mv-backgrounds`, { cache: "no-store" }));
      setLongMvBackgroundVideos(data.items || []);
    } catch (error) { setLongMvStatus(error instanceof Error ? error.message : "Could not load indexed background videos."); }
  }

  async function refreshLongMvProjects() {
    try {
      const data = await readJson<{ projects: Array<{ title: string; safe_title: string; created: string; duration: number; track_count: number; output_exists: boolean }> }>(await fetch(`${BRIDGE_URL}/quick-long-mv-projects`, { cache: "no-store" }));
      setLongMvProjects(data.projects || []);
    } catch (error) { setLongMvStatus(error instanceof Error ? error.message : "Could not load saved Long MV projects."); }
  }

  async function loadLongMvProject(safeTitle = longMvSavedProject) {
    if (!safeTitle) { setLongMvStatus("Choose a saved Long MV project first."); return; }
    try {
      const data = await readJson<{ title: string; safe_title: string; duration: number; chapters: string; output: string; output_exists: boolean; character_asset?: string; background_dna_id?: string; effect?: string; effect_strength?: number; track_cards?: boolean; track_card_duration?: number; youtube: { title: string; description: string; tags: string[]; playlist: string }; tracks: Array<{ name: string; file: string; duration: number; background?: string; english_title?: string }> }>(await fetch(`${BRIDGE_URL}/quick-long-mv-project?title=${encodeURIComponent(safeTitle)}`, { cache: "no-store" }));
      const restoredTracks = await Promise.all(data.tracks.map(async (track) => {
        const response = await fetch(`${BRIDGE_URL}/quick-long-mv-track?title=${encodeURIComponent(data.safe_title)}&file=${encodeURIComponent(track.file)}`, { cache: "no-store" });
        if (!response.ok) throw new Error(`Saved music file is missing: ${track.name}`);
        const blob = await response.blob();
        return new File([blob], track.file, { type: blob.type || "audio/mpeg", lastModified: Date.now() });
      }));
      setLongMvTracks(restoredTracks);
      setLongMvTitle(data.title); setLongMvCharacter(data.character_asset || ""); if (data.background_dna_id) setLongMvBackgroundDna(data.background_dna_id);
      setLongMvEffect(data.effect || "validated-neon-mist"); setLongMvEffectStrength(data.effect_strength ?? 0.24);
      setLongMvTrackCards(data.track_cards ?? true); setLongMvTrackCardDuration(data.track_card_duration ?? 5);
      setLongMvTrackEnglishTitles(data.tracks.map((track) => track.english_title || ""));
      setLongMvPlaylist(data.youtube?.playlist || "中国传统音乐 · 古筝治愈音乐");
      setLongMvResult({ title: data.safe_title, output: data.output, duration: data.duration, chapters: data.chapters, metadata: data.youtube });
      setLongMvStatus(`✓ Loaded ${data.title} · ${restoredTracks.length} music files restored · ${data.output_exists ? "finished video ready" : "finished video missing"}. You can change effects and generate again.`);
    } catch (error) { setLongMvStatus(error instanceof Error ? error.message : "Could not load the Long MV project."); }
  }

  async function uploadLongMv(result = longMvResult) {
    if (!result) { setLongMvStatus("Generate the long MV first."); return; }
    if (!youtubeConnected) { setLongMvStatus("Connect YouTube first, then upload the completed long MV."); return; }
    setYoutubeBusy(true); setLongMvStatus(`Uploading ${longMvPrivacy} to YouTube and adding it to ${longMvPlaylist}…`);
    try {
      const created = await readJson<{ job: string }>(await fetch(`${BRIDGE_URL}/youtube-upload`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ title: result.title, youtube_title: result.metadata.title, description: result.metadata.description, tags: result.metadata.tags, playlist: longMvPlaylist, privacy: longMvPrivacy }),
      }));
      const uploaded = await waitForYoutubeJob(created.job);
      if (uploaded.video_id) setLongMvUploadedVideoId(uploaded.video_id);
      if (uploaded.playlist && uploaded.playlist_added === false) {
        setLongMvStatus(`✓ Video uploaded safely, but YouTube did not update ${longMvPlaylist} after ${uploaded.playlist_attempts || 1} attempt(s). Use RETRY PLAYLIST ONLY—do not upload again. ${uploaded.playlist_error || ""}`);
      } else {
        setLongMvStatus(`✓ Uploaded${uploaded.playlist ? ` and added to ${longMvPlaylist}` : ""}.`);
      }
      if (uploaded.url) setYoutubeUrl(uploaded.url);
    } catch (error) { setYoutubeBusy(false); setLongMvStatus(error instanceof Error ? error.message : "YouTube upload failed."); }
  }

  async function retryLongMvPlaylist() {
    if (!longMvUploadedVideoId) { setLongMvStatus("No uploaded video ID is available. Scan YouTube or upload once before retrying the playlist."); return; }
    setYoutubeBusy(true); setLongMvStatus(`Retrying playlist only for ${longMvUploadedVideoId}… The video will not be uploaded again.`);
    try {
      const data = await readJson<{ results: Array<{ title: string; url: string; added: number; already_present: number }> }>(await fetch(`${BRIDGE_URL}/youtube-playlist-organize`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ groups: [{ title: longMvPlaylist, description: "Chinese traditional instrumental music, guzheng, cinematic landscapes, relaxation and meditation.", privacy: "public", video_ids: [longMvUploadedVideoId] }] }),
      }));
      const result = data.results?.[0];
      setLongMvStatus(result ? `✓ Playlist updated: ${result.title}. ${result.added ? "Video added." : "Video was already present."}` : "Playlist update returned no result.");
    } catch (error) { setLongMvStatus(error instanceof Error ? error.message : "Playlist-only retry failed."); }
    finally { setYoutubeBusy(false); }
  }

  async function generateLongMv() {
    if (longMvTracks.length < 2) { setLongMvStatus("Choose at least two music files."); return; }
    setLongMvBusy(true); setLongMvResult(null); setLongMvStatus("Saving tracks and preparing the long MV…");
    try {
      const activeBackgroundDna = longMvBackgroundDnaPresets.find((preset) => preset.id === longMvBackgroundDna) || longMvBackgroundDnaPresets[0];
      const form = new FormData(); form.append("title", longMvTitle); form.append("character_asset", longMvCharacter); form.append("background_assets", JSON.stringify(longMvBackgroundAssets)); form.append("background_dna_id", activeBackgroundDna.id); form.append("background_dna", activeBackgroundDna.prompt); form.append("character_position", longMvPosition); form.append("character_scale", String(longMvScale)); form.append("effect", longMvEffect); form.append("effect_strength", String(longMvEffectStrength)); form.append("track_cards", String(longMvTrackCards)); form.append("track_card_duration", String(longMvTrackCardDuration)); form.append("track_english_titles", JSON.stringify(longMvTrackEnglishTitles)); form.append("playlist", longMvPlaylist);
      form.append("music_style", "Traditional Chinese instrumental music, guzheng, healing, cinematic and contemplative"); form.append("mv_theme", "A reusable instrument performer across serene Chinese landscapes");
      longMvTracks.forEach((file) => form.append("audio", file, file.name)); longMvBackgrounds.forEach((file) => form.append("background", file, file.name));
      const created = await readJson<{ job: string }>(await fetch(`${BRIDGE_URL}/quick-long-mv`, { method: "POST", body: form }));
      for (let attempt = 0; attempt < 3600; attempt += 1) {
        const state = await readJson<{ status: string; progress?: number; error?: string; title?: string; output?: string; duration?: number; chapters?: string; metadata?: { title: string; description: string; tags: string[]; playlist: string } }>(await fetch(`${BRIDGE_URL}/quick-long-mv-status?job=${encodeURIComponent(created.job)}`, { cache: "no-store" }));
        setLongMvStatus(`${state.status}${state.progress != null ? ` · ${state.progress}%` : ""}`);
        if (state.status === "completed" && state.title && state.output && state.metadata) {
          const result = { title: state.title, output: state.output, duration: state.duration || 0, chapters: state.chapters || "", metadata: state.metadata };
          setLongMvResult(result); setLongMvBusy(false); setLongMvStatus(`✓ Long MV ready: ${state.output}`); return;
        }
        if (state.status === "failed" || state.status === "missing") throw new Error(state.error || "Long MV generation failed.");
        await new Promise((resolve) => window.setTimeout(resolve, 2000));
      }
      throw new Error("Long MV generation timed out.");
    } catch (error) { setLongMvBusy(false); setLongMvStatus(error instanceof Error ? error.message : "Long MV generation failed."); }
  }

  async function loadYoutubeComments(more = false) {
    const url = more ? commentsSource : commentsUrl.trim();
    if (!url) { setCommentsStatus("Paste a YouTube video link first."); return; }
    setCommentsBusy(true); setCommentsStatus("Loading public comments…");
    if (!more) { setCommentsRows([]); setCommentsNext(""); setCommentsSource(""); }
    try {
      const query = new URLSearchParams({ url });
      if (more) query.set("page", commentsNext);
      const data = await readJson<{ video_id: string; comments: typeof commentsRows; next_page_token: string }>(await fetch(`${BRIDGE_URL}/video-learning-comments?${query}`, { cache: "no-store" }));
      setCommentsRows(old => more ? [...old, ...data.comments] : data.comments);
      setCommentsNext(data.next_page_token || ""); setCommentsSource(url);
      setCommentsStatus(`Loaded ${data.comments.length} top-level comments from ${data.video_id}. Replies are not included.`);
    } catch (error) { setCommentsStatus(error instanceof Error ? error.message : "Could not load comments."); }
    finally { setCommentsBusy(false); }
  }

  async function refreshVideoLearningLibrary() {
    try {
      const data = await readJson<{ items: VideoLearningLibraryItem[] }>(await fetch(`${BRIDGE_URL}/video-learning-library`, { cache: "no-store" }));
      setVideoLearningLibrary(data.items || []);
    } catch (error) { setVideoLearningStatus(error instanceof Error ? error.message : "Could not load the video knowledge library."); }
  }

  async function refreshKnowledgeGraph() {
    try {
      const data = await readJson<KnowledgeGraph>(await fetch(`${BRIDGE_URL}/video-knowledge-graph`, { cache: "no-store" }));
      setKnowledgeGraph(data);
      setKnowledgeNodePositions(createKnowledgeLayout(data.nodes));
      if (!selectedKnowledgeNode && data.nodes.length) setSelectedKnowledgeNode(data.nodes[0]);
    } catch (error) { setVideoLearningStatus(error instanceof Error ? error.message : "Could not build the knowledge map."); }
  }

  function knowledgeColumn(type: string) {
    return type === "expression_intent" ? 0 : type === "acting_technique" || type === "interaction_technique" || type === "framing_technique" ? 1 : type === "camera_technique" || type === "color_style_technique" || type === "setting_technique" || type === "audience_technique" || type === "motion_technique" ? 2 : type === "procedure" || type === "prompt_technique" || type === "transition_technique" || type === "continuity_technique" ? 3 : 4;
  }

  function createKnowledgeLayout(nodes: KnowledgeNode[]) {
    const layout: Record<string, { x: number; y: number }> = {};
    const groups = [0, 1, 2, 3, 4].map((column) => nodes.slice(0, 100).filter((node) => knowledgeColumn(node.type) === column));
    groups.forEach((group, column) => group.forEach((node, index) => { layout[node.id] = { x: 100 + column * 350, y: 42 + (index + 0.5) * (810 / Math.max(1, group.length)) }; }));
    return layout;
  }

  function moveKnowledgeNode(event: ReactPointerEvent<SVGSVGElement>) {
    if (!draggedKnowledgeNode || !knowledgeSvgRef.current) return;
    const rect = knowledgeSvgRef.current.getBoundingClientRect();
    const graphWidth = 1600 / knowledgeGraphZoom; const graphHeight = 900 / knowledgeGraphZoom;
    const x = Math.max(18, Math.min(graphWidth - 18, (event.clientX - rect.left) * graphWidth / rect.width));
    const y = Math.max(18, Math.min(graphHeight - 18, (event.clientY - rect.top) * graphHeight / rect.height));
    setKnowledgeNodePositions((current) => ({ ...current, [draggedKnowledgeNode]: { x, y } }));
  }

  async function compileKnowledgeBrief() {
    if (!selectedKnowledgeIds.length) { setVideoLearningStatus("Select one or more knowledge nodes first."); return; }
    try {
      const data = await readJson<{ brief: string }>(await fetch(`${BRIDGE_URL}/video-knowledge-compile`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ node_ids: selectedKnowledgeIds, objective: knowledgeObjective }) }));
      setCompiledKnowledgeBrief(data.brief);
      setAdditionalVisualPrompt((current) => [current.trim(), data.brief].filter(Boolean).join("\n\n"));
      setVideoLearningStatus(`✓ Compiled ${selectedKnowledgeIds.length} learned node(s) into the current generation prompt.`);
    } catch (error) { setVideoLearningStatus(error instanceof Error ? error.message : "Could not compile the selected knowledge."); }
  }

  async function loadVideoLearningItem(id: string) {
    if (!id) return;
    try {
      const data = await readJson<VideoLearningRecord>(await fetch(`${BRIDGE_URL}/video-learning-item?id=${encodeURIComponent(id)}`, { cache: "no-store" }));
      setVideoLearningRecord(data); setVideoLearningStatus(`Loaded ${data.title} · ${data.frame_count} learned frames.`);
    } catch (error) { setVideoLearningStatus(error instanceof Error ? error.message : "Could not load the learned video."); }
  }

  async function searchVideoLearning() {
    try {
      const data = await readJson<{ results: VideoLearningLibraryItem[] }>(await fetch(`${BRIDGE_URL}/video-learning-search`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ query: videoLearningQuery }) }));
      setVideoLearningLibrary(data.results || []);
      setVideoLearningStatus(`${data.results?.length || 0} matching learned video(s).`);
    } catch (error) { setVideoLearningStatus(error instanceof Error ? error.message : "Video knowledge search failed."); }
  }

  async function learnReferenceVideo() {
    if (!videoLearningFile) { setVideoLearningStatus("Choose a reference video first."); return; }
    setVideoLearningBusy(true); setVideoLearningRecord(null); setVideoLearningStatus("Uploading reference video…");
    try {
      const form = new FormData(); form.append("video", videoLearningFile, videoLearningFile.name); form.append("title", videoLearningTitle || videoLearningFile.name.replace(/\.[^.]+$/, "")); form.append("frame_count", String(videoLearningFrameCount)); form.append("analysis_mode", videoLearningMode);
      let created: { job: string };
      if (videoLearningFile.size > 48 * 1024 * 1024) {
        const initialized = await readJson<{ upload_id: string }>(await fetch(`${BRIDGE_URL}/video-learning-upload-init`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ filename: videoLearningFile.name, title: videoLearningTitle || videoLearningFile.name.replace(/\.[^.]+$/, ""), frame_count: videoLearningFrameCount, analysis_mode: videoLearningMode, total_size: videoLearningFile.size }) }));
        const chunkSize = 8 * 1024 * 1024; const totalChunks = Math.ceil(videoLearningFile.size / chunkSize);
        for (let index = 0; index < totalChunks; index += 1) {
          const chunk = videoLearningFile.slice(index * chunkSize, Math.min(videoLearningFile.size, (index + 1) * chunkSize));
          await readJson(await fetch(`${BRIDGE_URL}/video-learning-upload-chunk?id=${encodeURIComponent(initialized.upload_id)}&index=${index}`, { method: "POST", headers: { "Content-Type": "application/octet-stream" }, body: chunk }));
          setVideoLearningStatus(`Uploading reference video in safe chunks… ${index + 1}/${totalChunks} · ${Math.round((index + 1) / totalChunks * 100)}%`);
        }
        created = await readJson<{ job: string }>(await fetch(`${BRIDGE_URL}/video-learning-upload-complete`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ upload_id: initialized.upload_id }) }));
      } else {
        created = await readJson<{ job: string }>(await fetch(`${BRIDGE_URL}/video-learning-start`, { method: "POST", body: form }));
      }
      for (let attempt = 0; attempt < 900; attempt += 1) {
        const state = await readJson<{ status: string; progress?: number; message?: string; error?: string; result?: VideoLearningRecord }>(await fetch(`${BRIDGE_URL}/video-learning-status?job=${encodeURIComponent(created.job)}`, { cache: "no-store" }));
        setVideoLearningStatus(`${state.message || state.status}${state.progress != null ? ` · ${state.progress}%` : ""}`);
        if (state.status === "completed" && state.result) { setVideoLearningRecord(state.result); setVideoLearningBusy(false); await refreshVideoLearningLibrary(); return; }
        if (state.status === "failed" || state.status === "missing") throw new Error(state.error || "Video learning failed.");
        await delay(1500);
      }
      throw new Error("Video learning timed out.");
    } catch (error) { setVideoLearningBusy(false); setVideoLearningStatus(error instanceof Error ? error.message : "Video learning failed."); }
  }

  function applyLearnedVideoToDna() {
    if (!videoLearningRecord) return;
    const learned = videoLearningRecord.knowledge;
    const guard = "REFERENCE-LEARNING RULE: borrow only general cinematic grammar. Do not copy faces, recognizable people, exact costumes, logos, readable text, copyrighted characters, or an exact source frame composition.";
    const promptBlock = [guard, `Learned visual grammar from ${videoLearningRecord.title}: ${learned.style_dna}`, learned.cast_count_rules && `Cast lock: ${learned.cast_count_rules}`, learned.facial_expression_language && `Expression and eye-line language: ${learned.facial_expression_language}`, learned.relationship_arc && `Relationship arc: ${learned.relationship_arc}`, learned.interaction_language && `Interaction cue-response language: ${learned.interaction_language}`, learned.dramatic_subtext && `Dramatic subtext: ${learned.dramatic_subtext}`, learned.acting_skills_reference && `Screen-acting direction: ${learned.acting_skills_reference}`, learned.pose_motion_language && `Pose and motion language: ${learned.pose_motion_language}`, learned.choreography_structure && `Choreography: ${learned.choreography_structure}`, learned.formations_spacing && `Formations and spacing: ${learned.formations_spacing}`, `Blocking and actions: ${learned.composition_blocking}. ${learned.actions.join("; ")}`, learned.camera_movement && `Camera movement: ${learned.camera_movement}`, learned.transition_grammar && `Transitions: ${learned.transition_grammar}`, learned.continuity_rules && `Continuity: ${learned.continuity_rules}`, learned.physics_quality_rules && `Physical-quality guard: ${learned.physics_quality_rules}`, `Reusable motifs: ${learned.symbols_motifs.join("; ")}`, `Avoid: ${learned.avoid_copying.join("; ")}`].filter(Boolean).join("\n");
    setVisualDNA({ seed: `VIDEO-LEARNED-${Date.now().toString(36).toUpperCase()}`, paletteProgression: learned.palette_lighting, cameraLens: learned.camera_lens, worldDesign: learned.locations_world, editingComposition: learned.editing_rhythm, imageTexture: learned.style_dna, locked: true });
    setAdditionalVisualPrompt((current) => [current.trim(), promptBlock].filter(Boolean).join("\n\n"));
    setVideoLearningStatus("✓ Applied learned camera, palette, blocking, rhythm and motifs to the current project DNA. Character identity was not copied.");
  }

  return (
    <main>
      <header className="topbar">
        <a className="brand" href="#">
          <span className="mark">
            <i />
            <i />
            <i />
            <i />
          </span>
          MP4<span>MTV</span>
        </a>
        <div className="pipeline">
          <b className={step >= 1 ? "on" : ""}>01 CREATE</b>
          <i />
          <b className={step >= 2 ? "on" : ""}>02 ASSETS</b>
          <i />
          <b className={step >= 3 ? "on" : ""}>03 RENDER</b>
        </div>
        <a
          className="github"
          href="https://github.com/fengdi2015/MP4toMTV"
          target="_blank"
        >
          OPEN SOURCE ↗
        </a>
      </header>
      <section className="hero">
        <p>AI LYRIC VIDEO WORKSHOP</p>
        <h1>
          From first line
          <br />
          to <em>final frame.</em>
        </h1>
        <div className="hero-note">
          <span>LOCAL-FIRST WORKFLOW</span>
          <p>
            Create the song brief, bring the music back, and turn it into a
            synchronized 1080p lyric video.
          </p>
          <div className="save-row">
            <b>
              {title.trim()
                ? savedAt
                  ? "✓ AUTO-SAVED"
                  : "SAVING…"
                : "ADD A TITLE TO AUTO-SAVE"}
            </b>
            {projects.length > 0 && (
              <select
                value=""
                onChange={(e) => {
                  const p = projects.find((x) => x.id === e.target.value);
                  if (p) loadProject(p);
                }}
              >
                <option value="">OPEN SAVED PROJECT…</option>
                {projects.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.title}
                  </option>
                ))}
              </select>
            )}
            {folderProjects.length > 0 && (
              <select value="" aria-label="Past song folders" onChange={(event) => void loadFolderProject(event.target.value)}>
                <option value="">PAST SONG FOLDERS ({folderProjects.length})…</option>
                {folderProjects.map((project) => (
                  <option key={project.title} value={project.title}>
                    {project.title} · {project.image_count} images{project.audio_count ? " · audio" : ""}
                  </option>
                ))}
              </select>
            )}
          </div>
        </div>
      </section>
      <nav className="tabs">
        <button className={step === 6 ? "active" : ""} onClick={() => { setStep(6); if (!characterMovies.length) void refreshCharacterMovies(); void refreshLongMvBackgrounds(); void refreshLongMvProjects(); }}><span>♫</span> Long MV</button>
        <button className={step === 7 ? "active" : ""} onClick={() => { setStep(7); void refreshVideoLearningLibrary(); void refreshKnowledgeGraph(); }}><span>◉</span> Video Learning</button>
        <button className={step === 5 ? "active" : ""} onClick={() => setStep(5)}><span>🎬</span> Footage MV</button>
        <button
          className={step === 4 ? "active" : ""}
          onClick={() => setStep(4)}
        >
          <span>⚡</span> Quick MV
        </button>
        <button
          className={step === 1 ? "active" : ""}
          onClick={() => setStep(1)}
        >
          <span>01</span> Write song
        </button>
        <button
          className={step === 2 ? "active" : ""}
          onClick={() => setStep(2)}
        >
          <span>02</span> Advanced media
        </button>
        <button
          className={step === 2 && !!audioDnaResult ? "active" : ""}
          onClick={() => {
            setStep(2);
            window.setTimeout(() => {
              const target = document.getElementById(audioDnaResult ? "music-dna-pieces" : "music-dna-sampler");
              target?.scrollIntoView({ behavior: "smooth", block: "start" });
            }, 120);
          }}
        >
          <span>♫</span> Music DNA{audioDnaResult ? ` · ${audioDnaResult.pieces.length}` : ""}
        </button>
        <button
          className={step === 3 ? "active" : ""}
          onClick={() => setStep(3)}
        >
          <span>03</span> Make MTV
        </button>
      </nav>
      <div className="project-tools">
        <button onClick={openFolder}>OPEN SONG FOLDER ↗</button>
        <button onClick={openFinished}>OPEN FINISHED VIDEOS ↗</button>
        <button
          type="button"
          disabled={!title.trim() || subtitleReviewBusy}
          onClick={() => {
            setStep(3);
            window.setTimeout(() => {
              void loadSubtitleReview();
              window.setTimeout(() => document.getElementById("srt-timing-editor")?.scrollIntoView({ behavior: "smooth", block: "start" }), 180);
            }, 120);
          }}
        >
          {subtitleReviewBusy ? "LOADING SRT…" : "EDIT SRT TIMING"}
        </button>
        <button className="recreate" disabled={rendering} onClick={render}>
          {rendering ? "RECREATING…" : "RECREATE MTV ↻"}
        </button>
      </div>
      {activeRenders.length > 0 && (
        <div className="project-status" role="status" aria-live="polite">
          {activeRenders.map((job) => (
            <div key={job.title}><b>RE-RENDERING {job.title}…</b> Output written: {(job.size / 1048576).toFixed(1)} MB. You may continue using other projects while it finishes.</div>
          ))}
        </div>
      )}
      {message && step !== 3 && <div className="project-status">{message}</div>}
      {step === 7 && (
        <section className="quick-mv-page">
          <div className="quick-mv-head">
            <div><span>VIDEO LEARNING · LOCAL KNOWLEDGE LIBRARY</span><h2>Learn reusable direction and tutorial knowledge from video.</h2><p>For tutorials, audio is transcribed first. Vision is added only where demonstrations, interfaces, diagrams or silent actions carry knowledge the transcript cannot explain.</p></div>
            <b>TRANSCRIPT · TIMECODES · VISUAL EVIDENCE · SEARCH</b>
          </div>
          <section style={{ margin: "16px 0", border: "2px solid #111", padding: 14 }}>
            <h3>YOUTUBE COMMENTS · 留言參考</h3>
            <p>Paste a video link to read public top-level comments. Uses your connected YouTube account and API quota; comments are not automatically added to the knowledge graph.</p>
            <div className="long-project-bar"><input aria-label="YouTube video URL" value={commentsUrl} onChange={event => setCommentsUrl(event.target.value)} placeholder="https://www.youtube.com/watch?v=…" /><button type="button" disabled={commentsBusy} onClick={() => void loadYoutubeComments(false)}>GET COMMENTS</button></div>
            <p role="status">{commentsStatus}</p>
            {commentsRows.length > 0 && <div style={{ maxHeight: 350, overflowY: "auto" }}>{commentsRows.map(row => <article key={row.id} style={{ borderTop: "1px solid #aaa", padding: "8px 0", whiteSpace: "pre-wrap" }}><b>{row.author}</b> · {row.published_at.slice(0, 10)} · ♥ {row.likes} · {row.reply_count} replies<div>{row.text}</div></article>)}</div>}
            {commentsNext && <button type="button" disabled={commentsBusy} onClick={() => void loadYoutubeComments(true)}>LOAD MORE</button>}
          </section>
          <input ref={videoLearningInput} type="file" accept="video/*,.mp4,.mov,.mkv,.webm" hidden onChange={(event) => { const file = event.target.files?.[0] || null; setVideoLearningFile(file); if (file && !videoLearningTitle) setVideoLearningTitle(file.name.replace(/\.[^.]+$/, "")); }} />
          <div className="quick-mv-grid">
            <label className="quick-wide">REFERENCE VIDEO
              <button type="button" onClick={() => videoLearningInput.current?.click()}>{videoLearningFile ? `✓ ${videoLearningFile.name} · CLICK TO REPLACE` : "CHOOSE VIDEO FILE…"}</button>
              <small>Use video you own or are authorized to analyze. The learner stores frames and derived visual grammar locally.</small>
            </label>
            <label>KNOWLEDGE TITLE<input value={videoLearningTitle} onChange={(event) => setVideoLearningTitle(event.target.value)} placeholder="Example: Taiwan rain cinema" /></label>
            <label>ANALYSIS MODE<select value={videoLearningMode} onChange={(event) => setVideoLearningMode(event.target.value)}><option value="auto">Auto detect</option><option value="tutorial">Tutorial / knowledge</option><option value="dance">Dance / choreography</option><option value="performance">Performance / acting</option><option value="narrative">Narrative cinema</option></select></label>
            <label>REPRESENTATIVE FRAMES<select value={videoLearningFrameCount} onChange={(event) => setVideoLearningFrameCount(Number(event.target.value))}><option value={8}>8 · quick</option><option value={18}>18 · recommended</option><option value={24}>24 · detailed</option><option value={36}>36 · facial + dance detail</option></select></label>
            <div className="quick-wide"><button type="button" disabled={videoLearningBusy || !videoLearningFile} onClick={() => void learnReferenceVideo()}>{videoLearningBusy ? "LEARNING VIDEO…" : "LEARN VISUAL LANGUAGE"}</button><small style={{ display: "block", marginTop: 8 }}>{videoLearningStatus}</small></div>
          </div>
          <div className="long-project-bar">
            <select value="" onChange={(event) => void loadVideoLearningItem(event.target.value)}><option value="">OPEN LEARNED VIDEO…</option>{videoLearningLibrary.map((item) => <option key={item.id} value={item.id}>{item.title} · {item.frame_count} frames · {item.duration.toFixed(0)}s</option>)}</select>
            <input value={videoLearningQuery} onChange={(event) => setVideoLearningQuery(event.target.value)} placeholder="Search: intimate rain shelter, low-angle battle, warm café…" />
            <button type="button" onClick={() => void searchVideoLearning()}>SEARCH KNOWLEDGE</button>
            <button type="button" onClick={() => void refreshVideoLearningLibrary()}>SHOW ALL</button>
          </div>
          <section style={knowledgeGraphFullscreen ? { position: "fixed", inset: 0, zIndex: 9999, background: "#f5f2e9", padding: 14, overflow: "auto" } : { marginTop: 18, border: "2px solid #111", background: "#f5f2e9", padding: 14 }}>
            <div className="quick-mv-head"><div><span>LYRIC EXPRESSION KNOWLEDGE GRAPH</span><h2>Meaning → expressive technique → prompt direction.</h2><p>Start from what the lyric must communicate, choose acting, framing, camera, color, setting, audience and interaction techniques, then verify them through supporting evidence.</p></div><b>{knowledgeGraph.counts.nodes} NODES · {knowledgeGraph.counts.edges} EDGES</b></div>
            <div className="long-project-bar">
              <input value={knowledgeGraphQuery} onChange={(event) => setKnowledgeGraphQuery(event.target.value)} placeholder="Search meaning or technique: longing, intimacy, eye contact, camera…" />
              <select value={knowledgeGraphType} onChange={(event) => setKnowledgeGraphType(event.target.value)}><option value="all">ALL NODE TYPES</option>{Array.from(new Set(knowledgeGraph.nodes.map((node) => node.type))).sort().map((type) => <option key={type} value={type}>{type.replaceAll("_", " ").toUpperCase()}</option>)}</select>
              <button type="button" onClick={() => void refreshKnowledgeGraph()}>REFRESH MAP</button>
              <button type="button" onClick={() => setKnowledgeNodePositions(createKnowledgeLayout(knowledgeGraph.nodes))}>RESET LAYOUT</button>
              <button type="button" onClick={() => setKnowledgeGraphZoom((value) => Math.max(.65, Number((value - .15).toFixed(2))))}>− ZOOM</button>
              <button type="button" onClick={() => setKnowledgeGraphZoom(1)}>FIT 100%</button>
              <button type="button" onClick={() => setKnowledgeGraphZoom((value) => Math.min(1.8, Number((value + .15).toFixed(2))))}>+ ZOOM</button>
              <button type="button" onClick={() => setKnowledgeGraphFullscreen((value) => !value)}>{knowledgeGraphFullscreen ? "EXIT FULL SCREEN" : "OPEN FULL SCREEN"}</button>
            </div>
            {(() => {
              const query = knowledgeGraphQuery.trim().toLowerCase();
              const visible = knowledgeGraph.nodes.filter((node) => (knowledgeGraphType === "all" || node.type === knowledgeGraphType) && (!query || `${node.label} ${node.summary}`.toLowerCase().includes(query))).slice(0, 80);
              const positions = new Map<string, { x: number; y: number }>(visible.map((node) => [node.id, knowledgeNodePositions[node.id] || { x: 530, y: 320 }]));
              const color: Record<string, string> = { expression_intent: "#f4b942", acting_technique: "#ff9eb5", interaction_technique: "#ff9eb5", framing_technique: "#ffc7d5", camera_technique: "#9dd9ff", color_style_technique: "#c9b4ff", setting_technique: "#b6e388", audience_technique: "#b6e388", motion_technique: "#9de2c0", procedure: "#d9ff73", prompt_technique: "#d9ff73", transition_technique: "#7fd5ee", continuity_technique: "#7fd5ee", warning: "#ff8a74", evidence: "#fff" };
              return <div style={{ display: "grid", gridTemplateColumns: knowledgeGraphFullscreen ? "minmax(0, 4fr) minmax(300px, 1fr)" : "minmax(0, 2fr) minmax(280px, 1fr)", gap: 14, marginTop: 12 }}>
                <div style={{ overflow: "auto", border: "2px solid #111", background: "#17202b", height: knowledgeGraphFullscreen ? "calc(100vh - 205px)" : 650 }}><svg ref={knowledgeSvgRef} viewBox={`0 0 ${1600 / knowledgeGraphZoom} ${900 / knowledgeGraphZoom}`} onWheel={(event) => { event.preventDefault(); setKnowledgeGraphZoom((value) => Math.max(.65, Math.min(1.8, Number((value + (event.deltaY < 0 ? .1 : -.1)).toFixed(2))))); }} onPointerMove={moveKnowledgeNode} onPointerUp={() => setDraggedKnowledgeNode(null)} onPointerCancel={() => setDraggedKnowledgeNode(null)} onPointerLeave={() => setDraggedKnowledgeNode(null)} style={{ display: "block", width: "100%", height: "100%", minWidth: 760, minHeight: 600, touchAction: "none", userSelect: "none" }}>
                  <defs><marker id="knowledge-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse"><path d="M 0 0 L 10 5 L 0 10 z" fill="#8291a6" /></marker></defs>
                  {knowledgeGraph.edges.map((edge, index) => { const from = positions.get(edge.source); const to = positions.get(edge.target); return from && to ? <g key={`${edge.source}-${edge.target}-${index}`}><line x1={from.x} y1={from.y} x2={to.x} y2={to.y} stroke="#8291a6" strokeWidth="1" opacity=".55" markerEnd="url(#knowledge-arrow)" /><text x={(from.x + to.x) / 2} y={(from.y + to.y) / 2 - 3} fill="#aebbd0" fontSize="6.5" textAnchor="middle">{edge.relation}</text></g> : null; })}
                  {visible.map((node) => { const point = positions.get(node.id)!; const selected = selectedKnowledgeIds.includes(node.id); return <g key={node.id} onClick={() => setSelectedKnowledgeNode(node)} onPointerDown={(event) => { event.currentTarget.setPointerCapture(event.pointerId); setDraggedKnowledgeNode(node.id); setSelectedKnowledgeNode(node); }} style={{ cursor: draggedKnowledgeNode === node.id ? "grabbing" : "grab" }}><circle cx={point.x} cy={point.y} r={selected ? 18 : 14} fill={color[node.type] || "#d7dde8"} stroke={selected ? "#d9ff73" : "#0b0d10"} strokeWidth={selected ? 4 : 2} /><text x={point.x} y={point.y + 25} fill="#fff" fontSize="8" fontWeight="700" textAnchor="middle">{node.label.length > 28 ? `${node.label.slice(0, 27)}…` : node.label}</text><text x={point.x} y={point.y + 36} fill="#9fb0c6" fontSize="6.5" textAnchor="middle">{node.type.replaceAll("_", " ")}</text></g>; })}
                </svg></div>
                <aside style={{ border: "2px solid #111", background: "#fff", padding: 14 }}>
                  {selectedKnowledgeNode ? <><span>{selectedKnowledgeNode.type.replaceAll("_", " ").toUpperCase()}</span><h3>{selectedKnowledgeNode.label}</h3><p style={{ whiteSpace: "pre-wrap" }}>{selectedKnowledgeNode.summary}</p>{selectedKnowledgeNode.timestamp != null && <p><b>Timestamp:</b> {selectedKnowledgeNode.timestamp.toFixed(1)}s</p>}{selectedKnowledgeNode.asset && selectedKnowledgeNode.source_id && <img src={`${BRIDGE_URL}/video-learning-asset?id=${encodeURIComponent(selectedKnowledgeNode.source_id)}&name=${encodeURIComponent(selectedKnowledgeNode.asset)}`} alt={selectedKnowledgeNode.label} style={{ width: "100%", border: "2px solid #111" }} />}<button type="button" onClick={() => setSelectedKnowledgeIds((current) => current.includes(selectedKnowledgeNode.id) ? current.filter((id) => id !== selectedKnowledgeNode.id) : [...current, selectedKnowledgeNode.id])}>{selectedKnowledgeIds.includes(selectedKnowledgeNode.id) ? "REMOVE FROM SHOT PACKAGE" : "ADD TO SHOT PACKAGE"}</button></> : <p>Select a node to inspect it.</p>}
                </aside>
              </div>;
            })()}
            <div className="quick-mv-grid" style={{ marginTop: 14 }}>
              <label className="quick-wide">SHOT OBJECTIVE<input value={knowledgeObjective} onChange={(event) => setKnowledgeObjective(event.target.value)} placeholder="Example: Show restrained attraction through delayed eye contact without melodrama." /></label>
              <label className="quick-wide">SELECTED KNOWLEDGE NODES<textarea readOnly value={selectedKnowledgeIds.join("\n")} /></label>
              <div className="quick-wide"><button type="button" disabled={!selectedKnowledgeIds.length} onClick={() => void compileKnowledgeBrief()}>COMPILE + APPLY TO CURRENT SHOT PROMPT</button></div>
              {compiledKnowledgeBrief && <label className="quick-wide">COMPILED SHOT LEARNING PACKAGE<textarea style={{ minHeight: 360 }} readOnly value={compiledKnowledgeBrief} /></label>}
            </div>
          </section>
          {videoLearningRecord && (
            <div style={{ marginTop: 18 }}>
              <div className="quick-mv-head"><div><span>LEARNED KNOWLEDGE</span><h2>{videoLearningRecord.title}</h2><p>{videoLearningRecord.knowledge.summary}</p></div><button type="button" onClick={applyLearnedVideoToDna}>APPLY TO CURRENT MV DNA</button></div>
              {videoLearningRecord.transcript && <div className="project-status"><b>{videoLearningRecord.transcript.sufficient ? "TRANSCRIPT SUFFICIENT" : "TRANSCRIPT + VISUAL EVIDENCE"}</b> · {videoLearningRecord.transcript.message}{videoLearningRecord.transcript.coverage != null ? ` · ${(videoLearningRecord.transcript.coverage * 100).toFixed(0)}% speaking coverage` : ""}</div>}
              <div className="quick-mv-grid">
                {videoLearningRecord.knowledge.transcript_summary && <label className="quick-wide">TUTORIAL KNOWLEDGE SUMMARY<textarea readOnly value={videoLearningRecord.knowledge.transcript_summary} /></label>}
                {videoLearningRecord.knowledge.tutorial_procedures?.length ? <label className="quick-wide">ACTIONABLE PROCEDURES<textarea readOnly value={videoLearningRecord.knowledge.tutorial_procedures.join("\n")} /></label> : null}
                {videoLearningRecord.knowledge.tutorial_key_terms?.length ? <label>KEY TERMS<textarea readOnly value={videoLearningRecord.knowledge.tutorial_key_terms.join("\n")} /></label> : null}
                {videoLearningRecord.knowledge.tutorial_warnings?.length ? <label>WARNINGS + LIMITATIONS<textarea readOnly value={videoLearningRecord.knowledge.tutorial_warnings.join("\n")} /></label> : null}
                {videoLearningRecord.knowledge.tutorial_visual_evidence?.length ? <label className="quick-wide">VISUAL EVIDENCE USED<textarea readOnly value={videoLearningRecord.knowledge.tutorial_visual_evidence.join("\n")} /></label> : null}
                {videoLearningRecord.knowledge.tutorial_chapters?.length ? <label className="quick-wide">TIMECODED TUTORIAL CHAPTERS<textarea style={{ minHeight: 300 }} readOnly value={videoLearningRecord.knowledge.tutorial_chapters.map((chapter) => `${chapter.start.toFixed(1)}–${chapter.end.toFixed(1)}s · ${chapter.title}\n${chapter.spoken_knowledge}\nVisual evidence: ${chapter.visual_evidence}\nSteps: ${chapter.actionable_steps.join(" → ")}`).join("\n\n")} /></label> : null}
                {videoLearningRecord.transcript?.text && <label className="quick-wide">SEARCHABLE RAW TRANSCRIPT<textarea style={{ minHeight: 300 }} readOnly value={videoLearningRecord.transcript.text} /></label>}
                <label>STYLE DNA<textarea readOnly value={videoLearningRecord.knowledge.style_dna} /></label>
                <label>COLOR + LIGHT<textarea readOnly value={videoLearningRecord.knowledge.palette_lighting} /></label>
                <label>CAMERA + LENS<textarea readOnly value={videoLearningRecord.knowledge.camera_lens} /></label>
                <label>BLOCKING + COMPOSITION<textarea readOnly value={videoLearningRecord.knowledge.composition_blocking} /></label>
                <label>EDITING RHYTHM<textarea readOnly value={videoLearningRecord.knowledge.editing_rhythm} /></label>
                <label>LOCATIONS + WORLD<textarea readOnly value={videoLearningRecord.knowledge.locations_world} /></label>
                {videoLearningRecord.knowledge.cast_count_rules && <label>CAST + IDENTITY LOCK<textarea readOnly value={videoLearningRecord.knowledge.cast_count_rules} /></label>}
                {videoLearningRecord.knowledge.facial_expression_language && <label>FACIAL EXPRESSION + EYE LINE<textarea readOnly value={videoLearningRecord.knowledge.facial_expression_language} /></label>}
                {videoLearningRecord.knowledge.relationship_arc && <label>RELATIONSHIP ARC<textarea readOnly value={videoLearningRecord.knowledge.relationship_arc} /></label>}
                {videoLearningRecord.knowledge.interaction_language && <label>INTERACTION · CUE / RESPONSE<textarea readOnly value={videoLearningRecord.knowledge.interaction_language} /></label>}
                {videoLearningRecord.knowledge.dramatic_subtext && <label>DRAMATIC SUBTEXT<textarea readOnly value={videoLearningRecord.knowledge.dramatic_subtext} /></label>}
                {videoLearningRecord.knowledge.acting_skills_reference && <label>SCREEN-ACTING DIRECTION<textarea readOnly value={videoLearningRecord.knowledge.acting_skills_reference} /></label>}
                {videoLearningRecord.knowledge.pose_motion_language && <label>POSE + MOTION LANGUAGE<textarea readOnly value={videoLearningRecord.knowledge.pose_motion_language} /></label>}
                {videoLearningRecord.knowledge.choreography_structure && <label>CHOREOGRAPHY STRUCTURE<textarea readOnly value={videoLearningRecord.knowledge.choreography_structure} /></label>}
                {videoLearningRecord.knowledge.formations_spacing && <label>FORMATIONS + SPACING<textarea readOnly value={videoLearningRecord.knowledge.formations_spacing} /></label>}
                {videoLearningRecord.knowledge.camera_movement && <label>CAMERA MOVEMENT<textarea readOnly value={videoLearningRecord.knowledge.camera_movement} /></label>}
                {videoLearningRecord.knowledge.transition_grammar && <label>TRANSITION GRAMMAR<textarea readOnly value={videoLearningRecord.knowledge.transition_grammar} /></label>}
                {videoLearningRecord.knowledge.continuity_rules && <label>SCENE CONTINUITY<textarea readOnly value={videoLearningRecord.knowledge.continuity_rules} /></label>}
                {videoLearningRecord.knowledge.physics_quality_rules && <label>ANATOMY + PHYSICS GUARD<textarea readOnly value={videoLearningRecord.knowledge.physics_quality_rules} /></label>}
                {videoLearningRecord.knowledge.audio_motion_sync && <label>AUDIO + MOTION SYNC<textarea readOnly value={videoLearningRecord.knowledge.audio_motion_sync} /></label>}
                <label>ACTIONS<textarea readOnly value={videoLearningRecord.knowledge.actions.join("\n")} /></label>
                <label>SYMBOLS + MOTIFS<textarea readOnly value={videoLearningRecord.knowledge.symbols_motifs.join("\n")} /></label>
                <label className="quick-wide">SAFE REUSABLE PROMPT BLOCKS<textarea readOnly value={videoLearningRecord.knowledge.reusable_prompt_blocks.join("\n\n")} /></label>
                <label className="quick-wide">DO NOT COPY / FAILURE GUARD<textarea readOnly value={videoLearningRecord.knowledge.avoid_copying.join("\n")} /></label>
                {videoLearningRecord.knowledge.timecoded_video_prompt && <label className="quick-wide">READY-TO-USE TIMECODED VIDEO PROMPT<textarea style={{ minHeight: 420 }} readOnly value={videoLearningRecord.knowledge.timecoded_video_prompt} /></label>}
              </div>
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(230px, 1fr))", gap: 12, marginTop: 14 }}>
                {videoLearningRecord.knowledge.shots.map((shot, index) => {
                  const frame = videoLearningRecord.frames.find((item) => item.number === shot.frame_number) || videoLearningRecord.frames[index];
                  return <article key={`${shot.frame_number}-${index}`} style={{ border: "2px solid #111", background: "#fff", padding: 10 }}>
                    {frame && <img src={`${BRIDGE_URL}/video-learning-asset?id=${encodeURIComponent(videoLearningRecord.id)}&name=${encodeURIComponent(frame.name)}`} alt={`Learned frame ${shot.frame_number} at ${shot.timestamp.toFixed(1)} seconds`} style={{ width: "100%", aspectRatio: "16 / 9", objectFit: "cover" }} />}
                    <b>{shot.timestamp.toFixed(1)}s · {shot.shot_type}</b><p>{shot.visible_action}</p><small>{shot.camera} · {shot.composition}<br />{shot.lighting_color}{shot.facial_expression && <><br /><b>Expression:</b> {shot.facial_expression} · {shot.eye_line}</>}{shot.interaction_cue_response && <><br /><b>Interaction:</b> {shot.interaction_partner} · {shot.interaction_cue_response}</>}{shot.proximity_touch && <><br /><b>Distance / touch:</b> {shot.proximity_touch}</>}{shot.emotional_intent && <><br /><b>Playable intent:</b> {shot.emotional_intent}</>}{shot.dramatic_beat && <><br /><b>Dramatic beat:</b> {shot.dramatic_beat} · confidence {shot.subtext_confidence}</>}{shot.body_pose && <><br /><b>Pose:</b> {shot.body_pose}</>}{shot.hand_gesture && <><br /><b>Hands:</b> {shot.hand_gesture}</>}{shot.footwork_weight && <><br /><b>Footwork:</b> {shot.footwork_weight}</>}{shot.formation_spacing && <><br /><b>Formation:</b> {shot.formation_spacing}</>}{shot.motion_direction && <><br /><b>Direction:</b> {shot.motion_direction}</>}{shot.transition_mechanism && <><br /><b>Transition:</b> {shot.transition_mechanism}</>}{shot.observation_confidence && <><br /><b>Confidence:</b> {shot.observation_confidence}</>}<br />MV use: {shot.mv_use}</small>
                  </article>;
                })}
              </div>
            </div>
          )}
        </section>
      )}
      {step === 4 && (
        <section className="quick-mv-page">
          <div className="quick-mv-head">
            <div>
              <span>QUICK MV · SIMPLE WORKFLOW</span>
              <h2>Song to finished video.</h2>
              <p>Choose the essentials once. MP4MTV creates the shot plan, applies Shot DNA, generates a cover plus every scene, then prepares the video.</p>
            </div>
            <b>GPT IMAGE 2 · COVER INCLUDED · AUTO LOUDNESS</b>
          </div>
          <div className="quick-mv-grid">
            <label>SONG TITLE
              <input value={title} onChange={(event) => setTitle(event.target.value)} onBlur={() => { if (title.trim() && (!audio || !images.length)) void recoverQuickProjectMedia(); }} placeholder="Song title" />
            </label>
            <label>FINISHED SONG · MP3 / WAV / M4A
              <input type="file" accept="audio/*,.mp3,.wav,.m4a" onChange={(event) => { const selected = event.target.files?.[0] || null; setAudio(selected); if (selected) void saveQuickAudio(selected); }} />
              <small>{audio ? `✓ ${audio.name}` : "No song selected"} · {images.length} image(s) loaded</small>
              <small style={{ display: "block", marginTop: 8, padding: 8, border: "2px solid #111", background: "#d9ff73", color: "#111", fontWeight: 800 }}>
                AUTO LOUDNESS MATCH · The full song is analyzed at render time. Audio below −18 LUFS is raised toward −16 LUFS with a −1 dBTP ceiling; already-loud audio is preserved.
              </small>
              <button type="button" onClick={() => void recoverQuickProjectMedia()}>RESTORE SAVED AUDIO + IMAGES</button>
              {storyboard.length > 0 && storyboard.some((shot, index) => {
                const shotIndex = Math.max(0, Number(shot.number || index + 1) - 1);
                return !images.some((item) => item.file.name.toLowerCase() === `ai-${String(shotIndex).padStart(2, "0")}.png`);
              }) && (
                <button
                  type="button"
                  disabled={aiBusy || shotDnaBusy !== null}
                  onClick={() => void quickGenerateMissingImages()}
                  style={{ marginTop: 8, background: "#ffd400", color: "#111", border: "3px solid #111", fontWeight: 900 }}
                >
                  {aiBusy || shotDnaBusy !== null ? "GENERATING…" : `GENERATE ${storyboard.filter((shot, index) => {
                    const shotIndex = Math.max(0, Number(shot.number || index + 1) - 1);
                    return !images.some((item) => item.file.name.toLowerCase() === `ai-${String(shotIndex).padStart(2, "0")}.png`);
                  }).length} MISSING IMAGES`}
                </button>
              )}
            </label>
            <label className="quick-wide">LYRICS
              <textarea value={lyrics} onChange={(event) => setLyrics(event.target.value)} placeholder="Paste lyrics here" />
            </label>
            <label>CHARACTER 1 · OPTIONAL
              <select value={quickCharacterFile} onChange={(event) => {
                const value = event.target.value;
                setQuickCharacterFile(value);
                if (value) void loadQuickCharacterImage(value, 1);
                else {
                  setReferences((current) => current.filter((item) => item.role !== "Female lead — Quick MV Lead 1"));
                  setQuickCharacterChanged(true);
                }
              }}>
                <option value="">No loaded character — generate from Visual ID / DNA</option>
                {characterFileLibrary.filter(isSingleshotCharacter).map((filename) => (
                  <option key={filename} value={filename}>{characterLibraryBasename(filename)}</option>
                ))}
              </select>
            </label>
            <label>CHARACTER 2 · MALE LEAD · OPTIONAL
              <select value={quickSecondCharacterFile} onChange={(event) => {
                const value = event.target.value;
                setQuickSecondCharacterFile(value);
                if (value) void loadQuickCharacterImage(value, 2);
                else {
                  setReferences((current) => current.filter((item) => item.role !== "Male lead — Quick MV Lead 2"));
                  setQuickCharacterChanged(true);
                }
              }}>
                <option value="">No second character</option>
                {characterFileLibrary.filter(isSingleshotCharacter).map((filename) => (
                  <option key={filename} value={filename}>{characterLibraryBasename(filename)}</option>
                ))}
              </select>
              <button type="button" onClick={refreshCharacterFileLibrary}>REFRESH SINGLESHOT FOLDER</button>
              {(quickCharacterFile || quickSecondCharacterFile) && quickCharacterChanged && (
                <small role="alert" style={{ display: "block", marginTop: 8, padding: 8, border: "2px solid #111", background: "#fff3a6", color: "#111", fontWeight: 800 }}>
                  CAST CHANGED — the previous shots and images are invalid. Click GENERATE ALL IMAGES + COVER to rebuild everything with the selected character pair.
                </small>
              )}
            </label>
            <label>VISUAL ID
              <select value={visualIdentityId} onChange={(event) => setVisualIdentityId(event.target.value)}>
                <option value="">Choose visual identity…</option>
                {visualIdentities.map((identity) => <option key={identity.id} value={identity.id}>{identity.name}</option>)}
              </select>
            </label>
            <label>STYLE DNA
              <select value="" onChange={(event) => { if (event.target.value) applyDnaPreset(event.target.value); }}>
                <option value="">{visualDNA ? `Active: ${visualDNA.seed}` : "Choose Style DNA…"}</option>
                {[...builtInVisualDnaPresets, ...customDnaPresets].map((preset) => <option key={preset.name} value={preset.name}>{preset.name}</option>)}
              </select>
            </label>
            <div className="quick-wide" style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", gap: 12, padding: 14, border: "3px solid #111", background: "#e9ddff" }}>
              <label>SECONDARY VISUAL ID · OPTIONAL
                <select value={secondaryVisualIdentityId} onChange={(event) => setSecondaryVisualIdentityId(event.target.value)}>
                  <option value="">No secondary Visual ID</option>
                  {visualIdentities.filter((identity) => identity.id !== visualIdentityId).map((identity) => <option key={`fusion-${identity.id}`} value={identity.id}>{identity.name}</option>)}
                </select>
              </label>
              <label>SECONDARY STYLE DNA · OPTIONAL
                <select value={secondaryDnaPresetName} onChange={(event) => setSecondaryDnaPresetName(event.target.value)}>
                  <option value="">No secondary Style DNA</option>
                  {[...builtInVisualDnaPresets, ...customDnaPresets].filter((preset) => preset.dna.seed !== visualDNA?.seed).map((preset) => <option key={`fusion-${preset.name}`} value={preset.name}>{preset.name}</option>)}
                </select>
              </label>
              <label>SECONDARY INFLUENCE
                <input type="range" min="10" max="50" step="5" value={fusionRatio} onChange={(event) => setFusionRatio(Number(event.target.value))} />
                <b>{baseRatio}% BASE · {fusionRatio}% SECONDARY</b>
              </label>
              <label>FUSION PRIORITY
                <select value={fusionFocus} onChange={(event) => setFusionFocus(event.target.value)}>
                  <option value="balanced">Balanced</option>
                  <option value="locations and world design">Locations + world</option>
                  <option value="palette and lighting">Palette + lighting</option>
                  <option value="camera and composition">Camera + composition</option>
                  <option value="image texture and finish">Texture + finish</option>
                </select>
              </label>
              <div style={{ gridColumn: "1 / -1", display: "flex", gap: 10, alignItems: "center", justifyContent: "space-between", flexWrap: "wrap" }}>
                <small><b>{fusionActive ? "FUSION ACTIVE" : "FUSION OFF"}</b> · The base preset resolves conflicts. Fusion creates one coherent world, never a split-screen or collage.</small>
                <button type="button" disabled={!fusionActive} onClick={() => { setSecondaryVisualIdentityId(""); setSecondaryDnaPresetName(""); }}>CLEAR FUSION</button>
              </div>
            </div>
            <label>SHOT DNA
              <select value={quickShotDnaId} onChange={(event) => setQuickShotDnaId(event.target.value)}>
                <option value="auto">Auto-varied for every shot · recommended</option>
                {[...new Set(posePromptPresets.map((item) => item.group))].map((group) => (
                  <optgroup key={group} label={group}>
                    {posePromptPresets.filter((item) => item.group === group).map((preset) => <option key={preset.id} value={preset.id}>{preset.name}</option>)}
                  </optgroup>
                ))}
              </select>
            </label>
            <div className="quick-wide" style={{ display: "grid", gridTemplateColumns: "minmax(220px, auto) 1fr", gap: 12, alignItems: "center", padding: 12, border: "2px solid #111", background: "#fff3a6" }}>
              <button type="button" onClick={applyJingweiActionSet}>APPLY JINGWEI ACTION CINEMA</button>
              <small><b>ANTI-BORING PRESET:</b> selects the corrected Jingwei Visual ID, Style DNA and 12-beat Shot DNA together, then adds action-scale, camera-variation and no-repeated-pose rules.</small>
            </div>
            <div className="quick-wide" style={{ display: "grid", gridTemplateColumns: "minmax(220px, auto) 1fr", gap: 12, alignItems: "center", padding: 12, border: "3px solid #111", background: "#b9e6d3" }}>
              <button type="button" onClick={applyGuanYuFiveGatesSet}>APPLY 千里单骑 · GUAN YU</button>
              <small><b>COMPLETE SONG PACKAGE:</b> loads the lyrics and music style, locks Guan Yu, the Green Dragon Crescent Blade, Red Hare and armor, then applies a five-gate journey with wide → tracking → close-up → detail → restrained slow motion.</small>
            </div>
            <div className="quick-wide" style={{ display: "grid", gridTemplateColumns: "minmax(220px, auto) 1fr", gap: 12, alignItems: "center", padding: 12, border: "3px solid #111", background: "#d9e3df" }}>
              <button type="button" onClick={applyWalkedThroughWinterSet}>APPLY 淋过冬天的人</button>
              <small><b>TAIWAN INDIE PACKAGE:</b> loads the finished lyrics, face-locked quiet female lead, partial-only companion, seasonal rain-and-light Style DNA, and the exact 10-shot recovery arc.</small>
            </div>
          </div>
          <div className="quick-dna-previews">
            <article className={!selectedQuickVisual ? "is-empty" : ""}>
              {selectedQuickVisual ? <img src={selectedQuickVisual.image} alt={`${selectedQuickVisual.name} example`} /> : <div className="quick-preview-empty">VISUAL</div>}
              <div><span>VISUAL ID EXAMPLE</span><b>{selectedQuickVisual?.name || "Select a Visual ID"}</b><p>{selectedQuickVisual?.description || "The selected art direction and example image will appear here."}</p></div>
            </article>
            <article className={!selectedQuickDna ? "is-empty" : ""}>
              {selectedQuickDna ? <img src={visualDnaPreviewImage(selectedQuickDna.name)} alt={`${selectedQuickDna.name} DNA example`} /> : <div className="quick-preview-empty">STYLE</div>}
              <div><span>STYLE DNA EXAMPLE</span><b>{selectedQuickDna?.name || "Select Style DNA"}</b>{selectedQuickDna ? <ul><li><strong>COLOR</strong>{selectedQuickDna.dna.paletteProgression}</li><li><strong>CAMERA</strong>{selectedQuickDna.dna.cameraLens}</li><li><strong>WORLD</strong>{selectedQuickDna.dna.worldDesign}</li><li><strong>TEXTURE</strong>{selectedQuickDna.dna.imageTexture}</li></ul> : <p>Palette, camera, location and image texture will appear here.</p>}</div>
            </article>
            <article className={!selectedQuickShotDna ? "is-empty" : ""}>
              <div className="quick-shot-figure" aria-hidden="true"><i /><i /><i /></div>
              <div><span>SHOT DNA EXAMPLE</span><b>{selectedQuickShotDna?.name || "Auto-varied per shot"}</b><p>{selectedQuickShotDna?.prompt || "MP4MTV chooses varied movement and composition for each generated shot."}</p></div>
            </article>
          </div>
          <div className="quick-mv-actions">
            <div>
              <strong>1</strong><span><b>TEST COVER</b><small>Generates one cover image only; keeps existing scene images</small></span>
            </div>
            <button type="button" disabled={aiBusy || shotDnaBusy !== null} onClick={() => void quickGenerateCoverOnly()}>
              {aiBusy ? "GENERATING…" : "GENERATE ONE COVER ART"}
            </button>
            <button type="button" disabled={aiBusy || shotDnaBusy !== null} onClick={() => void quickCompareOpenAiCovers()}>
              {aiBusy ? "GENERATING…" : "COMPARE GPT IMAGE 2 VS 2.5 FLARE"}
            </button>
            <div>
              <strong>2</strong><span><b>GENERATE VISUALS</b><small>Creates plan + Shot DNA + cover + all images</small></span>
            </div>
            <button type="button" disabled={aiBusy || shotDnaBusy !== null} onClick={() => void quickGenerateAllImages()}>
              {aiBusy || shotDnaBusy !== null ? "GENERATING…" : "GENERATE COVER + ALL IMAGES"}
            </button>
            {storyboard.length > 0 && storyboard.some((shot, index) => {
              const shotIndex = Math.max(0, Number(shot.number || index + 1) - 1);
              return !images.some((item) => item.file.name.toLowerCase() === `ai-${String(shotIndex).padStart(2, "0")}.png`);
            }) && (
              <button type="button" disabled={aiBusy || shotDnaBusy !== null} onClick={() => void quickGenerateMissingImages()}>
                {aiBusy || shotDnaBusy !== null ? "GENERATING…" : `GENERATE MISSING IMAGES (${storyboard.filter((shot, index) => {
                  const shotIndex = Math.max(0, Number(shot.number || index + 1) - 1);
                  return !images.some((item) => item.file.name.toLowerCase() === `ai-${String(shotIndex).padStart(2, "0")}.png`);
                }).length})`}
              </button>
            )}
            {activeImageJob && (
              <button type="button" className="stop-generation" disabled={stoppingImageJob} onClick={() => void stopImageGeneration()}>
                {stoppingImageJob ? "STOPPING…" : "STOP GENERATION"}
              </button>
            )}
            <div>
              <strong>3</strong><span><b>GENERATE VIDEO</b><small>Uses the finished song, lyrics and generated images</small></span>
            </div>
            <button type="button" disabled={rendering || !images.length} onClick={() => void render()}>
              {rendering ? "RENDERING…" : "GENERATE VIDEO"}
            </button>
            <div>
              <strong>4</strong><span><b>UPLOAD TO YOUTUBE</b><small>Uploads the completed MV privately by default</small></span>
            </div>
            {!youtubeConnected ? (
              <button type="button" disabled={youtubeBusy || !youtubeClientConfigured} onClick={connectYoutube}>
                {youtubeBusy ? "CONNECTING…" : "CONNECT YOUTUBE"}
              </button>
            ) : (
              <button type="button" disabled={youtubeBusy || rendering || !hasExistingVideo} onClick={() => void publishYoutube()}>
                {youtubeBusy ? "UPLOADING…" : `UPLOAD ${youtubePrivacy.toUpperCase()} TO YOUTUBE`}
              </button>
            )}
          </div>
          <small className="quick-upload-readiness" aria-live="polite">
            Upload readiness: {youtubeConnected ? "✓ YouTube connected" : "✗ connect YouTube"} · {hasExistingVideo ? "✓ finished Quick MV found" : rendering ? "rendering video…" : "✗ generate video first"}
          </small>
          {youtubeAuthorizationUrl && !youtubeConnected && (
            <a className="quick-youtube-approval" href={youtubeAuthorizationUrl} target="_blank" rel="noreferrer">OPEN GOOGLE APPROVAL ↗</a>
          )}
          {youtubeStatus && <div className="quick-mv-status" role="status" aria-live="polite">{youtubeStatus}{youtubeUrl && <> · <a href={youtubeUrl} target="_blank" rel="noreferrer">OPEN ON YOUTUBE ↗</a></>}</div>}
          {(aiMessage || message) && <div className="quick-mv-status" role="status" aria-live="polite">{aiMessage || message}</div>}
        </section>
      )}
      {step === 6 && (
        <section className="long-mv-page">
          <div className="footage-mv-head"><div><span>QUICK LONG MV · MULTI-TRACK</span><h2>Build one long traditional music program.</h2><p>Arrange several songs, loop a reusable instrument performer over a supplied or AI-created background, write clickable YouTube chapters, and upload to the planned playlist.</p></div><b>AUTO LOUDNESS MATCH</b></div>
          <div className="long-project-bar"><select value={longMvSavedProject} onFocus={() => void refreshLongMvProjects()} onChange={(event) => setLongMvSavedProject(event.target.value)}><option value="">OPEN SAVED LONG MV…</option>{longMvProjects.map((project) => <option key={project.safe_title} value={project.safe_title}>{project.title} · {project.track_count} songs · {project.output_exists ? "ready" : "video missing"}</option>)}</select><button type="button" onClick={() => void refreshLongMvProjects()}>REFRESH PROJECTS</button><button type="button" disabled={!longMvSavedProject} onClick={() => void loadLongMvProject()}>LOAD PROJECT</button><small>Every completed Long MV is saved automatically with its chapters, backgrounds, performer, DNA and YouTube metadata.</small></div>
          <div className="long-mv-grid">
            <label>PROGRAM TITLE<input value={longMvTitle} onChange={(event) => setLongMvTitle(event.target.value)} /></label>
            <label>MUSIC FILES · SELECT 2 OR MORE<input type="file" multiple accept="audio/*,.mp3,.wav,.m4a,.aac,.flac,.ogg" onChange={(event) => { setLongMvTracks(Array.from(event.target.files || [])); setLongMvTrackEnglishTitles([]); setLongMvResult(null); }} /><small>{longMvTracks.length} track(s) selected</small></label>
            <label>INSTRUMENT CHARACTER MOVIE · DEFAULT ON<select value={longMvCharacter} onChange={(event) => setLongMvCharacter(event.target.value)}><option value="">No performer overlay (turn off)</option>{characterMovies.map((asset) => <option key={`long-${asset.asset}`} value={asset.asset}>{asset.action} · {asset.name}</option>)}</select><button type="button" onClick={() => void refreshCharacterMovies()}>REFRESH LIBRARY</button><small>{longMvCharacter ? "✓ Performer overlay will be included across every song." : "Performer overlay is off."}</small></label>
            <label>UPLOAD BACKGROUNDS · ONE PER SONG<input type="file" multiple accept="image/*,video/mp4,video/webm,video/quicktime" onChange={(event) => { const files = Array.from(event.target.files || []); setLongMvBackgrounds(files); if (files.length) setLongMvBackgroundAssets([]); }} /><small>{longMvBackgrounds.length ? `✓ ${longMvBackgrounds.length} background(s), assigned in order` : "No uploaded backgrounds"}</small></label>
            <label>OR SELECT INDEXED BACKGROUND VIDEOS<select multiple size={6} value={longMvBackgroundAssets} onChange={(event) => { const values = Array.from(event.currentTarget.selectedOptions).map((option) => option.value); setLongMvBackgroundAssets(values); if (values.length) setLongMvBackgrounds([]); }}>{longMvBackgroundVideos.map((video) => <option key={video.id} value={video.id}>{video.name} · {Math.round(video.duration)}s</option>)}</select><button type="button" onClick={() => void refreshLongMvBackgrounds()}>REFRESH INDEXED VIDEOS</button><small>{longMvBackgroundVideos.length ? `Ctrl-click to select several · ${longMvBackgroundVideos.length} available` : "No indexed videos yet · use Footage MV → Scan Library"}</small></label>
            <label>AI BACKGROUND DNA<select value={longMvBackgroundDna} onChange={(event) => setLongMvBackgroundDna(event.target.value)} disabled={Boolean(longMvBackgrounds.length || longMvBackgroundAssets.length)}>{longMvBackgroundDnaPresets.map((preset) => <option key={preset.id} value={preset.id}>{preset.name}</option>)}</select><small>{longMvBackgroundDnaPresets.find((preset) => preset.id === longMvBackgroundDna)?.prompt}</small>{Boolean(longMvBackgrounds.length || longMvBackgroundAssets.length) && <b>DNA applies only when AI creates the backgrounds.</b>}</label>
            <label>PERFORMER POSITION<select value={longMvPosition} onChange={(event) => setLongMvPosition(event.target.value)}><option value="left">Left</option><option value="center">Center</option><option value="right">Right</option></select></label>
            <label>PERFORMER SIZE<input type="range" min="0.35" max="1.05" step="0.05" value={longMvScale} onChange={(event) => setLongMvScale(Number(event.target.value))} /><b>{Math.round(longMvScale * 100)}%</b></label>
            <label>SPECIAL EFFECT<select value={longMvEffect} onChange={(event) => setLongMvEffect(event.target.value)}><option value="validated-neon-mist">Neon Atmosphere · Moving particles + visible mist</option><option value="neon-particles-original">Original Neon Particles · Audio-reactive spectrum</option><option value="neon-particles-high">High-Floating Neon Particles · Spectrum + full-frame rise</option><option value="rising-mist-particles">Rising mist + floating particles</option><option value="rising-mist">Soft smoke / rising mist</option><option value="floating-particles">Upward floating light particles</option><option value="none">No special effect</option></select><small>{longMvEffect === "validated-neon-mist" ? "Verified preset: audio-reactive spectrum, two visible drifting mist layers, and particles whose positions update every frame." : longMvEffect === "neon-particles-original" ? "Original MP4MTV effect: glowing audio-reactive spectrum, reflection and animated sparks." : longMvEffect === "neon-particles-high" ? "Keeps the original spectrum while neon dots rise from the baseline through the full picture." : "The atmospheric effect floats above the complete scene without replacing its background."}</small></label>
            <label>EFFECT STRENGTH<input type="range" min="0.05" max="0.32" step="0.01" value={longMvEffectStrength} onChange={(event) => setLongMvEffectStrength(Number(event.target.value))} /><b>{Math.round(longMvEffectStrength * 100)}%</b><small>Subtle is recommended.</small></label>
            <label>TRACK-CHANGE CARD<select value={longMvTrackCards ? "on" : "off"} onChange={(event) => setLongMvTrackCards(event.target.value === "on")}><option value="on">On · bilingual · recommended</option><option value="off">Off</option></select><small>Shows NOW PLAYING, track number, source title and a concise English title at every chapter boundary.</small></label>
            <label>CARD DURATION<input type="range" min="2" max="10" step="1" value={longMvTrackCardDuration} disabled={!longMvTrackCards} onChange={(event) => setLongMvTrackCardDuration(Number(event.target.value))} /><b>{longMvTrackCardDuration} seconds</b><small>Five seconds is recommended for readable titles.</small></label>
            <label>YOUTUBE PLAYLIST<input value={longMvPlaylist} onChange={(event) => setLongMvPlaylist(event.target.value)} /><small>Exact-name match; created privately if it does not exist.</small></label>
            <label>UPLOAD PRIVACY<select value={longMvPrivacy} onChange={(event) => setLongMvPrivacy(event.target.value)}><option value="private">Private</option><option value="unlisted">Unlisted</option><option value="public">Public</option></select></label>
          </div>
          <div className="long-track-list">
            <div><b>ORDER</b><b>SONG NAME · BACKGROUND</b><b>ACTIONS</b></div>
            {longMvTracks.map((file, index) => { const uploaded = longMvBackgrounds[index % Math.max(1, longMvBackgrounds.length)]; const selectedId = longMvBackgroundAssets[index % Math.max(1, longMvBackgroundAssets.length)]; const selected = longMvBackgroundVideos.find((video) => video.id === selectedId); const backgroundName = uploaded?.name || selected?.name || `${longMvBackgroundDnaPresets.find((preset) => preset.id === longMvBackgroundDna)?.name} · AI generates a unique image`; return <div key={`${file.name}-${file.lastModified}-${index}`}><span>{String(index + 1).padStart(2, "0")}</span><b>{file.name.replace(/\.[^.]+$/, "")}<small style={{ display: "block", color: "var(--muted)", marginTop: 4 }}>BG: {backgroundName}</small></b><span><button disabled={index === 0} onClick={() => moveLongMvTrack(index, -1)}>↑</button><button disabled={index === longMvTracks.length - 1} onClick={() => moveLongMvTrack(index, 1)}>↓</button><button onClick={() => setLongMvTracks((current) => current.filter((_, itemIndex) => itemIndex !== index))}>REMOVE</button></span></div>; })}
            {!longMvTracks.length && <p>Choose several MP3/WAV/M4A files. Their order here becomes the playback and chapter order.</p>}
          </div>
          <div className="quick-mv-actions">
            <button type="button" disabled={longMvBusy || longMvTracks.length < 2} onClick={() => void generateLongMv()}>{longMvBusy ? "GENERATING LONG MV…" : "GENERATE LONG MV + METADATA"}</button>
            {!youtubeConnected ? <button type="button" disabled={youtubeBusy || !youtubeClientConfigured} onClick={connectYoutube}>CONNECT YOUTUBE</button> : <button type="button" disabled={youtubeBusy || !longMvResult} onClick={() => void uploadLongMv()}>{youtubeBusy ? "YOUTUBE WORKING…" : `UPLOAD TO ${longMvPlaylist}`}</button>}
            {youtubeConnected && longMvUploadedVideoId && <button type="button" disabled={youtubeBusy || !longMvPlaylist.trim()} onClick={() => void retryLongMvPlaylist()}>RETRY PLAYLIST ONLY</button>}
          </div>
          {longMvStatus && <div className="footage-status" role="status" aria-live="polite">{longMvStatus}{youtubeUrl && <> · <a href={youtubeUrl} target="_blank" rel="noreferrer">OPEN ON YOUTUBE ↗</a></>}</div>}
          {longMvResult && <div className="long-mv-result"><b>CLICKABLE YOUTUBE CHAPTERS</b><pre>{longMvResult.chapters}</pre><small>Saved with the project and inserted into the YouTube description. Every timestamp is clickable after upload.</small><p><b>Metadata title:</b> {longMvResult.metadata.title}</p><p><b>Output:</b> {longMvResult.output}</p></div>}
        </section>
      )}
      {step === 5 && (
        <section className="footage-mv-page">
          <div className="footage-mv-head"><div><span>REFERENCE FOOTAGE · LOCAL LIBRARY</span><h2>Scan once. Match every song.</h2><p>Build lightweight previews from the original 4K clips, then create a non-repeating lyric-driven shortlist. Originals remain untouched.</p></div><b>{footageCount ? `${footageCount} CLIPS READY` : "LOCAL · NO TOKEN COST"}</b></div>
          <div className="footage-controls">
            <label>REFERENCE VIDEO FOLDER<input value={footageFolder} onChange={(event) => setFootageFolder(event.target.value)} /></label>
            <button disabled={footageBusy || !footageFolder.trim()} onClick={() => void scanFootageLibrary()}>{footageBusy && !footageMatches.length ? "SCANNING…" : "SCAN / REFRESH LIBRARY"}</button>
            <button disabled={footageBusy || !lyrics.trim()} onClick={() => void autoMatchFootage()}>AUTO MATCH TO LYRICS</button>
          </div>
          <div className="footage-character-controls">
            <label>CHARACTER · SINGLESHOT FOLDER
              <select value={footageCharacterFile} onChange={(event) => setFootageCharacterFile(event.target.value)}>
                <option value="">CHOOSE CHARACTER…</option>
                {characterFileLibrary.filter(isSingleshotCharacter).map((filename) => <option key={`footage-${filename}`} value={filename}>{characterLibraryBasename(filename)}</option>)}
              </select>
            </label>
            <button type="button" onClick={() => void refreshCharacterFileLibrary()}>REFRESH CHARACTERS</button>
            <label>OPTIONAL FRAME DIRECTION
              <input value={footageFramePrompt} onChange={(event) => setFootageFramePrompt(event.target.value)} placeholder="Walking through rain, looking back, reaching for a door…" />
            </label>
            <small>The footage frame controls scene and composition. The Singleshot image controls face, hair and clothing. The original video remains untouched.</small>
          </div>
          <div className="footage-chroma-controls" style={{ display: "grid", gridTemplateColumns: "240px 220px 1fr auto", gap: 10, alignItems: "end", padding: "14px 22px", borderBottom: "1px solid var(--ink)", background: "#dbe8f5" }}>
            <label>OPENROUTER VIDEO MODEL<select value={openrouterVideoModel} onChange={(event) => setOpenrouterVideoModel(event.target.value)}><option value="x-ai/grok-imagine-video">Grok Imagine · character reference</option><option value="minimax/hailuo-3">MiniMax H3 · character reference</option><option value="minimax/hailuo-3-max">MiniMax H3 Max · text only</option></select></label>
            <label>IMAGE GUIDANCE<select value={openrouterImageMode} onChange={(event) => setOpenrouterImageMode(event.target.value)}><option value="first_frame">Animate this exact image · recommended</option><option value="frame_to_frame">First frame → last frame</option><option value="reference">Use only as identity / style reference</option></select></label>
            {openrouterImageMode === "frame_to_frame" && <label>LAST FRAME · SINGLESHOT FOLDER<select value={openrouterLastFrameFile} onChange={(event) => setOpenrouterLastFrameFile(event.target.value)}><option value="">CHOOSE ENDING IMAGE…</option>{characterFileLibrary.filter(isSingleshotCharacter).map((filename) => <option key={`last-frame-${filename}`} value={filename}>{characterLibraryBasename(filename)}</option>)}</select></label>}
            <label>MOTION TYPE<select value={openrouterMotionType} onChange={(event) => setOpenrouterMotionType(event.target.value)}><option value="walk">Walking loop</option><option value="instrument">Instrument performance</option></select></label>
            <label>CHARACTER MOVIE PROMPT<textarea value={openrouterVideoPrompt} onChange={(event) => setOpenrouterVideoPrompt(event.target.value)} rows={4} /></label>
            <button type="button" disabled={openrouterVideoBusy || !openrouterVideoPrompt.trim() || !footageCharacterFile || (openrouterImageMode === "frame_to_frame" && !openrouterLastFrameFile)} onClick={() => void generateOpenrouterCharacterMovie()}>{openrouterVideoBusy ? "GENERATING…" : openrouterImageMode === "frame_to_frame" ? "GENERATE FIRST → LAST FRAME VIDEO" : "GENERATE 5S LOOP WITH SELECTED CHARACTER"}</button>
            <small>“Animate this exact image” anchors only the opening. “First frame → last frame” anchors both ends and generates the transition between them; the selected OpenRouter model must support both frame types. “Identity / style reference” permits freer composition.</small>
          </div>
          <div className="footage-chroma-controls" style={{ display: "grid", gridTemplateColumns: "1.2fr 1.2fr auto 140px 220px", gap: 10, alignItems: "end", padding: "14px 22px", borderBottom: "1px solid var(--ink)", background: "#e7edbf" }}>
            <div><span>TRANSPARENT CHARACTER MOVIE LIBRARY</span><b>Create once, then overlay walking, dancing or acting motion on any background</b></div>
            <label>REUSABLE CHARACTER MOVIE
              <select value={characterMovieAsset} onFocus={() => { if (!characterMovies.length) void refreshCharacterMovies(); }} onChange={(event) => { setCharacterMovieAsset(event.target.value); if (event.target.value) setGreenScreenClip(null); }}>
                <option value="">USE NEW GREEN-SCREEN CLIP…</option>
                {characterMovies.map((asset) => <option key={asset.asset} value={asset.asset}>{asset.action} · {asset.name}</option>)}
              </select>
            </label>
            <button type="button" onClick={() => greenScreenInput.current?.click()}>{greenScreenClip ? "CHANGE CHARACTER CLIP…" : "CHOOSE CHARACTER CLIP…"}</button>
            <input hidden ref={greenScreenInput} type="file" accept="video/mp4,video/quicktime,video/webm,video/x-matroska,video/x-msvideo" onChange={(event) => { const file = event.target.files?.[0]; if (file) { setGreenScreenClip(file); setCharacterMovieAsset(""); setFootageStatus(`✓ Green-screen character clip loaded: ${file.name}. Name it and save it to the library.`); } event.target.value = ""; }} />
            <label>POSITION<select value={chromaPosition} onChange={(event) => setChromaPosition(event.target.value)}><option value="left">Left</option><option value="center">Center</option><option value="right">Right</option></select></label>
            <label>CHARACTER SIZE<input type="range" min="0.35" max="1.15" step="0.05" value={chromaScale} onChange={(event) => setChromaScale(Number(event.target.value))} /><strong>{Math.round(chromaScale * 100)}%</strong></label>
            {greenScreenClip && <><label>LIBRARY NAME<input value={characterMovieName} onChange={(event) => setCharacterMovieName(event.target.value)} /></label><label>ACTION<select value={characterMovieAction} onChange={(event) => setCharacterMovieAction(event.target.value)}><option value="walking-left">Walking left</option><option value="walking-right">Walking right</option><option value="slow-dance">Slow dance</option><option value="turn-and-look">Turn and look</option><option value="standing-emotion">Standing emotion</option><option value="custom">Custom</option></select></label><button type="button" disabled={characterMovieBusy} onClick={() => void saveTransparentCharacterMovie()}>{characterMovieBusy ? "CREATING TRANSPARENT MOVIE…" : "REMOVE BACKGROUND + SAVE"}</button></>}
            <small>{characterMovieAsset ? `✓ LIBRARY ASSET READY: ${characterMovieAsset}` : greenScreenClip ? `NEW SOURCE: ${greenScreenClip.name}` : "Choose a saved transparent movie, or upload a clean, evenly lit green-screen full-body clip."}</small>
          </div>
          <div className="footage-status" role="status" aria-live="polite">{footageStatus}</div>
          {footageMatches.length > 0 && <div className="footage-match-grid">{footageMatches.map((match) => (
            <article key={`${match.number}-${match.clip.id}`}>
              {footageCompositeVideos[match.number] ? <video src={footageCompositeVideos[match.number]} controls playsInline style={{ display: "block", width: "100%", aspectRatio: "16 / 9", objectFit: "cover", background: "#111" }} /> : <img src={footageGeneratedFrames[match.number] || `${BRIDGE_URL}/footage-preview?library=${encodeURIComponent(footageLibraryId)}&name=${encodeURIComponent(match.clip.preview)}`} alt={match.clip.name} />}
              <div><span>SHOT {match.number} · {match.range_start.toFixed(1)}s–{(match.range_start + match.range_duration).toFixed(1)}s</span><b>{match.clip.name}</b><p>{match.lyric}</p><small>{match.clip.width}×{match.clip.height} · {match.clip.duration.toFixed(1)}s · {match.desired.join(" / ") || match.clip.tags.slice(0, 3).join(" / ")}</small>
                <button type="button" disabled={footageFrameBusy !== null || !footageCharacterFile} onClick={() => void generateFootageCharacterFrame(match)}>{footageFrameBusy === match.number ? "GENERATING…" : footageGeneratedFrames[match.number] ? "REGENERATE WITH CHARACTER" : "CREATE FRAME WITH CHARACTER"}</button>
                <button type="button" disabled={chromaBusy !== null || (!greenScreenClip && !characterMovieAsset)} onClick={() => void renderGreenScreenCharacter(match)}>{chromaBusy === match.number ? "COMPOSITING…" : footageCompositeVideos[match.number] ? "RENDER AGAIN WITH CHARACTER MOVIE" : "COMBINE CHARACTER MOVIE + BACKGROUND"}</button>
              </div>
            </article>
          ))}</div>}
        </section>
      )}
      {step === 2 && (
        <div className="image-guide">
          <div>
            <span>IMAGE PLANNING</span>
            <b>10–12 images recommended</b>
          </div>
          <p>
            Images are distributed evenly across the full song. Fewer images
            automatically become longer, cinematic scenes; more images create
            faster music-video cuts. The final image stays through the ending.
          </p>
          <em>{images.length} ADDED</em>
        </div>
      )}
      {step === 1 && (
        <section className="create-grid">
          <div className="editor">
            <label>SONG TITLE</label>
            <input
              className="title-input"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
            />
            <div className="label-row">
              <label>LYRICS</label>
              <span>{lyrics.trim().split(/\s+/).length} WORDS</span>
            </div>
            <textarea
              className="lyrics"
              value={lyrics}
              onChange={(e) => setLyrics(e.target.value)}
            />
            <div style={{ display: "grid", gridTemplateColumns: "repeat(2, minmax(0, 1fr))", gap: 10, marginTop: 12 }}>
              <label style={{ border: "2px solid var(--ink)", padding: 10, background: printLyrics ? "var(--acid)" : "#fff" }}>
                <input type="checkbox" checked={printLyrics} onChange={(e) => setPrintLyrics(e.target.checked)} /> PRINT LYRICS ON VIDEO
                <small style={{ display: "block", marginTop: 5 }}>{printLyrics ? "Lyrics will be burned into the MV." : "Instrumental mode: lyrics guide visuals only; no captions or Whisper."}</small>
              </label>
              <label>ORIGINAL LYRIC AUTHOR<input value={lyricAuthor} onChange={(e) => setLyricAuthor(e.target.value)} placeholder="Example: 琼瑶" /><small>Included in YouTube metadata and project credits.</small></label>
            </div>
            <label style={{ display: "block", marginTop: 12 }}>
              ENGLISH LYRIC TRANSLATION · OPTIONAL
              <textarea value={englishLyrics} disabled={!printLyrics} onChange={(e) => setEnglishLyrics(e.target.value)} placeholder="One English line for each original lyric line. When supplied, captions print Chinese + English together." style={{ width: "100%", minHeight: 180, marginTop: 6 }} />
              <small>Keep exactly one translated line for every non-empty original line. The text remains editable before rendering.</small>
            </label>
          </div>
          <aside className="direction">
            <h2>Suno direction</h2>
            <div className="style-library">
              <div>
                <span>STYLE LIBRARY</span>
                <b>Load a production preset</b>
              </div>
              <select
                aria-label="Suno style preset"
                value={libraryStyle}
                onChange={(e) => setLibraryStyle(e.target.value)}
              >
                {styleLibrary.map((style) => (
                  <option key={style.name}>{style.name}</option>
                ))}
              </select>
              <button onClick={loadLibraryStyle}>LOAD STYLE ↓</button>
            </div>
            <Option
              label="Genre"
              values={genres}
              value={genre}
              set={setGenre}
            />
            <Option label="Mood" values={moods} value={mood} set={setMood} />
            <Option
              label="Voice"
              values={["Female vocal", "Male vocal", "Duet", "Instrumental"]}
              value={voice}
              set={setVoice}
            />
            <div className="range">
              <label>
                TEMPO <b>{tempo} BPM</b>
              </label>
              <input
                type="range"
                min="55"
                max="180"
                value={tempo}
                onChange={(e) => setTempo(+e.target.value)}
              />
            </div>
            <label>PRODUCTION DETAILS</label>
            <textarea
              className="details"
              value={details}
              onChange={(e) => setDetails(e.target.value)}
            />
            <div className="prompt">
              <span>SUNO STYLE PROMPT</span>
              <p>{prompt}</p>
              <button onClick={copyPrompt}>
                COPY ↗
              </button>
            </div>
            <button className="next" onClick={() => setStep(2)}>
              I MADE THE SONG <span>→</span>
            </button>
          </aside>
        </section>
      )}
      {step === 2 && (
        <section className="asset-page">
          <div className="section-title">
            <span>02</span>
            <div>
              <h2>Build the song folder.</h2>
              <p>
                Develop a visual story, generate a consistent shot series, then
                add the finished music.
              </p>
            </div>
          </div>
          <div className="storyboard-studio">
            <div className="storyboard-head">
              <div>
                <span>AI STORYBOARD DIRECTOR</span>
                <h3>One song. One visual world. 1–14 shots.</h3>
                {title.trim() === "南中烈焰" && <p><a href="http://127.0.0.1:8879/review.html" target="_blank" rel="noreferrer">南中烈焰 · 全曲首帧审核 v2（48镜，身份暂定）</a></p>}
                <p>
                  The LLM reads the lyrics and production style, builds an
                  editable shot list, and locks a visual bible across every
                  generated image.
                </p>
              </div>
              <button
                className="setup-button"
                onClick={() => setShowAiSetup((v) => !v)}
              >
                AI SETUP {aiReady.openai ? "✓" : "!"}
              </button>
            </div>
            {showAiSetup && (
              <div className="ai-setup">
                <label>
                  OPENAI API KEY
                  <input
                    type="password"
                    value={openaiKey}
                    onChange={(e) => setOpenaiKey(e.target.value)}
                    placeholder={
                      aiReady.openai
                        ? "Configured — enter only to replace"
                        : "sk-…"
                    }
                  />
                </label>
                <label>
                  APIFRAME API KEY
                  <input
                    type="password"
                    value={apiframeKey}
                    onChange={(e) => setApiframeKey(e.target.value)}
                    placeholder={
                      aiReady.apiframe
                        ? "Configured — enter only to replace"
                        : "afk_…"
                    }
                  />
                </label>
                <button onClick={saveAiKeys}>SAVE LOCALLY</button>
                <small>
                  OpenAI powers storyboards and GPT Image. APIframe is optional
                  unless you select Flux, Wan, Ideogram, or model comparison.
                </small>
              </div>
            )}
            <div className="model-strip">
              <span>ART DIRECTOR MODEL</span>
              <select value={artDirector} onChange={(event) => setArtDirector(event.target.value)}>
                <option value="openai">OpenAI · GPT-5.6 Terra</option>
                <option value="deepseek">DeepSeek · configured model</option>
                <option value="minimax">MiniMax · configured model</option>
                <option value="custom">Custom OpenAI-compatible endpoint</option>
              </select>
              <em>Keys, base URLs and exact model IDs are read from .env</em>
            </div>
            <section className="visual-identity-picker">
              <div className="visual-identity-head">
                <div>
                  <span>VISUAL IDENTITY</span>
                  <b>Choose one distinct look for this video</b>
                </div>
                <button
                  type="button"
                  className={!visualIdentityId ? "selected" : ""}
                  onClick={() => {
                    setVisualIdentityId("");
                    if (storyboard.length) setAiMessage("Visual identity cleared. Rebuild the storyboard before generating images.");
                  }}
                >CUSTOM / NONE</button>
              </div>
              <div className="visual-identity-grid">
                {visualIdentities.map((identity) => (
                  <button
                    type="button"
                    key={identity.id}
                    className={visualIdentityId === identity.id ? "selected" : ""}
                    aria-pressed={visualIdentityId === identity.id}
                    onClick={() => {
                      setVisualIdentityId(identity.id);
                      setAiMessage(`${identity.name} selected. It will be enforced on the next test image and every full-scene image. Rebuild the storyboard only if you also want its shot descriptions rewritten for this style.`);
                    }}
                  >
                    <img src={identity.image} alt={`${identity.name} visual identity example`} />
                    <span>{identity.name}</span>
                    <small>{identity.description}</small>
                  </button>
                ))}
              </div>
              <p>{visualIdentity ? `${visualIdentity.name} will guide palette, lighting, texture, lenses, and art direction without copying the sample composition.` : "No preset selected. Use Additional Visual Prompt for a fully custom look."}</p>
            </section>
            <section className="visual-dna-panel">
              <div className="visual-dna-head">
                <div>
                  <span>PROJECT VISUAL DNA</span>
                  <b>{visualDNA ? `Seed ${visualDNA.seed}` : "Give this video a unique visual grammar"}</b>
                </div>
                <div className="visual-dna-actions">
                  <button type="button" onClick={suggestVisualDNA}>
                    {visualDNA ? "SUGGEST 3 REMIXES" : "SUGGEST 3 DNA"}
                  </button>
                  {visualDNA && <button type="button" className={visualDNA.locked ? "locked" : ""} onClick={() => setVisualDNA({ ...visualDNA, locked: !visualDNA.locked })}>
                    {visualDNA.locked ? "🔒 LOCKED" : "LOCK DNA"}
                  </button>}
                </div>
              </div>
              <div className="visual-dna-library">
                <label>
                  DNA PRESET LIBRARY
                  <select defaultValue="" onChange={(event) => { if (event.target.value) applyDnaPreset(event.target.value); event.target.value = ""; }}>
                    <option value="">Choose a Visual DNA preset…</option>
                    <optgroup label="Built-in presets">
                      {builtInVisualDnaPresets.map((preset) => <option key={preset.name} value={preset.name}>{preset.name}</option>)}
                    </optgroup>
                    {customDnaPresets.length > 0 && <optgroup label="My saved presets">
                      {customDnaPresets.map((preset) => <option key={preset.name} value={preset.name}>{preset.name}</option>)}
                    </optgroup>}
                  </select>
                </label>
                <span>{builtInVisualDnaPresets.length} built-in · {customDnaPresets.length} locally saved</span>
              </div>
              {visualDNA && (
                <div className="visual-dna-portability">
                  <div className="visual-dna-save">
                    <input value={dnaPresetName} onChange={(event) => setDnaPresetName(event.target.value)} placeholder="My DNA preset name" />
                    <button type="button" onClick={saveDnaPreset}>SAVE AS PRESET</button>
                    <button type="button" onClick={copyVisualDNA}>COPY DNA</button>
                    <button type="button" onClick={pasteVisualDNA}>PASTE DNA</button>
                  </div>
                  <textarea value={dnaTransferText} onChange={(event) => setDnaTransferText(event.target.value)} placeholder="Visual DNA JSON appears here when copied. You can also paste JSON here." />
                  <button type="button" onClick={importVisualDNA}>IMPORT JSON FROM BOX</button>
                </div>
              )}
              <label className="ethnic-community-select">
                <span>CHINESE ETHNIC COMMUNITY / REGION</span>
                <select value={ethnicCommunity} onChange={(event) => setEthnicCommunity(event.target.value)}>
                  <option value="">{detectedCommunity ? `AUTO-DETECTED — ${detectedCommunity}` : "AUTO-DETECT FROM STORY / LYRICS"}</option>
                  {ethnicCommunities.map((community) => <option key={community} value={community}>{community}</option>)}
                </select>
                <small>{ethnicCommunity || detectedCommunity ? `${ethnicCommunity || detectedCommunity} will be enforced for cultural accuracy.` : "Choose a community, or mention one in the title, lyrics, premise, or visual prompt."}</small>
              </label>
              {dnaSuggestions.length > 0 && (
                <div className="dna-suggestion-grid">
                  {dnaSuggestions.map((candidate, index) => (
                    <article key={candidate.seed}>
                      <span>DIRECTION {index + 1}</span>
                      <b>{candidate.seed}</b>
                      <p><strong>PALETTE</strong>{candidate.paletteProgression}</p>
                      <p><strong>CAMERA</strong>{candidate.cameraLens}</p>
                      <p><strong>WORLD</strong>{candidate.worldDesign}</p>
                      <p><strong>TEXTURE</strong>{candidate.imageTexture}</p>
                      <button type="button" onClick={() => {
                        setVisualDNA(candidate);
                        setDnaSuggestions([]);
                        setAiMessage(`Visual DNA ${candidate.seed} selected. It will be used by the next test image and full-scene generation.`);
                      }}>USE THIS DNA</button>
                    </article>
                  ))}
                </div>
              )}
              {!visualDNA ? (
                <p>Create a reproducible palette, camera system, world, editing rhythm and image texture. It stays with this project and is applied to every shot.</p>
              ) : (
                <div className="visual-dna-grid">
                  {([
                    ["paletteProgression", "COLOR + LIGHTING PROGRESSION"],
                    ["cameraLens", "CAMERA + LENS LANGUAGE"],
                    ["worldDesign", "LOCATION · ERA · WEATHER · DESIGN"],
                    ["editingComposition", "EDITING RHYTHM + COMPOSITION"],
                    ["imageTexture", "IMAGE TEXTURE"],
                  ] as [keyof typeof visualDnaPools, string][]).map(([key, label]) => (
                    <label key={key}>
                      <span>{label}</span>
                      <button type="button" disabled={visualDNA.locked} onClick={() => createVisualDNA(key)}>REMIX</button>
                      <textarea
                        value={visualDNA[key]}
                        disabled={visualDNA.locked}
                        onChange={(event) => setVisualDNA({ ...visualDNA, [key]: event.target.value })}
                      />
                    </label>
                  ))}
                </div>
              )}
              {visualDNA && <small>{visualDNA.locked ? "Locked: story rebuilds preserve this direction." : "Editable. Remix one dimension or remix all; rebuild the storyboard after changes."}</small>}
            </section>
            <div className="creative-brief">
              <label>
                STORY MODE
                <select
                  value={storyMode}
                  onChange={(e) => setStoryMode(e.target.value)}
                >
                  <option value="Still Image Lyric Montage">Still Image Lyric Montage — Simple</option>
                  <option value="Narrative Film">Narrative Film</option>
                  <option value="Romance">Romance</option>
                  <option value="Performance">Performance</option>
                  <option value="Dream / Abstract">Dream / Abstract</option>
                  <option value="Mixed">Mixed — Story + Performance</option>
                </select>
              </label>
              <label>
                MAIN CHARACTER
                <select
                  value={mainCharacter}
                  onChange={(e) => setMainCharacter(e.target.value)}
                >
                  <option value="Man">M — Man</option>
                  <option value="Woman">F — Woman</option>
                  <option value="Both">Both — Man + Woman</option>
                </select>
              </label>
              <label>
                CHARACTER ETHNICITY
                <select
                  value={ethnicity}
                  onChange={(e) => setEthnicity(e.target.value)}
                >
                  <option value="Unspecified">Not specified</option>
                  <option value="Chinese">Chinese</option>
                  <option value="Korean">Korean</option>
                  <option value="Japanese">Japanese</option>
                  <option value="Asian">Asian — general</option>
                  <option value="Southeast Asian">Southeast Asian</option>
                  <option value="South Asian">South Asian</option>
                  <option value="Black">Black / African descent</option>
                  <option value="White">White / European descent</option>
                  <option value="Latino">Latino / Hispanic</option>
                  <option value="Middle Eastern">Middle Eastern / North African</option>
                  <option value="Indigenous">Indigenous</option>
                  <option value="Mixed">Mixed / Multiracial</option>
                </select>
              </label>
              <label>
                ADDITIONAL VISUAL PROMPT
                <textarea
                  value={additionalVisualPrompt}
                  onChange={(e) => setAdditionalVisualPrompt(e.target.value)}
                  placeholder="Example: 1990s Shanghai, rainy neon streets, red umbrella, intimate cinematic realism…"
                />
              </label>
              <label className="theme-premise">
                STORY PREMISE / THEME — OPTIONAL, BUT AUTHORITATIVE
                <button
                  type="button"
                  onClick={() => {
                    const expeditionDna = builtInVisualDnaPresets.find((preset) => preset.name === "Northern Expedition · Against the Wind");
                    const expeditionShots = posePromptPresets.find((preset) => preset.id === "northern-expedition-against-wind");
                    setTitle("逆风北伐");
                    setLyrics(NORTHERN_EXPEDITION_LYRICS);
                    setGenre("Cinematic Guofeng Historical Epic");
                    setMood("Determined · Defiant · Triumphant");
                    setVoice("Powerful mature low male vocal");
                    setTempo(84);
                    setDetails("cinematic Three Kingdoms guofeng war anthem, mature low male vocal, low male military choir, war drums, guqin, xiao, pipa, erhu, restrained suona, bronze percussion, sweeping orchestral strings, cold northern wind, explosive chorus, victorious dawn ending");
                    setStoryMode("Narrative Film");
                    setMainCharacter("Man");
                    setEthnicity("Chinese");
                    setShotCount(14);
                    setVisualIdentityId("northern-expedition-zhuge-liang");
                    if (expeditionDna) setVisualDNA({
                      ...expeditionDna.dna,
                      worldDesign: `${expeditionDna.dna.worldDesign}. Huang Zhong appears only at the supernatural turning point as a dignified deceased veteran archer leading disciplined spirits of fallen Shu soldiers through snow, ink mist and restrained warm-gold dust; the living and dead remain visually distinct.`,
                      editingComposition: `${expeditionDna.dna.editingComposition}. Reserve shots 9–10 for Huang Zhong's ghost-army manifestation and arrow-led advance; dissolve the spirits into the living banners before the final chorus.`,
                      imageTexture: `${expeditionDna.dna.imageTexture}. Ghost material is pale ink translucency, snow and restrained warm-gold particulate edges—solemn historical fantasy, never horror, skeletons, rot, saturated cyan game energy or duplicate clones.`,
                    });
                    setStoryPremise(`${NORTHERN_EXPEDITION_PREMISE}\n\n${HUANG_ZHONG_GHOST_ARMY_DNA}`);
                    setAdditionalVisualPrompt(`${expeditionShots?.prompt || ""}\n\n${HUANG_ZHONG_GHOST_ARMY_DNA}`);
                    setEnglishTitle("AGAINST THE WIND · THE NORTHERN EXPEDITION");
                    setCoverPromotion("IF FATE WILL NOT YIELD, WE CARVE THE ROAD");
                    setPromoDescription("A cinematic Three Kingdoms anthem about Zhuge Liang leading Shu north against wind, doubt and destiny.");
                    setCoverArtPrompt("Original premium Chinese historical-fantasy film poster for 逆风北伐. Foreground: face-locked Zhuge Liang in indigo war robes and a silver-gray crane cloak, three-quarter profile, calmly pointing a closed feather fan north. Midground: deceased veteran Huang Zhong plants a massive bow in the snow as distinct Shu spirit archers resolve behind him. Background: an immense oath-bound ghost army extends through Qishan like a pale ink landscape, gradually dissolving into rice-paper brush marks and restrained warm-gold mineral dust; distant living Shu banners continue toward dawn. Strong near-real/far-ink depth gradient, moon-white, ink gray, old bronze, muted ochre and pale gold, expanding clean dawn sky for title. Epic ancestral scale but entirely original Chinese design; no green spectral warriors, copied fantasy-film armor, skeletons, horror, game aura, collage, extra text, logos or watermark.");
                    setCameraPreset("northern-expedition-cinematic");
                    setStoryTreatment("");
                    setStoryboard([]);
                    setTestImageReady(false);
                    setAiMessage("✓ 逆风北伐 preset applied: Three Kingdoms DNA + KG techniques + Zhuge Liang/Jiang Wei/Wei Yan/赵云 continuity + Huang Zhong's dignified ghost army in shots 9–10 + 14-shot northward camera grammar. Develop the storyboard, generate images, then review the mandatory camera-only proof.");
                  }}
                >
                  APPLY NORTHERN EXPEDITION · 应用逆风北伐
                </button>
                <button
                  type="button"
                  onClick={() => {
                    const seriesDna = builtInVisualDnaPresets.find((preset) => preset.name === "Three Kingdoms · Historical Series Cinema");
                    const seriesShots = posePromptPresets.find((preset) => preset.id === "three-kingdoms-episode-sequence");
                    setStoryMode("Narrative Film");
                    setMainCharacter("Both");
                    setEthnicity("Chinese");
                    setShotCount(14);
                    setVisualIdentityId("three-kingdoms-historical-series");
                    if (seriesDna) setVisualDNA({ ...seriesDna.dna });
                    setStoryPremise(THREE_KINGDOMS_SERIES_PREMISE);
                    setAdditionalVisualPrompt(seriesShots?.prompt || "");
                    setEnglishTitle("THREE KINGDOMS");
                    setCoverPromotion("");
                    setStoryTreatment("");
                    setStoryboard([]);
                    setTestImageReady(false);
                    setAiMessage("✓ Reusable Three Kingdoms series preset applied. Add this episode's English promotion line, then develop its unique storyboard.");
                  }}
                >
                  APPLY THREE KINGDOMS SERIES · 应用三国志系列
                </button>
                <button
                  type="button"
                  onClick={() => {
                    const changbanDna = builtInVisualDnaPresets.find((preset) => preset.name === "Changban · White Rider Rescue");
                    const changbanShots = posePromptPresets.find((preset) => preset.id === "changban-white-rider-sequence");
                    setStoryMode("Narrative Film");
                    setMainCharacter("Male");
                    setEthnicity("Chinese");
                    setShotCount(14);
                    setVisualIdentityId("changban-white-rider");
                    if (changbanDna) setVisualDNA({ ...changbanDna.dna });
                    setStoryPremise(CHANGBAN_WHITE_RIDER_PREMISE);
                    setAdditionalVisualPrompt(changbanShots?.prompt || "");
                    setEnglishTitle("THE WHITE RIDER OF CHANGBAN");
                    setCoverPromotion("ONE RIDER · TEN THOUSAND BLADES");
                    setStoryTreatment("");
                    setStoryboard([]);
                    setTestImageReady(false);
                    setAiMessage("✓ Changban White Rider preset applied: Zhao Yun, white horse, silver spear, secured infant, reverse-flow battle grammar and 14 distinct shots. Load a Zhao Yun identity reference if desired, then click DEVELOP STORYBOARD.");
                  }}
                >
                  APPLY CHANGBAN WHITE RIDER · 应用长坂白袍孤骑
                </button>
                <button
                  type="button"
                  onClick={() => {
                    const redCliffsDna = builtInVisualDnaPresets.find((preset) => preset.name === "Red Cliffs · Ensemble War Cinema");
                    const redCliffsShots = posePromptPresets.find((preset) => preset.id === "red-cliffs-ensemble-sequence");
                    setStoryMode("Narrative Film");
                    setMainCharacter("Both");
                    setEthnicity("Chinese");
                    setShotCount(14);
                    setVisualIdentityId("red-cliffs-historical-epic");
                    if (redCliffsDna) setVisualDNA({ ...redCliffsDna.dna });
                    setStoryPremise(RED_CLIFFS_DIRECTOR_PREMISE);
                    setAdditionalVisualPrompt(redCliffsShots?.prompt || "");
                    setEnglishTitle("THREE KINGDOMS");
                    setCoverPromotion("BATTLE OF RED CLIFFS · 208 CE");
                    setStoryTreatment("");
                    setStoryboard([]);
                    setTestImageReady(false);
                    setAiMessage("✓ Red Cliffs ensemble preset applied: 4 face-locked heroes, 2 faction crowd systems, 14 varied shots, historical Visual ID and Style DNA. Load any hero references you want, then click DEVELOP STORYBOARD.");
                  }}
                >
                  APPLY RED CLIFFS ENSEMBLE DIRECTOR · 应用赤壁群像导演
                </button>
                <textarea
                  value={storyPremise}
                  onChange={(e) => setStoryPremise(e.target.value)}
                  placeholder="Paste the story setup, mystery, relationship history, turning point, and ending truth. Example: years after a disappearance at sea, a signal returns only at high tide…"
                />
                <small>The director preserves these story facts and uses Story theme / motif reference images only in shots where they belong.</small>
              </label>
            </div>
            <div style={{ display: "flex", gap: 8, margin: "18px 0 10px", padding: 6, border: "2px solid var(--ink)", background: "#fff" }}>
              <button type="button" className={characterWorkspace === "cast" ? "active" : ""} onClick={() => setCharacterWorkspace("cast")} style={{ flex: 1, padding: 12, fontWeight: 900 }}>
                MV CAST · LOAD FROM LIBRARY
              </button>
              <button type="button" className={characterWorkspace === "studio" ? "active" : ""} onClick={() => setCharacterWorkspace("studio")} style={{ flex: 1, padding: 12, fontWeight: 900 }}>
                CHARACTER STUDIO · CREATE / EDIT
              </button>
            </div>
            {characterWorkspace === "studio" && <div className="character-library">
              <div>
                <span>CHARACTER LIBRARY</span>
                <b>Generate a reusable multi-view identity sheet</b>
                <small>Front · three-quarter · side profile · full body. Saved in this song folder and automatically added as a shot reference.</small>
              </div>
              <section style={{ gridColumn: "1 / -1", border: "2px solid var(--ink)", background: "#eef4ff", padding: 14, display: "grid", gap: 12 }}>
                <div><span>COUPLE BUILDER</span><br /><b>Merge one male identity + one female identity into one reusable couple sheet</b><br /><small>Each person keeps their own face, hairstyle, accessories and original clothing. The result is saved permanently and can be selected directly in Quick MV.</small></div>
                <label>COUPLE NAME<input value={coupleName} onChange={(event) => setCoupleName(event.target.value)} placeholder="Lead Couple, Summer Couple…" /></label>
                <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
                  {(["male", "female"] as const).map((member) => {
                    const source = member === "male" ? coupleMaleSource : coupleFemaleSource;
                    const inputRef = member === "male" ? coupleMaleInput : coupleFemaleInput;
                    const selectedLibraryFilename = source
                      ? characterFileLibrary.find((filename) => characterLibraryBasename(filename) === source.file.name) || ""
                      : "";
                    return <section key={member} style={{ border: "1px solid var(--ink)", background: "#fff", padding: 12, display: "grid", gap: 8 }}>
                      <b>{member === "male" ? "1 · MALE IDENTITY" : "2 · FEMALE IDENTITY"}</b>
                      <button type="button" onClick={() => inputRef.current?.click()}>{source ? "BROWSE / CHANGE IMAGE…" : "BROWSE IMAGE…"}</button>
                      <input hidden ref={inputRef} type="file" accept="image/jpeg,image/png,image/webp" onChange={(event) => {
                        const file = event.target.files?.[0];
                        if (!file) return;
                        const asset = { file, url: URL.createObjectURL(file) };
                        if (member === "male") setCoupleMaleSource(asset); else setCoupleFemaleSource(asset);
                        setAiMessage(`✓ ${member === "male" ? "Male" : "Female"} couple identity selected: ${file.name}`);
                        event.target.value = "";
                      }} />
                      <select value={selectedLibraryFilename} onChange={(event) => void loadCoupleLibraryImage(event.target.value, member)}>
                        <option value="" disabled>{characterFileLibrary.length ? "OR SELECT FROM CHARACTER FOLDER…" : "REFRESH CHARACTER FOLDER FIRST"}</option>
                        {characterFileLibrary.filter((filename) => characterLibraryKind(filename) === "character" && !/(?:^|[-_\s])duo(?:[-_\s.]|$)/i.test(characterLibraryBasename(filename))).map((filename) => <option key={`${member}-${filename}`} value={filename}>{characterLibraryBasename(filename)}</option>)}
                      </select>
                      {source
                        ? <div style={{ display: "flex", gap: 8, alignItems: "center" }}><img src={source.url} alt={`${member} identity`} style={{ width: 72, height: 72, objectFit: "cover", border: "2px solid var(--ink)" }} /><span><strong>✓ SELECTED</strong><br /><small>{source.file.name}</small></span></div>
                        : <small style={{ color: "#9b1c1c" }}>Not selected yet.</small>}
                    </section>;
                  })}
                </div>
                <button type="button" disabled={aiBusy || !coupleMaleSource || !coupleFemaleSource} onClick={() => void generateCoupleSet()}>
                  {aiBusy ? "GENERATING COUPLE…" : coupleMaleSource && coupleFemaleSource ? "CREATE + SAVE COUPLE IDENTITY ✦" : "SELECT MALE + FEMALE, THEN CREATE ✦"}
                </button>
                <small><b>MODEL:</b> GPT Image 2 is used automatically because Couple Builder requires both identity references in the same request.</small>
                {coupleResult && <section style={{ border: "3px solid var(--ink)", background: "#fff", padding: 12, display: "grid", gap: 10 }}>
                  <b>✓ SAVED COUPLE IDENTITY</b>
                  <img src={coupleResult.url} alt="Generated reusable couple identity sheet" style={{ width: "100%", maxHeight: 420, objectFit: "contain", background: "#eee" }} />
                  <small>{coupleResult.file.name} · saved in CHARACTER · SINGLESHOT FOLDER · loaded into Quick MV</small>
                </section>}
              </section>
              <label>
                DEFAULT PRESET
                <select defaultValue="" onChange={(e) => applyCharacterPreset(e.target.value)}>
                  <option value="" disabled>Choose a character…</option>
                  {builtInCharacterPresets.map((preset) => <option key={preset.name} value={preset.name}>{preset.name}</option>)}
                </select>
              </label>
              <label>
                SAVED CHARACTERS
                <select defaultValue="" onChange={(e) => loadSavedCharacter(e.target.value)}>
                  <option value="" disabled>{savedCharacters.length ? "Load a saved identity…" : "No saved characters yet"}</option>
                  {savedCharacters.map((character) => <option key={character.id} value={character.id}>{character.name} · {character.role}</option>)}
                </select>
              </label>
              <label>
                CHARACTER NAME
                <input value={characterName} onChange={(e) => setCharacterName(e.target.value)} placeholder="Lead, Mei, Jian…" />
              </label>
              <label>
                ROLE
                <select value={characterRole} onChange={(e) => setCharacterRole(e.target.value)}>
                  <option>Female lead</option><option>Male lead</option><option>Supporting character</option><option>Child character</option>
                </select>
              </label>
              <label>
                WARDROBE PALETTE
                <select value={characterWardrobe} onChange={(e) => {
                  const value = e.target.value;
                  setCharacterWardrobe(value);
                  const label = wardrobePresets.find(([id]) => id === value)?.[1];
                  if (value === "keep-original") {
                    setWardrobeSource(null);
                    setReferences((current) => current.filter((item) => item.role !== "Wardrobe reference — mandatory clothing only"));
                    setAiMessage("✓ Keeping the original clothing from the selected character identity. Separate wardrobe references were detached.");
                  } else {
                    setAiMessage(value ? `✓ Wardrobe changed to ${label}. This overrides clothing in the preset and uploaded photo.` : "Using the wardrobe from the saved character or character preset.");
                  }
                }}>
                  {wardrobePresets.map(([id, label]) => <option key={id || "default"} value={id}>{label}</option>)}
                </select>
              </label>
              <label>
                HAIRSTYLE LOCK
                <select value={characterHairstyle} onChange={(e) => {
                  setCharacterHairstyle(e.target.value);
                  const label = hairstylePresets.find(([id]) => id === e.target.value)?.[1];
                  setAiMessage(`✓ Hairstyle locked: ${label}. Wardrobe images cannot change it.`);
                }}>
                  {hairstylePresets.map(([id, label]) => <option key={id || "source"} value={id}>{label}</option>)}
                </select>
              </label>
              <label className="character-description">
                LOCKED APPEARANCE
                <textarea value={characterDescription} onChange={(e) => setCharacterDescription(e.target.value)} placeholder="Age, face shape, eyes, hairstyle, build, exact wardrobe and colors, distinctive details…" />
              </label>
              <div className="character-source" style={{ gridColumn: "1 / -1", display: "grid", gridTemplateColumns: "1fr 1fr", gap: 14, alignItems: "stretch" }}>
                <section style={{ border: "1px solid var(--ink)", background: "#f7f9fc", padding: 14, display: "grid", gap: 9 }}>
                  <b>1 · CHARACTER IDENTITY</b>
                  <small>Select immediately from any folder:</small>
                  <button type="button" onClick={() => characterSourceInput.current?.click()} style={{ border: 0, background: "var(--ink)", color: "#fff", padding: 12, font: "900 11px Arial", cursor: "pointer" }}>
                    {characterSource ? "BROWSE / CHANGE CHARACTER IMAGE…" : "BROWSE CHARACTER IMAGE…"}
                  </button>
                  <small>Or use the reusable folder:</small>
                  <div style={{ display: "flex", flexWrap: "wrap", gap: 7 }}>
                    <button type="button" onClick={async () => {
                      try { await readJson(await fetch(`${BRIDGE_URL}/open-character-library`)); setAiMessage("Character folder opened. Drop images there, return to the app, click Refresh, then choose the filename below."); }
                      catch (error) { setAiMessage(error instanceof Error ? error.message : "Could not open the character folder."); }
                    }}>OPEN CHARACTER FOLDER ↗</button>
                    <button type="button" onClick={refreshCharacterFileLibrary}>REFRESH</button>
                  </div>
                  <select value="" onChange={(event) => void loadCharacterLibraryImage(event.target.value)}>
                    <option value="" disabled>{characterFileLibrary.length ? "SELECT CHARACTER FROM FOLDER…" : "FOLDER EMPTY — ADD IMAGES, THEN REFRESH"}</option>
                    {characterFileLibrary.filter((filename) => characterLibraryKind(filename) === "character").map((filename) => <option key={filename} value={filename}>{characterLibraryBasename(filename)}</option>)}
                  </select>
                  {characterSource && <div style={{ display: "flex", alignItems: "center", gap: 9 }}><img src={characterSource.url} alt="Selected character identity" style={{ width: 64, height: 64, objectFit: "cover", border: "2px solid var(--ink)" }} /><strong>SELECTED: {characterSource.file.name}</strong></div>}
                </section>
                <section style={{ border: "1px solid var(--ink)", background: "#fffbed", padding: 14, display: "grid", gap: 9 }}>
                  <b>2 · WARDROBE REFERENCE</b>
                  <small>Select immediately from any folder:</small>
                  <button type="button" onClick={() => wardrobeSourceInput.current?.click()} style={{ border: 0, background: "var(--ink)", color: "var(--acid)", padding: 12, font: "900 11px Arial", cursor: "pointer" }}>
                    {wardrobeSource ? "BROWSE / CHANGE WARDROBE IMAGE…" : "BROWSE WARDROBE IMAGE…"}
                  </button>
                  <input
                    hidden
                  ref={wardrobeSourceInput}
                  type="file"
                  accept="image/jpeg,image/png,image/webp"
                  onChange={(event) => {
                    const file = event.target.files?.[0];
                    if (!file) return;
                    const asset = { file, url: URL.createObjectURL(file) };
                    setWardrobeSource(asset);
                    setCharacterWardrobe("wardrobe-reference");
                    setReferences((current) => [
                      ...current.filter((item) => item.role !== "Wardrobe reference — mandatory clothing only"),
                      { ...asset, role: "Wardrobe reference — mandatory clothing only" },
                    ].slice(0, 8));
                    setAiMessage(`✓ Wardrobe Reference mode activated: ${file.name}. It will control clothing only, not character identity or hair.`);
                    event.target.value = "";
                  }}
                />
                  <small>Or use the reusable folder:</small>
                  <div style={{ display: "flex", flexWrap: "wrap", gap: 7 }}>
                    <button type="button" onClick={async () => {
                      try { await readJson(await fetch(`${BRIDGE_URL}/open-wardrobe`)); setAiMessage("Clothes folder opened. Drop images there, return to the app, click Refresh, then choose the filename below."); }
                      catch (error) { setAiMessage(error instanceof Error ? error.message : "Could not open the clothes folder."); }
                    }}>OPEN CLOTHES FOLDER ↗</button>
                    <button type="button" onClick={refreshWardrobeLibrary}>REFRESH</button>
                  </div>
                  <select value="" onChange={(event) => void loadWardrobeImage(event.target.value)}>
                    <option value="" disabled>{wardrobeLibrary.length ? "SELECT WARDROBE FROM FOLDER…" : "FOLDER EMPTY — ADD IMAGES, THEN REFRESH"}</option>
                    {wardrobeLibrary.map((filename) => <option key={filename} value={filename}>{filename}</option>)}
                  </select>
                  {wardrobeSource && <div style={{ display: "flex", alignItems: "center", gap: 9 }}><img src={wardrobeSource.url} alt="Selected clothing style" style={{ width: 64, height: 64, objectFit: "cover", border: "2px solid var(--acid)" }} /><strong>SELECTED: {wardrobeSource.file.name}</strong></div>}
                </section>
                <input
                  hidden
                  ref={characterSourceInput}
                  type="file"
                  accept="image/*"
                  onChange={(event) => {
                    const file = event.target.files?.[0];
                    if (!file) return;
                    const asset = { file, url: URL.createObjectURL(file) };
                    const saved = loadCharacterTextForImage(file.name);
                    setCharacterSource(asset);
                    const role = namedCharacterRole(saved?.role || characterRole, saved?.name || characterName);
                    setReferences((current) => [...current.filter((item) => item.file.name !== file.name), { ...asset, role }].slice(0, 8));
                    setAiMessage(saved ? `✓ Character identity and saved character text added to the active cast: ${file.name}` : `✓ Character identity photo added to the active cast: ${file.name}. Reference-locked character text was added automatically.`);
                    event.target.value = "";
                  }}
                />
              </div>
              <div style={{ display: "flex", flexWrap: "wrap", gap: 9, alignItems: "center" }}>
                <button type="button" disabled={aiBusy} onClick={() => void generateCharacterSet()} aria-describedby="character-generation-status">
                  {aiBusy ? "GENERATING…" : "GENERATE + ADD CHARACTER TO CAST ✦"}
                </button>
                <button type="button" disabled={aiBusy} onClick={beginNewCharacter}>＋ ADD ANOTHER CHARACTER</button>
                <strong>{references.filter((item) => isCharacterReferenceRole(item.role)).length} ACTIVE CAST MEMBER{references.filter((item) => isCharacterReferenceRole(item.role)).length === 1 ? "" : "S"}</strong>
              </div>
              <div id="character-generation-status" role="status" aria-live="polite" style={{ gridColumn: "1 / -1", padding: 10, border: "1px solid var(--ink)", background: aiBusy ? "#fff4a8" : "#f7f9fc", fontWeight: 700 }}>
                {aiMessage || "Ready. Add a project title and either an identity image or Locked Appearance, then generate."}
              </div>
            </div>}
            {characterWorkspace === "cast" && <div className="cast-builder">
              <div className="cast-builder-head">
                <span>MV CAST · LOAD PREPARED CHARACTERS</span>
                <b>Choose reusable character sheets from the library. Their face, hairstyle, body proportions, and clothing are locked during image generation.</b>
                <button onClick={() => referenceInput.current?.click()} disabled={references.length >= 8}>
                  ＋ ADD REFERENCE IMAGES
                </button>
              </div>
              <div style={{ display: "grid", gridTemplateColumns: "auto auto auto minmax(240px,1fr)", gap: 8, alignItems: "end", marginTop: 14, padding: 12, border: "2px solid var(--ink)", background: "#e8f0fa" }}>
                <strong style={{ gridColumn: "1 / -1", font: "900 12px Arial" }}>LOAD CHARACTER DIRECTLY FROM LIBRARY</strong>
                <small style={{ gridColumn: "1 / -1" }}><b>Saved Character Sets</b> are browser-local metadata. <b>Character Folder files</b> are the permanent reusable library and remain available after an IP/browser change.</small>
                <label style={{ gridColumn: "1 / -1", font: "900 10px Arial" }}>SAVED CHARACTER SETS
                  <select defaultValue="" disabled={!savedCharacters.length || references.length >= 8} onChange={(event) => { loadSavedCharacter(event.target.value, true); event.target.value = ""; }} style={{ display: "block", width: "100%", marginTop: 5, padding: 9 }}>
                    <option value="" disabled>{savedCharacters.length ? "CHOOSE A SAVED CHARACTER…" : "NO SAVED CHARACTER SETS — CREATE ONE IN CHARACTER STUDIO"}</option>
                    {savedCharacters.map((character) => <option key={character.id} value={character.id}>{character.name} · {character.role}</option>)}
                  </select>
                </label>
                <button type="button" onClick={async () => {
                  try { await readJson(await fetch(`${BRIDGE_URL}/open-character-library`)); setAiMessage("Character folder opened. Add images there, return to the app, click Refresh, then select one below."); }
                  catch (error) { setAiMessage(error instanceof Error ? error.message : "Could not open the character folder."); }
                }}>OPEN CHARACTER FOLDER ↗</button>
                <button type="button" onClick={refreshCharacterFileLibrary}>REFRESH</button>
                <label style={{ font: "900 10px Arial" }}>ASSIGN ROLE
                  <select value={characterRole} onChange={(event) => setCharacterRole(event.target.value)} style={{ display: "block", marginTop: 5, padding: 7 }}>
                    <option>Female lead</option><option>Male lead</option><option>Supporting character</option><option>Child character</option>
                  </select>
                </label>
                <label style={{ font: "900 10px Arial" }}>SELECT CHARACTER TO ADD
                  <select value="" disabled={!characterFileLibrary.length || references.length >= 8} onChange={(event) => void loadCharacterLibraryImage(event.target.value)} style={{ display: "block", width: "100%", marginTop: 5, padding: 7 }}>
                    <option value="" disabled>{characterFileLibrary.length ? "CHOOSE CHARACTER FROM FOLDER…" : "FOLDER EMPTY — ADD IMAGES, THEN REFRESH"}</option>
                    {characterFileLibrary.filter((filename) => characterLibraryKind(filename) === "character").map((filename) => <option key={filename} value={filename}>{characterLibraryBasename(filename)}</option>)}
                  </select>
                </label>
              </div>
              <div style={{ marginTop: 10, padding: 12, border: "2px solid var(--ink)", background: "#f7f9fc" }}>
                <strong style={{ display: "block", marginBottom: 4, font: "900 12px Arial" }}>PERMANENT REFERENCE LIBRARY · CATEGORIZED · NEWEST FIRST</strong>
                <small style={{ display: "block", marginBottom: 10 }}>Files in <b>singleshot</b> load as character identities; <b>pose</b> files load as pose/action-only guides; <b>visualstyle</b> files load as visual-style guides. Top-level generated sheets remain character identities.</small>
                {!characterFileLibrary.length && <small>No character images found on disk. Click Refresh after adding or generating one.</small>}
                {(["character", "pose", "visualstyle"] as const).map((kind) => {
                  const files = characterFileLibrary.filter((filename) => characterLibraryKind(filename) === kind);
                  if (!files.length) return null;
                  const heading = kind === "character" ? "CHARACTERS · GENERATED SETS + SINGLESHOT" : kind === "pose" ? "POSE / ACTION ONLY" : "VISUAL STYLE";
                  return <details key={kind} style={{ marginTop: 9, border: "1px solid var(--ink)", background: "#fff" }}>
                    <summary style={{ padding: 11, cursor: "pointer", font: "900 11px Arial", background: kind === "pose" ? "#fff0f2" : kind === "visualstyle" ? "#f5efff" : "#effaf4" }}>{heading} · {files.length} <span style={{ float: "right" }}>OPEN ▾</span></summary>
                    <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(155px, 1fr))", gap: 10, maxHeight: 520, overflowY: "auto", padding: 10, borderTop: "1px solid var(--ink)" }}>
                      {files.map((filename) => (
                        <button key={filename} type="button" disabled={references.length >= 8} title={references.length >= 8 ? "Remove one active reference first." : `Load as ${characterLibraryLabel(filename)}`} onClick={() => void loadCharacterLibraryImage(filename)} style={{ padding: 7, background: "white", color: "var(--ink)", textAlign: "left", overflow: "hidden" }}>
                          <img src={`${BRIDGE_URL}/character-library-asset?name=${encodeURIComponent(filename)}`} alt={filename} loading="lazy" style={{ width: "100%", aspectRatio: "16 / 10", objectFit: "cover", display: "block", marginBottom: 6, border: "1px solid var(--ink)" }} />
                          <span style={{ display: "block", marginBottom: 4, color: kind === "pose" ? "#b00020" : kind === "visualstyle" ? "#5b2aa8" : "#075d35", font: "900 9px Arial" }}>{characterLibraryLabel(filename)}</span>
                          <span style={{ display: "block", font: "800 10px Arial", overflowWrap: "anywhere" }}>{characterLibraryBasename(filename)}</span>
                        </button>
                      ))}
                    </div>
                  </details>;
                })}
              </div>
              <div style={{ marginTop: 10, padding: 12, border: "2px solid var(--ink)", background: "#fffbed", display: "grid", gap: 7 }}>
                <label style={{ font: "900 11px Arial" }}>
                  CHARACTER TEXT USED IN IMAGE GENERATION
                  <textarea
                    value={characterDescription}
                    onChange={(event) => setCharacterDescription(event.target.value)}
                    placeholder="Describe the selected character's age, face, build, hairstyle, wardrobe, colors, and continuity details…"
                    style={{ display: "block", width: "100%", minHeight: 92, marginTop: 7 }}
                  />
                </label>
                <small>
                  <b>Active identity:</b> {characterName || "Lead"} · {characterRole}
                  {characterSource ? ` · reference image: ${characterSource.file.name}` : " · no character reference image selected"}
                </small>
                <small>
                  This is the same Locked Appearance text sent to Test One Image, Generate Images, selective regeneration, and storyboard generation. Changes here update Locked Appearance above immediately.
                </small>
              </div>
              <div style={{ display: "grid", gridTemplateColumns: "auto auto auto minmax(220px,1fr)", gap: 8, alignItems: "end", marginTop: 14, padding: 12, border: "1px solid var(--ink)", background: "#fff" }}>
                <button type="button" disabled={references.length >= 8} onClick={() => supportSourceInput.current?.click()} style={{ gridColumn: "1 / -1", border: 0, background: "var(--ink)", color: "var(--acid)", padding: 13, font: "900 12px Arial", cursor: "pointer" }}>
                  ＋ ADD {supportRole.toUpperCase()} IMAGE…
                </button>
                <input
                  hidden
                  ref={supportSourceInput}
                  type="file"
                  accept="image/jpeg,image/png,image/webp"
                  multiple
                  onChange={(event) => {
                    const files = Array.from(event.target.files || []);
                    if (!files.length) return;
                    setReferences((current) => [...current, ...files.map((file) => ({ file, url: URL.createObjectURL(file), role: supportRole }))].slice(0, 8));
                    setAiMessage(`✓ Added ${files.length} ${supportRole} reference image${files.length === 1 ? "" : "s"}. Rebuild the storyboard to assign them to relevant shots.`);
                    event.target.value = "";
                  }}
                />
                <button type="button" onClick={async () => {
                  try { await readJson(await fetch(`${BRIDGE_URL}/open-support-library`)); setAiMessage("Support-elements folder opened. Put location, prop, motif, style, crowd, or fighting-pose images there, return here, then click Refresh."); }
                  catch (error) { setAiMessage(error instanceof Error ? error.message : "Could not open the support-elements folder."); }
                }}>OPEN SUPPORT ELEMENTS FOLDER ↗</button>
                <button type="button" onClick={refreshSupportLibrary}>REFRESH</button>
                <label style={{ font: "900 10px Arial" }}>USE AS
                  <select value={supportRole} onChange={(event) => setSupportRole(event.target.value)} style={{ display: "block", marginTop: 5, padding: 7 }}>
                    <option>Location</option><option>Prop / object</option><option>Story theme / motif</option><option>Visual style</option><option>Crowd / group</option><option>Pose / action only</option>
                  </select>
                </label>
                <label style={{ font: "900 10px Arial" }}>SELECT IMAGE FROM LIBRARY
                  <select value="" disabled={!supportLibrary.length || references.length >= 8} onChange={(event) => void loadSupportImage(event.target.value)} style={{ display: "block", width: "100%", marginTop: 5, padding: 7 }}>
                    <option value="" disabled>{supportLibrary.length ? "CHOOSE LOCATION / PROP / POSE IMAGE…" : "FOLDER EMPTY — ADD IMAGES, THEN REFRESH"}</option>
                    {supportLibrary.map((filename) => <option key={filename} value={filename}>{filename}</option>)}
                  </select>
                </label>
              </div>
              <section style={{ marginTop: 14, border: "3px solid var(--ink)", background: "#f3ecff", padding: 14, display: "grid", gap: 12 }}>
                <div style={{ display: "flex", justifyContent: "space-between", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
                  <div><b>CREATION STUDIO · MOVIE CLIP REFERENCES</b><br /><small>Extract eight still frames, select the strongest ones, assign their purpose, and save them for reuse.</small></div>
                  <button type="button" disabled={clipBusy} onClick={() => clipInput.current?.click()}>{clipBusy ? "EXTRACTING…" : "＋ ADD MOVIE CLIP…"}</button>
                  <input hidden ref={clipInput} type="file" accept="video/mp4,video/quicktime,video/x-m4v,video/webm,video/x-matroska" onChange={(event) => { const file = event.target.files?.[0]; if (file) void extractClipFrames(file); event.target.value = ""; }} />
                </div>
                {clipFrames.length > 0 && <>
                  <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(150px,1fr))", gap: 10 }}>
                    {clipFrames.map((frame, index) => {
                      const selected = selectedClipFrames.includes(index);
                      return <button key={frame.name} type="button" onClick={() => setSelectedClipFrames((current) => selected ? current.filter((item) => item !== index) : [...current, index])} style={{ padding: 6, border: selected ? "4px solid #ff375f" : "2px solid var(--ink)", background: selected ? "#fff1f4" : "#fff", cursor: "pointer" }}>
                        <img src={frame.data_url} alt={`Movie frame at ${frame.timestamp} seconds`} style={{ display: "block", width: "100%", aspectRatio: "16/9", objectFit: "cover" }} />
                        <span style={{ display: "block", marginTop: 5, font: "900 10px Arial" }}>{selected ? "✓ SELECTED" : "SELECT"} · {frame.timestamp.toFixed(1)}s</span>
                      </button>;
                    })}
                  </div>
                  <div style={{ display: "flex", gap: 10, alignItems: "end", flexWrap: "wrap" }}>
                    <label style={{ font: "900 10px Arial" }}>SAVE AND USE AS
                      <select value={clipFrameRole} onChange={(event) => setClipFrameRole(event.target.value)} style={{ display: "block", marginTop: 5, padding: 8 }}>
                        <option>Visual style</option><option>Location</option><option>Pose / action only</option><option>Female lead</option><option>Male lead</option><option>Supporting character</option><option>Wardrobe reference — mandatory clothing only</option><option>Prop / object</option><option>Story theme / motif</option>
                      </select>
                    </label>
                    <button type="button" disabled={clipBusy || !selectedClipFrames.length || references.length >= 8} onClick={() => void saveSelectedClipFrames()}>
                      SAVE {selectedClipFrames.length || "SELECTED"} FRAME{selectedClipFrames.length === 1 ? "" : "S"} + ADD TO REFERENCES
                    </button>
                    <small>{Math.max(0, 8 - references.length)} reference slots available.</small>
                  </div>
                </>}
              </section>
              <div className="cast-builder-list">
                {references.map((item, index) => (
                  <div className="reference-chip" key={`${item.file.name}-${index}`}>
                    <img
                      src={item.url}
                      alt={`Generation reference ${index + 1}`}
                      title="Click to zoom character reference"
                      onClick={() => setZoomedReferenceIndex(index)}
                    />
                    <span>{index + 1}</span>
                    <button
                      aria-label={`Remove reference ${index + 1}`}
                      onClick={() => setReferences((current) => current.filter((_, i) => i !== index))}
                    >×</button>
                    <select
                      aria-label={`Role for reference ${index + 1}`}
                      value={item.role}
                      onChange={(e) => {
                        setReferences((current) => current.map((reference, i) =>
                          i === index ? { ...reference, role: e.target.value } : reference
                        ));
                        if (storyboard.length) setAiMessage("Role changed. Rebuild the storyboard before generating images.");
                      }}
                    >
                      {!characterRoleKinds.includes(item.role as typeof characterRoleKinds[number]) && isCharacterReferenceRole(item.role) && <option value={item.role}>{item.role}</option>}
                      <option>Male lead</option><option>Female lead</option>
                      <option>Supporting character</option><option>Child character</option>
                      <option>Crowd / group</option><option>Location</option>
                      <option>Visual style</option><option>Prop / object</option>
                      <option>Story theme / motif</option><option>Pose / action only</option>
                    </select>
                  </div>
                ))}
                {!references.length && <p>No references loaded. The director will define and lock the cast and world from your title, lyrics, Visual ID, and DNA.</p>}
              </div>
              <small>{references.length}/8 loaded · Character sheets are identity + hair + wardrobe locks. Rebuild the storyboard after changing the cast.</small>
              <input
                hidden ref={referenceInput} type="file" accept="image/*" multiple
                onChange={(e) => { addReferences(e.target.files); e.target.value = ""; }}
              />
            </div>}
            <div className="storyboard-actions">
              <label>
                SHOT COUNT
                <select
                  value={shotCount}
                  onChange={(e) => setShotCount(+e.target.value)}
                >
                  {Array.from({ length: 14 }, (_, index) => index + 1).map(
                    (count) => (
                      <option key={count} value={count}>
                        {count} {count === 1 ? "shot" : "shots"}
                        {count === 10 ? " — recommended default" : ""}
                      </option>
                    ),
                  )}
                </select>
              </label>
              <label className="model-choice">
                SCENE IMAGE MODEL
                <select
                  value={imageModel}
                  onChange={(e) => setImageModel(e.target.value)}
                >
                  {imageModels.map(([id, name, description]) => (
                    <option key={id} value={id}>
                      {name} — {description}
                    </option>
                  ))}
                </select>
              </label>
              <button disabled={aiBusy} onClick={createStoryboard}>
                {aiBusy ? "WORKING…" : "DEVELOP STORYBOARD →"}
              </button>
            </div>
            <div className="test-image-gate">
              <div>
                <span>IMAGE APPROVAL</span>
                <b>Test one shot before generating the full sequence</b>
                <small className="generation-style-summary">
                  <strong>ACTIVE FOR NEXT GENERATION</strong>
                  VISUAL ID: {visualIdentity?.name || "Custom / None"} · DNA: {visualDNA ? `Seed ${visualDNA.seed}` : "Not set"}
                </small>
                <small>{storyboard.length ? `Ready to test shot ${String(compareShotIndex + 1).padStart(2, "0")}.` : "Develop the storyboard first. The button enables when shots are ready."}</small>
              </div>
              <button disabled={aiBusy} onClick={compareImageModels}>
                {aiBusy ? "WORKING…" : "TEST ONE IMAGE"}
              </button>
            </div>
            {storyboard.length > 0 && (
              <>
                <div className="story-treatment">
                  <label>STORY TREATMENT — EDIT, THEN REBUILD SHOTS IF NEEDED</label>
                  <textarea
                    value={storyTreatment}
                    onChange={(e) => setStoryTreatment(e.target.value)}
                  />
                  <button disabled={aiBusy} onClick={createStoryboard}>
                    REBUILD SHOTS FROM TREATMENT
                  </button>
                </div>
                <div className="visual-bible">
                  <label>LOCKED VISUAL BIBLE</label>
                  <textarea
                    value={visualBible}
                    onChange={(e) => setVisualBible(e.target.value)}
                  />
                </div>
                <div className="test-image-gate" style={{ background: "#f5f0ff", borderColor: "#c9b5eb" }}>
                  <div>
                    <span>BULK SHOT DNA</span>
                    <b>Improve motion for every character shot in one cheap-model call</b>
                    <small>Automatically varies pose families and camera geometry. Scene-only and object-detail shots are skipped.</small>
                  </div>
                  <button type="button" disabled={shotDnaBusy !== null || aiBusy} onClick={buildAllShotDna}>
                    {shotDnaBusy === -1 ? "ANALYZING ALL…" : "BUILD SHOT DNA FOR ALL"}
                  </button>
                </div>
                <div className="shot-list">
                  {storyboard.map((shot, i) => (
                    <article key={i}>
                      <button
                        type="button"
                        className={`shot-select ${selectedShots.includes(i) ? "selected" : ""}`}
                        aria-pressed={selectedShots.includes(i)}
                        onClick={() => setSelectedShots((current) => current.includes(i)
                          ? current.filter((value) => value !== i)
                          : [...current, i])}
                      >
                        {String(i + 1).padStart(2, "0")}
                        <small>{selectedShots.includes(i) ? "SELECTED" : "SELECT"}</small>
                      </button>
                      <input
                        value={shot.section}
                        aria-label={`Shot ${i + 1} song section`}
                        onChange={(e) =>
                          setStoryboard((v) =>
                            v.map((x, n) =>
                              n === i ? { ...x, section: e.target.value } : x,
                            ),
                          )
                        }
                      />
                      <textarea
                        className="shot-story"
                        value={shot.story}
                        aria-label={`Shot ${i + 1} story`}
                        onChange={(e) =>
                          setStoryboard((v) =>
                            v.map((x, n) =>
                              n === i ? { ...x, story: e.target.value } : x,
                            ),
                          )
                        }
                      />
                      {quickShotDnaId === "guan-yu-five-gates-sequence" && <label style={{ display: "grid", gap: 6, font: "900 10px Arial", letterSpacing: 1 }}>
                        千里单骑 · CHINESE LOCATION LABEL
                        <input
                          value={shot.location_name_zh || ""}
                          placeholder="例如：东岭关"
                          aria-label={`Shot ${i + 1} Chinese location label`}
                          onChange={(e) => setStoryboard((v) => v.map((x, n) => n === i ? { ...x, location_name_zh: e.target.value } : x))}
                        />
                        <small style={{ fontWeight: 500, letterSpacing: 0 }}>Special to this preset. Printed once at the lower-left of this image.</small>
                      </label>}
                      <textarea
                        value={shot.image_prompt}
                        aria-label={`Shot ${i + 1} image prompt`}
                        onChange={(e) =>
                          setStoryboard((v) =>
                            v.map((x, n) =>
                              n === i
                                ? { ...x, image_prompt: e.target.value }
                                : x,
                            ),
                          )
                        }
                      />
                      <div className="shot-dna-panel">
                        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8 }}>
                          <b style={{ font: "900 10px Arial", letterSpacing: 1 }}>SHOT DNA · ACTION + CAMERA ONLY</b>
                          <button type="button" disabled={shotDnaBusy !== null} onClick={() => buildShotDna(i)}>
                            {shotDnaBusy === i ? "ANALYZING…" : shot.shot_dna ? "REBUILD FROM EXISTING PROMPT" : "BUILD FROM EXISTING PROMPT"}
                          </button>
                        </div>
                        <textarea
                          value={shot.shot_dna || ""}
                          placeholder="Use the economical model to extract pose, blocking, weight, motion direction and camera mechanics—or paste your own Shot DNA here."
                          aria-label={`Shot ${i + 1} Shot DNA`}
                          onChange={(e) => setStoryboard((current) => current.map((item, n) => n === i
                            ? { ...item, shot_dna: e.target.value }
                            : item))}
                        />
                        <small>This overrides static pose language during image generation without changing character identity, wardrobe, Visual ID or project DNA.</small>
                      </div>
                      <div className="shot-reference-plan">
                        <label>
                          ACTION / POSE PRESET
                          <select
                            value=""
                            aria-label={`Shot ${i + 1} action pose preset`}
                            onChange={(e) => {
                              const preset = posePromptPresets.find((item) => item.id === e.target.value);
                              if (!preset) return;
                              setStoryboard((current) => current.map((item, n) => n === i
                                ? { ...item, image_prompt: withPosePrompt(item.image_prompt, preset.prompt) }
                                : item));
                              setAiMessage(`✓ Applied “${preset.name}” to shot ${i + 1}. You can edit the resulting prompt before generation.`);
                            }}
                          >
                            <option value="">Choose movement…</option>
                            {[...new Set(posePromptPresets.map((item) => item.group))].map((group) => (
                              <optgroup key={group} label={group}>
                                {posePromptPresets.filter((item) => item.group === group).map((preset) => (
                                  <option key={preset.id} value={preset.id}>{preset.name}</option>
                                ))}
                              </optgroup>
                            ))}
                          </select>
                        </label>
                        <label>
                          SHOT TYPE
                          <select
                            value={shot.composition || "scene_only"}
                            onChange={(e) => setStoryboard((current) => current.map((item, n) =>
                              n === i ? { ...item, composition: e.target.value as Shot["composition"] } : item
                            ))}
                          >
                            <option value="single_character">Single character</option>
                            <option value="multi_character">Multiple characters</option>
                            <option value="scene_only">Scene / environment</option>
                            <option value="object_detail">Object / detail</option>
                          </select>
                        </label>
                        <div>
                          <b>REFERENCES USED</b>
                          {references.length ? references.map((reference, referenceIndex) => {
                            const number = referenceIndex + 1;
                            const selected = (shot.reference_indices || []).includes(number);
                            return (
                              <button
                                type="button"
                                className={selected ? "selected" : ""}
                                key={number}
                                onClick={() => setStoryboard((current) => current.map((item, n) => n === i ? {
                                  ...item,
                                  reference_indices: selected
                                    ? (item.reference_indices || []).filter((value) => value !== number)
                                    : [...(item.reference_indices || []), number].sort((a, b) => a - b),
                                } : item))}
                              >
                                {number} · {reference.role}
                              </button>
                            );
                          }) : <span>No references uploaded</span>}
                        </div>
                        <label className="hand-prop-control">
                          <input
                            type="checkbox"
                            checked={shot.use_hand_prop ?? false}
                            disabled={!allowHandProps}
                            onChange={(e) => setStoryboard((current) => current.map((item, n) =>
                              n === i ? { ...item, use_hand_prop: e.target.checked } : item
                            ))}
                          />
                          HOLD PROP
                          <input
                            type="text"
                            value={shot.hand_prop || ""}
                            disabled={!allowHandProps || !shot.use_hand_prop}
                            placeholder="flower, card…"
                            onChange={(e) => setStoryboard((current) => current.map((item, n) =>
                              n === i ? { ...item, hand_prop: e.target.value } : item
                            ))}
                          />
                        </label>
                      </div>
                    </article>
                  ))}
                </div>
                <div className="cover-option">
                  <label className="cover-toggle">
                    <input
                      type="checkbox"
                      checked={makeCover}
                      onChange={(e) => setMakeCover(e.target.checked)}
                    />
                    <span>
                      <b>GENERATE YOUTUBE COVER ART</b>
                      <small>
                        Uses the song title and is automatically placed first in
                        the MTV.
                      </small>
                    </span>
                  </label>
                  <label className="promo-copy">
                    PROMOTIONAL DESCRIPTION
                    <input
                      value={promoDescription}
                      disabled={!makeCover}
                      onChange={(e) => setPromoDescription(e.target.value)}
                      placeholder="Official music video · A cinematic story in music"
                    />
                  </label>
                  <label className="promo-copy">
                    ENGLISH / INTERNATIONAL TITLE
                    <input
                      value={englishTitle}
                      disabled={!makeCover}
                      onChange={(e) => setEnglishTitle(e.target.value)}
                      placeholder="THREE KINGDOMS"
                    />
                    <small>Used exactly on the cover and as the preferred English discovery title in YouTube metadata.</small>
                  </label>
                  <label className="promo-copy">
                    COVER PROMOTION LINE
                    <input
                      value={coverPromotion}
                      disabled={!makeCover}
                      onChange={(e) => setCoverPromotion(e.target.value)}
                      placeholder="BATTLE OF RED CLIFFS · 208 CE"
                    />
                    <small>Episode-specific. Change this for every Three Kingdoms song.</small>
                  </label>
                  <label className="promo-copy" style={{ gridColumn: "1 / -1" }}>
                    SHARED COVER + VIDEO VISUAL PROMPT
                    <textarea
                      value={coverArtPrompt}
                      onChange={(event) => setCoverArtPrompt(event.target.value)}
                      placeholder="Describe: emotional concept; visible cast and meaningful action; expression; setting and era; foreground/midground/background; title-safe negative space; shot size, angle and lens; lighting; palette; atmosphere; wardrobe; texture; thumbnail contrast; and exclusions."
                      style={{ width: "100%", minHeight: 150, marginTop: 6 }}
                    />
                    <div style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap", marginTop: 7 }}>
                      <button type="button" disabled={coverPromptBusy || !title.trim() || !lyrics.trim()} onClick={() => void enhanceCoverArtPrompt()}>
                        {coverPromptBusy ? "ART DIRECTING…" : coverArtPrompt.trim() ? "AI ENHANCE COVER PROMPT" : "AI BUILD DETAILED COVER PROMPT"}
                      </button>
                      {coverConcept && <small><b>Concept:</b> {coverConcept}</small>}
                    </div>
                    <small>AI reads the complete song, Visual ID, DNA, story and cast. The editable result controls cover and video art; cover-only title/layout instructions are ignored in scene images.</small>
                  </label>
                  <button
                    type="button"
                    disabled={aiBusy || !title.trim()}
                    onClick={() => void regenerateCoverArt()}
                    style={{
                      alignSelf: "end",
                      minHeight: 48,
                      padding: "12px 20px",
                      border: "3px solid var(--ink)",
                      borderRadius: 0,
                      background: aiBusy || !title.trim() ? "#b8b8b8" : "var(--ink)",
                      color: aiBusy || !title.trim() ? "#555" : "var(--acid)",
                      font: "900 12px Arial",
                      letterSpacing: ".04em",
                      boxShadow: aiBusy || !title.trim() ? "none" : "5px 5px 0 #ff375f",
                      cursor: aiBusy || !title.trim() ? "not-allowed" : "pointer",
                    }}
                  >
                    {aiBusy ? "WORKING…" : images.some((item) => /cover/i.test(item.file.name)) ? "REGENERATE COVER ART ✦" : "GENERATE COVER ART ✦"}
                  </button>
                </div>
                <label className="global-prop-toggle">
                  <input
                    type="checkbox"
                    checked={allowHandProps}
                    onChange={(e) => setAllowHandProps(e.target.checked)}
                  />
                  <span>
                    <b>ALLOW HAND-HELD PROPS IN SELECTED SHOTS</b>
                    <small>Off by default. When off, characters keep empty hands even if lyrics mention a card, flower, letter, or similar object.</small>
                  </span>
                </label>
                <div className="reference-row">
                  <button
                    type="button"
                    disabled={aiBusy || !selectedShots.length}
                    onClick={() => regenerateSelectedShots()}
                  >
                    {aiBusy ? "WORKING…" : `REGENERATE SELECTED (${selectedShots.length})`}
                  </button>
                  <button
                    type="button"
                    onClick={() => setSelectedShots(selectedShots.length === storyboard.length ? [] : storyboard.map((_, index) => index))}
                  >
                    {selectedShots.length === storyboard.length ? "CLEAR ALL" : "SELECT ALL"}
                  </button>
                  <label className="comparison-shot">
                    COMPARISON SHOT
                    <select
                      value={compareShotIndex}
                      onChange={(e) => setCompareShotIndex(+e.target.value)}
                    >
                      {storyboard.map((shot, index) => (
                        <option key={index} value={index}>
                          {String(index + 1).padStart(2, "0")} — {shot.section}
                        </option>
                      ))}
                    </select>
                  </label>
                  <button
                    className="generate-scenes"
                    disabled={aiBusy}
                    onClick={() => void generateStoryboardImages()}
                  >
                    {aiBusy ? "GENERATING…" : testImageReady ? "CONTINUE — GENERATE ALL SHOTS ✦" : "GENERATE ALL SCENES ✦"}
                  </button>
                  {activeImageJob && (
                    <button type="button" className="stop-generation" disabled={stoppingImageJob} onClick={() => void stopImageGeneration()}>
                      {stoppingImageJob ? "STOPPING…" : "STOP GENERATION"}
                    </button>
                  )}
                </div>
              </>
            )}
            {aiMessage && <div className="ai-message">{aiMessage}</div>}
          </div>
          <div className="drop-grid">
            <Drop
              title="FINISHED MUSIC"
              subtitle="MP3, WAV, M4A or MP4"
              filled={audio?.name}
              onClick={() => audioInput.current?.click()}
              onDrop={(f) => setAudio(f[0])}
            />
            <Drop
              title="COVER + SCENE ART"
              subtitle="JPG, PNG, WEBP · add or replace manually"
              filled={
                images.length
                  ? `${images.length} image${images.length > 1 ? "s" : ""} added`
                  : undefined
              }
              onClick={() => imageInput.current?.click()}
              onDrop={(f) => addImages(f as unknown as FileList)}
            />
            <input
              hidden
              ref={audioInput}
              type="file"
              accept="audio/*,video/mp4,video/quicktime,video/x-m4v,video/webm,video/x-matroska,.mov,.m4v,.mkv"
              onChange={(e) => {
                const selected = e.target.files?.[0] || null;
                setAudio(selected);
                if (selected && extractAfterAudioSelect.current) {
                  extractAfterAudioSelect.current = false;
                  void extractFullLyrics(selected);
                }
              }}
            />
            <input
              hidden
              ref={imageInput}
              type="file"
              accept="image/*"
              multiple
              onChange={(e) => addImages(e.target.files)}
            />
            <input
              hidden
              ref={replaceImageInput}
              type="file"
              accept="image/*"
              onChange={(e) => replaceImage(e.target.files?.[0])}
            />
          </div>
          <section className="audio-dna-panel" id="music-dna-sampler">
            <div className="audio-dna-head" style={{ borderBottom: "1px solid var(--ink)", paddingBottom: 14 }}>
              <div>
                <span>AUTHORIZED AUDIO CAPTURE</span>
                <b>Direct Windows system audio · FFmpeg finish</b>
                <p>Records audio you own or have permission to capture without Audacity, then saves a lossless 48 kHz stereo 24-bit WAV and loads it as Finished Music.</p>
              </div>
              <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                <button disabled={systemCaptureBusy || systemCaptureRecording || !title.trim()} onClick={startSystemAudioRecording}>
                  {systemCaptureBusy && !systemCaptureRecording ? "STARTING…" : "START RECORDING"}
                </button>
                <button disabled={systemCaptureBusy || !systemCaptureRecording} onClick={stopSystemAudioRecording} style={systemCaptureRecording ? { background: "#b42318", color: "white" } : undefined}>
                  {systemCaptureBusy && systemCaptureRecording ? "EXPORTING…" : "STOP + SAVE WAV"}
                </button>
              </div>
            </div>
            {systemCaptureMessage && <div className="ai-message" role="status" aria-live="polite">{systemCaptureMessage}</div>}
            <div className="audio-dna-head">
              <div>
                <span>AUDIO ANALYTICS</span>
                <b>Music DNA sampler</b>
                <p>Find representative patterns across a WAV or MP3 and merge them into one compact reference track.</p>
              </div>
              <button disabled={audioDnaBusy} onClick={analyzeAudioDna}>
                {audioDnaBusy ? "ANALYZING…" : "CREATE MUSIC DNA"}
              </button>
            </div>
            <div className="audio-dna-source">
              <input
                hidden
                ref={dnaAudioInput}
                type="file"
                accept=".wav,.mp3,.m4a,.aac,.flac,audio/*"
                onClick={(event) => { event.currentTarget.value = ""; }}
                onChange={(event) => {
                  const selected = event.target.files?.[0] || null;
                  setDnaAudio(selected);
                  setAudioDnaResult(null);
                  setAudioDnaMessage(selected ? `Ready to analyze ${selected.name}. Click CREATE MUSIC DNA.` : "No audio file was selected.");
                }}
              />
              <button onClick={() => dnaAudioInput.current?.click()}>CHOOSE WAV / MP3 FROM ANY FOLDER</button>
              <span>{dnaAudio ? `DNA source: ${dnaAudio.name}` : audio ? `Using project music: ${audio.name}` : folderProjects.some((project) => project.title === title.trim() && project.audio_count > 0) ? `Using saved project audio: ${title.trim()}` : "No DNA source selected"}</span>
              <button type="button" disabled={audioDnaBusy || !(dnaAudio || audio)} onClick={() => void loadPreviousAudioDna()}>LOAD PREVIOUS PIECES</button>
              {audioDnaResult && <button type="button" className="audio-dna-show-pieces" onClick={() => document.getElementById("music-dna-pieces")?.scrollIntoView({ behavior: "smooth", block: "center" })}>SHOW {audioDnaResult.pieces.length} PIECES ↓</button>}
              {dnaAudio && <button className="audio-dna-use-project" onClick={() => setDnaAudio(null)}>USE PROJECT MUSIC INSTEAD</button>}
            </div>
            <div className="audio-lyrics-tools">
              <label>
                LYRIC LANGUAGE
                <select value={lyricLanguage} onChange={(event) => setLyricLanguage(event.target.value)}>
                  <option value="auto">Auto detect</option>
                  <option value="en">English</option>
                  <option value="zh">Chinese</option>
                </select>
              </label>
              <label style={{ display: "flex", alignItems: "center", gap: 8 }}>
                <input type="checkbox" checked={lyricLlmReview} onChange={(event) => setLyricLlmReview(event.target.checked)} />
                LLM PROOFREADING GATE
              </label>
              <button disabled={lyricExtractBusy} onClick={() => {
                if (audio) void extractFullLyrics(audio);
                else {
                  extractAfterAudioSelect.current = true;
                  audioInput.current?.click();
                }
              }}>
                {lyricExtractBusy ? "EXTRACTING…" : "EXTRACT LYRICS"}
              </button>
              <small>Accepts audio or imported video. Whisper transcribes locally; the optional LLM gate conservatively corrects likely homophones and typos, flags uncertain lines, fills the Lyrics box, and saves both raw and reviewed versions.</small>
            </div>
            <div className="media-production-flow" aria-label="MV production workflow">
              <div>
                <span>DIRECT MV WORKFLOW</span>
                <b>Lyrics → visual plan → images → finished video</b>
              </div>
              <button disabled={lyricExtractBusy} onClick={() => {
                if (audio) void extractFullLyrics(audio);
                else {
                  extractAfterAudioSelect.current = true;
                  audioInput.current?.click();
                }
              }}>
                <i>1</i>{lyricExtractBusy ? "EXTRACTING…" : extractedLyrics ? "RE-EXTRACT LYRICS" : "EXTRACT LYRICS"}
              </button>
              <button disabled={aiBusy || !title.trim() || !lyrics.trim()} onClick={createStoryboard}>
                <i>2</i>{aiBusy ? "WORKING…" : storyboard.length ? "REBUILD MV THEME + SHOTS" : "CREATE MV THEME + SHOTS"}
              </button>
              <button disabled={aiBusy || !storyboard.length} onClick={generateStoryboardImages}>
                <i>3</i>{aiBusy ? "GENERATING…" : images.length ? "REGENERATE SHOT IMAGES" : "GENERATE SHOT IMAGES"}
              </button>
              <button disabled={rendering || !audio || !lyrics.trim() || !images.length} onClick={render}>
                <i>4</i>{rendering ? "RENDERING…" : hasExistingVideo ? "RECREATE MV" : "GENERATE MV"}
              </button>
            </div>
            {extractedLyrics && (
              <div className="extracted-lyrics">
                <label>EXTRACTED LYRICS — EDIT IF NEEDED</label>
                <textarea value={extractedLyrics} onChange={(event) => setExtractedLyrics(event.target.value)} />
                <div>
                  <span><strong>AUTO-SAVED</strong> {extractedLyricsPath}</span>
                  <button onClick={() => { setLyrics(extractedLyrics); setAudioDnaMessage("✓ Extracted lyrics copied into the project lyric editor."); }}>USE AS PROJECT LYRICS</button>
                </div>
              </div>
            )}
            {uncertainLyricLines.length > 0 && (
              <div className="audio-dna-message" style={{ borderColor: "#d97706", background: "#fff7dc" }}>
                <b>REVIEW {uncertainLyricLines.length} UNCERTAIN LYRIC LINE{uncertainLyricLines.length === 1 ? "" : "S"}</b>
                {uncertainLyricLines.map((line, index) => <div key={`${line}-${index}`}>• {line}</div>)}
              </div>
            )}
            <div className="audio-dna-controls">
              <label>PIECES<input type="number" min="1" max="12" value={dnaPieceCount} onChange={(e) => setDnaPieceCount(Math.max(1, Math.min(12, +e.target.value || 1)))} /></label>
              <label>SECONDS PER PIECE<input type="number" min="3" max="20" value={dnaClipSeconds} onChange={(e) => setDnaClipSeconds(Math.max(3, Math.min(20, +e.target.value || 3)))} /></label>
              <label style={{ display: "flex", gap: 8, alignItems: "center" }}>
                <input type="checkbox" checked={dnaReduceVocals} onChange={(event) => setDnaReduceVocals(event.target.checked)} />
                REDUCE HUMAN VOICE
              </label>
              <small>Choose 3–20 seconds per piece. Short 3- or 4-second excerpts capture compact hooks; the default three 6-second excerpts create an 18-second fingerprint selected for energy, dynamics, texture, and position.</small>
              {dnaReduceVocals && <small>Stereo center-channel cancellation reduces centered vocals before fragment creation. It may also reduce centered bass, kick, and lead instruments; mono recordings are preserved because reliable vocal separation is not possible.</small>}
            </div>
            {audioDnaMessage && <div className="audio-dna-message">{audioDnaMessage}</div>}
            {audioDnaResult && (
              <div className="audio-dna-result" id="music-dna-pieces">
                <div className="audio-dna-stats">
                  <b>{audioDnaResult.duration.toFixed(1)}s SOURCE</b>
                  <span>{audioDnaResult.codec.toUpperCase()} · {audioDnaResult.sample_rate} Hz · {audioDnaResult.channels} channel{audioDnaResult.channels === 1 ? "" : "s"}</span>
                  <b>{audioDnaResult.output_duration.toFixed(1)}s DNA</b>
                </div>
                <div className="audio-dna-pieces">
                  {audioDnaResult.pieces.map((piece, index) => (
                    <div key={piece.file || index} className="audio-dna-piece-card">
                      <b>PIECE {index + 1}</b>
                      <span>{piece.start.toFixed(1)}–{piece.end.toFixed(1)}s · {piece.character} <i>{piece.energy}% energy</i></span>
                      <audio controls preload="metadata" src={`${BRIDGE_URL}/audio-dna-asset?name=${encodeURIComponent(piece.file)}`} style={{ width: "100%" }} />
                      <button type="button" disabled={audioDnaBusy} onClick={() => void deleteAudioDnaPiece(piece.file)} style={{ justifySelf: "start", color: "#a00", fontWeight: 900 }}>
                        DELETE FRAGMENT
                      </button>
                    </div>
                  ))}
                </div>
                <audio controls src={`${BRIDGE_URL}/audio-dna-asset?name=${encodeURIComponent(audioDnaResult.output)}`} />
                {audioDnaResult.vocal_reduction_note && <p><strong>VOICE PROCESSING:</strong> {audioDnaResult.vocal_reduction_note}</p>}
                <p className="audio-dna-saved"><strong>AUTO-SAVED</strong> {audioDnaResult.saved_path}</p>
                <a href={`${BRIDGE_URL}/audio-dna-asset?name=${encodeURIComponent(audioDnaResult.output)}`} download={audioDnaResult.output}>DOWNLOAD MUSIC DNA WAV</a>
              </div>
            )}
          </section>
          {images.length > 0 && (
            <>
              <div className="sequence-note">
                <b>SET IMAGE SEQUENCE</b>
                <span>
                  Drag images into order, or use the arrow buttons. The first
                  image is the cover; scenes play left to right.
                </span>
                <button type="button" disabled={subtitleReviewBusy} onClick={loadSavedLyricsIntoMedia} style={{ marginLeft: "auto", border: "1px solid var(--ink)", background: "var(--acid)", padding: "9px 11px", fontWeight: 900, fontSize: 10 }}>
                  {subtitleReviewBusy ? "LOADING…" : "LOAD SAVED LYRIC TIMING"}
                </button>
                <input
                  hidden
                  ref={subtitleInput}
                  type="file"
                  accept=".srt,application/x-subrip,text/plain"
                  onChange={(event) => {
                    const file = event.target.files?.[0];
                    if (file) void importSubtitleFile(file);
                    event.target.value = "";
                  }}
                />
                <button type="button" disabled={subtitleReviewBusy} onClick={() => subtitleInput.current?.click()} style={{ border: "1px solid var(--ink)", background: "#fff", padding: "9px 11px", fontWeight: 900, fontSize: 10 }}>
                  {subtitleReviewBusy ? "WORKING…" : "IMPORT SRT"}
                </button>
              </div>
              {subtitleLoadStatus && (
                <div className="image-action-status" role="status" aria-live="polite" style={{ marginBottom: 12 }}>
                  <b>LYRIC TIMING</b>
                  <span>{subtitleLoadStatus}</span>
                </div>
              )}
              {(regeneratingShots.length > 0 || /regenerat|rewrit|selected scene/i.test(aiMessage)) && (
                <div className={`image-action-status ${regeneratingShots.length ? "working" : "done"}`} role="status" aria-live="polite">
                  <b>{regeneratingShots.length ? `WORKING ON SCENE ${regeneratingShots.map((index) => index + 1).join(", ")}` : "IMAGE UPDATE"}</b>
                  <span>{aiMessage}</span>
                </div>
              )}
              <div className={`thumbs ${subtitleCues.length ? "lyrics-loaded" : ""}`}>
                {images.map((x, i) => (
                  <div
                    key={x.url}
                    className={draggedImage === i ? "dragging" : ""}
                    style={subtitleCues.length ? { width: 320, height: "auto", minHeight: 300, background: "#fff" } : undefined}
                    draggable
                    onDragStart={() => setDraggedImage(i)}
                    onDragEnd={() => setDraggedImage(null)}
                    onDragOver={(e) => e.preventDefault()}
                    onDrop={(e) => {
                      e.preventDefault();
                      if (draggedImage !== null) moveImage(draggedImage, i);
                      setDraggedImage(null);
                    }}
                  >
                    <img
                      src={x.url}
                      alt={`${i === 0 ? "Cover" : `Scene ${i}`} — ${x.file.name}`}
                      title="Click to zoom"
                      style={subtitleCues.length ? { height: 170, objectFit: "cover" } : undefined}
                      onClick={() => setZoomedImageIndex(i)}
                    />
                    <button
                      className="remove-image"
                      aria-label={`Remove ${x.file.name}`}
                      onClick={() =>
                        setImages((v) => v.filter((_, n) => n !== i))
                      }
                    >
                      ×
                    </button>
                    <span>{i === 0 ? "COVER" : `SCENE ${i}`}</span>
                    <button
                      type="button"
                      className="replace-image"
                      onClick={() => {
                        setReplaceImageIndex(i);
                        replaceImageInput.current?.click();
                      }}
                    >
                      REPLACE
                    </button>
                    {(() => {
                      const hasCover = /cover/i.test(images[0]?.file.name || "");
                      const shotIndex = i - (hasCover ? 1 : 0);
                      return shotIndex >= 0 && shotIndex < storyboard.length ? (
                        <>
                        <button
                          type="button"
                          className="regenerate-image"
                          disabled={aiBusy}
                          onClick={() => regenerateSelectedShots([shotIndex], "gpt-image-2")}
                        >
                          {regeneratingShots.includes(shotIndex) ? "REGENERATING…" : "REGENERATE GPT"}
                        </button>
                        <button
                          type="button"
                          className="rewrite-regenerate-image"
                          disabled={aiBusy}
                          onClick={() => rewritePromptAndRegenerate(shotIndex)}
                        >
                          {regeneratingShots.includes(shotIndex) ? "WORKING…" : "NEW PROMPT + IMAGE"}
                        </button>
                        </>
                      ) : null;
                    })()}
                    <div className="sequence-controls">
                      <button
                        disabled={i === 0}
                        aria-label="Move image earlier"
                        onClick={() => moveImage(i, i - 1)}
                      >
                        ←
                      </button>
                      <em>{i + 1}</em>
                      <button
                        disabled={i === images.length - 1}
                        aria-label="Move image later"
                        onClick={() => moveImage(i, i + 1)}
                      >
                        →
                      </button>
                    </div>
                    {subtitleCues.length > 0 && (
                      <div className="image-lyric-map" style={{ padding: "12px 10px 48px", maxHeight: 250, overflowY: "auto" }}>
                        <b style={{ display: "block", marginBottom: 7, font: "900 9px monospace", color: "#687000" }}>{lyricsForImage(i).length} LYRIC LINE{lyricsForImage(i).length === 1 ? "" : "S"}</b>
                        {lyricsForImage(i).map((cue, cueIndex) => (
                          <p key={`${cue.start}-${cueIndex}`} style={{ margin: "5px 0", font: "12px/1.4 Georgia,serif" }}>
                            <time style={{ marginRight: 7, color: "var(--muted)", font: "9px monospace" }}>{cue.start.toFixed(1)}s</time>{cue.text}
                          </p>
                        ))}
                      </div>
                    )}
                  </div>
                ))}
                <button
                  className="add-card"
                  onClick={() => imageInput.current?.click()}
                >
                  ＋<span>ADD SCENE</span>
                </button>
              </div>
            </>
          )}
          <div className="folder-summary">
            <span>SONG FOLDER</span>
            <b>{title || "Untitled"}/</b>
            <p>
              lyrics.txt · title.txt · style.txt {audio && `· ${audio.name}`}{" "}
              {images.length > 0 && `· ${images.length} image(s)`}
            </p>
            <div style={{ display: "grid", gap: 8, margin: "14px 0" }}>
              <label style={{ display: "grid", gap: 5, textAlign: "left" }}>
                <strong style={{ font: "700 10px monospace" }}>IMPORT PREPARED WORKING FOLDER</strong>
                <input
                  value={workingProjectPath}
                  onChange={(event) => setWorkingProjectPath(event.target.value)}
                  placeholder="C:\\...\\output\\project-folder"
                  aria-label="Prepared working project folder path"
                />
              </label>
              <button disabled={workingImportBusy} onClick={importWorkingProject}>
                {workingImportBusy ? "IMPORTING…" : "TRANSFER + CREATE SRT"}
              </button>
              <small>Copies images, audio, lyrics, scenes and motion plan into input, locks the audio, creates reviewed-lyrics.srt, then opens the timing editor.</small>
            </div>
            <button className="next" onClick={() => setStep(3)}>
              CHOOSE EFFECT <span>→</span>
            </button>
          </div>
        </section>
      )}
      {step === 3 && (
        <section className="render-page">
          <div className="section-title">
            <span>03</span>
            <div>
              <h2>Give the song a pulse.</h2>
              <p>
                MP4toMTV uses vocal-focused multi-pass Whisper consensus, reports
                low-confidence timing, and renders the film with FFmpeg.
              </p>
            </div>
          </div>
          <div className="effect-grid">
            {effects.map(([id, name, desc], i) => (
              <button
                key={id}
                className={effect === id ? "selected" : ""}
                onClick={() => setEffect(id)}
              >
                <div className={`effect-preview e${i}`}>
                  <i />
                  <i />
                  <i />
                  <i />
                  <i />
                  <i />
                  <i />
                </div>
                <b>{name}</b>
                <span>{desc}</span>
                <em>{effect === id ? "SELECTED" : "SELECT"}</em>
              </button>
            ))}
          </div>
          <section style={{ margin: "18px 0", border: "2px solid var(--ink)", background: "#fff", padding: 16, display: "grid", gap: 10 }}>
            <div><span style={{ fontSize: 11, fontWeight: 900 }}>CAMERA EFFECT · REUSABLE MOTION PRESET</span><h3 style={{ margin: "4px 0" }}>Approved 九镜运镜</h3></div>
            <select value={cameraPreset} onChange={(event) => setCameraPreset(event.target.value)} style={{ padding: 10, fontWeight: 800 }}>
              <option value="northern-expedition-cinematic">逆风北伐 · 14-shot northward campaign — resolve, handoff, advance, dawn release</option>
              <option value="nine-shot-cinematic">Nine-shot cinematic — push, pull, detail, distance, lateral, vertical, intimate, diagonal, release</option>
              <option value="default">Gentle default camera drift</option>
              <option value="static">Static images — no camera movement</option>
            </select>
            <small>The approved nine moves repeat in sequence when a project has more than nine images. Motion is deterministic, smoothly interpolated on a 4K transform surface, and never oscillates.</small>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              <button type="button" disabled={motionPlanBusy || !title.trim()} onClick={() => void loadMotionPlan()}>
                {motionPlanBusy ? "LOADING…" : motionPlan ? "RELOAD MOTION PLAN" : "EDIT SHOT MOTION"}
              </button>
              {motionPlan && <button type="button" disabled={motionPlanBusy} onClick={() => void saveMotionPlan()}>SAVE MOTION PLAN</button>}
            </div>
            {motionPlan && (
              <div style={{ display: "grid", gap: 10, maxHeight: 520, overflowY: "auto", padding: 8, border: "1px solid #aaa", background: "#f7f7f4" }}>
                {motionPlan.shots.map((shot, index) => (
                  <details key={index} open={index === 0} style={{ border: "1px solid #bbb", background: "white", padding: 10 }}>
                    <summary style={{ cursor: "pointer", fontWeight: 900 }}>SHOT {index + 1} · {shot.intent}</summary>
                    <label style={{ display: "grid", gap: 4, marginTop: 10, fontSize: 12, fontWeight: 800 }}>
                      CAMERA INTENT
                      <input value={shot.intent} onChange={(event) => updateMotionShot(index, "intent", event.target.value)} />
                    </label>
                    {([
                      ["zoom_start", "START ZOOM", 1, 1.5, .01], ["zoom_end", "END ZOOM", 1, 1.5, .01],
                      ["x_start", "START X", 0, 1, .01], ["x_end", "END X", 0, 1, .01],
                      ["y_start", "START Y", 0, 1, .01], ["y_end", "END Y", 0, 1, .01],
                      ["hold_seconds", "OPENING HOLD (SECONDS)", 0, 10, .1], ["move_ratio", "SCENE USED FOR MOVE", .1, .95, .01],
                    ] as [keyof MotionShot, string, number, number, number][]).map(([key, label, min, max, stepValue]) => (
                      <label key={key} style={{ display: "grid", gridTemplateColumns: "170px 1fr 58px", gap: 8, alignItems: "center", marginTop: 7, fontSize: 11, fontWeight: 800 }}>
                        <span>{label}</span>
                        <input type="range" min={min} max={max} step={stepValue} value={Number(shot[key])} onChange={(event) => updateMotionShot(index, key, Number(event.target.value))} />
                        <output>{Number(shot[key]).toFixed(2)}</output>
                      </label>
                    ))}
                  </details>
                ))}
                <small>Saving validates every value, preserves this custom plan on future renders, invalidates stale approval, and requires a new faithful camera-only proof.</small>
              </div>
            )}
          </section>
          <div className="render-bar">
            <div>
              <span>READY TO RENDER</span>
              <b>{title || "Untitled"} — 1920 × 1080 MP4</b>
              <small>
                {audio?.name || "Music missing"} · {images.length} visual
                {images.length === 1 ? "" : "s"} · synchronized lyrics + SRT
              </small>
            </div>
            <button disabled={rendering} onClick={render}>
              {rendering
                ? hasExistingVideo
                  ? "RECREATING…"
                  : "PREPARING…"
                : hasExistingVideo
                  ? "RECREATE MTV ↻"
                  : "MAKE MTV"} <span>▶</span>
            </button>
          </div>
          {message && <div className="status">{message}</div>}
          {cameraProofUrl && (
            <section style={{ marginTop: 16, border: "3px solid #b45700", background: "#fff7e8", padding: 16, display: "grid", gap: 12 }}>
              <b>MANDATORY CAMERA-ONLY PROOF</b>
              <span>Review the movement without lyrics, smoke, or equalizer distractions.</span>
              <video key={cameraProofUrl} src={cameraProofUrl} controls playsInline style={{ width: "100%", maxWidth: 960, background: "#000" }} />
              <button type="button" disabled={cameraProofApproved} onClick={() => void approveCameraProof()}>
                {cameraProofApproved ? "✓ CAMERA MOTION APPROVED" : "APPROVE CAMERA MOTION"}
              </button>
              {cameraProofApproved && <small>Click RECREATE MTV again. Approval expires automatically if images, order, scene timing, or motion plan changes.</small>}
            </section>
          )}
          <section style={{ marginTop: 18, border: "2px solid var(--ink)", background: "#fff", padding: 18, display: "grid", gap: 12 }}>
            <div style={{ display: "flex", justifyContent: "space-between", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
              <div>
                <span style={{ fontSize: 11, fontWeight: 900 }}>YOUTUBE PUBLISHER · PYTHON DATA API</span>
                <h3 style={{ margin: "4px 0" }}>Upload the finished MV with resumable transfer</h3>
                <small>{youtubeConnected ? "✓ YouTube connected" : youtubeClientConfigured ? "OAuth client found · authorization required" : "OAuth client is not configured"}</small>
              </div>
              <button type="button" disabled={youtubeBusy || !youtubeClientConfigured} onClick={connectYoutube}>
                {youtubeConnected ? "RECONNECT YOUTUBE" : "CONNECT YOUTUBE"}
              </button>
            </div>
            {youtubeAuthorizationUrl && (
              <a href={youtubeAuthorizationUrl} target="_blank" rel="noreferrer" style={{ display: "inline-block", padding: "12px 16px", border: "3px solid var(--ink)", background: "#4285f4", color: "white", fontWeight: 900, width: "fit-content" }}>
                OPEN GOOGLE APPROVAL ↗
              </a>
            )}
            {!youtubeClientConfigured && (
              <p style={{ margin: 0 }}>Save a Google Desktop OAuth JSON as <b>youtube-client-secret.json</b> in the MP4MTV folder, then restart the bridge.</p>
            )}
            <div style={{ border: "1px solid #bbb", padding: 12, display: "grid", gap: 9, background: "#fafafa" }}>
              <div style={{ display: "flex", gap: 10, alignItems: "end", flexWrap: "wrap" }}>
                <label style={{ display: "grid", gap: 5, fontWeight: 800, flex: "1 1 420px" }}>
                  TARGET AUDIENCE
                  <input value={youtubeTargetAudience} onChange={(event) => setYoutubeTargetAudience(event.target.value)} />
                </label>
                <button type="button" disabled={youtubeMetadataBusy || !title.trim() || !lyrics.trim()} onClick={() => void buildYoutubeMetadata(false)}>
                  {youtubeMetadataBusy ? "AI PACKAGING…" : "BUILD SUGGESTED VIDEO PACKAGE"}
                </button>
              </div>
              <small>Builds bilingual metadata, a recognizable series/playlist, next-watch copy, pinned comment, end-screen direction and exact Chinese + English cover text. Always includes #SUNO.</small>
              <details style={{ borderTop: "1px solid #bbb", paddingTop: 8 }}>
                <summary style={{ cursor: "pointer", fontWeight: 900 }}>YOUTUBE RESEARCH TRENDS · {youtubeTrendKeywords.length} ENABLED</summary>
                <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(260px,1fr))", gap: 7, marginTop: 10 }}>
                  {youtubeResearchTrends.map((keyword) => (
                    <label key={keyword} style={{ display: "flex", gap: 7, alignItems: "center", fontWeight: 700, fontSize: 12 }}>
                      <input
                        type="checkbox"
                        checked={youtubeTrendKeywords.includes(keyword)}
                        onChange={(event) => setYoutubeTrendKeywords((current) => event.target.checked
                          ? [...current, keyword]
                          : current.filter((item) => item !== keyword))}
                      />
                      {keyword}
                    </label>
                  ))}
                </div>
                <small>These are candidates, not mandatory stuffing. The packager selects only terms that accurately match the current song, vocals, instruments and story.</small>
              </details>
            </div>
            <label style={{ display: "grid", gap: 5, fontWeight: 800 }}>
              YOUTUBE TITLE
              <input value={youtubeTitle} maxLength={100} onChange={(event) => setYoutubeTitle(event.target.value)} placeholder={`${title || "Song"} | Official Lyric Music Video`} />
            </label>
            <label style={{ display: "grid", gap: 5, fontWeight: 800 }}>
              DESCRIPTION + TAGS
              <textarea rows={7} value={youtubeDescription} maxLength={5000} onChange={(event) => setYoutubeDescription(event.target.value)} placeholder="Video description, credits and hashtags" />
              <small>MP4MTV automatically adds the Music Story channel and 2026流行歌曲 城市民谣 playlist links when uploading. Existing links are not duplicated.</small>
            </label>
            <label style={{ display: "grid", gap: 5, fontWeight: 800 }}>
              YOUTUBE API TAGS · {youtubeTags.length}/25
              <textarea rows={3} value={youtubeTags.join(", ")} onChange={(event) => setYoutubeTags(event.target.value.split(",").map((tag) => tag.trim()).filter(Boolean).slice(0, 25))} placeholder="Exact title, genre, emotional and discovery tags" />
            </label>
            <label style={{ display: "grid", gap: 5, fontWeight: 800 }}>
              ADD TO PLAYLIST · OPTIONAL
              <input value={youtubePlaylist} maxLength={150} onChange={(event) => setYoutubePlaylist(event.target.value)} placeholder="2026流行歌曲 城市民谣" />
              <small>Uses an exact-name match. If missing, MP4MTV creates the playlist as private, then adds the uploaded video.</small>
            </label>
            {youtubeMetadataDetails && (
              <details>
                <summary style={{ cursor: "pointer", fontWeight: 900 }}>VIEW ALTERNATIVE COPY + THUMBNAIL OPTIONS</summary>
                <div style={{ display: "grid", gap: 6, marginTop: 8, fontSize: 13 }}>
                  <span><b>Alternatives:</b> {youtubeMetadataDetails.alternative_titles.join(" · ")}</span>
                  <span><b>Hook:</b> {youtubeMetadataDetails.hook}</span>
                  <span><b>Short:</b> {youtubeMetadataDetails.short_description}</span>
                  <span><b>Thumbnail:</b> {youtubeMetadataDetails.thumbnail_text.join(" · ")}</span>
                  <span><b>SEO:</b> {youtubeMetadataDetails.seo_angle}</span>
                  <span><b>Series:</b> {youtubeMetadataDetails.series_name} · {youtubeMetadataDetails.series_name_english}</span>
                  <span><b>Cover:</b> {youtubeMetadataDetails.cover_chinese_text} · {youtubeMetadataDetails.cover_english_text}</span>
                  <span><b>New cover direction:</b> {youtubeMetadataDetails.cover_visual_direction}</span>
                  <span><b>Next video match:</b> {youtubeMetadataDetails.next_video_search}</span>
                  <span><b>End screen:</b> {youtubeMetadataDetails.end_screen_text}</span>
                  <span><b>Pinned comment:</b> {youtubeMetadataDetails.pinned_comment}</span>
                </div>
              </details>
            )}
            <div style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap", padding: 12, border: "2px solid var(--ink)", background: "#eef6ff" }}>
              <button
                type="button"
                disabled={aiBusy || youtubeMetadataBusy}
                onClick={() => void buildYoutubeMetadata(true)}
              >
                {youtubeMetadataBusy ? "BUILDING AI PACKAGE…" : aiBusy ? "GENERATING COVER…" : "ONE-CLICK AI PACKAGE + BILINGUAL COVER"}
              </button>
              <small>One click builds a fresh Suggested Video package, then immediately uses its exact bilingual copy and visual direction. It forces a different pose, crop, camera distance and composition; existing scene images are kept.</small>
            </div>
            <div style={{ display: "flex", gap: 14, alignItems: "center", flexWrap: "wrap" }}>
              <label style={{ fontWeight: 900 }}>PRIVACY&nbsp;
                <select value={youtubePrivacy} onChange={(event) => setYoutubePrivacy(event.target.value)}>
                  <option value="private">Private — safest default</option>
                  <option value="unlisted">Unlisted — anyone with link</option>
                  <option value="public">Public — visible immediately</option>
                </select>
              </label>
              <label style={{ fontWeight: 900 }}>
                <input type="checkbox" checked={autoUploadYoutube} onChange={(event) => setAutoUploadYoutube(event.target.checked)} /> AUTO-UPLOAD AFTER A SUCCESSFUL RENDER
              </label>
              <button type="button" disabled={youtubeBusy} onClick={() => void publishYoutube()} style={{ marginLeft: "auto" }}>
                {youtubeBusy ? "YOUTUBE WORKING…" : `UPLOAD ${youtubePrivacy.toUpperCase()} TO YOUTUBE`}
              </button>
            </div>
            <small aria-live="polite">
              Upload readiness: {youtubeConnected ? "✓ connected" : "✗ connect YouTube"} · {hasExistingVideo ? "✓ finished video found" : "✗ finished video not found"} · {youtubeTitle.trim() ? "✓ title ready" : "✗ title missing"}
            </small>
            {youtubePrivacy === "public" && <strong style={{ color: "#a00" }}>PUBLIC uploads become visible on your channel immediately.</strong>}
            {youtubeStatus && <div className="status" role="status" aria-live="polite">{youtubeStatus}{youtubeUrl && <> · <a href={youtubeUrl} target="_blank" rel="noreferrer">OPEN ON YOUTUBE ↗</a></>}</div>}
            <section style={{ border: "2px solid var(--ink)", padding: 14, display: "grid", gap: 12, background: "#fff8df" }}>
              <div style={{ display: "flex", justifyContent: "space-between", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
                <div>
                  <span style={{ fontSize: 11, fontWeight: 900 }}>YOUTUBE PLAYLIST ORGANIZER</span>
                  <h3 style={{ margin: "4px 0" }}>Group similar public songs</h3>
                  <small>Preview first. Applying only creates/reuses playlists and adds missing memberships; it never deletes videos, playlists or the existing all-songs list.</small>
                </div>
                <button type="button" disabled={youtubePlaylistBusy || !youtubeConnected} onClick={scanYoutubePlaylistPlan}>
                  {youtubePlaylistBusy ? "WORKING…" : youtubePlaylistPlan ? "RESCAN + REBUILD PREVIEW" : "SCAN + PREVIEW GROUPS"}
                </button>
              </div>
              {youtubePlaylistPlan && (
                <>
                  <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(280px,1fr))", gap: 10 }}>
                    {youtubePlaylistPlan.groups.map((group) => (
                      <label key={group.key} style={{ border: "1px solid #aaa", padding: 10, background: "#fff", display: "grid", gap: 6 }}>
                        <span style={{ display: "flex", gap: 8, alignItems: "center", fontWeight: 900 }}>
                          <input
                            type="checkbox"
                            checked={youtubePlaylistSelection.includes(group.key)}
                            disabled={!group.videos.length || youtubePlaylistBusy}
                            onChange={(event) => setYoutubePlaylistSelection((current) => event.target.checked
                              ? [...current, group.key]
                              : current.filter((key) => key !== group.key))}
                          />
                          {group.title} · {group.videos.length}
                        </span>
                        <small>{group.description}</small>
                        <details>
                          <summary style={{ cursor: "pointer", fontWeight: 800 }}>VIEW MATCHED SONGS</summary>
                          <ol style={{ margin: "7px 0 0", paddingLeft: 22, maxHeight: 180, overflowY: "auto" }}>
                            {group.videos.map((video) => <li key={video.id}>{video.title} <small>· {video.views} views</small></li>)}
                          </ol>
                        </details>
                      </label>
                    ))}
                  </div>
                  <div style={{ display: "flex", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
                    <label style={{ fontWeight: 900 }}>NEW PLAYLIST PRIVACY&nbsp;
                      <select value={youtubeNewPlaylistPrivacy} onChange={(event) => setYoutubeNewPlaylistPrivacy(event.target.value)}>
                        <option value="private">Private — review before publishing</option>
                        <option value="unlisted">Unlisted</option>
                        <option value="public">Public — immediately visible</option>
                      </select>
                    </label>
                    <button type="button" disabled={youtubePlaylistBusy || !youtubePlaylistSelection.length} onClick={applyYoutubePlaylistPlan} style={{ marginLeft: "auto" }}>
                      {youtubePlaylistBusy ? "APPLYING…" : `APPLY ${youtubePlaylistSelection.length} SELECTED GROUPS`}
                    </button>
                  </div>
                  <small>{youtubePlaylistPlan.notice}</small>
                </>
              )}
            </section>
            <section style={{ border: "2px solid var(--ink)", padding: 14, display: "grid", gap: 10, background: "#f3f7ff" }}>
              <div style={{ display: "flex", justifyContent: "space-between", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
                <div>
                  <span style={{ fontSize: 11, fontWeight: 900 }}>YOUTUBE CARD PLANNER</span>
                  <h3 style={{ margin: "4px 0" }}>Scan the channel and plan related-video cards</h3>
                  <small>Recommendations only: YouTube’s Data API cannot write cards. Open Studio from each reviewed row to add it manually.</small>
                </div>
                <button type="button" disabled={youtubeCardBusy || !youtubeConnected} onClick={scanYoutubeCardPlan}>
                  {youtubeCardBusy ? "SCANNING CHANNEL…" : youtubeCardPlan ? "RESCAN CHANNEL" : "SCAN CHANNEL + BUILD PLAN"}
                </button>
              </div>
              {youtubeCardPlan && (
                <details open>
                  <summary style={{ cursor: "pointer", fontWeight: 900 }}>
                    {youtubeCardPlan.channel.title} · {youtubeCardPlan.plans.length} uploaded videos
                  </summary>
                  <div style={{ overflowX: "auto", maxHeight: 520, overflowY: "auto", marginTop: 10 }}>
                    <table style={{ width: "100%", minWidth: 980, borderCollapse: "collapse", fontSize: 12 }}>
                      <thead style={{ position: "sticky", top: 0, background: "#dce8ff", zIndex: 1 }}>
                        <tr>
                          <th style={{ textAlign: "left", padding: 8 }}>SOURCE VIDEO</th>
                          <th style={{ textAlign: "left", padding: 8 }}>CARD TARGET</th>
                          <th style={{ textAlign: "left", padding: 8 }}>TIME</th>
                          <th style={{ textAlign: "left", padding: 8 }}>REASON / STATUS</th>
                          <th style={{ padding: 8 }}>ACTION</th>
                        </tr>
                      </thead>
                      <tbody>
                        {youtubeCardPlan.plans.map((row, index) => (
                          <tr key={row.source_id} style={{ borderTop: "1px solid #b8c5d8", opacity: row.eligible ? 1 : .55 }}>
                            <td style={{ padding: 8, maxWidth: 260 }}>
                              <b>{row.source_title}</b><br />
                              <small>{row.source_privacy}{row.made_for_kids ? " · Made for Kids — cards unavailable" : ""}</small>
                            </td>
                            <td style={{ padding: 8 }}>
                              <select
                                aria-label={`Card target for ${row.source_title}`}
                                value={`${row.target_type}|${row.target_id}`}
                                disabled={!row.eligible}
                                onChange={(event) => {
                                  const [targetType, targetId] = event.target.value.split("|", 2);
                                  const collection = targetType === "playlist" ? youtubeCardPlan.playlists : youtubeCardPlan.videos;
                                  const target = collection.find((item) => item.id === targetId);
                                  updateYoutubeCardRow(index, { target_type: targetType as YoutubeCardPlanRow["target_type"], target_id: targetId, target_title: target?.title || "" });
                                }}
                              >
                                <option value="none|">No card</option>
                                <optgroup label="Public videos">
                                  {youtubeCardPlan.videos.filter((item) => item.privacy === "public" && item.id !== row.source_id).map((item) => (
                                    <option key={item.id} value={`video|${item.id}`}>{item.title}</option>
                                  ))}
                                </optgroup>
                                <optgroup label="Public playlists">
                                  {youtubeCardPlan.playlists.filter((item) => item.privacy === "public").map((item) => (
                                    <option key={item.id} value={`playlist|${item.id}`}>{item.title}</option>
                                  ))}
                                </optgroup>
                              </select>
                            </td>
                            <td style={{ padding: 8 }}>
                              <input
                                aria-label={`Card time for ${row.source_title}`}
                                type="number" min={0} max={Math.max(0, row.duration_seconds - 1)}
                                value={row.timestamp_seconds} disabled={!row.eligible}
                                onChange={(event) => updateYoutubeCardRow(index, { timestamp_seconds: Math.max(0, Number(event.target.value) || 0) })}
                                style={{ width: 75 }}
                              /> s<br />
                              <small>{Math.floor(row.timestamp_seconds / 60)}:{String(row.timestamp_seconds % 60).padStart(2, "0")}</small>
                            </td>
                            <td style={{ padding: 8, maxWidth: 280 }}>{row.reason}</td>
                            <td style={{ padding: 8, textAlign: "center" }}>
                              <a
                                href={row.studio_url} target="_blank" rel="noreferrer"
                                aria-disabled={!row.eligible || !row.target_id}
                                style={{ pointerEvents: !row.eligible || !row.target_id ? "none" : "auto", opacity: !row.eligible || !row.target_id ? .45 : 1, fontWeight: 900 }}
                              >OPEN STUDIO ↗</a>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </details>
              )}
            </section>
          </section>
          {(hasExistingVideo || Boolean(audio) || folderProjects.some((project) => project.title === title.trim() && project.audio_count > 0)) && (
            <section id="srt-timing-editor" className={`subtitle-review ${alignmentReviewRequired ? "needs-review" : ""}`}>
              <div className="subtitle-review-head">
                <div>
                  <span>{alignmentReviewRequired ? "⚠ TIMING REVIEW REQUIRED" : "LYRIC TIMING EDITOR"}</span>
                  <b>Adjust difficult sung lyrics before the final render</b>
                </div>
                <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                  <button type="button" disabled={subtitleReviewBusy || !audio || !lyrics.trim()} onClick={prepareDraftSubtitles}>PREPARE DRAFT SRT</button>
                  <button type="button" disabled={subtitleReviewBusy} onClick={loadSubtitleReview}>{subtitleReviewOpen ? "RELOAD SRT" : "LOAD SAVED SRT"}</button>
                </div>
              </div>
              {subtitleReviewOpen && (
                <>
                  <div className="subtitle-audio-deck">
                    <div>
                      <span>LIVE PLAYHEAD</span>
                      <b>{reviewPlayhead.toFixed(3)}s</b>
                    </div>
                    <audio
                      ref={reviewAudio}
                      controls
                      preload="metadata"
                      src={`${BRIDGE_URL}/project-review-audio?title=${encodeURIComponent(title.trim())}`}
                      onTimeUpdate={(event) => setReviewPlayhead(event.currentTarget.currentTime)}
                      onSeeked={(event) => setReviewPlayhead(event.currentTarget.currentTime)}
                    />
                    <button type="button" onClick={() => void reviewAudio.current?.play()}>PLAY</button>
                    <button type="button" onClick={() => reviewAudio.current?.pause()}>PAUSE</button>
                  </div>
                  <div className="subtitle-review-tools">
                    <span>Play or scrub the song, pause on a vocal boundary, then record the playhead into START or END.</span>
                    <button type="button" onClick={() => { setSubtitleCuesDirty(true); setSubtitleCues((cues) => cues.map((cue) => ({ ...cue, start: Math.max(0, cue.start - .5), end: Math.max(.5, cue.end - .5) }))); }}>ALL −0.5s</button>
                    <button type="button" onClick={() => { setSubtitleCuesDirty(true); setSubtitleCues((cues) => cues.map((cue) => ({ ...cue, start: cue.start + .5, end: cue.end + .5 }))); }}>ALL +0.5s</button>
                  </div>
                  <div className="subtitle-cue-list">
                    {subtitleCues.map((cue, index) => (
                      <div className="subtitle-cue" key={`${index}-${cue.text}`}>
                        <strong>{index + 1}</strong>
                        <label>START<input type="number" min="0" step="0.1" value={cue.start} onChange={(event) => updateSubtitleCue(index, "start", event.target.value)} /></label>
                        <label>END<input type="number" min="0" step="0.1" value={cue.end} onChange={(event) => updateSubtitleCue(index, "end", event.target.value)} /></label>
                        <label className="subtitle-text">LYRIC<input value={cue.text} onChange={(event) => updateSubtitleCue(index, "text", event.target.value)} /></label>
                        <div className="subtitle-cue-actions">
                          <button type="button" onClick={() => seekReviewAudio(cue.start, true)}>▶ CUE</button>
                          <button type="button" onClick={() => captureReviewTime(index, "start")}>SET START</button>
                          <button type="button" onClick={() => captureReviewTime(index, "end")}>SET END</button>
                          <button type="button" onClick={() => deleteSubtitleCue(index)} style={{ color: "#a00" }}>DELETE LINE</button>
                        </div>
                      </div>
                    ))}
                  </div>
                  <div className="subtitle-review-actions">
                    <button type="button" disabled={subtitleReviewBusy} onClick={saveSubtitleReview}>SAVE REVIEWED TIMING</button>
                    <button type="button" disabled={subtitleReviewBusy || !subtitleCues.length || activeRenders.some((job) => job.title === title.trim())} onClick={rerenderReviewedSubtitles}>
                      {activeRenders.some((job) => job.title === title.trim()) ? "RE-RENDERING…" : "RE-RENDER REVIEWED LYRICS"}
                    </button>
                  </div>
                </>
              )}
            </section>
          )}
        </section>
      )}
      {zoomedImageIndex !== null && images[zoomedImageIndex] && (
        <div className="image-lightbox" role="dialog" aria-modal="true" aria-label="Large image preview" onClick={() => setZoomedImageIndex(null)}>
          <div className="image-lightbox-content" onClick={(event) => event.stopPropagation()}>
            <div className="image-lightbox-head">
              <div>
                <b>{/cover/i.test(images[zoomedImageIndex].file.name) ? "COVER" : `SCENE ${zoomedImageIndex}`}</b>
                <span>{images[zoomedImageIndex].file.name}</span>
              </div>
              <button type="button" onClick={() => setZoomedImageIndex(null)} aria-label="Close image preview">×</button>
            </div>
            <img src={images[zoomedImageIndex].url} alt={`Large preview of ${images[zoomedImageIndex].file.name}`} />
            <div className="image-lightbox-nav">
              <button type="button" disabled={zoomedImageIndex === 0} onClick={() => setZoomedImageIndex((index) => index === null ? null : Math.max(0, index - 1))}>← PREVIOUS</button>
              <span>{zoomedImageIndex + 1} / {images.length}</span>
              <button type="button" disabled={zoomedImageIndex === images.length - 1} onClick={() => setZoomedImageIndex((index) => index === null ? null : Math.min(images.length - 1, index + 1))}>NEXT →</button>
            </div>
          </div>
        </div>
      )}
      {zoomedReferenceIndex !== null && references[zoomedReferenceIndex] && (
        <div className="image-lightbox" role="dialog" aria-modal="true" aria-label="Large character reference preview" onClick={() => setZoomedReferenceIndex(null)}>
          <div className="image-lightbox-content" onClick={(event) => event.stopPropagation()}>
            <div className="image-lightbox-head">
              <div>
                <b>{references[zoomedReferenceIndex].role.toUpperCase()}</b>
                <span>{references[zoomedReferenceIndex].file.name}</span>
              </div>
              <button type="button" onClick={() => setZoomedReferenceIndex(null)} aria-label="Close character preview">×</button>
            </div>
            <img src={references[zoomedReferenceIndex].url} alt={`Large preview of ${references[zoomedReferenceIndex].file.name}`} />
            <div className="image-lightbox-nav">
              <button type="button" disabled={zoomedReferenceIndex === 0} onClick={() => setZoomedReferenceIndex((index) => index === null ? null : Math.max(0, index - 1))}>← PREVIOUS CHARACTER</button>
              <span>{zoomedReferenceIndex + 1} / {references.length}</span>
              <button type="button" disabled={zoomedReferenceIndex === references.length - 1} onClick={() => setZoomedReferenceIndex((index) => index === null ? null : Math.min(references.length - 1, index + 1))}>NEXT CHARACTER →</button>
            </div>
          </div>
        </div>
      )}
      <footer>
        <span>MP4toMTV / LOCAL AI LYRIC SYNC</span>
        <span>Your media stays on your machine.</span>
      </footer>
    </main>
  );
}
function Option({
  label,
  values,
  value,
  set,
}: {
  label: string;
  values: string[];
  value: string;
  set: (x: string) => void;
}) {
  return (
    <div className="option">
      <label>{label}</label>
      <div>
        {values.map((x) => (
          <button
            key={x}
            className={x === value ? "active" : ""}
            onClick={() => set(x)}
          >
            {x}
          </button>
        ))}
      </div>
    </div>
  );
}
function Drop({
  title,
  subtitle,
  filled,
  onClick,
  onDrop,
}: {
  title: string;
  subtitle: string;
  filled?: string;
  onClick: () => void;
  onDrop: (f: File[]) => void;
}) {
  return (
    <button
      className={`drop ${filled ? "filled" : ""}`}
      onClick={onClick}
      onDragOver={(e) => e.preventDefault()}
      onDrop={(e) => {
        e.preventDefault();
        onDrop(Array.from(e.dataTransfer.files));
      }}
    >
      <i>{filled ? "✓" : "＋"}</i>
      <b>{filled || title}</b>
      <span>{filled ? "CLICK TO REPLACE" : subtitle}</span>
    </button>
  );
}

export default function Home() {
  const [advanced, setAdvanced] = useState(false);
  const [professionalOpened, setProfessionalOpened] = useState(false);
  return <><div hidden={advanced}><GuidedHome onAdvanced={() => { setProfessionalOpened(true); setAdvanced(true); }} /></div>{professionalOpened && <div hidden={!advanced}><button className="g-back" onClick={() => setAdvanced(false)}>← Back to guided production</button><ProfessionalHome /></div>}</>;
}
