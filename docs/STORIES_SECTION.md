# Stories 18-24 section (v4.8)

A third, fully separate studio inside Local Shorts Studio for **original 60-75 second Hindi story Shorts for
viewers aged 18 to 24**. Pick **🎬 Stories 18-24** in the sidebar. The history and kids sections are not changed.

## What it makes

- **Stories.** Adventure, mystery, survival, thriller, sci-fi, folklore, heist and emotional stories, each set
  somewhere different (Sundarbans, Spiti, Ladakh, the Thar desert, a Mumbai local train, a Kolkata tram, deep
  sea, Mars and more). Each story has a hook in the first line, rising stakes, a turn, a twist that was hinted
  earlier, a climax and a last line that stays with you. A second AI pass scores logic, originality, tension and
  safety, and the story is rewritten when it scores under 8.
- **Original and safe.** The writer is told to invent everything; known films, books and characters are flagged
  and rewritten. Gore, real crimes, drugs, self-harm and other words that make a video unsafe for ads are
  flagged too. Danger is shown through tension, never through injury.
- **Pictures.** Cinematic, photo-real vertical pictures with the same face for the same character, a slow
  camera move on each, and two shots for longer scenes.
- **Voice.** One deep, natural Hindi storyteller (Gemini voice `Charon`) reads the whole story with pauses and
  tension. Without a Gemini key, or after the free daily limit, it uses the edge voice `MadhurNeural`.
- **Captions** sit in one place, with the spoken word in gold; nothing covers them.
- **Sound** is mixed to -14 LUFS with a quiet music bed.

## Settings

Defaults are in `stories.example.toml`. Copy what you want to change into `stories/config.toml` (it is kept
when you download a newer version). Your own ideas go in `stories/topics.txt`, one per line, optionally
with a genre after a bar: `idea | mystery`.

## YouTube

The section has its own YouTube connection (`stories/data`). Every upload is marked **not made for kids** and
**contains AI-made (synthetic) media**, and the description says the story is fiction. Category: Entertainment.
