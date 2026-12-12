> **Start with the [README](../README.md)**: today the only step is double-clicking `START_STUDIO.bat`. Older steps below that mention `setup_windows.bat` or `run_dashboard.bat` are replaced by it.

# Local Shorts Studio v3.8

**New: ⚡ AUTO button.** Tab 1 → "AUTO: make a complete video" (or `python -m studio.pipeline auto`) makes one
finished, upload-ready Short with no further clicks: research, fact-checked script, images, AI-marked close-up
shots and living motion, narration, animated explanations timed to the narration, phrase captions, sound, QA,
automatic length repair and an `upload/` folder with title, description, tags and thumbnail. Watch it once and
approve it in "Review & upload". Details: RELEASE_v3.8.md.

## v3.7 (latest): see RELEASE_v3.7.md
Shorter 40 s scripts, banned generic hooks, a fact check that covers every sentence and on-screen label (and
says "not verified" when web search wasn't available), stricter image checks, a built-in music bed when
assets\music is empty, one trend-based topic a day from Google Trends India, and niche presets:
`python configure.py --preset rahasya`.

## v3.6 — Documentary Visual Director (history only)

This release adds **verified explanatory graphics** (animated dates, timeline markers, two-number comparisons, and optional user-confirmed schematic place sequences), without regenerating narration, modifying scripts, or consuming more cloud image credits. After **Prepare one history story**, open **2 · Visual Director** to inspect or disable selected verified facts; then open **3 · Living scenes / Render** to finalize. The new graphics are integrated into the existing video-caption render and capped at three automatic inserts. When research/fact-check data is incomplete the feature shows nothing rather than making up history. See `RELEASE_v3.6.md`.

# Local Shorts Studio v3.5 — Scene-Grounded Motion Assistant

See `RELEASE_v3.5.md` for accuracy limits, installation and operation.

# v3.3 IMPORTANT — One topic, two-stage visual review, full-length video QA

**New dashboard workflow:** `1 · Prepare story & images` creates **exactly one** new history topic, script and 9:16 source images (no narration or final MP4 yet). Open `2 · Living scenes / Render` to inspect scenes one-by-one; choose water, clouds, fire, flag, lantern light, foliage or smoke; drag your mouse directly on the image, click **Save painted region**, preview and edit as needed. Then choose **Render with saved motion** or **Skip painting & render**. This generates narration, music/SFX if configured and the finished Short for **the same prepared topic**. `3 · Review & upload` shows the complete MP4 and QA checks. Only approve after reviewing.

**Fixed:** Streamlit v2 `BidiComponentInvalidDefaultKeyError` for painter mask state; visible brush pointer and Save controls; video track truncated while audio continues; safe clean-cut transition grouping with duration gate; no extra topics on render failure; preserve existing masks and generated assets on retry.

**Existing v3.2 videos** remain accessible in the review queue and Cinematic polish. The scheduled `daily` CLI still uses the existing automatic render path; the interactive two-stage flow is triggered from the dashboard. YouTube upload remains disabled by default and manual approval remains mandatory.

**No commercial-use guarantee** is implied by software tests. See the project's licensing and YouTube review notes before publishing. Do not share a `.env` file or private ZIP containing API keys. The one-click bootstrap imports locally saved settings from an earlier installation.

---

# Local Shorts Studio v3.1 — History Edition

**Start:** extract the archive, open `LocalShortsStudio`, and double-click
`START_STUDIO.bat`. Open the URL shown in the terminal if the browser does not
open automatically. Python 3.11/3.12 and FFmpeg are prerequisites.

**One click → one topic and one video.** The **Generate 1** dashboard button
never runs a two-video batch. Click it again for a different, unused history
topic. The separate scheduled daily command still uses `videos_per_day = 2`
when scheduled independently.

**New optional Living scenes:** Paint a selected water, fire, cloud, flag,
lantern, smoke, or foliage area, save a region, preview it, and re-render the
**same** video with local masked effects. No new AI/API requests. The prior
video can be restored. Unpainted scenes retain the established v3.0 renderer.

**This build is private:** it contains the user's previously supplied `.env`
file. Never redistribute, upload to GitHub or publish the keys. Rotate any
previously exposed tokens. The app reuses existing `.env` and `config.toml`
without requiring repeated edits.

See **`RELEASE_v3.1.md`** and `START_HERE.txt` for full instructions and tests.

---

# Local Shorts Studio v2.7 — History One-Click

**START HERE:** Extract the archive, fill replacement keys in `.env`, and double-click `START_STUDIO.bat`. Windows Python 3.11/3.12 and FFmpeg are prerequisites. If startup fails, the console remains open and logs are in `logs/`. The configured history/Hindi workflow is cumulative from v2.1–v2.6; do not replay previous PowerShell patch instructions. See `RELEASE_v2.7.md` for limitations.

# Local Shorts Studio v2.7 — History One-Click

**START HERE:** Extract the archive, fill replacement keys in `.env`, and double-click `START_STUDIO.bat`. Windows Python 3.11/3.12 and FFmpeg are prerequisites. If startup fails, the console remains open and logs are in `logs/`. The configured history/Hindi workflow is cumulative from v2.1–v2.6; do not replay previous PowerShell patch instructions. See `RELEASE_v2.7.md` for limitations.

# v2.6 History-only safe-motion release

**Windows:** extract the ZIP and double-click `START_STUDIO.bat`. Read `RELEASE_v2.6.md` for setup, upgrade, limitations and testing. Existing v2.5 features are retained.

# Local Shorts Studio v2: free, automated, 2 Shorts a day

The old build needed a paid OpenAI key for every script and image. This version runs on **free tiers and
your own PC** by default and keeps OpenAI only as an optional fallback. A daily scheduled run picks a fresh
topic, researches it, writes and self-reviews the script, makes the visuals, narrates, renders with animated
captions, checks quality and puts the video in a review queue (or uploads it on a schedule).

## v2.5 changes (reliability with free quotas)
- **Quota manager:** counts requests per model per day (`data\quota.json`, resets at midnight Pacific like Google's
  quota), spaces requests to stay under per-minute limits, and when a provider says "daily limit reached" it skips that
  model for the rest of the day instead of waiting 90 seconds per call.
- **Smarter Gemini use:** Flash (about 20 free requests a day) is kept for research, script and fact-check. Critique,
  topic ideas and image checks use Flash-Lite (about 500 a day). If Flash runs out, Flash-Lite takes over automatically.
- **Groq fixed:** no longer uses Groq's strict JSON mode, which rejected Hindi answers (`json_validate_failed`).
- **Cloudflare fixed:** it was returning an empty answer because its default output limit was used up by the model's
  reasoning. The limit is raised and every reply format is read.
- **Plan repair:** whatever shape a model returns is cleaned up. Scenes given as plain text are accepted, a broken
  revision never replaces a working plan (this caused `'str' object has no attribute 'get'`), and multi-sentence
  scenes are split so the video gets the scene count you set.
- `check_setup.bat` now shows today's quota use.

## v2.4 changes (human narration, cleaner images)
- **Expressive narration (default, unlimited):** each sentence is voiced phrase by phrase. Questions are slower with a
  rising pitch, exclamations get more energy, "..." builds suspense, and commas, full stops and question marks get
  natural pauses. Word-exact captions stay.
- **Gemini TTS (optional, most human):** `[voice] engine = "gemini"`. A directed documentary narrator with real question
  intonation and emphasis. The free tier allows about 10 requests a day, so one request narrates a whole video and
  it's split into scenes at the pauses. If quota runs out or the split looks wrong, it falls back to edge voices
  automatically.
- **Scripts written for the ear:** real questions, "..." before reveals, varied sentence length.
- **Image checks:** a free Gemini vision pass rejects phones and modern objects in historical scenes, text and
  watermarks, and broken anatomy, then regenerates. Each prompt now includes the exact period and place.
- **Less repetition:** shot types are varied, the main character appears in at most 4 scenes, and scenes that copy the
  character reference are regenerated without it.
- **Fixed:** broken Hindi letters in info cards (letter spacing broke Devanagari shaping).
- **Self-healing lock:** a lock left by a crashed or closed run is removed automatically when its process is gone.
  Errors that stop a run are written to `logs\pipeline.log`.

## v2.3 changes (living motion: no more slideshow)
- **2.5D camera:** a free depth model (Depth Anything V2 Small, 27 MB, downloads once, runs on CPU) separates
  near and far, so push-ins and pans have real parallax like a camera move. Without the model, a heuristic
  depth map is used automatically.
- **Animated elements, chosen per scene by the planner:** fire areas in the image shimmer with heat haze and glow
  flicker, embers and sparks rise, smoke and fog drift, rain falls, dust floats in light beams, water shimmers,
  candle/torch-lit faces flicker. The planner now designs prompts that include moving elements.
- **Film finish:** subtle grain and vignette on every frame.
- **Info cards:** animated date/place/person labels (e.g. "1193 ई. • नालंदा") on 3-5 scenes add learning value.
- **Optional real AI video:** `i2v_max_scenes` in `[motion]` animates the opening (and fire scenes) with an image-to-video
  model in your own ComfyUI (LTX-Video / Wan). Free but needs a strong GPU; on a 4 GB card a single clip takes many
  minutes, so it is off by default. Falls back to living motion if it fails.
- Switch back to the old zoom/pan any time with `engine = "kenburns"` (faster).
- Render time: living motion is heavier than Ken Burns. Expect about 2-4 minutes per Short on a 4-core CPU with
  NVENC; raise `render_workers` if you have more cores.

## v2.2 changes (documentary sound, monetisation readiness, speed, reliability)
- **Documentary audio:** narration is EQ'd, de-essed and compressed like broadcast voice-over. Each scene gets its
  own delivery (calm, tense, dramatic, reveal, somber) through voice rate and pitch. A cinematic hit under the hook,
  soft whooshes on transitions, scene ambience and sound effects (your `assets/sfx/` files first, then free CC0
  sounds from Freesound if you add `FREESOUND_API_KEY`). Music is picked by the story's mood from
  `assets/music/<mood>/` and ducked under the voice. Mastered to -14 LUFS.
- **Fact-check pass:** a second search-grounded check of every claim. Unsupported claims, or legends told as fact, are
  rewritten automatically, and QA blocks the video if any remain.
- **Better metadata:** hook-first description, sources, all credits (stock, CC0 sounds, music), AI disclosure,
  #shorts plus 4 focused hashtags, and a suggested pinned comment.
- **Your own voice:** `python -m studio.pipeline rerender <id> --voice my_take.m4a` rebuilds a video around your
  recording. See `CHANNEL_STRATEGY.md` for why this matters for monetisation.
- **Faster:** narration and images are made at the same time, several of each in parallel, and scene clips render in
  parallel (NVENC used automatically). Research is cached per topic.
- **Reliable:** if a run crashes (internet, quota), the next run resumes it and reuses the finished plan,
  narration and images. Manual: `python -m studio.pipeline resume <id>`. Full log in `logs\pipeline.log`.
  A lock stops the scheduler and the dashboard from running at the same time.

## v2.1 changes (after the first real video)
- Cuts the ~1 s of silence edge-tts adds around every scene (the first video had ~9 s of dead air).
- One-sentence scenes plus an automatic punch-in cut halfway through longer scenes, so the picture changes
  every 2-3 s without using more free image credits.
- Scene 1 is planned as the most striking, bright image; faster opening zoom; eased camera moves.
- A character reference portrait is made first and fed into every scene with the main character.
- Bigger hook text (its own short on-screen line) and bigger captions.
- The AI editor now flags legends stated as fact, dark openings and repeated framing.
- New QA checks: dead air and visual pace.

## What changed
| Step | Before | Now (default, free) | Fallbacks |
|---|---|---|---|
| Topic | typed by hand | `topics.txt`, then fresh ideas in your niche, no repeats, rotating story formats | |
| Research | OpenAI web search (paid) | Gemini free tier with Google Search grounding, sources saved | model knowledge, flagged "check facts" |
| Script + shot plan | OpenAI (paid) | Gemini free tier → Groq free tier → Cloudflare → Ollama (local) | OpenAI (paid) |
| Quality gate | none | AI editor scores hook, clarity, originality, accuracy; auto-revises until ≥ 7.5/10 | |
| Images | GPT Image (paid) | Cloudflare Workers AI FLUX.2 [klein] (free daily allowance), character reference for consistency | ComfyUI on your PC, OpenAI (paid) |
| Stock video | broken | Pexels (free key) only for scenes where real footage is honest, credits added | |
| Voice | edge-tts, one file | edge-tts per scene (free) with word timings | your own recording later |
| Captions | sentence timing guessed | word-by-word highlighted captions synced to the voice, hook title on screen | |
| Edit | one zoom, hard cuts | 5 camera motions, varied transitions, music ducking, -14 LUFS loudness | |
| QA | none | duration, resolution, loudness, black frames, pace, duplicate/blurry images | |
| Publish | manual | review queue → YouTube Data API upload scheduled at your times, AI disclosure set | |

Fixed bugs from the old build: a crash when building the report (`pexels_credits` undefined), a crash when
you uploaded your own voice, the Pexels code never being called, and caption paths breaking on Windows.

## Free-tier limits (checked December 2026, they change)
- **Gemini API free tier**: Flash models are free with per-minute and per-day caps you can see in AI Studio;
  free-tier prompts may be used by Google to improve products, so don't send private data.
  Google Search grounding is reported at about 5,000 free grounded prompts a month. One video uses ~4-6 calls.
- **Groq free plan**: `openai/gpt-oss-120b` about 30 requests/min and 1,000/day.
- **Cloudflare Workers AI**: 10,000 free neurons a day. FLUX.2 klein 4B at 896x1600 is ~210 neurons per
  image, so ~45 images a day: enough for 2 videos x 8 scenes plus retries.
- **edge-tts**: free, needs internet. **Pexels**: free key, credit the creator (done automatically).
2 videos a day costs **₹0** with these. The only paid parts are optional (OpenAI).

## Hardware
Nothing heavy runs locally by default: a normal PC with 8-16 GB RAM is enough; rendering a 50 s Short takes
1-4 minutes on CPU, faster with NVIDIA NVENC.
Going fully offline (no cloud at all) needs a GPU:
- **Ollama for scripts**: `qwen3:8b` wants ~6 GB VRAM or 16 GB RAM (slow on CPU). On a 4 GB GPU use `qwen3:4b`,
  but Hindi/Marathi writing gets noticeably weaker, so keep Gemini/Groq first.
- **ComfyUI for images**: FLUX needs 12 GB+ VRAM for good speed. With a 4 GB card, SDXL-Lightning or SD 1.5
  with `--lowvram` works at roughly 30-90 s per image and lower quality than cloud FLUX.

## Install (Windows)
1. Install Python 3.11+ (tick "Add to PATH") and FFmpeg (add its `bin` to PATH).
2. Double-click `setup_windows.bat`. It creates `config.toml` and `.env`.
3. Get free keys and paste them into `.env`:
   - Gemini: aistudio.google.com → Get API key
   - Groq (backup): console.groq.com → API Keys
   - Cloudflare (images): dash.cloudflare.com → copy Account ID; My Profile → API Tokens → create a token
     with the "Workers AI" permission
   - Pexels (optional stock video): pexels.com/api
   - Freesound (optional CC0 sound effects): freesound.org/apiv2/apply, then copy the API key (client secret)
4. Edit `config.toml`: niche, language, voice, publish times. Add topics to `topics.txt` (optional).
5. Run `check_setup.bat` to see what is ready.
6. Run `run_dashboard.bat` → **Generate** to make your first video and judge it.

Test without any keys: in `config.toml` set `order = ["mock"]` under both `[llm]` and `[images]`
(voice still needs internet).

## Automate 2 videos a day
- PowerShell in the folder: `.\install_schedule.ps1 -Time "05:30"`. Every day at 05:30 it makes
  `videos_per_day` videos (2) and logs to `logs\daily.log`. The PC must be on (or it runs when it wakes).
- Open the dashboard → **Review queue** to watch, approve or reject. Approving uploads the video as private
  with `publishAt` at the next free slot from `publish_times` (09:30 and 18:30 by default).
- Command line equivalents: `python -m studio.pipeline daily | list | approve <id> | upload <id> | resume <id> | rerender <id> [--voice file]`.

## YouTube upload (official API, optional)
1. console.cloud.google.com → new project → enable **YouTube Data API v3**.
2. OAuth consent screen (External, add yourself as test user) → Credentials → OAuth client ID → Desktop app
   → download JSON as `client_secret.json` into this folder.
3. `python -m studio.pipeline auth` and sign in with the channel's account.
4. In `config.toml` set `[youtube] enabled = true`. Keep `require_manual_approval = true`: you watch each video
   before it is scheduled. Uploads are marked as containing realistic synthetic media.

## Getting quality and staying monetisable
- One niche, one voice, one visual style. Edit `visual_style` and `formats` so videos look like *your* channel.
- Read every script. The AI editor catches weak hooks, not every factual error; history channels live or die
  on accuracy. Videos without search sources are flagged "not grounded" in QA.
- Swap in your own voice recording or add a personal intro now and then: human contribution is what
  separates a channel from "mass-produced" content.
- Watch retention in YouTube Studio after a week and change formats that lose viewers in the first 3 seconds.

## Honest expectations about monetisation
- The YouTube Partner Program currently needs **1,000 subscribers plus 4,000 public watch hours in 12 months,
  or 10 million Shorts views in 90 days**. From **1 February 2027** new applicants need double:
  8,000 hours or 20 million Shorts views. Monetising in 15 days is very unlikely for a new channel;
  plan for months.
- Since July 2025 YouTube's "inauthentic content" policy removes monetisation from repetitive,
  template-made, mass-produced videos, including AI ones. AI-assisted videos that teach something real and show
  clear creative input stay eligible. That's why this pipeline varies formats, researches facts, and keeps a
  human review step. Don't turn the review off to upload more.

## Why not drive the ChatGPT website with a bot?
Scripted use of the ChatGPT web app breaks OpenAI's terms (automated access and scraping), gets accounts
banned, and breaks on every UI change or captcha. The free APIs above do the same job legitimately and reliably.

## Why not free AI video APIs?
Checked December 2026: hosted image-to-video services give only a few watermarked, low-res clips a day as a
free tier, which isn't enough for 2 Shorts x 11 scenes and not safe for commercial use. Open models (LTX-Video,
Wan) are free but need a strong GPU. The living-motion engine gets most of the "real footage" feel for free,
on any PC, and the ComfyUI hook is there for when you have a bigger GPU.

