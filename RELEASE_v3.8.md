# Local Shorts Studio v3.8 — One-click AUTO video, AI-marked shots, animated explanations

Built on v3.7 (script writer, fact check, Visual Director, living motion, cinematic cuts are all kept).
This release fixes what the review of the Rani Lakshmibai video (54 s, v3.7) found.

## What the review found in the v3.7 video
| # | Problem in the v3.7 output | Fix in v3.8 |
|---|---|---|
| 1 | Ran **54.2 s** with 11 scenes and ~133 words, although the target is 40 s and the budget ~100 words | Script is cut to budget before images (`planner.tighten`), and Auto re-voices a shorter script once if the final video is still over `max_seconds` |
| 2 | Each picture stayed **~5 s** on screen with one slow zoom: reads as a slideshow | **Shot director**: one picture becomes 2-3 camera set-ups (wide → close-up on what the sentence is about → detail), cut on word boundaries |
| 3 | Captions broke phrases: "में अंग्रेजों की", "से मैदान थर्रा", "थी?" alone | Phrase-aware captions: a postposition/helper verb never starts a caption, punctuation always ends one, lonely one-word captions are merged |
| 4 | Hook title small, thin and over the turban; fact cards tiny and faded at the top | Hook is large text on a transparent glass panel with a gold accent, placed away from faces; cards are glass tags |
| 5 | Only 3 small text cards: nothing **explained** the story on screen | **Explainer**: animated transparent graphics timed to the exact word (dates, numbers, places with a pin, a lock-on ring + name tag on the person, quotes, source/legend tags, keyword emphasis, VS for contrasts) |
| 6 | Picture problems the vision check let through: conical East-Asian hats on British cavalry, modern multi-storey buildings in Jhansi, ending on a bronze statue of the Rani | Stricter free vision check (wrong-army headgear, modern buildings/artillery, bronze reliefs and statues of a real person) |
| 7 | Face protection silently OFF on new installs: OpenCV 5 removed the Haar face detector | requirements pinned to OpenCV 4.x (reinstalled once on next start); stronger face check (alt2 cascade + skin + eyes) |
| 8 | Living-motion scenes were a locked-off camera | Masked scenes also get a slow eased camera push |
Loudness (-14.1 LUFS), no black frames and no dead air were already fine and stay unchanged.

## New
1. **⚡ AUTO button** (tab 1, next to Prepare) and `python -m studio.pipeline auto`: topic → research → script →
   fact check → images → AI scene marking → living-motion masks → narration → shots, explanations, captions,
   sound → QA → automatic length repair → `upload/` folder (title, description, tags, pinned comment,
   thumbnail). A live progress bar shows each step. The daily scheduler uses the same pipeline
   (`[auto] daily_uses_auto = true`). Publishing still needs your Approve click.
2. **AI scene marking** (`studio/scene_intel.py`): one free Gemini Flash-Lite vision call per picture marks the
   subject the sentence is about, close-up details, faces, the text-safe zone, and the parts that really move
   (fire, lamp flames, water, clouds, smoke, flags, leaves). Boxes are refined to pixels locally (GrabCut +
   colour gates) and saved as living-motion masks; faces are always cut out. ~10 calls per video of the
   ~500/day free quota. No key or quota used up → local face/saliency detectors; nothing breaks.
3. **Shot director** (`studio/shot_director.py`): close-ups are framed on those boxes, never tighter than 1.9x,
   and sharpened once so they stay crisp at 1080x1920. Scenes with motion masks stay one continuous shot.
4. **Explainer** (`studio/explainer.py`): beats come from (a) the script itself (the writer now returns an
   `explain` field per scene: zero extra calls), else (b) one free "overlay director" call, else (c) offline
   rules. **Every word on screen must already be in that scene's narration** (or its fact-checked card), so a
   model cannot put a new name, date or number on screen. Pure ASS vector graphics in the existing caption pass:
   no extra encode.

## Settings (added automatically on start, your values are never changed)
`[shots]`, `[intel]`, `[explainer]`, `[auto]` sections; see config.example.toml.

## Tested here
- 60 existing + 14 new v3.8 tests: 74/74 pass.
- Full offline AUTO run (mock providers) end to end, including the length-repair branch and upload package.
- Sample: the v3.7 Lakshmibai video re-edited by v3.8 (`sample_v3.8_rani_lakshmibai.mp4`): same pictures and
  same voice track, new shots, explanations, captions and hook. Overlay plan written in the same format the
  script writer returns; scene marking used the local detectors (no API key in the test machine).
- Not tested here: live Gemini/Groq/Cloudflare calls, the Windows launcher, a full run on your PC.
No software guarantees monetisation; original voice, strong topics and a consistent schedule matter most.
