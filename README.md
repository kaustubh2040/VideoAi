# Local Shorts Studio v5.2

Makes finished, upload-ready YouTube Shorts (Hindi history / mysteries by default) on your own Windows PC,
using free AI services: research, fact-checked script, images, narration, motion, captions, music and QA.

**New in v5.2: a calmer, clearer History video** ([notes](docs/RELEASE_v5.2.md)): each picture now holds about
3-6 seconds with slower, gentler moves (no more jumps every 1-2 seconds), and the extra time goes to maps, clocks
and icons. The script is simple again: one story in time order, short spoken lines, one clear question at the start.
The 3D move now cuts out the person and moves them as one piece, so faces no longer stretch. About 30 famous people
(Shivaji Maharaj, Akbar, Rani Lakshmibai, Razia Sultan ...) are drawn with their known look, and a portrait you put in
the faces folder wins. A new history sound kit (26 sounds: 5 kinds of rain, thunder, fire, water, horses, swords, war
drums, bells, page turns ...) replaces any meme-style sound. Fire, water, lamps and eyes are marked more carefully.
New highlight cards: a name plate when a famous person first appears, chapter cards for time jumps ("तीन साल बाद"), a
battle card with crossed swords, battle maps with moving armies, an old-ink map look, a sun-and-moon sky dial for old
eras, and fort and oil-lamp icons. Once you connect YouTube, the link is kept in your own user folder (never in git),
so every new zip stays connected.

**New in v5.1: a cleaner, checked History video** ([notes](docs/RELEASE_v5.1.md)): the full-screen map now
really shows (v5.0 fell back to the small corner map), and the spoken year rides on its place name
("पुणे • 1663"). Icons never sit on a person and never take the scene of a name or date card; a trader no longer
gets a pair of scales and there is no bare "army" icon. No pop-up repeats the words of the caption. The hook
question shows big at the start and then leaves the screen clear. History videos use 16 pictures instead of 12.
The final file has a 16 Mbps ceiling (about 120 MB a minute instead of about 500 MB). The fact check now also
checks dates on the on-screen cards and the real place of each scene, so pictures show a palace when the story
happened in one.

**New in v5.0: the look of the best channels** ([notes](docs/RELEASE_v5.0.md)): **History**: every date and
small detail must come from the research before the voice is recorded, a new framing about every 2 seconds, a
full-screen relief map that glides from India to the place with pins and moving journey lines, the real photo
landing as evidence with a red year stamp, number chips that stack at the top, the hook question held at the
top until the answer, a stronger depth camera where people breathe, sway and blink, period-correct dress and
buildings per era with the same face for each named person, a light colour look per era, a timeline that fills
from one year to the other, and new sounds (pen, paper, stamp, low drone under the hook). **Stories 18-24**: the
same depth camera, phone chats that fill bubble by bubble, incoming calls and notifications, time and place
typed in the corner, the twist word filling the screen, a held breath before the twist with a heartbeat under
the turn, "3 दिन बाद" cards with a film-burn flash and a "भाग 2" end card for series. Map: made with Natural
Earth (public domain).

**New in v4.9: history scripts that flow** ([notes](docs/RELEASE_v4.9.md)): history Shorts now run 50-60
seconds and are told as one continuous, cinematic story in time order, in simple Hindi, with no source sentence
in the middle of the action, no moral the story did not earn and a real ending. A flow score, rule checks and a
last read-aloud pass keep every line following the one before. Pictures and sound are unchanged.

**New in v4.8: Stories 18-24** ([guide](docs/STORIES_SECTION.md)): a third section in the sidebar,
**🎬 Stories 18-24**, for original 60-75 second Hindi adventure, mystery, survival, thriller, sci-fi, folklore,
heist and emotional stories with cinematic pictures and one deep, natural storyteller voice. It has its own
settings (`stories.example.toml`), videos (`stories/output`) and YouTube channel; uploads are never marked Made
for Kids and always say the pictures and voice are made with AI. **Kids stories** now use one warm storyteller
voice instead of flat separate voices, have no quiz or study lines by default, run 60-75 seconds with gripping
adventure, mystery, magic and journey stories from many places, and never cut a character in half or let an
effect cover the caption.

**New in v4.6: kids videos tested end to end**: eight very different test stories, a video judge that scores
every kids video out of 100 with a fix for each miss, wide, medium and close camera shots, things to count on
screen, story props, text that wraps instead of being cut, and a note on how kids Shorts earn money from 2027
([guide](docs/KIDS_SECTION.md)).

**New in v4.5: Kids stories** ([guide](docs/KIDS_SECTION.md)): pick **🧸 Kids stories** in the sidebar to switch the
whole dashboard to a separate studio for simple-Hindi animated stories for ages 3 to 12. Cartoon characters are
drawn once, cut out and reused, then really animated (walking, jumping, talking, waving) over painted places, with
59 cartoon effects, a question the child answers during a pause, a kind lesson and a goodbye question. It has its
own settings (`kids.example.toml`), ideas list (`kids/topics.txt`), videos (`kids/output`) and YouTube channel
connection, and every upload is marked Made for Kids. The history section works exactly as before.

