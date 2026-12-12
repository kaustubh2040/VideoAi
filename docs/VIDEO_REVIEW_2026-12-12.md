# Review of the v3.9 test video (Krishnadevaraya's "24-hour schedule"), 12 December 2026

File: branch `Output-Uploaded-to-analyse-and-understand-creation`, compressed copy (16 MB of the 66 MB original).
The branch has no meta.json, plan or fact-check report, so the review is from the video itself.

## Technical

| | Measured | Verdict |
|---|---|---|
| Format | 1080x1920, 30 fps, H.264 + AAC 48 kHz | correct for Shorts |
| Length | 39.8 s | good (25-50 s) |
| Loudness | -14.5 LUFS, range 1.7 LU | ideal for phones |
| Dead air | none over 0.3 s | good |
| Cuts | 14 cuts, about 2.7 s per shot | good pace |
| Hook text | on screen from the first frame | good |
| Ending | a question for the comments | good |

## Scores

| Area | Score | Why |
|---|---|---|
| Ad safety (monetisation) | 9/10 | No gore, no profanity, respectful. Fine for full ads. |
| Copyright | 8/10 | AI pictures, no third-party clips. Music: only safe if it is the built-in synth or YouTube Audio Library tracks. Voice: Gemini TTS is fine; the edge-tts fallback uses Microsoft's free read-aloud service, a grey area for commercial use. |
| Accuracy | 4/10 | Several details are invented (below). This is the biggest problem: wrong facts get corrected in comments and hurt trust. |
| "Inauthentic content" risk | medium | A "24-hour schedule" timetable filled with guessed hours is a template; repeated across videos it is what the policy targets. The takeaway line and question ending help. |
| Retention structure | 7/10 | Hook, twist ("पर असली कमाल शाम ढलने पर"), takeaway, question ending are all there. |
| Visuals | 6/10 | Gothic pointed church window in a Vijayanagara court, European-looking helmets on guards, the king's face changes between scenes, the last close-up has an odd golden eye, and "सबसे संपूर्ण सम्राट?" sits over the crown with low contrast. |
| **Overall** | **6/10** | Ready technically, not yet ready on accuracy. |

## Facts checked

| Line in the video | What sources say |
|---|---|
| Day starts with "सादे दही-चावल" | Domingo Paes (c. 1520): before dawn the king drank sesame (gingelly) oil, exercised with weights and a sword, wrestled and rode until sunrise. The real routine is more striking than the invented one. |
| "रोज़ सुबह एक लाख की सेना संभालते" | No source for a daily review of exactly 1 lakh troops. |
| "दो करोड़ टका का खजाना" | Invented figure; *taka* is not Vijayanagara's coin (varaha / pagoda / hun). |
| Portuguese envoys bring a "gun deal" | Partly true: Portuguese arquebusiers helped take Raichur in 1520; the main trade was horses. |
| "तेनाली राम जैसे दिग्गज कवि" | Known mostly from later folk tales; should be framed as such. |
| Daily temple inspection, verses "at night", "रात नौ बजे" Vedic close | No source for these times; they fill the timetable. Krishnadevaraya did write the Telugu *Amuktamalyada*. |

Sources: [Paes on Krishnadevaraya's routine](https://notesonindianhistory.com/2018/03/krishnadeva-raya-personal-appearance.html?m=1),
[Battle of Raichur](https://en.wikipedia.org/wiki/Battle_of_Raichur), [Tenali Rama](https://en.wikipedia.org/wiki/Tenali_Rama).

## Why it happened

The v3.9 fact-check asks a model whether each line is supported. A model with search can still accept a
plausible detail. The format "a day in the life" invites a timetable, and the writer filled the hours.

## What v4.0 changes because of this video

1. **Evidence per line.** Every scene with a number, amount, currency, clock time or daily habit must carry
   the research note it comes from; a deterministic check compares it with the notes and sends the script back
   if it doesn't match. Numbers must appear in the notes. A routine needs its eyewitness named.
2. **Name the witness.** When the notes name an eyewitness or chronicle, the narration says so once, and a
   "स्रोत • डोमिंगो पेस" tag appears on screen.
3. **Folk figures framed** ("किस्सों वाले तेनाली राम").
4. **"A day in the life"** only for people whose day is described by a first-hand account.
5. **Period guard** in every image prompt and the vision check (no Gothic windows or European helmets in an
   Indian court; natural eyes and hands).
6. **Same face**: one fixed seed per main character on the first try.
7. **Readable question card**: a dark panel behind the ending question.
8. **One real photo** per video when one is free to use (Wikimedia Commons, PD / CC0 / CC BY), with credit.
