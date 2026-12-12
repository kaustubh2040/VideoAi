# Local Shorts Studio v2.9 — configured private history release

Based on v2.8; video rendering modules are unchanged.

- Includes user-supplied `.env` and `config.toml` as expressly requested.
- Preserves personal settings locally across versions; no need to retype settings.
- Automatically chooses a free local port from 8501 to 8530.
- Uses `START_STUDIO.bat` for one-click Windows startup.
- Startup logs redact API keys and tokens when reporting command failures.
- Tests updated so they do not presume credentials are blank.
- Python 3.11/3.12 and FFmpeg remain prerequisites, not bundled.
- This is **not a native Windows .exe**; producing a compiled Windows executable needs a Windows build environment.
- No live end-to-end generation or monetisation eligibility guarantee.

**Private package:** the included credentials were previously disclosed. Revoke and regenerate them when possible. Avoid distributing this ZIP.
