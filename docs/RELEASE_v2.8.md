# Local Shorts Studio v2.8 — safer Windows startup and persistent settings

This release changes **startup only**. The working history scripts, images, motion engine, audio, rendering, and YouTube approval flow are unchanged from v2.7.

## Busy ports
The launcher checks ports **8501 to 8530**, selecting the first available. If another Studio instance occupies 8501, the new instance starts on 8502 (or higher) rather than closing. It preserves other running apps and logs the selected address. Streamlit opens the browser at the actual port.

## Keep settings across upgrades
- Existing `.env` and `config.toml` inside the project always take priority and are not overwritten.
- On launch, the app saves these settings in the current Windows user's `%LOCALAPPDATA%\LocalShortsStudio\settings` directory (not in the ZIP).
- If a new extraction lacks credentials, the launcher restores those local settings, or imports an older Studio installation under Downloads automatically.
- **You do not need to re-enter settings on every update.** You still need to configure *new* keys once if the existing credentials have been revoked.
- Your account secrets are never included in release ZIPs. Keep your Windows user account secure and do not share your `.env` or persistent settings folder.

## Existing v2.7 installation: easiest upgrade
1. Close the currently failed launcher. Your other running Studio processes can remain open.
2. Extract `LocalShortsStudio_v2.8_StartupPatch.zip`.
3. Copy `START_STUDIO.bat` and `studio_bootstrap.py` into your **existing v2.7 LocalShortsStudio folder**, replacing only those two files.
4. Double-click `START_STUDIO.bat`. The current `.env` and `config.toml` are untouched.

## Troubleshooting
The terminal remains open if startup fails. Check `logs\startup.log`, `logs\streamlit.log` and `logs\startup_traceback.log`. Never share API credentials from logs.

## Verification
Python source compilation, regression tests, and simulated busy-port fallback passed in the build environment. Windows execution and live AI provider generation cannot be verified on the user's PC from this environment.
