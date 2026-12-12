from studio.config import load_config
import studio.pipeline, studio.render, studio.motion, studio.living, studio.living_ui, studio.painter_component, studio.continuity, studio.continuity_ui, studio.continuity_preview, streamlit, studio.archival, studio.youtube, studio.youtube_ui
cfg = load_config()
assert cfg["channel"]["language"] == "Hindi"
assert cfg["youtube"]["require_manual_approval"] is True
assert "openai" not in cfg["llm"]["order"]
assert "openai" not in cfg["images"]["order"]
assert hasattr(streamlit.components, "v2"), "Streamlit components v2 missing; run pip install -r requirements.txt"
print("STARTUP CHECK OK: history Hindi, safe providers, manual approval")

assert callable(studio.painter_component.painter_widget), "Living painter missing"
