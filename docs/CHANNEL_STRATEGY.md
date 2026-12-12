# Channel strategy: growing a monetisable Hindi history Shorts channel

No software can guarantee monetisation. YouTube people review your channel before you get into the Partner
Program (YPP). This plan raises your chances, and the pipeline is built to support it.

## 1. The bar you have to clear
- **YPP entry today:** 1,000 subscribers plus either 4,000 public watch hours in 12 months or **10M Shorts views in
  90 days**. From **1 Feb 2027** new applicants need **8,000 hours or 20M Shorts views**. Shorts ads also need
  10M Shorts views every 90 days. If you get in before February, the old thresholds apply to you.
- **Fan Funding** (memberships, Super Thanks) opens earlier: 500 subscribers, 3 uploads in 90 days, and
  3M Shorts views or 3,000 hours.
- **Realistic timeline:** a new channel usually needs 3 to 9 months of steady, good uploads. Fifteen days only happens
  with a viral breakout, and you can't plan for that.
- **Shorts views do not count toward watch hours.** Add one long-form video (4-10 min) a week, and Shorts can then
  send viewers to it. A long-form mode is the logical next step for this tool.

## 2. Staying clear of "inauthentic / reused content"
Reviewers look at the **channel as a whole**. Problems they flag: videos that look and sound the same,
template churn with no point of view, AI voice reading facts anyone could copy, and content you didn't make.
What protects you, and what this pipeline does:

| Reviewer asks | What we do |
|---|---|
| Is it original? | Your own script for every video, researched and fact-checked; 7 rotating story formats; no repeat topics |
| Does it add value? | Each Short teaches one specific, sourced thing; legends are labelled as legends |
| Is there a human creator? | **You review every video before upload.** Record your own narration for some videos (`rerender --voice`) |
| Is it honest? | AI-visual disclosure in the description plus `containsSyntheticMedia` on upload; sources listed |
| Are assets licensed? | Generated images, Pexels, CC0 Freesound, synthetic SFX, your licensed music, all credited |

**Strongest single upgrade:** narrate in your own voice. Even 1 video in 3 with your real voice, or a recurring
10-second personal intro, changes how a reviewer sees the channel. Record on your phone in a quiet room.
`python -m studio.pipeline rerender <id> --voice my_take.m4a` rebuilds the video around it with the same
mastering chain.

### v3.9: what the studio now does automatically
- Every script has the channel's own **takeaway** line (our commentary), not only facts.
- Scripts, titles and pictures are kept **advertiser-friendly**: battles without gore, deaths stated plainly,
  no profanity, no blaming a community. Graphic war content gets no ads in any context.
- Each video is compared with your **last 15** so openings, title shapes, first shots and music moods rotate.
- The **readiness score** in Review & upload shows what still needs you before you approve.
- AI disclosure: since May 2026 YouTube labels undisclosed realistic AI by itself, so we always disclose. The
  label does not reduce reach or earnings.

### v4.0: proof on screen ("सबूत के साथ" made real)
- Every number, time and daily habit in a script must come from the research notes; invented details are sent
  back to the writer. Daily-routine stories say who recorded them ("डोमिंगो पेस के मुताबिक"), and a
  "स्रोत" tag shows the eyewitness on screen.
- One **real photo** per video when a free one exists (temple, fort, coin, painting), credited on screen and in
  the description. Real material is the clearest sign the channel is not mass-produced AI.
- Uploads go out with an English title localisation, into your series playlist, with the question as the first
  comment (pin it in the app). Connect the channel in tab 5.

### v4.1: every video edited for its own story
- YouTube's inauthentic-content rule (July 2025) targets channels whose videos follow one repeated template.
  Each video now gets one of 8 edit styles that fits the story, never the same style twice in a row, with its
  own grade, transitions and caption colour.
- Edits follow the script: a place gets a map with a pin, a journey a route line, a time a clock, a year a
  timeline, and rain, storms, fire, snow or fog appear when the story or the picture has them. At least 3 per
  video, each with its own generated sound. This is visible effort per video, which is what reviewers look for.
- Keep the identity steady anyway: same voice, same sign-off, same caption font. The variety is in the edit,
  not the brand.

## 3. Positioning
- **Niche:** "Untold stories of Indian history" in Hindi. Keep it narrow for the first 100 videos.
- **Channel promise** (bio and banner): *"इतिहास की वो कहानियाँ जो किताबों में नहीं मिलीं, 60 सेकंड में, सबूत के साथ।"*
- **Consistent identity:** same narrator voice, same caption style, same visual style, same sign-off line.

## 4. Series (people subscribe to series, not single videos)
Put a series name in `topics.txt` lines, for example "सिंहगड फाइल्स #3: ...".
1. **मराठा फाइल्स**: Shivaji Maharaj's commanders, forts and battles
2. **मिथ vs सच**: popular legends checked against sources
3. **एक फैसला**: one decision that changed Indian history
4. **भूले हुए नायक**: forgotten people (scientists, queens, soldiers)
5. **किले की कहानी**: one fort per episode, with stock footage of the fort today

Make a YouTube playlist per series and add each Short after upload (one tap in Studio).

## 5. What makes a Short work (and what the pipeline enforces)
- **0-1.5 s:** a striking image plus an on-screen hook question plus a sound hit. If they don't stop, nothing else matters.
- **By scene 3:** open the question the viewer needs answered. **Around the middle:** a twist or second hook.
- **Every 2-3 s:** something changes: a new image, a punch-in, a sound.
- **No dead air:** silence is trimmed between scenes.
- **A payoff that keeps the hook's promise** (the title too: pick the title option the video pays off best). The last line loops back or asks a real question; pin that question
  as a comment (it's saved in `meta.json` as `pinned_comment`).
- **Length:** 35-50 s is the sweet spot for story Shorts.

## 6. Posting rhythm
- 2 Shorts a day at fixed times (09:30 and 18:30 IST in `config.toml`). Consistency beats volume.
- If quality drops, post 1 a day. A weak video drags down how YouTube tests the next one.
- Weekly: 1 long-form video once that mode exists, plus 1 community post or poll.

Benchmarks for the Shorts feed: **viewed vs swiped away** around 70% is excellent and under 30% stops
distribution; **average % viewed** above 70% is excellent. Shorts revenue is paid on engaged views, so replays help.

## 7. Weekly review (30 minutes, every Sunday)
In YouTube Studio > Analytics, for each Short:
1. **Viewed vs swiped away.** Under ~60% viewed means the hook is weak. Change the hook style or the first image.
2. **Average % viewed.** Under 70% means pacing; check where the retention graph drops.
3. **Subscribers gained per video.** Make more of the series that convert.
Write down what worked in `topics.txt` comments and add topics like the winners.

## 8. Before you apply to YPP
- Hide or delete your weakest early videos if they look template-made.
- Make sure the About page, banner and playlists look like a real channel.
- Have a few own-voice videos and at least a few long-form videos on the channel.
- Check that every description lists its sources and credits (the pipeline writes these).
