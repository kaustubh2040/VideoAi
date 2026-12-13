# Local Shorts Studio v4.4

v4.4 makes each Short built for watch time and replays, repairs its own problems, and keeps working when the
free Gemini limits run out.

## What changed

**Viral story structures.** Scripts now use one of six structures: mystery reveal, myth-buster, mid-action story,
"you are there", number shock and versus. The planner never repeats the same structure within two videos. Each
script gets three hook options; the critic picks the strongest and the planner keeps the best-rated version of the
script, not just the last one. Every video gets one clear angle, checked against your last 20 videos so you don't
publish the same idea twice (YouTube's "reused content" policy looks at this).

**Loop ending.** The last line points back to the hook, and the final half second fades into the first frame, so the
Short replays smoothly. The question for viewers moved from the end of the video to the pinned comment, where it no
longer breaks the loop. Music fades out quicker to match.

**Self-repair doctor.** After QA, each failed check is matched to one known cause and one fix that reruns only the
cheapest stage:
- loudness wrong: re-master the audio (two-pass loudnorm), no AI;
- dark or flagged picture: regenerate only that picture;
- title too long: shorten it locally;
- too long or too short: one tightening pass of the script;
- render error: one re-render with effects turned off.

Each problem is tried once, at most 3 repairs and 6 extra AI calls per video. If a repair makes the video worse, the
old files are restored. The result shows a repair report: what was fixed and what is left for you.

**Facts.** When Gemini search is busy or used up, research and fact checks use Wikipedia (free, no key, cached). Fact
checks run on Flash-Lite, which has a much larger free limit. An unverified claim now triggers a rewrite instead of
being let through.

**Fewer AI calls.** The picture check and the scene marking are one vision call instead of two. Malformed AI answers
are repaired locally instead of being retried.

**Free AI budget today.** The Setup tab shows how many requests each free model has left today, how many videos that
is enough for, and when the limits reset (midnight Pacific, 1:30 PM IST).

**Monetization.** The YouTube tab has a ready-made channel About text that explains how the videos are made (original
research, narration and editing, AI used as a tool). This helps in the YouTube Partner Program review.

**Fixes.** v4.3.1's render fix (effect formulas that overflowed into NaN) is included.

## New settings (config.toml)

All are on by default, so you don't need to add them.

```toml
[quality]
wikipedia_fallback = true

[intel]
merge_vision = true

[viral]
enabled = true

[doctor]
enabled = true
max_repairs = 3
max_ai_calls = 6
```

The example config now uses `target_seconds = 36`, `min_seconds = 20`, `music_volume = 0.18` and
`loop_ending = true`. If you already have your own config.toml, it keeps your old values; copy these over if you
want them.

## How it was tested

- 201 automated tests pass (19 new for v4.4).
- A full one-click run with stand-in AI answers completed; the doctor found 3 flagged pictures, regenerated them and
  re-rendered, and the final video passed loudness (-14.2 LUFS), edit score (7.7) and the hook check.
- A 31.5 second render with real pictures, a late punch-in and the cannon effect: the last frame matches the first
  (difference 3.8 out of 255), so the loop is seamless.
- The app opens with no errors in Streamlit's test runner.

Not tested here: live Gemini and Wikipedia calls (my test machine has no access to them) and running on Windows. The
first real run on your PC is the true check; the doctor's repair report will show anything that needs a look.

## v4.4.1: the one-click run no longer stops for lack of a topic

"Could not find a new topic" happened when topics.txt was used up and the AI's topic ideas came back in a shape
the studio didn't read, or all repeated earlier videos. Now:

- topic ideas are read from any answer shape (a list, a different key, plain text lines);
- if every idea repeats an earlier video, a second, stronger model is asked for less famous ideas, and told which
  ideas were rejected;
- if the AI is busy or out of free requests, a built-in reserve of 34 well-documented history topics is used (plus
  the 14 rahasya topics for the mysteries niche); each is still researched and fact-checked;
- Hindi titles are compared word by word correctly when checking for repeats;
- the Make tab shows how many topics are left in topics.txt and in the reserve;
- if no topic can be found at all, the message says exactly why, and no longer says a topic was prepared.
