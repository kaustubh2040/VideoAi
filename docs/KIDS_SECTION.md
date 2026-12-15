# Kids stories section (v4.8)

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

## The 59 cartoon effects

- **Nature (12)**: sun, moon, twinkling stars, clouds, rain, snow, rainbow, wind swirl, falling leaves,
  blooming flowers, soft lightning, night sky
- **Feelings (12)**: hearts, happy burst, surprise marks, bouncing question mark, idea bulb, sweat drop,
  tears, angry puff, zzz, music notes, laugh lines, dizzy stars
- **Magic and rewards (10)**: sparkle, magic trail, confetti, balloons, fireworks, glitter rain, star burst,
  trophy, medal, gift pop
- **Interaction (11)**: 3-2-1 timer, quiz card, things to count (pebbles, apples, stars, fish and 8 more), counting numbers, find circle, repeat-after-me bubble, think
  cloud, thumbs up, tick, clapping hands, sound waves
- **Objects (8)**: falling apple, butterfly, birds, buzzing bee, fish splash, bubbles, footprints, speed lines
- **Frames (6)**: title ribbon, lesson card, the end, iris wipe, star wipe, cloud puff

They appear when a matching word is spoken (for example "बारिश" brings rain), when the story asks for them,
or to match a scene's mood.

## New in v4.6: tested end to end, and a video judge

- **Eight very different test stories** (`studio/kids/samples.py`): a fable with two animals, the thirsty crow
  with a pot as a prop, a toddler brushing habit indoors with a mother, an owl at night, three sea friends and a
  find question, a "why does it rain" story with a talking cloud, the lion and the mouse, and Akbar and Birbal.
  Every age band, every format and every kind of question. Practice runs now use the one that fits your idea.
- **Video judge** (`studio/kids/judge.py`): after each video it measures the real frames and scores it out of
  100: a moving first second, never more than 1.5 s still, no slow stretch, quick scenes, bright colours, a
  turn for the child, no dead air, length, effects, varied movement and camera shots, and whether it is too
  similar to your last videos (YouTube does not pay for videos that feel mass-produced from a template). The
  score and a fix for each miss are saved in `judge.json`; below 65 the video is marked as needing attention.
- **Camera shots**: wide to open, to arrive somewhere new and for questions; close on a character's feelings;
  medium for other talk and the lesson; never two close shots in a row. Captions and effects follow the shot.
- **Counting you can see**: the things to count pop onto the ground while the question is asked, and the
  numbers appear on each one only when the answer is spoken, so the pause never gives it away.
- **Props**: an object the story turns on (a pot, a kite) can join the cast; it stands still instead of
  breathing. The thing to find in a find question always stays visible.
- **Text never cut**: the lesson card, question card, title, repeat line and goodbye wrap onto two lines and
  shrink to fit. Effects fire on whole words only (no sleepy "zzz" on "सोचो").
- **Pace by age**: speech and story length follow the age band (slower for 3-5, a little quicker for 7-12).
- **Cleaner cutouts**: a grass patch or green shadow an AI painter adds under the feet is removed.

## New in v4.7: stories that hang together, and fixes from the pond video review

The pond (golden swan) video of 13 December moved well but scored about 5.5/10 as a story: the lesson was
patience, yet the hero never waited; the feathers shone "again" without ever dimming; the quiz answer showed
before the pause; the hero was a practice drawing with no arms; and the place looked like a theatre stage.

- **Story spine** (`writer.py`): the writer first plans what the hero wants, what stops them, the choice they
  make, what changes and the lesson, then writes the scenes from it. Scenes are joined by "so" and "but"
  (इसलिए, तो, लेकिन, पर, तभी), never "and then". The hook shows the stake.
- **Story checks without AI**: at least two linked scenes; the lesson's virtue must appear in the hero's own
  twist or solve line (patience means waiting, sharing means giving); "फिर से/दोबारा" only after something was
  lost; a guess question must not contain its own answer; the goodbye ends on its question. The AI critic also
  scores logic and whether the lesson is shown, lists the questions a child would ask, and a story that does
  not hang together cannot score high however cute it is.
