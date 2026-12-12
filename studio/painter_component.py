"""Self-contained Streamlit v2 HTML Canvas mask painter (no third-party JS/Python deps).

The browser draws on a transparent overlay. Only a user clicking SAVE sends a
PNG of the overlay to Streamlit; server code validates it before writing.
"""
import re
from functools import lru_cache

HTML = """
<div class="livingPaint">
  <div class="livingStage" style="width:288px;height:512px;position:relative;touch-action:none;user-select:none;">
    <canvas class="livingBase" width="288" height="512" style="position:absolute;inset:0;"></canvas>
    <canvas class="livingOverlay" width="288" height="512" style="position:absolute;inset:0;opacity:.60;cursor:crosshair;touch-action:none;"></canvas>
    <div class="livingCursor" aria-hidden="true"></div>
  </div>
  <div class="livingTools">
    <button class="livingBrush" type="button">Paint</button>
    <button class="livingEraser" type="button">Erase</button>
    <button class="livingClear" type="button">Clear drawing</button>
    <button class="livingSave" type="button">Save painted region</button>
  </div>
  <div class="livingInfo" aria-live="polite">Paint only the object that should move, then click Save.</div>
</div>
"""

CSS = """
.livingPaint{padding:4px 0;max-width:360px;font-family:system-ui,sans-serif;}
.livingStage{border-radius:8px;overflow:hidden;border:2px solid #6c9ab4;}
.livingCursor{position:absolute;left:0;top:0;width:24px;height:24px;border:2px solid #fff;border-radius:50%;box-shadow:0 0 0 1px #222,0 0 8px #111;pointer-events:none;display:none;transform:translate(-50%,-50%);z-index:3;}
.livingTools{display:flex;flex-wrap:wrap;gap:6px;margin:10px 0;}
.livingTools button{border:1px solid #8f9498;border-radius:7px;padding:7px 10px;cursor:pointer;color:inherit;background:transparent;font-size:12px;}
.livingTools button.livingSave{background:#176f94;color:white;border-color:#176f94;font-weight:600;}
.livingTools button.active{outline:2px solid #51a4c7;}
.livingInfo{font-size:12px;opacity:.8;min-height:32px;}
"""

JS = r"""
export default function(component) {
  const { parentElement, data, setStateValue } = component;
  const root = parentElement.querySelector('.livingPaint');
  if (!root) return;
  const scene = root.querySelector('.livingBase');
  const mask = root.querySelector('.livingOverlay');
  const bgCtx = scene.getContext('2d');
  const ctx = mask.getContext('2d', {willReadFrequently: true});
  const tip = root.querySelector('.livingInfo');
  const cursor = root.querySelector('.livingCursor');
  const brushes = root.querySelector('.livingBrush');
  const eraser = root.querySelector('.livingEraser');
  let deleting = false, drawing = false;
  const color = String(data.color || '#17A9E8');
  const size = Math.min(75, Math.max(4, Number(data.brush || 24)));
  const showMode = () => {
    brushes.classList.toggle('active', !deleting);
    eraser.classList.toggle('active', deleting);
  };
  showMode();
  cursor.style.width = size + "px"; cursor.style.height = size + "px";
  const backdrop = new Image();
  backdrop.onload = () => bgCtx.drawImage(backdrop, 0, 0, 288, 512);
  backdrop.src = String(data.image || '');
  if (data.saved_mask) {
    const already = new Image();
    already.onload = () => {
      ctx.drawImage(already, 0, 0, 288, 512);
      const layer = ctx.getImageData(0, 0, 288, 512);
      const r = parseInt(color.slice(1, 3), 16), g = parseInt(color.slice(3, 5), 16), b = parseInt(color.slice(5, 7), 16);
      for (let i = 0; i < layer.data.length; i += 4) {
        const value = layer.data[i];
        layer.data[i] = r; layer.data[i + 1] = g; layer.data[i + 2] = b;
        layer.data[i + 3] = value;
      }
      ctx.putImageData(layer, 0, 0);
    };
    already.src = String(data.saved_mask);
  }
  const point = e => {
    const r = mask.getBoundingClientRect();
    return [(e.clientX - r.left) * mask.width / r.width, (e.clientY - r.top) * mask.height / r.height];
  };
  const start = e => {
    if (e.button !== 0 && e.pointerType !== 'touch') return;
    drawing = true;
    mask.setPointerCapture(e.pointerId);
    const [x, y] = point(e);
    ctx.globalCompositeOperation = deleting ? 'destination-out' : 'source-over';
    ctx.strokeStyle = color; ctx.fillStyle = color;
    ctx.lineWidth = size; ctx.lineCap = 'round'; ctx.lineJoin = 'round';
    ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(x + .01, y + .01); ctx.stroke();
    e.preventDefault();
  };
  const move = e => {
    if (!drawing) return;
    const [x, y] = point(e);
    ctx.lineTo(x, y); ctx.stroke();
    e.preventDefault();
  };
  const stop = () => {if (drawing) {drawing = false; ctx.closePath();}};
  const showCursor = e => { const r=mask.getBoundingClientRect(); cursor.style.left=(e.clientX-r.left)+'px'; cursor.style.top=(e.clientY-r.top)+'px'; cursor.style.display='block'; };
  const hideCursor = () => {cursor.style.display='none';};
  mask.addEventListener('pointerenter',showCursor);
  mask.addEventListener('pointerleave',hideCursor);
  mask.addEventListener('pointermove',showCursor);
  mask.addEventListener('pointerdown', start);
  mask.addEventListener('pointermove', move);
  mask.addEventListener('pointerup', stop);
  mask.addEventListener('pointercancel', stop);
  brushes.onclick = () => {deleting = false; showMode();};
  eraser.onclick = () => {deleting = true; showMode();};
  root.querySelector('.livingClear').onclick = () => {
    ctx.clearRect(0, 0, 288, 512);
    tip.textContent = 'Drawing cleared. Save to replace the old region, or remove it in Studio.';
  };
  root.querySelector('.livingSave').onclick = () => {
    ctx.globalCompositeOperation = 'source-over';
    const png = mask.toDataURL('image/png');
    tip.textContent = 'Sending painted region to Studio...';
    setStateValue('mask_png', png);
  };
  return () => {
    mask.removeEventListener('pointerenter',showCursor);
    mask.removeEventListener('pointerleave',hideCursor);
    mask.removeEventListener('pointermove',showCursor);
    mask.removeEventListener('pointerdown', start);
    mask.removeEventListener('pointermove', move);
    mask.removeEventListener('pointerup', stop);
    mask.removeEventListener('pointercancel', stop);
  };
}
"""


@lru_cache(maxsize=1)
def component():
    import streamlit as st
    return st.components.v2.component(
        "localshorts_living_painter_v1", html=HTML, css=CSS, js=JS)


def safe_key(key: str) -> str:
    """Streamlit 1.6x joins a component id and its event name with "__",
    so the id itself must never contain two underscores in a row."""
    return re.sub(r"_{2,}", "_", str(key)).strip("_") or "painter"


def painter_widget(*, data, key: str):
    """Use a declared state callback: required by Streamlit Components v2.

    Passing a default for an unregistered state triggers
    BidiComponentInvalidDefaultKeyError in Streamlit 1.5x/1.6x.
    """
    widget = component()
    return widget(data=data, default={"mask_png": ""},
                  on_mask_png_change=lambda: None, key=safe_key(key))
