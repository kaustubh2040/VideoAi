# v2.7 History one-click release

Integrated from the latest v2.6.2 history package, itself based on v2.5 (the cumulative v2.1–v2.5 upgrades). No need to run old patch commands.

## Preserved
- Hindi documentary narration; Gemini TTS with edge fallback; per-scene pacing, fact-check, sources, image screening, original history topic planner, 2.5D motion, audio mastering and review queue.
- CPU-friendly motion; optional heavy i2v disabled. Face/edge protection and conservative crop from v2.6 remain enabled.

## Updated
- One-click Windows launcher calls a Python standard-library bootstrap; logs failures and leaves cmd window open.
- Includes real `config.toml` and blank `.env` to avoid hidden first-use config, with 12:30/19:30 IST and original Hindi history niche.
- Uses 11 scenes, 88 px captions, face/edge safeguards and reduced punch crop, and defaults to Gemini TTS.
- Free-only provider orders and manual YouTube approval.
- Dashboard explicitly reports missing keys or generation exceptions.

## Important limitations
- No secrets are bundled: replace compromised keys.
- Live API generation cannot be tested without safe valid credentials and access to providers.
- Cannot verify Windows launcher from a Linux build machine.
- Runtime goal of <=15 minutes is a target, not a verified benchmark.
- Internet, free quota and provider commercial licensing policies are external dependencies.

## Diagnostics
- `logs/startup.log` basic launcher events. `logs/startup_traceback.log` bootstrap stack traces.
- `logs/last_command_error.log` dependency/import command failures.
- `logs/pipeline.log` generation errors.
