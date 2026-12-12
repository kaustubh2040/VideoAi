"""Tiny offline appearance calibration from *manually* painted regions.

No pretrained model is trained here. It learns coarse per-effect hue/saturation
histograms from user-approved masks and may VETO suspicious *new* heuristic
regions. It never invents a region or overrides the trained sky/water/person
semantic model. This conservative design limits false positives on historical
costumes/architecture and needs no paid services, extra packages, or GPU.
"""
from __future__ import annotations
from pathlib import Path
from functools import lru_cache

import cv2
import numpy as np
from . import living
from .config import OUTPUT

CALIBRATABLE = frozenset({'fire', 'foliage'})
MIN_EXAMPLES = 2
MAX_EXAMPLES = 40


def _hist(image: np.ndarray, mask: np.ndarray) -> np.ndarray | None:
    if mask.shape != image.shape[:2]:
        mask = cv2.resize(mask, (image.shape[1],image.shape[0]), interpolation=cv2.INTER_NEAREST)
    if np.count_nonzero(mask>40) < 35:
        return None
    hsv = cv2.cvtColor(image,cv2.COLOR_BGR2HSV)
    values=cv2.calcHist([hsv],[0,1],(mask>40).astype(np.uint8),[18,8],[0,180,0,256])
    count=values.sum()
    return (values/count).astype(np.float32) if count > 0 else None


def _read_examples(effect: str, root: Path) -> list[np.ndarray]:
    if effect not in CALIBRATABLE or not root.is_dir():
        return []
    hists=[]
    # Look only at user-confirmed masks, never self-generated auto labels.
    for movie in sorted(root.iterdir(),reverse=True):
        if not movie.is_dir():
            continue
        images=movie/'images'; folder=movie/'living_masks'
        if not folder.is_dir():
            continue
        for m in sorted(folder.glob(f'scene_*.{effect}.png')):
            settings=m.with_suffix('.json')
            if settings.is_file():
                # Auto masks have a sidecar; exclude all sidecars to be safe.
                continue
            img=images/(m.name.split('.')[0]+'.png')
            if not img.is_file():
                continue
            src=cv2.imread(str(img))
            mark=cv2.imread(str(m),cv2.IMREAD_GRAYSCALE)
            if src is None or mark is None:
                continue
            small=living.cover_crop(src,288,512)
            hist=_hist(small,mark)
            if hist is not None:
                hists.append(hist)
            if len(hists)>=MAX_EXAMPLES:
                return hists
    return hists


def build_library(root: Path = OUTPUT) -> dict[str,list[np.ndarray]]:
    """Read the user's masks once per job; avoid repeated image I/O."""
    return {effect:_read_examples(effect,root) for effect in sorted(CALIBRATABLE)}


def count_examples(root: Path = OUTPUT) -> dict[str,int]:
    return {effect:len(items) for effect,items in build_library(root).items()}


def appearance_agrees(effect:str, image:np.ndarray, candidate:np.ndarray,
                      *, root: Path = OUTPUT,
                      profiles: list[np.ndarray] | None = None) -> tuple[bool,str]:
    """Veto only. Low sample count abstains from judging rather than hallucinating."""
    examples=_read_examples(effect,root) if profiles is None else profiles
    if len(examples)<MIN_EXAMPLES:
        return True, f'calibration unavailable ({len(examples)} painted examples)'
    cand=_hist(image,candidate)
    if cand is None:
        return False,'candidate region too small for reliable appearance matching'
    # Compare to the most similar manually painted example, not an average of
    # e.g. red fire and yellow fire. Threshold is intentionally forgiving.
    matches=[float(cv2.compareHist(cand,h,cv2.HISTCMP_BHATTACHARYYA)) for h in examples]
    distance=min(matches)
    if distance > 0.69:
        return False,f'appearance inconsistent with confirmed {effect} examples (distance={distance:.2f})'
    return True,f'approved-example appearance distance={distance:.2f} ({len(examples)} examples)'