- **Answers never early**: the words before the thinking pause and the words after it are captioned apart.
- **Real pictures only in real videos**: characters and places drawn in a practice run are marked and drawn
  properly in the next real run, and the writer never builds a story around them.
- **No stage backgrounds**: places are asked for edge to edge with no stage, floor slab, border or frame, and a
  picture that still ends in a flat grey band is drawn again. Stories use 2 or 3 places.
- **Nobody covers anybody**: two wide characters shrink together until they no longer overlap, and stray
  pixels under the feet are trimmed so characters stand on their shadows.
- **Voices**: pitch shifts are kept between -30 Hz and +50 Hz (beyond that edge-tts voices buzz), and two
  characters on the same voice get their own small pitch and speed shift. The narrator is unchanged.
- **Judge**: adds "story hangs together", "the problem starts early" (within about 8 seconds) and, for ages 3-5,
  "calm pace for little ones" (fast cutting tires young children).
- **Timing**: `meta.json` now lists minutes per stage (story, pictures, voices, animation, captions and final
  video, checks), and the log prints each one, so a slow PC shows which step to speed up. A full practice video
  (no AI or picture calls) took 1.2 minutes on a 4-core cloud computer.
- Bigger title and answer-option text for phones.

## New in v4.8: a real storyteller, gripping stories, nothing overlapping

From the review of the Nilu and swan video:

- **Voice.** The whole story is now read by one warm Hindi storyteller (Gemini voice `Sulafat`), the way a
  young aunt tells a story at night: slower before a surprise, a small lift in action, a slightly different voice
  for each character. It is one recording, so the flow feels like a real person. The free Gemini voice allows
  about 10 recordings a day; after that, or without a Gemini key, the studio uses the edge voices as before.
  Change it under `[voices]`: `engine = "gemini"` or `"edge"`, `storyteller = "Sulafat"` (or Achernar, Aoede,
  Kore, Vindemiatrix).
- **Stories.** No quiz, no question pause and no "सीख:" line by default (`quiz = false`, `lesson_line = false`
  under `[story]`; set them to `true` to bring them back). Stories run 60-75 seconds in 12 scenes and need a
  turn or twist in the middle. New kinds: mystery, magic and journey, besides adventure, clever and fable, with
  20 new original ideas set in Ladakh, the Thar desert, the Sundarbans, Kerala backwaters, Mumbai, Japan, the
  North Pole, space and more. The writer is told to make each story original and good enough that a
  22-year-old would enjoy it too.
- **Nothing overlaps.** A close or medium shot never cuts a character in half at the edge: the camera moves to
  the nearest clean position, or steps back to a wider shot. Head effects (ideas, hearts) go above the head
  only when there is room under the caption, otherwise beside it. Confetti, rain, star bursts and other
  screen-wide effects are drawn only below the caption and title. Clouds and rain never sit on a face.
- **Judge.** Without a quiz, the judge checks that a surprise lands between 30 and 80 percent of the video.

## Will kids Shorts make money?

Yes, but less, and from February 2027 YouTube's Shorts rules change for everyone:

- Made for Kids videos show only contextual ads (no personalised ads, fewer ad types), so each view earns less.
- From 1 February 2027 a channel needs at least 10 million qualified Shorts views in the last 90 days to get a
  share of Shorts ad money, checked every month. New channels can join the Partner Program with 8,000
  long-video watch hours in a year or 20 million Shorts views in 90 days.
- Videos that look mass-produced from one template are not paid at all, which is why the judge checks variety.

Sources: https://support.google.com/youtube/answer/12504220 ,
https://blog.youtube/news-and-events/youtube-partner-program-updates-2027-new-opportunities-earn/ ,
https://support.google.com/youtube/answer/9713557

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
