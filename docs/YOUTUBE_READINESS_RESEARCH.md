# YouTube readiness research (checked 12 Dec 2026)

What YouTube's own pages say today about monetising an AI-assisted Hindi history Shorts channel, and what each
rule means for this studio. Sources are listed at the end; official YouTube pages come first.

## 1. Getting into YPP and staying paid

| Fact | What it means for us |
|---|---|
| From **1 Feb 2027**, new YPP applicants need 1,000 subscribers plus **8,000 watch hours (12 months) or 20M qualified Shorts views (90 days)**. Channels already in YPP keep their status. | Shorts-only growth is now a much higher bar. A weekly long-form video (4-10 min) gives a second route through watch hours. |
| Fan funding (memberships, Super Thanks), Shopping and Creator Partnerships stay at 500 subs + 3,000 hours or 3M Shorts views. | A realistic first milestone. |
| From 1 Feb 2027 a channel needs **10M qualified Shorts views every 90 days** to earn from the Shorts Creator Pool each month. | Consistent quality matters more than volume. |
| A channel stays "active" with 5 Shorts uploaded every 90 days (or 1M Shorts views / 1,000 hours). | Easy to meet. |
| Shorts revenue is paid on **engaged views**, not the public view count (every start and replay counts as a view since 31 Mar 2025). | Retention and replays, not raw plays, earn money. |
| Music only reduces the creator pool when it is YouTube partner music or Dream Track. Our synthesised beds and your own licensed tracks do not. | Keep using our own music. Library tracks you add can still trigger Content ID claims, so keep their licences. |

## 2. Monetisation policy: "inauthentic content" (the main risk for AI channels)

The policy (renamed from "repetitious content" in July 2025, clarified on 16 July 2026) is judged on the
**channel as a whole**. Not monetisable:

- "AI-generated content made with generic or unoriginal templates".
- "Image slideshows, templated storylines, or scrolling text with minimal or no narrative, commentary, or
  educational value".
- Videos that "vary little from one to the next" and are easy to mass-produce; tutorials repeating what is
  already common on YouTube.
- Off-putting or emotionally manipulative content made to chase views.
- AI personas of real people discussing finance, legal, health or medical topics.
- Realistic visuals that trick viewers about real events (fake deaths, fake disasters).

Allowed: AI used for "a unique character and narrative you invented", AI background visuals, and a series with a
consistent format **when each video has a distinct storyline, focus, or concept**.

What this means for us:
1. Every video must teach something specific and sourced, with a clear story, not a list read over pictures.
2. The channel must not look like one template: vary hook shapes, title shapes, opening shots and music across
   videos, while keeping a recognisable identity (voice, captions, sign-off).
3. Each video needs a point of view: a short line of the channel's own take ("why this still matters", "what
   most people get wrong"), which counts as commentary.
4. Motion, cuts and graphics matter: a still-image slideshow is the example YouTube names.
5. Your own voice on some videos and your human review before upload are the strongest signals of a real creator.

## 3. AI disclosure

- Realistic AI-made or AI-altered content must be disclosed. On Shorts the label is an overlay on the video.
- Since **May 2026** YouTube also detects photorealistic AI itself and labels undisclosed videos automatically.
- YouTube says the label alone does not change recommendations or earnings.

What this means for us: keep `containsSyntheticMedia = true` on upload (already on) and keep the line in the
description saying visuals are AI illustrations, not archival footage. Never present an AI picture as a real photo.

## 4. Advertiser-friendly rules that hit a history channel

| Topic | Full ads | Limited or no ads |
|---|---|---|
| War and battles | Non-graphic educational coverage of war and conflict | Graphic injury, death or suffering: **no ads in any context** |
| Dead bodies | Fully obscured or non-graphic, in historical context | Bodies with obvious injury: limited ads |
| Executions, torture | | Real executions or torture: no ads regardless of context |
| Shock | Light or moderately shocking, in a documentary context | Content whose whole purpose is to shock: no ads |
| Tragedy | Discussion of loss of life that is not exploitative | Content that profits from or exploits a sensitive event: no ads |
| Language | Occasional mild words | Strong profanity in title or thumbnail: no ads |

The rules cover the video, title, thumbnail, description and tags. Communal or religious framing that blames a
community also falls under the hateful and controversial-issues rules.

What this means for us: battles are fine when shown as strategy, movement and aftermath without gore. Image
prompts and the image checker must reject blood, wounds, corpses, beheadings and torture. Scripts must describe
deaths factually without lingering, and never blame a religion or community for what rulers did.

## 5. What the Shorts feed rewards

- **Viewed vs swiped away** is the hook test. Around 70% is excellent, around 50% average, under 30% the Short
  stops being shown.
- **Average percentage viewed**: above 70% excellent, 50-70% solid.
- **Replays count**, so an ending that flows back into the opening adds engaged views.

What this means for us: a scroll-stopping first 1.5 s (image, on-screen claim, sound), an open question by 3 s,
a second hook near the middle, a payoff that keeps the title's promise, and an ending that loops or asks a real
question. Titles must be curious but honest: clickbait that the video does not deliver lowers retention and
breaks the misleading-metadata rules.

## 6. Where the studio stands today

Already good: own researched and fact-checked scripts, rotating formats, no repeat topics, living motion and shot
cuts (not a slideshow), explainer graphics, synthesised licence-free sound, AI disclosure on upload, sources in the
description, private scheduled uploads with human approval.

Gaps found in the code:
1. No ad-safety check: neither the script critic nor the image checker looks for gore, graphic death or
   communal blame (`studio/planner.py` critic, `studio/images.py` vision check).
2. Variety is only checked for topics. Nothing stops ten videos in a row with the same hook shape, title shape,
   opening shot or music (`studio/planner.py` `pick_topic`).
3. No required "value" beat: the script has no slot for the channel's own take or the takeaway.
4. Retention structure is only described in the prompt; the critic does not score the open loop, the mid-video
   re-hook or the loop ending, and QA does not check them.
5. Metadata has one title, no honesty check against the payoff, and no readiness summary before upload.

## Sources

- YouTube Help, Changes to the YouTube Partner Program: https://support.google.com/youtube/answer/12843009
- YouTube Help, Channel monetization policies (inauthentic and reused content): https://support.google.com/youtube/answer/1311392
- YouTube Help, Advertiser-friendly content guidelines: https://support.google.com/youtube/answer/6162278
- YouTube Help, Shorts monetization policies: https://support.google.com/youtube/answer/12504220
- YouTube blog, Improving AI labels for viewers and creators (27 May 2026): https://blog.youtube/news-and-events/improving-ai-labels-viewers-creators/
- How YouTube Works, AI: https://www.youtube.com/howyoutubeworks/ai/
- TechCrunch, YouTube clarifies policies around AI slop and upsetting videos (20 Jul 2026): https://techcrunch.com/2026/07/20/youtube-clarifies-policies-around-ai-slop-and-upsetting-videos/
- Gyre, Shorts view count update (feed metrics and benchmarks, not an official source): https://gyre.pro/blog/youtube-shorts-view-count-update-impact-strategy-what-to-do-next
