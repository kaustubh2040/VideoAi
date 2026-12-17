# Local Shorts Studio v5.1 (History)

Made from a full test of v5.0 on the Shaista Khan raid video (December 2026). Every change has a test in
`tests/test_v51_history.py`; nothing else in the flow changed.

| # | Change | Setting |
|---|--------|---------|
| 1 | The full-screen map works again. In v5.0 a naming mistake made every full-screen map fall back to the small corner map when `map_look = "auto"`. | `[effects] map_stage` |
| 2 | Icons stay off people: no icon in a scene with a main character, none in a scene that has a name, date, number, quote or place card, and an icon that would still cover a detected face is left out. "व्यापारी" no longer triggers the scales icon; the bare army icon is off (big numbers of soldiers still get the counter). | `[effects] icons_avoid_people = true` |
| 3 | No keyword pop-up that repeats the words of the caption at the same moment. | `[explainer] keyword_popups = false` |
| 4 | The hook question shows big in the hook and then leaves the screen. The small header can come back for a few seconds. | `[explainer] question_header_seconds = 0` |
| 5 | When the map takes the scene where a year is said, the year is shown with the place ("पुणे • 1663"). | automatic |
| 6 | 16 pictures per History video instead of 12, so no picture is reused about 4 times. A settings file that still has the old default 12 moves to 16 at start-up; a value you chose stays. About a third more picture requests per video. | `[script] scenes = 16` |
| 7 | A bit-rate ceiling on the final History file: about 120 MB a minute instead of about 500 MB. YouTube re-encodes every upload to a far lower rate, so the ceiling only shortens your upload. 0 switches it off. | `[render] max_mbps = 16` |
| 8 | The fact check also checks dates on on-screen cards ("1663 • 5 मार्च" was wrong; the raid was on the night of 5 April 1663) and removes a card with an unconfirmed detail. It also records the real place of each scene (for example Lal Mahal, a mansion in Pune), and the picture prompt follows it. | `[script] detail_lock = true` |

Still to check on a real run: script, voice and word-by-word caption timing, which need the AI services.
