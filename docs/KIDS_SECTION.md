# Kids stories section (v4.5)

A second, fully separate studio inside Local Shorts Studio for **animated Hindi story Shorts for children aged 3
to 12**. Pick **🧸 Kids stories** in the sidebar and the whole dashboard switches to it; pick **📜 History shorts**
and everything is exactly as before.

## What stays separate

| | History section | Kids section |
|---|---|---|
| Settings | `config.toml` | `kids.example.toml`, or your own copy `kids/config.toml` |
| Ideas | `topics.txt` | `kids/topics.txt` (`idea | format`), then a bank of 38 classic and original stories, then fresh AI ideas |
| Videos | `output/` | `kids/output/` |
| Characters | (none) | `kids/cast/` (drawn once, reused) |
| YouTube | your history channel | its own connection in `kids/data/` (pick the kids channel when Google asks) |
| Shared | API keys in `.env` and the daily AI budget counter | same |

Nothing in the history pipeline, settings or tests was changed; all 215 history checks still pass.

## How a kids video is made

1. **Idea**: your list first, then the story bank (Panchatantra, Hitopadesha, Jataka, Aesop, Akbar-Birbal,
   Tenali Raman and originals), rotating six formats: fable, clever, adventure, why, habit, bedtime.
2. **Story** (Gemini or Groq, same keys): 10 beats, each one short spoken line:
   hook (a question in 9 words or fewer), meet, problem, try, **ask** (the child answers), twist, solve,
   celebrate, moral (`सीख: ...`), goodbye question that loops back to the start.
   Words per line are capped by age band (3-5: 9, 4-8: 12, 7-12: 14) and speech is slower than history
   (1.9 words a second). A second AI pass scores it as a kids editor; up to two rewrites.
3. **Safety rules** (no AI needed): no scary or violent words, nothing a child could copy at home (fire, wires,
   jumping from heights, strangers), no junk food habits, no famous cartoon characters, no selling, no scary art.
   A story that still breaks one is never rendered.
4. **Pictures** (Cloudflare, same account): each character is drawn on plain green (magenta for green
   characters), cut out cleanly and saved in `kids/cast`, so Golu the bunny looks the same in every video.
   Places are painted once each and reused.
5. **Voices** (free edge voices): a narrator plus 7 character voices (child, small animal, big animal, elder,
   hero, mother, funny), with a happy, curious, calm or excited delivery per line.
6. **Animation**: characters really move: hop, jump, walk in and out, run, wave, dance, spin, think, sleep,
   peek, fall and cheer (20 actions), bob while they talk, breathe while they listen, and cast soft shadows. The
   camera punches in on the first frame, pushes towards whoever speaks, shakes on a surprise, and places change
   with an iris, star or cloud wipe.
7. **Interaction** (what young children like most): an on-screen question card, a 3-2-1 timer and a 2.2 s
   pause (longer for counting and repeating), then the answer is spoken and ticked. Six kinds: guess, count,
   repeat a magic line, choose A or B, find something on screen, make a sound together.
8. **Captions**: big words that light up in yellow as they are spoken, a name chip on the speaker, a title
   ribbon on the first scene and a lesson card on the moral.
9. **Sound**: 22 cartoon sound effects and cheerful music (happy, adventure, curious or bedtime), made on your
   PC, quieter under speech, mastered to YouTube's -14 LUFS.
10. **Checks**: size, length, loudness, black frames, story rules, safety, a pause exists, the lesson is there,
    at least 3 effects, clean cutouts and Made for Kids. Then you watch it in **2 · Review & upload**.

## The 58 cartoon effects

- **Nature (12)**: sun, moon, twinkling stars, clouds, rain, snow, rainbow, wind swirl, falling leaves,
  blooming flowers, soft lightning, night sky
- **Feelings (12)**: hearts, happy burst, surprise marks, bouncing question mark, idea bulb, sweat drop,
  tears, angry puff, zzz, music notes, laugh lines, dizzy stars
- **Magic and rewards (10)**: sparkle, magic trail, confetti, balloons, fireworks, glitter rain, star burst,
  trophy, medal, gift pop
- **Interaction (10)**: 3-2-1 timer, quiz card, counting numbers, find circle, repeat-after-me bubble, think
  cloud, thumbs up, tick, clapping hands, sound waves
- **Objects (8)**: falling apple, butterfly, birds, buzzing bee, fish splash, bubbles, footprints, speed lines
- **Frames (6)**: title ribbon, lesson card, the end, iris wipe, star wipe, cloud puff

They appear when a matching word is spoken (for example "बारिश" brings rain), when the story asks for them,
or to match a scene's mood.

## YouTube rules for kids videos

- Every kids upload is marked **Made for kids**; this is required by US law (COPPA) for content made for
  children. YouTube then turns off comments, notifications, the mini player, end screens and personalised ads,
  so ads earn less per view than on the history channel.
- YouTube's kids quality principles reward kindness, curiosity, creativity, life lessons and variety, and give
  limited or no ads to videos that are heavily promotional, show bad behaviour, are sensational, or look
  mass-produced. The story rules above follow that list, and the rotating formats avoid the template look.
  Sources: [YouTube quality principles for kids](https://support.google.com/youtube/answer/10774223),
  [Made for kids](https://support.google.com/youtube/answer/9632097).

## Cloudflare: why there is no second free account

Cloudflare's terms ([section 2.2.1](https://www.cloudflare.com/terms/)) do not allow extra accounts used to get
around usage limits or quotas, and accounts that do this can be suspended, including the main one. So the
studio uses one account and spends less instead:

- characters and places are drawn once and reused (a story with known characters needs about 470 credits,
  a fully new one about 900 of the 10,000 free daily credits);
- pictures are smaller than history pictures;
- the run stops before writing a story when today's pictures are used up, so no AI text is wasted.

If you need more pictures a day: Cloudflare's paid Workers plan charges about $0.011 per 1,000 credits beyond the
free 10,000 a day ([pricing](https://developers.cloudflare.com/workers-ai/platform/pricing/)), or ComfyUI on your
own graphics card works with no limit (set the images order in `config.toml`).

## First steps

1. Start the studio as usual and pick **🧸 Kids stories** in the sidebar.
2. In **4 · Kids channel & setup**, press **Connect the kids channel** and choose the kids channel's account.
3. In **1 · Make a story**, try **Practice run** first (no credits), then make a real one.
4. Watch it in **2 · Review & upload** and upload. Characters can be flipped, locked or redrawn in tab 3.
