# YouTube-ready layer (v3.9) — short design

Approved by Kaustubh on 12 Dec 2026 ("Build it"). Research: `docs/YOUTUBE_READINESS_RESEARCH.md`.

## Intent
Videos already look and sound good; make every Auto video safe to monetise, built for retention and clicks,
clearly original and valuable, without new paid tools, on a 4 GB GPU PC, in at most ~30 minutes per video.

## Goals / non-goals / anti-goals
- Goals: retention structure in every script; ad-safe scripts and images; channel-level variety; a readiness
  report with honest title options before upload; updated strategy and a PC run guide; one-click start unchanged.
- Non-goals: YouTube Analytics feedback loop (later, after ~30 published videos); long-form mode.
- Anti-goals: extra paid services; more than one extra free model call per video; anything that blocks a video on
  a guess (deterministic checks block only on clear gore/profanity terms).

## Approaches
1. **Build into existing steps (chosen):** rules in the writer and editor prompts, deterministic checks in
   `validate`, the vision check and QA, a readiness report at packaging. Zero or one extra call per video.
2. Separate AI compliance reviewer after rendering: extra Gemini calls on a ~20/day free quota; rejected.
3. Analytics-driven learning loop: needs another Google sign-in and published data; deferred.

## Design
- New `studio/youtube_ready.py`: rules text for prompts, `ad_safety_problems(plan)`, `channel_patterns(history)`,
  `variety_problems(plan, patterns)`, `avoid_block(patterns)`, `readiness(plan, meta, cfg)` and report writer.
- Planner: plan schema adds `title_options` (3), `takeaway` (the channel's own one-line insight, spoken in a
  scene), `retention` {`open_loop_scene`, `rehook_scene`, `loop_ending`}. Writer prompt adds retention, value and
  ad-safety rules and the "avoid recent patterns" block. `validate` adds ad-safety, variety, takeaway and title
  option checks. Editor returns `retention`, `value`, `ad_safety` (full|limited|none); a plan is accepted only
  with `ad_safety == "full"` (missing = full, for older providers).
- Images: style prompt forbids blood, wounds, corpses, executions; vision check rejects them.
- History records hook, title, first shot and music mood so variety can be checked.
- QA adds a blocking "ad safety" check (deterministic terms in title, overlay, narration, prompts).
- Packaging writes `upload/READINESS.md` and `upload/title_options.txt`; meta gets `readiness` {score, checks}.
  Review tab shows the score, the checklist and a title picker that saves the chosen title.
- Docs: update `CHANNEL_STRATEGY.md`, add `docs/RUN_ON_YOUR_PC.md`, release notes v3.9, README link.

## Left to the builder
Exact keyword lists, score weights, and wording of prompt rules.