**New in v4.4** ([release notes](docs/RELEASE_v4.4.md)): six viral story structures that rotate, three hooks per
script with the best one kept, an ending that loops back to the first frame, a self-repair doctor that fixes failed
checks once each (audio, pictures, a safe re-render) and never loops, fact checks from Wikipedia when Gemini search
is busy, a "Free AI budget today" panel, and a ready-made channel About text for monetization review.

**New in v4.3** ([release notes](docs/RELEASE_v4.3.md)): story-first scripts again (at most 3 numbers),
20 reusable animated effects that appear on their spoken words (counter, calendar, scroll, seal, crown,
ship, coins, arrows, cannon blast and more), livelier editing with more cuts, push-ins and a flashback look,
name chips instead of rings on faces, and a new edit score in the quality check.

## Start in one click (Windows 10/11)

1. On GitHub click **Code → Download ZIP**, then extract the ZIP anywhere (for example `Downloads`).
2. Open the extracted folder and double-click **`START_STUDIO.bat`**.

That's it. The first start sets everything up by itself (5-10 minutes, needs internet):

- installs **Python 3.12** and **FFmpeg** with `winget` if they are missing
  (if Python was just installed, double-click `START_STUDIO.bat` once more);
- installs the Python packages into a private `.venv` folder;
- opens **Notepad with the `.env` file** so you can paste your free API keys. Save, close Notepad and it continues;
- opens the dashboard in your browser (`http://localhost:8501`). Keep the black window open while you work.

In the dashboard, press **⚡ AUTO: make a complete video** on tab 1, then watch and approve it in **Review & upload**.
Each video gets a **YouTube readiness score** (ad safety, facts traced to research, retention, originality,
disclosure) and three title options to pick from. Step-by-step help for your PC: [docs/RUN_ON_YOUR_PC.md](docs/RUN_ON_YOUR_PC.md).

**Upload with one click:** connect your channel once in tab **5 · YouTube channel**
([docs/YOUTUBE_SETUP.md](docs/YOUTUBE_SETUP.md)), then **✅ Approve & upload to YouTube** schedules the video at
your next publish time, adds it to your series playlist and posts its question as the first comment. A video that
failed QA can still be uploaded after you tick that you checked the problems.

New in v4.2 ([release notes](docs/RELEASE_v4.2.md)): the map is a small see-through inset, and maps,
clocks, timelines and fact tags are placed in the emptiest part of each picture, never on a face. A new
local face finder (YuNet, MIT licence) catches faces the old one missed. "आगरा से गोवा तक" now draws a route.
The real-photo tag and credit stay fully on screen, and an old manuscript is no longer shown as evidence for a
much later story.

New in v4.1 ([release notes](docs/RELEASE_v4.1.md)): every topic gets its own edit style (8 styles), 11 kinds of
transition each with its own small sound, and animated effects placed on the spoken word: a map that pins the
place, a route line for a journey, a clock showing the time, a year timeline, and rain, storm, lightning, snow,
fire, dust, fog, smoke and sun rays. At least 3 per video. Everything is drawn and generated by the app itself,
so none of it can carry a copyright claim.

New in v4.0 ([release notes](docs/RELEASE_v4.0.md)): every number, time and habit in the script must come from
the research notes, the eyewitness is named on screen, one real licensed photo per video (Wikimedia Commons),
English title localisation, steadier faces and period-correct buildings.

Later starts take a few seconds. Your keys and settings are also saved in your Windows user profile, so a
newer download of the studio finds them automatically. From v4.7 the kids section's settings, its drawn
characters and places, and its list of past videos also come across from your last download, so a new ZIP
starts ready to use.

### Free API keys you need

| Key | Used for | Where |
|---|---|---|
| `GEMINI_API_KEY` | scripts, research, voice | https://aistudio.google.com/apikey |
| `GROQ_API_KEY` (recommended) | backup for scripts | https://console.groq.com/keys |
| `CLOUDFLARE_ACCOUNT_ID` + `CLOUDFLARE_API_TOKEN` | images | https://dash.cloudflare.com (token with "Workers AI" permission) |
| `PEXELS_API_KEY`, `FREESOUND_API_KEY` (optional) | stock video, sound effects | pexels.com/api, freesound.org/apiv2/apply |

To change keys later, edit `.env` in the folder with Notepad and restart. Never share `.env` or upload it.

## Other files

| File | What it does |
|---|---|
| `START_STUDIO.bat` | **the one file to start everything** |
| `CHANGE_NICHE.bat` | switch channel niche (rahasya / history / trend explainer) |
| `check_setup.bat` | shows which services and keys are working |
| `install_schedule.ps1` | makes videos automatically every day (`.\install_schedule.ps1 -Time "05:30"`) |
| `topics.txt` | your own topic ideas, one per line (optional) |
| `docs/` | full guide, release notes and channel strategy |

If something fails, the window stays open; details are in `logs\startup.log` and `logs\streamlit.log`.

For developers: `python -m pytest` runs the tests; `python -m studio.pipeline auto` makes one video from the command line.
Full documentation: [docs/FULL_GUIDE.md](docs/FULL_GUIDE.md).
What YouTube requires and how the studio follows it: [docs/YOUTUBE_READINESS_RESEARCH.md](docs/YOUTUBE_READINESS_RESEARCH.md).
