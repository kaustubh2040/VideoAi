# Local Shorts Studio v5.0: the look of the best channels

Built from the study of top Hindi history and story Shorts and of your own uploaded videos (the plan rows H1-H12
and S1-S8). Everything is on by default, each part can be switched off in the settings, and a video that does not
use a tool renders exactly as before.

## History shorts

| Plan | What changed | Setting |
|---|---|---|
| H1 fact lock | Before the voice is recorded, every spoken date and small detail (a number of guards, a disguise, a time of night) must be in the research notes; anything else is rewritten or removed. The source chip only shows when it names a real source (a book, a report, a letter, a record). | `[script] detail_lock` |
| H2 2-second framing | A new framing (cut, push-in or punch crop) about every 2 seconds, from the same pictures. The quality check now aims for at most 3.2 s on one framing. | `[shots] pace = "fast"`, `max_hold` |
| H3 map stage | A named place or journey cuts to a full-screen relief map: the camera glides from the whole subcontinent down to the place, a pin lands with a pop, the name appears, and a journey draws itself as a dashed line with a moving marker. Atlas look (warm land, blue sea) or parchment look for old eras and dark stories. Falls back to the old map card if anything fails. | `[effects] map_stage`, `map_look` |
| H4 evidence | The real photo now lands like a printed piece of evidence: tilted print with a border and shadow, a red "असली तस्वीर" stamp and the year in gold, with paper and stamp sounds. | `[effects] evidence_card` |
| H5 fact bar | When the story says two or more numbers ("डेढ़ सौ संतरी", "पाँच लाख सैनिक", "26 साल"), each one pops into a gold chip at the top as it is said and stays there. Bare years are left to the timeline. | `[explainer] fact_bar` |
| H6 question header | When the hook is a question, it stays at the top of the screen until the answer, then flips away. | `[explainer] question_header` |
| H7 more shots | Punch crops of faces and details give more framings from the same pictures. | `[shots] pace` |
| H8 same face | The planner now lists the named people with one fixed English look each. Whenever a person is named in a scene, their look goes into the picture prompt with their own seed, so the same face comes back. (One main character already had this since v4.0; now every named person has it.) | `[images] era_look` |
| H9 period look | Each picture prompt gets a line for the era: Maratha angarakha, pagadi and Deccan forts; Mughal jama and red sandstone; Rajput, Sultanate, Vijayanagara, British India and ancient India too. The planner is asked to name the real place (Lal Mahal, not a tent camp). | `[images] era_look` |
| H10 sound pack | Swoosh and paper on maps, a pop per pin, a pen scratch on the timeline, paper and stamp on the evidence card, a tick per fact chip, a low drone under the hook. New built-in sounds: buzz, ding, typing, pen, burn. | `[effects] hook_drone` |
| H11 timeline | When two years are spoken in one line, the timeline marker starts at the first year and an orange bar fills to the second. (The timeline itself has existed since v4.1.) | always |
| H12 look per era | A light colour look on top of the edit style: an aged print look for ancient, Sultanate and Vijayanagara stories, a warm look for Maratha, Mughal and Rajput, a slightly faded look for British India. | `[effects] era_grade` |

### Living pictures (character motion)

The depth camera already existed (`[motion] parallax`), but at 0.55 it was too gentle to notice. It is now 0.8,
and pictures come alive without any AI video model:

- people in front breathe and sway a little, crowds of three or more faces move as a crowd;
- faces blink every 3 to 5 seconds when the eyes can be found;
- faces are protected from warping by blending toward the depth around them.

Settings: `[motion] parallax_strength`, `alive`, `blink`. Old configs are upgraded from 0.55 to 0.8
automatically (set `upgrade_parallax = false` under `[motion]` to keep yours).

Not included: talking mouths and walking figures. Lip sync and real body animation need an image-to-video model
that does not fit a free 4 GB GPU at a good quality per 20-minute video; `[motion] i2v_max_scenes` still lets you
use your own ComfyUI setup for a few hero shots.

## Stories 18-24

| Plan | What changed | Setting (`stories.example.toml`) |
|---|---|---|
| S1 depth camera | The same 2.5D depth camera with breathing and blinks replaces the flat zoom. Falls back to the flat camera per shot. | `[render] depth_camera` |
| S2 character motion | As above. | `[motion]` (shared with History) |
| S3 phone screens | A chat that fills bubble by bubble with typing dots and a ding, an incoming call with pulsing buttons and a buzz, or a notification banner. The writer adds them only where a phone is part of the story (at most 2 scenes). | `[fx] phone_screens` |
| S4 punch word | On the twist, the key word fills the screen with a white flash and a hit. | `[fx] punch_word` |
| S5 stamps | Time and place typed in the top corner ("रात 2:14 · हॉस्टल") with a typing sound, when the time or place changes. | `[fx] stamps` |
| S6 story sound | A heartbeat under the turn, half a second of silence before the twist line (the music dips there), a hit at the twist, the music lifting for the climax. | `[fx] story_sound`, `twist_pause` |
| S7 time jumps | "3 दिन बाद" cards with a film-burn flash, from the writer or found at the start of a line. | `[fx] time_jumps` |
| S8 Part 2 | A "भाग 2 जल्द..." card at the end when the writer marks the story as a series. | `[fx] part2_card`, `part2_text` |

Phone messages, stamps and the punch word go through the same YouTube safety check as the narration.

## Tested here

- 313 automated tests pass (one Streamlit test needs Streamlit installed and was not run).
- A practice History video and a practice Story video were built end to end and checked frame by frame
  (question header, chat bubbles, stamp, punch word).
- The map stage was checked on India to Pune and on a Pune to Agra journey.
- Living motion and blinks were checked on a frame from your uploaded video.

Not measured here: the speed of the depth model (Depth Anything V2 Small) on your PC, because it could not be
downloaded in the test machine; the built-in depth estimate was used in testing. The map stage takes about
11 seconds of CPU per map shot at full size.

## Credits

Relief map: made with Natural Earth. Free vector and raster map data at naturalearthdata.com, public domain
(`assets/maps/CREDITS.txt`).