## Better Hindi voices (optional, advanced)
edge-tts (default) is free and gives exact word timings for captions. AI4Bharat's Indic Parler-TTS
(Apache-2.0, Hindi and Marathi speakers) can sound more expressive and fits a 4 GB GPU in half precision, but it is slow,
sometimes garbles words, and gives no word timings. The most natural documentary sound is your own voice with
`rerender --voice`, which the mastering chain makes sound broadcast-ready.

## Files
- `studio/pipeline.py`: the automated flow and CLI · `studio/planner.py`: topics, research, script, critique
- `studio/llm.py`, `studio/images.py`: providers with fallback · `studio/tts.py`: narration + word timings
- `studio/render.py`: FFmpeg edit · `studio/quality.py`: checks · `studio/youtube.py`: upload
- `output/<id>/`: plan.json, images, audio, captions.ass, final_video.mp4, meta.json (title, description, QA)

## v2.8 startup (recommended)
Double-click `START_STUDIO.bat`. If localhost port 8501 is busy, Studio automatically tries 8502–8530. Existing `.env` and `config.toml` settings are copied to private local user settings for reuse in future extracted releases. See `RELEASE_v2.8.md`.

---

## v3.2 Cinematic Polish

This release replaces random slide, circle and zoom wipes with restrained film
cuts and occasional short dissolves. It also removes the unnecessary hard cut
to a second crop within a still image. After generating one video, use the new
**Cinematic polish** tab to inspect, preview, save and apply transition changes
without additional text/image/voice AI generation. The original is preserved
for restore. See `RELEASE_v3.2.md`.

---

## v3.4: Intelligent local masks + clean hook/fact typography

See `RELEASE_v3.4.md` for full details. After `Prepare one new history story`, choose **Auto-mask & Render**, **Auto-mark, then Review**, manual painting, or Skip in Stage 2. The first trained auto run may download a ~95MB MIT-licensed ONNX sky/water/person model. The model is executed locally after download; it is not a commercial API and has no daily quota. Fire/foliage suggestions are conservative geometry/color rules, NOT separately trained models. Flag, smoke and eye animation are not automated, to prevent distortion. On uncertain detection, the assistant leaves the scene alone. The separate mask previews show what was selected. No HTML widget is required for the video graphics: the renderer writes improved face-aware, smaller Hindi ASS text with no solid black bars.
