"""Subject-aware editorial graphics layout for Shorts.

Layouts remain deterministic and lightweight. No object is animated here; only
existing fact cards and hooks are repositioned with a translucent-free style.
The detector prefers empty visual regions and strongly avoids human faces.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
import cv2
import numpy as np

@lru_cache(maxsize=1)
def _face_cascade():
    return cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_frontalface_default.xml')


def _crop_small(src: Path, w=270, h=480) -> np.ndarray | None:
    try:
        im=cv2.imread(str(src))
        if im is None:
            return None
        H,W=im.shape[:2]
        scale=max(w/W,h/H)
        nw,nh=max(w,round(W*scale)),max(h,round(H*scale))
        im=cv2.resize(im,(nw,nh),interpolation=cv2.INTER_AREA)
        return im[(nh-h)//2:(nh-h)//2+h,(nw-w)//2:(nw-w)//2+w]
    except Exception:
        return None


def overlay_y(image: Path | None, *, kind: str = 'hook', output_height=1920) -> int:
    """Return safe title text baseline in output pixels.

    Never place informational labels near bottom caption/subtitle region.
    Face overlap is weighted heavily; center texture receives a small penalty.
    """
    if kind not in {'hook','card'}:
        raise ValueError(kind)
    image=Path(image) if image else None
    candidates=([.115,.17,.235,.335,.47,.535] if kind=='hook'
                else [.11,.165,.255,.34,.48,.54])
    if image is None:
        return round((.16 if kind=='hook' else .11)*output_height)
    im=_crop_small(image)
    if im is None:
        return round((.16 if kind=='hook' else .11)*output_height)
    H,W=im.shape[:2]
    gray=cv2.cvtColor(im,cv2.COLOR_BGR2GRAY)
    faces=[]
    try:
        faces=_face_cascade().detectMultiScale(gray,scaleFactor=1.08,minNeighbors=4,minSize=(30,30))
    except Exception:
        pass
    # Saliency proxy: busy edges/background that competes with typography.
    detail=cv2.Canny(gray,75,150)
    scores=[]
    for fraction in candidates:
        cy=int(H*fraction)
        # Hook can contain two lines, cards are deliberately smaller.
        half=int(H * (.055 if kind=='hook' else .035))
        x0,x1=int(.08*W),int(.92*W)
        y0,y1=max(0,cy-half),min(H,cy+half)
        area=detail[y0:y1,x0:x1]
        penalty=float(np.mean(area>0))*1.6
        # Prefer top-friendly title positions unless face collision occurs.
        penalty+=max(0,fraction-.17)*.08
        for fx,fy,fw,fh in faces:
            # Expand face so label does not hover just above a forehead.
            lx,rx=max(0,fx-fw*.17),min(W,fx+fw*1.17)
            ty,by=max(0,fy-fh*.22),min(H,fy+fh*1.15)
            intersection=max(0,min(x1,rx)-max(x0,lx))*max(0,min(y1,by)-max(y0,ty))
            penalty+=20*intersection/max(1,(x1-x0)*(y1-y0))
        scores.append((penalty,fraction))
    chosen=min(scores)[1]
    return int(output_height * chosen)


def wrap_text(text: str, *, max_chars: int = 32, max_lines: int = 2) -> str:
    """Word-aware ASS line break. Avoid oversized one-line black slabs."""
    text=' '.join(str(text).split())
    if len(text) <= max_chars:
        return text
    words=text.split(' ')
    lines=['']
    for word in words:
        proposed=(lines[-1]+' '+word).strip()
        if len(proposed)>max_chars and lines[-1] and len(lines)<max_lines:
            lines.append(word)
        else:
            lines[-1]=proposed
    return r'\N'.join(lines)
