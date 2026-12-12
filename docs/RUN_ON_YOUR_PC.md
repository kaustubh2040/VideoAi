# Run Local Shorts Studio on your PC

## What your PC needs
- Windows 10 or 11, 8 GB RAM or more, about 10 GB free disk space, internet while it works.
- A graphics card is optional. A 4 GB NVIDIA card is enough: it only speeds up video encoding (NVENC).
  Scripts, voices and pictures come from free online services, and the depth effect runs on the processor.
- Keep the NVIDIA driver up to date (GeForce Experience or nvidia.com) so fast encoding works.

## First start (one time, 5-10 minutes)
1. On GitHub open the repository, click **Code -> Download ZIP**, and extract it to a short path such as
   `C:\Studio` (long paths inside Downloads can break Windows installs).
2. Double-click **`START_STUDIO.bat`**. If Windows shows "Windows protected your PC", click **More info ->
   Run anyway**; the file only runs the studio from this folder.
3. If Python was missing, it installs Python 3.12 and asks you to double-click `START_STUDIO.bat` once more.
4. Notepad opens `.env`. Paste your free keys (where to get each one is written in the file and in README.md).
   Save and close Notepad; the studio continues.
5. Your browser opens the dashboard at http://localhost:8501. Keep the black window open while you work.

## Making a video
1. Tab **1**: press **AUTO: make a complete video**. The dashboard shows each step. Rendering itself takes a few
   minutes; most of the rest is waiting for the free services. If a video takes longer than 30 minutes, the
   readiness checklist says so.
2. Tab **4 · Review & upload**:
   - look at the **YouTube readiness** score. 85 or more is ready; below 65 fix or regenerate;
   - open **Readiness checklist** to see what is missing;
   - pick the title the video pays off best;
   - watch the whole video once with sound and check one fact against the listed sources;
   - press **Approve** (or **Approve & upload to YouTube** once your channel is connected in tab 5);
   - if QA failed, the button unlocks after you tick that you checked the problems.
   - the caption under the video says which edit style was used and which effects were added
     (for example "Mystery · clock, route, storm"). To change a transition, use tab 4's Continuity editor.
3. Everything for a manual upload is in `output\<video id>\upload\`: title, description, tags, pinned comment,
   thumbnail frame and `READINESS.md`.

## Upload straight from the studio
Connect your channel once in tab **5 · YouTube channel** (about 10 minutes, guide:
[YOUTUBE_SETUP.md](YOUTUBE_SETUP.md)). After that, Approve & upload does everything below for you, except
pinning the comment, which YouTube only allows in its app.

## When you upload by hand in YouTube Studio
- Altered or synthetic content: choose **Yes** (the pictures are realistic AI illustrations).
- Audience: **No, it's not made for kids**.
- Paste the pinned comment after the video is live and pin it.
- Add the Short to its series playlist.

## Free daily limits
The free Gemini tier allows only a few full-quality videos a day. Two videos a day is the safe rhythm; if a step
says a quota is used up, wait until the next day instead of retrying again and again.

## If something goes wrong
- The black window stays open and shows the error. Details are in `logs\startup.log` and `logs\streamlit.log`.
- Double-click `check_setup.bat` to see which keys and services work.
- To start over with fresh settings, delete `config.toml` (your keys in `.env` stay).
- If you kept an older `config.toml`, the new `[edit]` and `[effects]` settings are on by default anyway; copy
  them from `config.example.toml` only if you want to change them.
- An error that mentions `BidiComponentInvalidIdError` is fixed in v4.1: download the new ZIP.
- Never upload `.env`, `client_secret.json` or the `data` folder anywhere.
