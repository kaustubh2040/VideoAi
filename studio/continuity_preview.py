"""Fast, local, lower-resolution PREVIEW of an edited scene boundary.

This uses the identical cut/fade composition algorithm as the full renderer,
but previews still-image camera motion rather than the costlier living engine.
No Gemini, Cloudflare, Groq or other network operation is used.
"""
from __future__ import annotations

from pathlib import Path

from . import render


def preview(folder: Path, index: int, style: str, duration: float = 0.2,
            size: tuple[int, int] = (360, 640), fps: int = 15) -> Path:
    import json
    from . import continuity

    folder = Path(folder)
    data = json.loads((folder / 'plan.json').read_text(encoding='utf-8'))
    if index < 1 or index >= len(data['scenes']):
        raise ValueError('Invalid scene boundary')
    if style not in continuity.ALL_STYLES:
        raise ValueError('Invalid transition')
    if style == 'dissolve' and not 0.08 <= duration <= 0.35:
        raise ValueError('Invalid dissolve length')
    for n in (index, index + 1):
        if not (folder / 'images' / f'scene_{n:02d}.png').is_file():
            raise RuntimeError('A still-image preview is unavailable for stock/video scenes')
    outdir = folder / 'cinematic_preview'
    outdir.mkdir(exist_ok=True)
    a, b = [folder / 'images' / f'scene_{n:02d}.png' for n in (index, index+1)]
    overlap = 1 / fps if style == 'cut' else round(max(2, round(duration*fps))/fps, 6)
    pre, post = 1.25, 1.25
    left, right = outdir / 'left.mp4', outdir / 'right.mp4'
    # Preview at a fraction of final resolution to keep editing responsive.
    render.still_clip(a, left, pre + overlap, 'zoom_in', *size, fps, 25, split_after=0,
                      mc={'engine':'kenburns'})
    render.still_clip(b, right, post, 'zoom_in', *size, fps, 25, split_after=0,
                      mc={'engine':'kenburns'})
    output = outdir / f'boundary_{index:02d}_{style}.mp4'
    render.join_with_transitions([left, right], [pre + overlap, post], output,
                                 [overlap], 25, fps, styles=[style])
    left.unlink(missing_ok=True)
    right.unlink(missing_ok=True)
    return output
