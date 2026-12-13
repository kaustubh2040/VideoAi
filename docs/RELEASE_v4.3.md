# Local Shorts Studio v4.3: story-first scripts, 20 reusable effects, live editing

Based on the third test video (a Portuguese envoy at Jahangir's court, Agra 1618).

## What the video showed

- **The script read as a list of facts**: 1618, five o'clock, 20 lakh, 12 gaz, 12 elephants, 10 kilo
  saffron, 5 tonnes of rice. Old court words (दीवान-ए-खास, जामा) were not explained. A stock line
  ("पर असली कहानी यहाँ से शुरू होती है") announced a twist that never came, and the ending was a lesson.
  The writer rules added in v4.0 ("daily habits, amounts and times", evidence everywhere) pushed it there.
- **Name rings on the wrong person**: the "सम्राट जहाँगीर" ring sat on the Portuguese man, a keyword ring
  sat on a chest, and "सम्राट अपने चित्रकारों" (not a name) sat on a painter with the caption over it.
- **Small clock**: the clock and its label were too small on a phone and appeared during a transition.
- **Blurry close-up**: one push-in landed on gold bokeh.
- **Slideshow feel**: single pictures with slow zooms, few cuts, no visual change on the words that matter.
- **The low "editor score" in QA was the script critic's score**, not a measure of the editing.

## Changes

### Script: back to the v4.1 story style
- One story about one person or group; every scene follows from the last.
- At most 3 numbers in the whole video (one year is free). More than 3 is flagged; 6 or more forces a
  rewrite. Stock twist lines are flagged, scenes over 14 words are flagged.
- Simple spoken Hindi, old words explained, one new name per scene, the takeaway said in the narrator's
  own words as the last beat of the story, never as a lecture.
- Research now also writes the human story in 3-4 lines: who wanted what, what stood in the way, what
  happened, what changed.
- The script critic scores clarity; below 7 the script is rewritten before any image is made.

### 20 reusable assets (`studio/asset_library.py`)
Each asset is generic: it appears whenever its words are spoken, in any story, on the exact word, in the
emptiest part of the screen (away from faces), with its own sound. Each is used at most once per video,
about 4-5 per video. All are drawn or generated on your PC: no stock clips, no licence, no Content ID.

| Asset | Shows | Spoken words (examples) | Sound |
|---|---|---|---|
| counter | the spoken number counts up ("20 लाख") | बीस लाख रुपये, पाँच हज़ार सैनिक | ticks, pop |
| calendar | pages tear off to a date | 15 अगस्त, तारीख | paper |
| hourglass | sand runs down | सालों तक, सदियों, इंतज़ार | sand, chime |
| scales | a balance swings | सौदा, व्यापार, कीमत, न्याय | coin, clank |
| scroll | parchment unrolls, lines appear | फ़रमान, चिट्ठी, संदेश, हुक्म | paper |
| seal | a wax seal stamps down | संधि, समझौता, मुहर | stamp |
| crown | a crown drops with sparkles | ताज, राज्याभिषेक, गद्दी पर, बादशाह बने | shimmer |
| ship | a ship sails over waves | जहाज़, बेड़ा, बंदरगाह, समुद्र | waves |
| army | soldier icons fill row by row | सेना, फ़ौज, सैनिक, लश्कर | drum |
| magnifier | a lens sweeps over a page | सबूत, जाँच, रहस्य, जासूस | swoosh, chime |
| bars | prison bars slam down | कैद, जेल, गिरफ़्तार, ज़ंजीर | clank |
| quill | a quill writes a line | लिखा, किताब, इतिहासकार | scratch |
| bell | a temple bell swings with rings | मंदिर, पूजा, आरती | bell |
| stamp | a red stamp with the word | मिथक, झूठ, अफ़वाह, हकीकत | stamp |
| coins | gold coins tumble down | सोने के, खज़ाना, सिक्के, अशर्फ़ी | coins |
| petals | petals drift down | जश्न, स्वागत, शादी, विजय | shimmer |
| arrows | two volleys of arrows | तीर, बाण, धनुष | arrows |
| slash | a sword swipe with sparks | तलवार, जंग, युद्ध | shing |
| cannon | white flash, camera shake, smoke | तोप, धमाका, बारूद | boom |
| heartbeat | the frame edges darken red and pulse | डर, खतरा, साज़िश, धोखा, ज़हर | heartbeat |

Figurative speech does not count ("सोने चला गया" = went to sleep, "डर नहीं था", "बिजली बनकर").
13 new sounds were added to the generated sound kit (coin, shing, bell, heartbeat, stamp, scratch, clank,
drum, waves, arrows, sand, rewind, punch).

Settings in `config.toml` under `[effects]`: `max_assets = 5`, `edit_moves = true`, `max_punches = 4`.

### Live editing instead of a slideshow
- **More cuts**: 2 shots from 2.3 s, 3 from 4.2 s, 4 from 6 s, each at least 1.1 s, always on a word
  boundary. `pace = "classic"` under `[shots]` brings back the v4.2 pace.
- **A gentle reframe** (78 % of the picture, still sharp) when a picture has no detail worth a close-up.
- **Sharpness guard**: a close-up is skipped if that part of the picture is blurry (bokeh, soft background).
- **Varied camera moves**: new pan-down and two diagonal drifts; two shots in a row never move the same way.
- **Push-ins on the turn of the story** (लेकिन, अचानक, तभी, आख़िरकार) and on big numbers, at least 4 s
  apart, with a soft punch sound.
- **Flashback grade** once per video for सदियों पहले / बरसों पहले / बचपन / याद: sepia, vignette, film grain
  and a rewind sound.
- **Graphics wait for the transition** to finish before they appear (0.4 s).

### Explainer fixes
- Names are a chip in empty space with a small person icon. No more rings on people.
- A word after a title must look like a name (not अपने, not a plural like चित्रकारों).
- Every fact card, place tag, quote and keyword is placed in empty space with the same face-aware layout
  as the maps.
- The clock is a third bigger (radius 150 px) with a label that grows with it.

### Quality check
- "editor score" is renamed **script score** (it always rated the script).
- New **edit score** (0-10, a warning, not a block; `min_edit_score = 7.0`): shot pace, longest hold,
  camera variety, effects and assets, push-ins, sound on visual changes, transitions, and a penalty for
  any graphic on a face. The details are saved in the video's metadata as `edit_report`.

## Research used
- YouTube: inauthentic and repetitive content policy, mass-produced or template content
  (https://support.google.com/youtube/answer/1311392,
  https://www.tubefilter.com/2026/07/13/youtube-inauthentic-content-monetization-policy-update/).
  Every video now gets a different set of effects chosen from its own words, and the story is written
  fresh for each topic.
- Shorts editing for retention: a visual change every 1.5-3 s, pattern interrupts, sound on every visual
  change, text that moves with the voice
  (https://www.opus.pro/blog/ideal-youtube-shorts-length-format-retention,
  https://www.opus.pro/blog/video-editing-tips).

## Tests
176 automated tests pass (15 new). A test render with five scenes produced a map, a counting number, falling
coins, a cannon blast, a seal and petals, two push-ins and a flashback, all placed away from faces.
Not yet tested on Windows.

## v4.3.1 fix (Dec 13): render stopped on a late push-in

**What happened**: the Bernier video stopped at the final render with
`Error when evaluating the expression 'trunc(1920*(1+0.12*between(t,28.969,...)...`.
The push-in formula used `exp(-(t-28.969)*38)`. Before the push-in starts that is `exp(+1100)`, which is
infinity, and `0 x infinity` is not a number, so FFmpeg could not size the frame. It only happened when a
push-in landed later than about 19 seconds into the video, which is why the earlier test renders passed.

**Fix**:
- Every push-in, cannon shake and flash formula now uses the time since the effect started, clamped to
  0-2 seconds, so it stays finite at every moment of any length of video. The effect looks the same.
- Before the final render, each screen effect's formula is checked in Python over the whole video; an
  unsafe one is dropped on its own and logged, instead of stopping the video.
- If FFmpeg still refuses the push-in/shake pass, the final render runs once more without it (one retry,
  never a loop) and the log says why.
- 6 new tests (`tests/test_v431_screen_fix.py`), including a real FFmpeg render with effects at 28 to 55 s.

**Your stopped video**: it was kept. Open tab 3 (Living scenes / Render) and resume it; the narration,
images and plan are reused, only the render runs again.
