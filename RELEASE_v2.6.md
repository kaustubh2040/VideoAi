# Local Shorts Studio v2.6 — History quality and safe startup

## Starting on Windows

1. Extract the entire ZIP to a writable folder (for example `Downloads\LocalShortsStudio_v2.6`). Do not run directly inside ZIP.
2. Double-click **START_STUDIO.bat**. This creates `.venv` on first use, installs Python packages on first use only, copies sample configuration and opens Streamlit at http://localhost:8501. It DOES NOT install Python or FFmpeg; if missing it prints their installation steps.
3. For first-time cloud generation, add your existing free-tier API credentials to `.env`. No new credentials are bundled and none should be shared. Use the dashboard **Setup check** tab.
4. Use **Generate**; review the final video and sources in **Review queue** before approving. No automatic publication is enabled.

**Important:** Existing users should copy their current `.env` and `config.toml` into the new folder, without sharing secrets. Existing output and history can also be copied if desired. The new package does not include API keys or prior output. If your `config.toml` was copied from v2.5, apply the `[motion]` changes below to enable safe defaults.

## Focused v2.6 changes

- Remains **HISTORY ONLY**, retaining the script, audio, images, stock, publishing logic, provider fallbacks, and UI from v2.5.
- Depth motion reduced to avoid exaggerated rubber-sheet faces and masts; motion applies a feathered protection mask to detected faces and strong image contours, when OpenCV detection is available.
- Opening and standard camera movements are less aggressive; extra overscan protects image edges.
- Long-scene secondary crop is 1.12x rather than 1.4x; avoids abruptly cutting important historical action out of the shot.
- Startup is one double-click after external Python and FFmpeg prerequisites are installed. Dependency install is first run only, not every time.
- No extra paid API, video model, GPU requirement, or cloud service added. OpenAI is removed from the *default provider orders* so an old OpenAI key cannot silently incur charges. If copying old `config.toml`, remove `"openai"` from `[llm] order` and `[images] order`.

### Recommended settings for an existing config.toml

```toml
[render]
punch_in_after_seconds = 3.6

[motion]
engine = "living"
parallax = true
parallax_strength = 0.55
protect_faces = true
protect_edges = true
secondary_punch = 1.12
grain = 3.0
```

Place new keys *under the existing matching section*; don't create duplicate sections. Other existing settings remain unchanged.

## Performance and quality guardrails

- The face/edge detectors run once per image, not every frame. **The frame-by-frame living motion renderer remains CPU-heavy**. Actual runtime is hardware- and provider-dependent; <=15 minutes per 55-second video is a **target, not a benchmarked guarantee**.
- The 4GB GPU is not used for heavyweight image-to-video by default (`i2v_max_scenes = 0`). Free provider quotas and terms may change and can stop generation.
- Actual motion enhancement does not make a video automatically monetizable. YouTube considers whole-channel originality, editorial contribution and rights. Human approval is required. Realistic synthetic material may need disclosure.
- If a shot looks worse with depth, set `[motion] parallax = false`, leaving the living FX on. If motion is slow, set `[motion] engine = "kenburns"` as a quality-preserving failover for heavy scenes.

## Tests

`python -m unittest discover -s tests -v` runs the included source and tiny-frame motion regression tests after dependency setup. These tests cannot certify external API quotas, authenticity of visual details, historical facts, or monetization approval.

### Official YouTube policy references (checked Dec 2026)

- https://support.google.com/youtube/answer/1311392
- https://support.google.com/youtube/answer/14328491
- https://support.google.com/youtube/answer/72851
