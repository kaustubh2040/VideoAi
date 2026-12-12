# Local Shorts Studio v3.7 — Better scripts, real fact check, trend topics, niche presets

Built on **your v3.6** (Visual Director, Living scenes, cinematic cuts, face-aware graphics, one-click launcher
all kept unchanged). This release fixes what the review of the Kanhoji Angre and Lachit Borphukan videos found:
the pictures and sound were fine, the **writing and facts** were the weak part.

## What changed
1. **40-second scripts.** `[quality] target_seconds = 40` sets the word budget (85-100 Hindi words), 10 scenes
   of 5-11 words, max 50 s. The Kanhoji video ran 64 s. Shorter also means fewer images and a faster run.
2. **Hooks that stop the scroll.** "क्या आप जानते हैं", "आज हम", "इस वीडियो में", "दोस्तों" are rejected. Line 1 must
   be a specific claim with a name, number or stakes. The last line must be one complete, grammatical sentence.
3. **A fact check that actually checks.** It now checks every spoken sentence, every date/place card and the hook
   text, not only the claims the writer chose to list (that's how "सुतामला ने बोरफुकन नियुक्त किया" and "शहज़ादा
   आज़म" got through; it was Chakradhwaj Singha and Ram Singh I). It's strict about who did what, runs check,
   fix, re-check, and stores the check of the final script. If Gemini search wasn't available, the result is
   **not verified** instead of a backup model agreeing with itself. That also keeps Visual Director cards off.
   The editor sees the research notes and flags names or dates that aren't in them. Research and checks run at
   low temperature.
4. **Fewer wrong pictures.** Planner and vision check now catch steamships and motor boats in old scenes, wigs and
   uniforms from the wrong century, sea surf on a river, the hero shown as a statue or idol, more than one
   book/scroll/map scene, and images that don't show what the sentence says.
5. **Never silent underneath.** With no tracks in `assets\music`, a simple built-in mood bed is made once
   (about 4 s) and cached. Real tracks from YouTube Studio > Audio Library still sound better and always win.
6. **Trend topics (free, no key).** One video a day can come from Google Trends India. The topic writer ties a
   trend to your niche only when the link is real (a film about a real person, a place in the news, an
   anniversary), never breaking news, politics, crime or tragedy. `[trends] enabled = false` turns it off.
7. **Niche presets.** `python configure.py --preset rahasya` (recommended), `history` or `trend_explainer`.
   `topics_rahasya.txt` has 12 starter topics. `configure.py` always saves a backup of config.toml first.
8. **Auto settings upgrade.** START_STUDIO.bat runs `configure.py --add-missing` on each start, which only adds
   new settings and never changes your values. `python configure.py --upgrade` also sets the 40 s defaults.

## Speed
No new API calls per video except one extra grounded fact-check, and only when the first check found problems
(Flash-Lite takes over if Flash quota is used up). Fewer scenes make image generation and rendering faster.

## Tested here
- 54 existing tests + 6 new v3.7 tests: 60/60 pass.
- Full offline mock render through the v3.7 pipeline: complete video track, -14.2 LUFS, no black frames.
- Not tested here: live Gemini/Groq/Cloudflare calls, the Windows launcher, a full 1080p run on your PC.
No software guarantees monetisation.
