# Local Shorts Studio v4.0 (12 December 2026)

Built from the review of the v3.9 test video (docs/VIDEO_REVIEW_2026-12-12.md).

## Accuracy first
- **Evidence per line**: the writer copies the research note behind each line into `evidence`. A free,
  deterministic check (`youtube_ready.evidence_problems`) rejects a number, amount, currency, clock time or
  daily habit that the notes don't back, and any number missing from the notes. It sends the script back for a
  revision (no extra model calls beyond the normal revision).
- **Name the witness**: daily-routine stories must say who recorded them; the explainer shows a
  "स्रोत • <name>" tag when the narration says "... के मुताबिक" or "... ने लिखा".
- **Folk figures** (Tenali Rama and similar) must be framed as folk tales in the same sentence.
- Research asks for eyewitness accounts and what they actually say; the fact-checker now treats an unsourced
  habit, time, amount or wrong-period currency as unsupported.
- Readiness score: new 10-point check "Every number, time and habit traced to research".

## Value nobody else adds
- **One real photo per video** (`studio/archival.py`): a public-domain, CC0 or CC BY photo or painting of the
  real place or object from Wikimedia Commons, framed 9:16 with a "REAL PHOTO" tag and the credit on screen
  and in the description. Share-alike, non-commercial and no-derivatives licences are never used. Falls back to
  an AI picture when nothing free fits. `[archival] enabled = true`.
- **On-screen source tag** for the eyewitness.
- **English title and description** as a YouTube localisation.

## Better pictures
- Period guard in every prompt and in the vision check (wrong-region architecture and armour, unnatural eyes,
  extra fingers).
- The main character uses one fixed seed on the first try, so the face stays closer across scenes.
- The ending question card has a dark panel behind it.

## YouTube
- New tab **5 · YouTube channel**: upload `client_secret.json`, **Connect my channel**, see the channel name,
  choose publish mode (schedule / now / private), series playlist, question comment, English localisation,
  category. Guide: docs/YOUTUBE_SETUP.md.
- **Approve & upload** uploads with a progress bar, then adds the playlist and the comment.
- **A video that fails QA can still be uploaded** after you tick "I checked the problems". The override is
  recorded. CLI: `python -m studio.pipeline approve <id> --override-qa`.
- Expired connections (Google "Testing" apps end after 7 days) show a clear "click Connect again" message.

## Tests
129 automated tests (28 new). Offline mock video builds end to end.
