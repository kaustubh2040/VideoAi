# Local Shorts Studio v4.0

Makes finished, upload-ready YouTube Shorts (Hindi history / mysteries by default) on your own Windows PC,
using free AI services: research, fact-checked script, images, narration, motion, captions, music and QA.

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

New in v4.0 ([release notes](docs/RELEASE_v4.0.md)): every number, time and habit in the script must come from
the research notes, the eyewitness is named on screen, one real licensed photo per video (Wikimedia Commons),
English title localisation, steadier faces and period-correct buildings.

Later starts take a few seconds. Your keys and settings are also saved in your Windows user profile, so a
newer download of the studio finds them automatically.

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
