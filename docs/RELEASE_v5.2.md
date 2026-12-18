# Local Shorts Studio v5.2: a calmer, clearer History video

Made from the review of the auto-made Razia Sultan Short (61 s). Everything that worked stays; these are the changes.

## 1. Slower picture moves
- New default `[shots] pace = "calm"`: a picture holds about 3-6 s (shortest framing 2.6 s) instead of a new
  framing every 1-2 s. Camera moves are 15% gentler (`[motion] move_scale = 0.85`).
- The freed time carries one more map/clock/timeline and two more icons (`calm_extra_graphics`,
  `calm_extra_assets`), plus up to two masked punch-ins on key words (`calm_punches`).
- `pace = "fast"` brings back the v5.0 look. A config.toml from v5.0/v5.1 that still had the old default moves to
  calm on start-up; a pace you set yourself after updating stays.

## 2. Simple story script
- `[script] simple_story = true`: one story told in time order, short spoken lines, one question at the start, each
  line leads to the next, a clear ending. The critique and smoothing steps keep the script simple.

## 3. 3D move without stretched faces
- The person is cut out (face and body found first) and moved as one rigid piece over the background, so faces keep
  their shape. Close-ups keep the gentle zoom. `[motion] layered`, `fallback_parallax`.

## 4. Famous people look like themselves
- About 30 people (Shivaji Maharaj, Akbar, Aurangzeb, Rani Lakshmibai, Razia Sultan, Ashoka, Prithviraj Chauhan ...)
  get their known look: turban, beard, dress, age. `[images] famous_faces = true`.
- Put your own portrait, named like `shivaji.jpg`, in `%LOCALAPPDATA%\LocalShortsStudio\faces`; it is used as the
  face reference and survives new zips.

## 5. History sound kit
- 26 built-in sounds, no download needed: 5 kinds of rain (drizzle, heavy, on a roof, monsoon, rain with far
  thunder), far thunder and thunder crack, small and big fire, water lapping and flowing, soft wind, horse gallop,
  sword clash, crowd murmur, war drums, low drum, birds, footsteps on stone, door creak, page turn, quill, map pin,
  cloth swish, soft bell, knock. `[audio] sound_kit = "history"` keeps meme-style sounds out of history videos.
- Moving fire, rain, water and lamps get their own sound at the right moment (`living_sounds`), and each highlight
  card has a matching soft sound (`card_sounds`).

## 6. More careful marking
- Fire, water, lamps, smoke and shining things are found inside the place the picture analysis points to, never on
  a face. Eyes only blink when a real pair of eyes is found.

## 7. More maps, clocks and cards
- Battle map: two armies' arrows meet and crossed swords land (`battle_maps`). Old-ink map look for ancient,
  Sultanate and Vijayanagara stories.
- Sun-and-moon sky dial instead of a modern clock face for old eras (`sky_dial`, `old_era_sky_dial`).
- New top cards: a name plate when a famous person first appears (`[explainer] intro_cards`), chapter cards for
  time jumps ("तीन साल बाद", "उसी रात"), and a battle card with crossed swords.
- New icons: fort and oil lamp (diya). 22 icons in all.

## 8. YouTube stays connected across new zips
- After you connect once, the channel link and upload settings are also kept in
  `%LOCALAPPDATA%\LocalShortsStudio\youtube` (never in git). A new zip restores them on start. Disconnect removes the
  kept copy too. Kids and Stories channels are kept the same way.
