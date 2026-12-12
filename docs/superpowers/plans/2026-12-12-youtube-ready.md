# YouTube-ready layer (v3.9) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Make every Auto video ad-safe, retention-structured, varied across the channel and packaged with a readiness report.
**Architecture:** One new module `studio/youtube_ready.py` with pure functions; planner, images, quality, pipeline and app call it.
**Tech Stack:** Python 3.11+, unittest/pytest, Streamlit.
**Spec:** `docs/superpowers/specs/2026-12-12-youtube-ready-design.md`

## Global Constraints
- No new dependencies; no new paid services; at most one extra free model call per video (this plan adds zero).
- Old plans and older providers (no new fields) must still render: every new field is optional with a safe default.
- Deterministic checks block only on clear gore/profanity terms.

## Review Focus
- A plan with no `takeaway`/`title_options`/`retention` (old plan, mock provider): readiness still builds, no crash.
- Empty history file: variety check returns no problems.
- Narration that mentions a death factually ("वह युद्ध में मारा गया"): not flagged by ad safety.
- English words inside bigger words ("bloodline", "Woundwort"): matched on word boundaries only where sensible.
- Critic that omits `ad_safety`: treated as "full".

---

### Task 1: `studio/youtube_ready.py` core checks
**Files:** Create `studio/youtube_ready.py`; Test `tests/test_v39_youtube_ready.py`
**Produces:**
- `WRITER_RULES: str`, `CRITIC_RULES: str`, `IMAGE_SAFETY: str` (prompt text)
- `ad_safety_problems(plan: dict) -> list[str]`
- `channel_patterns(history: list[dict], n: int = 15) -> dict` (keys: `openings`, `title_shapes`, `first_shots`, `moods`)
- `variety_problems(plan: dict, patterns: dict) -> list[str]`
- `avoid_block(patterns: dict) -> str`
- `structure_problems(plan: dict) -> list[str]` (takeaway spoken, 3 title options ≤ 60 chars, loop ending)
- `readiness(plan: dict, meta: dict, cfg: dict) -> dict` → `{"score": int 0-100, "checks": [{"check","ok","detail"}], "title_options": [...]}`
- `write_report(folder: Path, report: dict) -> Path` (writes `upload/READINESS.md`, `upload/title_options.txt`)
- [ ] Tests: gore in image prompt flagged; factual death narration not flagged; profanity in title flagged; repeated
  opening vs history flagged; empty history no problems; missing takeaway flagged; readiness of a bare old plan returns
  a score without raising; report files written.
- [ ] Implement, run `python -m pytest tests/test_v39_youtube_ready.py -q`, commit.

### Task 2: Planner integration
**Files:** Modify `studio/planner.py`, `studio/mock.py`; Test same file.
- Schema adds `title_options`, `takeaway`, `retention`; PLAN_SYS += WRITER_RULES; CRITIC_SYS += CRITIC_RULES.
- `plan()` appends `avoid_block(channel_patterns(load_history()))`; critic gets recent titles.
- `validate()` += ad_safety_problems + structure_problems + variety_problems (variety via history).
- `build_plan` accepts only `review.get("ad_safety","full") == "full"`; normalize_plan coerces new fields.
- `record()` callers store hook, hook_overlay, first_shot, music_mood.
- [ ] Tests: validate flags gore; build_plan with mock completes and plan has defaults; critic `limited` causes a revision.

### Task 3: Images, QA, packaging, dashboard
**Files:** Modify `studio/pipeline.py` (`_style_prompt`, `_finish` record, `export_upload_package`), `studio/images.py` (vision prompt), `studio/quality.py` (blocking "ad safety" check), `app.py` (readiness + title picker).
- [ ] Tests: style prompt contains "no blood"; QA ad-safety check blocks on gore narration; export writes READINESS.md.

### Task 4: Docs and version
**Files:** `docs/CHANNEL_STRATEGY.md`, create `docs/RUN_ON_YOUR_PC.md`, `docs/RELEASE_v3.9.md`, `README.md`, `app.py` caption.
- [ ] Full test run passes; commit; push; fast-forward `main`.
