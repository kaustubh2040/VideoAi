# Local Shorts Studio v4.2: graphics in empty space, never on a face

Based on the second test video (Portuguese spies in 1630s Agra).

## What the video showed

- The map card was 845 px wide, solid, and sat in the middle of the screen: at 4 s it covered the
  narrator's whole face.
- "आगरा से गोवा तक" showed the same Agra pin again instead of a journey (a Hindi vowel sign broke the
  "से ... तक" rule), so the video had the same map twice.
- The REAL PHOTO tag and the credit were printed at the picture's edge, so the camera's slow push cut
  them ("EAL PHOTO"), and the tag sat under the source label.
- The real photo was a manuscript credited to someone active in 1394, shown as a record about Mughal
  cannon in the 1630s. That is not evidence for the story.

## Changes

- **Small, see-through map**: 40 % of the screen width (432 px), a glass card with the picture visible
  through the land and sea, zoomed out to show the coastline around the pin, readable place names.
- **Placement in empty space** (`studio/layout.py`): for the exact seconds a map, clock, timeline or fact
  tag is visible, the app maps every face (with the head-wear above and the chin below), the subject of
  the line and other details onto the screen, including camera close-ups and the slow zoom. It picks the
  spot with the least behind it, between the top labels and the captions. If every spot is busy, the
  graphic gets smaller and moves to a corner.
- **Better face finder**: YuNet (OpenCV Zoo, MIT licence, 227 KB, `assets/models/`) runs on your PC with
  no key and no internet. It found faces the old detector missed (a close-up portrait, two men side by
  side). Gemini's faces, when available, are combined with it. Old videos get the new faces on their next
  render without a new Gemini request.
- **One map per place**: a second map is only shown when it adds a new place; a journey is preferred to a
  plain pin.
- **Clock**: smaller (radius 112 px), see-through face, larger time label, placed like the map.
- **Real photo frame**: photo, tag and credit stay inside the centre 80 % and below the source label;
  a long author name is shortened, the licence never.
- **Real photo period check**: a document dated more than 120 years before the story's year is skipped.
  A modern photo of an old building is still allowed.
