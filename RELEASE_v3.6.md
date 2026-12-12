# Local Shorts Studio v3.6 — Documentary Visual Director

## Objective
Reduce the repeated illustrated-slideshow feeling by adding **meaningful, source-gated visual explanations** to the existing history videos, without changing their script, narrator, image provider, local living motion, or YouTube approval flow.

The upgrade builds on v3.5. It is **not** a new local AI video generator, a universal history fact-checker, or a guarantee of monetization.

## What is new
- **Visual Director** tab between Prepare and Living scenes/Render.
- Automatic documentary inserts from the existing `info_card` fields: animated chronological years, numerical side-by-side comparisons, or a single factual milestone. There are at most **three** by default, spaced apart.
- Timelines require two or more distinct years in ascending narration order; otherwise the editor uses a single date.
- Only activates when the plan has actual grounding sources and a complete, clean fact-check response. No unsupported or disputed facts are promoted into decorative authoritative graphics.
- **Optional schematic route**: Enter two to four independently verified locations in the Visual Director tab and confirm the order. This is explicitly labeled **not to geographic scale**; modern borders and routes are not fabricated.
- Integrated into the **existing single libass subtitles pass**, using small animated lines, markers and typography, avoiding expensive frame-by-frame rasterization. No new animation packages or additional LLM/image calls are required.
- If an aid takes over a verified info card, its old plain duplicate card is suppressed. Existing captions remain as before.
- Old videos can be re-edited from cached images and exact voice files using the existing guarded cinematic re-render path (keeps initial backup, restores old MP4 on failed QA).

## Workflows
1. **Prepare one history story** (unchanged: exactly one topic and script/images per click).
2. Optionally open **Visual Director**. Review the 0–3 source-gated suggestions; enable/disable and Save. Optional schematic routes are manually confirmed.
3. Open **Living scenes / Render**: paint, auto-mark, or skip movement exactly as before; finalize the same topic.
4. **Review & upload**: the original approval and QA gates still apply.

Automated daily mode creates visuals when a reliable fact-check is present, otherwise draws no extra factual graphics. It does not pause for an editor.

## Accuracy/copyright considerations
- The editor never generates additional historical facts. It reuses values from the plan that previously passed AI fact-checking. AI fact-checking is imperfect; review statements and source links before upload.
- It does not invent historical borders, battles, movement of armies, or quotations. A manually entered route is a schematic sequence, not a historical or geographic map.
- No third-party logos, font files, datasets, or new assets are redistributed. It uses local software tools already in the project.
- YouTube monetization and copyright compliance cannot be certified by any editing plugin. Continued human review, rights checks, and synthetic-content disclosure remain mandatory.
- The existing Edge TTS fallback has unresolved licensing questions. This upgrade does NOT change narration/voice configuration; check the commercial rights of every voice and music asset before publishing.

## Runtime
Visual Director generates ASS vector events during the existing final composition. Its analysis costs no neural inference, new provider tokens, or new video pass. Actual end-to-end time on a particular Windows machine is not guaranteed.

## Verification performed in build environment
- 49 original regression tests and 5 new Visual Director tests passed.
- Full offline mocked stage-by-stage pipeline: seven scenes → prepared images → cached synthetic narration → MP4 assembly → technical QA passed. 30.42s video, 30.39s audio, 365 frames, zero black frames, and -14 LUFS.
- Another local render used frames from the user's actual sample video for a 7-scene 18.2-second transition/graphics regression, completed with a full video stream. The historical text on that test was fixture-only, never inserted into the user's original MP4.
- Windows Streamlit UI and live API generation were **not** executed in this Linux build environment.

## Configuration
`[visual_director] enabled=true, max_aids=3` is provided in the new config template. If using the patch, these settings default to true/3 without needing to edit `config.toml`.

## Files touched
- New: `studio/visual_director.py`, `studio/visual_director_ui.py`, `tests/test_visual_director_v36.py`
- Updated: `app.py`, `studio/pipeline.py`, `studio/render.py`, README and config templates (full distribution only).
- Preserved: Startup scripts, images/LLM/TTS/audio modules, auto-mask system, cinematic transition module, YouTube uploader.

Detailed checks: `TEST_REPORT_v3.6.txt`.
