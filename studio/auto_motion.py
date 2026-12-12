"""Conservative, offline-first motion-region assistant.

Uses a permissively licensed MIT SkyWater-Seg ONNX model to distinguish sky,
water and people. It is NOT a general trained fire/flag/smoke detector: fire
and foliage suggestions have strictly bounded OpenCV heuristics and otherwise
ABSTAIN. No image/video/API keys leave the computer during inference.

Model: Realcat/skywater_seg (MIT), https://huggingface.co/Realcat/skywater_seg
~95 MB; optional first-time download over HTTPS. Input/output shape is tested
and model failure never becomes permission to animate ambiguous pixels.
"""
from __future__ import annotations

import hashlib
import re
import json
import os
import time
import urllib.request
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

from . import living
from .config import ROOT

MODEL_URL = "https://huggingface.co/Realcat/skywater_seg/resolve/main/skywater_segformer_b2_fp32.onnx"
MODEL_PATH = ROOT / "assets" / "models" / "skywater_segformer_b2_fp32.onnx"
LICENSE_URL = "https://huggingface.co/Realcat/skywater_seg"
SIZE_LIMIT = 130 * 1024 * 1024
MAX_SCENES = 5


@dataclass
class Proposal:
    effect: str
    mask: np.ndarray
    confidence: float
    method: str
    explanation: str


def is_installed() -> bool:
    return MODEL_PATH.is_file() and 30_000_000 < MODEL_PATH.stat().st_size < SIZE_LIMIT


def install_model(*, timeout: int = 75, log=print) -> Path:
    """HTTPS one-time download, no silently substituted/model-less 'AI' claims."""
    if is_installed():
        return MODEL_PATH
    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    part = MODEL_PATH.with_suffix(".onnx.part")
    try:
        req = urllib.request.Request(MODEL_URL, headers={"User-Agent": "LocalShortsStudio/3.4"})
        with urllib.request.urlopen(req, timeout=timeout) as src, part.open("wb") as dest:
            size = 0
            while True:
                blob = src.read(1024 * 1024)
                if not blob:
                    break
                size += len(blob)
                if size > SIZE_LIMIT:
                    raise RuntimeError("Unexpected model download size")
                dest.write(blob)
        if size < 30_000_000:
            raise RuntimeError("Incomplete pretrained model download")
        part.replace(MODEL_PATH)
        _session.cache_clear()
        log("Pretrained sky/water/person ONNX detector installed locally (MIT license).")
        return MODEL_PATH
    except Exception:
        part.unlink(missing_ok=True)
        raise


@lru_cache(maxsize=1)
def _session():
    if not is_installed():
        return None
    import onnxruntime as ort
    # CPU keeps the user GPU free for NVENC, supports 4GB GPU computers.
    options = ort.SessionOptions()
    options.intra_op_num_threads = min(4, max(1, os.cpu_count() or 2))
    options.inter_op_num_threads = 1
    options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    return ort.InferenceSession(str(MODEL_PATH), sess_options=options, providers=["CPUExecutionProvider"])


def _softmax(logits: np.ndarray) -> np.ndarray:
    x = logits - logits.max(axis=0, keepdims=True)
    z = np.exp(np.clip(x, -60, 0))
    return z / np.maximum(1e-8, z.sum(axis=0, keepdims=True))


def predict_semantics(bgr: np.ndarray) -> tuple[np.ndarray, np.ndarray] | None:
    """Return per-pixel sky/water/person probabilities & classes or None.

    OpenCV image input is the same 288x512 cover crop used by the painter.
    """
    session = _session()
    if session is None:
        return None
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    rgb = cv2.resize(rgb, (384, 384), interpolation=cv2.INTER_AREA).astype(np.float32) / 255
    mean = np.array([0.485, 0.456, 0.406], dtype=np.float32)
    std = np.array([0.229, 0.224, 0.225], dtype=np.float32)
    blob = ((rgb - mean) / std).transpose(2, 0, 1)[None].astype(np.float32)
    inp = session.get_inputs()[0]
    output = np.asarray(session.run(None, {inp.name: blob})[0])
    if output.ndim == 4:
        output = output[0]
    if output.ndim != 3:
        raise ValueError(f"Unknown trained model output shape: {output.shape}")
    if output.shape[0] == 4:
        logits = output
    elif output.shape[-1] == 4:
        logits = output.transpose(2, 0, 1)
    else:
        raise ValueError(f"Unsupported semantic classes: {output.shape}")
    prob = _softmax(logits)
    H, W = bgr.shape[:2]
    prob = np.stack([cv2.resize(p, (W, H), interpolation=cv2.INTER_LINEAR) for p in prob])
    return prob, np.argmax(prob, axis=0).astype(np.uint8)


def _face_guard(bgr: np.ndarray, person: np.ndarray | None = None) -> np.ndarray:
    H, W = bgr.shape[:2]
    blocked = np.zeros((H, W), dtype=np.uint8)
    if person is not None:
        blocked[person] = 255
    try:
        detector = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
        gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
        for x, y, w, h in detector.detectMultiScale(gray, scaleFactor=1.08, minNeighbors=4,
                                                      minSize=(22, 22)):
            x0, y0 = max(0, x-int(.10*w)), max(0, y-int(.12*h))
            x1, y1 = min(W, x+w+int(.10*w)), min(H, y+h+int(.17*h))
            blocked[y0:y1, x0:x1] = 255
    except Exception:
        pass
    return cv2.dilate(blocked, np.ones((9, 9), np.uint8))


def _clean_region(mask: np.ndarray, forbidden: np.ndarray, *, minimum=250,
                  max_coverage=.34, erode=3) -> np.ndarray | None:
    H, W = mask.shape
    candidate = (mask.astype(np.uint8) * 255) if mask.max() <= 1 else mask.astype(np.uint8)
    candidate[forbidden > 0] = 0
    candidate = cv2.morphologyEx(candidate, cv2.MORPH_OPEN, np.ones((3,3), np.uint8))
    if erode:
        candidate = cv2.erode(candidate, np.ones((erode, erode), np.uint8), iterations=1)
    count = int(np.count_nonzero(candidate))
    if count < minimum or count / (H * W) > max_coverage:
        return None
    return candidate


def _largest_likely_region(mask: np.ndarray, minimum=250, max_coverage=.32):
    H, W = mask.shape
    comps, labels, stats, _ = cv2.connectedComponentsWithStats((mask > 0).astype(np.uint8), 8)
    if comps <= 1:
        return None
    candidates = [(stats[i,cv2.CC_STAT_AREA],i) for i in range(1,comps)]
    area, idx = max(candidates)
    if area < minimum or area > H * W * max_coverage:
        return None
    out = np.zeros_like(mask)
    out[labels == idx] = 255
    return out


def _fire_region(bgr: np.ndarray, blocked: np.ndarray) -> np.ndarray | None:
    """Find visually bright flame cores then their contiguous orange tongues.

    Requires positive scene-plan evidence in analyze_scene(), so red clothes,
    warm stone, or saffron banners do not become standalone 'fire' evidence.
    This is not a semantic fire neural network, and must still be reviewed.
    """
    H,W=bgr.shape[:2]
    hsv=cv2.cvtColor(bgr,cv2.COLOR_BGR2HSV)
    hue,sat,val=cv2.split(hsv)
    # Flames contain a bright *core*, surrounded by less bright amber regions.
    amber=(hue>=3)&(hue<=36)&(sat>=90)&(val>=135)
    bright=amber&(sat>=108)&(val>=186)
    amber[blocked>0]=False;bright[blocked>0]=False
    m=cv2.morphologyEx(amber.astype(np.uint8),cv2.MORPH_OPEN,np.ones((3,3),np.uint8))
    n,labels,stats,_=cv2.connectedComponentsWithStats(m,8)
    result=np.zeros((H,W),dtype=np.uint8)
    accepted=0
    for idx in sorted(range(1,n),key=lambda i:-int(stats[i,cv2.CC_STAT_AREA])):
        x,y,w,h,area=[int(z) for z in stats[idx,:5]]
        if area<65 or area>H*W*.065 or w>W*.40 or h<W*.035:
            continue
        if h/max(1,w)<.65 or y>H*.93:
            continue
        region=labels==idx
        core=int(np.count_nonzero(bright & region))
        if core<20 or core/area<.07:
            continue
        # Reject largely uniform, flat geometric banners and flags. Actual
        # flames have diverse brightness and irregular boundaries.
        values=val[region]
        if values.std()<23:
            continue
        contours,_=cv2.findContours(region.astype(np.uint8),cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
        if not contours:
            continue
        perimeter=cv2.arcLength(max(contours,key=cv2.contourArea),True)
        irregular=perimeter*perimeter/(4*np.pi*max(1,area))
        if irregular<1.22:
            continue
        result[region]=255
        accepted+=1
        if accepted>=3:
            break
    if not accepted:
        return None
    # Retain actual flame silhouette; no big blurred rectangle in output.
    result=cv2.dilate(result,np.ones((3,3),np.uint8),iterations=1)
    result[blocked>0]=0
    return result if np.count_nonzero(result)>=85 else None


def _foliage_region(bgr: np.ndarray, blocked: np.ndarray, sky: np.ndarray | None) -> np.ndarray | None:
    H,W = bgr.shape[:2]
    hsv=cv2.cvtColor(bgr,cv2.COLOR_BGR2HSV);h,s,v=cv2.split(hsv)
    green=((h>=34)&(h<=83)&(s>=85)&(v>=45)&(v<=225))
    if sky is not None:
        green &= ~sky
    green[blocked>0]=False
    proposal=_clean_region(green,blocked,minimum=350,max_coverage=.16,erode=3)
    if proposal is None:
        return None
    return _largest_likely_region(proposal,minimum=350,max_coverage=.16)


# The plan's English image description is *evidence*, not ground truth. A
# candidate needs independent image confirmation. Negated phrases never count.
_SCENE_TERMS = {
    'water': r'\b(?:water|river|lake|ocean|sea|stream|pond|canal|waterfall|waves|shore|flood|boat|ship)\b',
    'clouds': r'\b(?:cloud|cloudy|cloudscape|overcast|stormy|sky|misty sky)\b',
    'fire': r'\b(?:fire|flames?|torches?|burn(?:ing|s)?|bonfire|campfire|blazing|candle|oil lamp|mashal|lantern)\b',
    'foliage': r'\b(?:tree|leaf|leaves|foliage|forest|grass|branches|woodland|bush|vegetation)\b',
}
_NEGATION = re.compile(r'\b(?:no|without|avoid|not|absent|exclude|excluding)\s+(?:[\w-]+\s*(?:,|or)?\s*){1,4}',re.I)


def scene_mentions(effect: str, context: dict | None) -> bool:
    """Use positive prompt+planner visual effects, never an invented image label."""
    if context is None:  # Direct image-only diagnosis, not automatic production.
        return True
    prompt = str(context.get('image_prompt') or context.get('prompt') or '')
    fx = context.get('fx') or []
    if isinstance(fx,str): fx=[fx]
    # Planner's fx list alone is only a hint; scene description must agree.
    positive_prompt = _NEGATION.sub(' ', prompt)
    pattern = _SCENE_TERMS.get(effect)
    if not pattern or not re.search(pattern,positive_prompt,re.I):
        return False
    # Opposite effect explicitly requested in fx is not a positive guarantee.
    return True


def scene_contexts_for(images: list[Path]) -> list[dict | None]:
    if not images:
        return []
    p=images[0].parent.parent/'plan.json'
    if not p.is_file():
        return [None]*len(images)
    try:
        scenes=json.loads(p.read_text(encoding='utf-8')).get('scenes',[])
        return [scenes[(living.scene_id(im) or 1)-1] if (living.scene_id(im) or 1)<=len(scenes) else {}
                for im in images]
    except (ValueError,OSError,TypeError,IndexError):
        return [{} for im in images]


def analyze_scene(image_path: Path, *, trained: bool = True, context: dict | None = None,
                  learned_examples: bool = True,
                  learned_library: dict | None = None) -> list[Proposal]:
    original = cv2.imread(str(image_path))
    if original is None:
        raise RuntimeError("Cannot load image for auto masking: " + str(image_path))
    W,H=288,512
    bgr = living.cover_crop(original, W, H)
    semantic = None
    if trained and is_installed():
        semantic = predict_semantics(bgr)
    if semantic is not None:
        prob, cls = semantic
        sky = (cls == 1) & (prob[1] >= .81)
        water = (cls == 2) & (prob[2] >= .82)
        people = (cls == 3) & (prob[3] >= .63)
        blocked = _face_guard(bgr, people)
    else:
        prob, sky, water = None, None, None
        blocked = _face_guard(bgr)
    proposals=[]
    if water is not None and scene_mentions("water",context):
        # No person or structure allowed to overlap moving water.
        mask = _clean_region(water,blocked,minimum=400,max_coverage=.46,erode=5)
        if mask is not None:
            score = float(np.mean(prob[2][mask>0]))
            if score >= .85:
                proposals.append(Proposal("water",mask,score,"trained-skywater-onnx",
                                          "High-confidence water (sky/person excluded)."))
    if sky is not None and scene_mentions("clouds",context):
        hsv=cv2.cvtColor(bgr,cv2.COLOR_BGR2HSV)
        sat=hsv[...,1];val=hsv[...,2]
        yy=np.arange(H)[:,None]
        clouds=sky & (sat<105)&(val>145)&(yy<H*.66)
        m=_clean_region(clouds,blocked,minimum=380,max_coverage=.22,erode=5)
        if m is not None:
            m=_largest_likely_region(m,minimum=380,max_coverage=.22)
        if m is not None:
            score=float(np.mean(prob[1][m>0]))
            if score>=.86:
                proposals.append(Proposal("clouds",m,min(.90,score),"trained-sky-mask+cloud-gate",
                                          "Bright low-saturation clouds within trained sky segment; not a fully trained cloud detector."))
    # Lightweight conservative extras. No automatic flag or smoke masks.
    fire=_fire_region(bgr,blocked) if scene_mentions("fire",context) else None
    if fire is not None and learned_examples:
        from .motion_learning import appearance_agrees
        accepted,reason=appearance_agrees('fire',bgr,fire,profiles=learned_library.get('fire') if learned_library else None)
        if not accepted: fire=None
    if fire is not None:
        proposals.append(Proposal("fire",fire,.78,"conservative-color+shape",
                                  "Plausible bright flame. Heuristic only; inspect preview."))
    # Only permit foliage automation when the trained person/sky exclusion
    # works. Otherwise green garments could be misidentified as leaves.
    if semantic is not None and scene_mentions("foliage",context):
        foliage=_foliage_region(bgr,blocked,sky)
        if foliage is not None:
            edges=cv2.Canny(cv2.cvtColor(bgr,cv2.COLOR_BGR2GRAY),55,130)
            edge_density=float(np.mean(edges[foliage>0]>0))
            if edge_density>=.045:
                from .motion_learning import appearance_agrees
                okay,reason=appearance_agrees('foliage',bgr,foliage,profiles=learned_library.get('foliage') if learned_library else None) if learned_examples else (True,'learning disabled')
                if okay:
                    proposals.append(Proposal("foliage",foliage,.72,"trained-person-guard+foliage-texture",
                                          "Small textured green region excluding trained person/sky masks; still a heuristic."))
    return proposals


def clear_auto_masks(images: list[Path]) -> int:
    """Remove only self-generated masks, never manually verified regions."""
    total=0
    for image in images:
        for effect,path in living.list_masks(image).items():
            side=path.with_suffix('.json')
            if not side.is_file():
                continue
            try:
                source=json.loads(side.read_text(encoding='utf8')).get('source')
            except (OSError,ValueError):
                source=None
            if source == 'auto':
                living.delete_mask(image,effect)
                total+=1
    return total


def analyze_story(images: list[Path], *, install: bool = False, save: bool = False,
                  maximum_scenes: int = MAX_SCENES, log=print) -> dict:
    """Select globally best regions, requiring scene context plus visual evidence.

    This is a decision system over an existing, genuinely trained 4-class
    segmenter plus deliberately restricted checks; it is not a trained model
    for flame/flag/smoke recognition. Known low-confidence classes abstain.
    """
    began=time.monotonic()
    model_error=''
    if install and not is_installed():
        try:
            install_model(log=log)
        except Exception as exc:
            model_error=(f'Trained sky/water model unavailable ({type(exc).__name__}: '
                         f'{str(exc)[:130]}). Model-dependent effects skipped.')
            log('  ! '+model_error)
    contexts=scene_contexts_for(images)
    from .motion_learning import build_library
    learned_library=build_library()
    report={'engine':'scene-grounded-trained-semantic-v2',
            'model':'SkyWater-Seg MIT ONNX' if is_installed() else 'not installed',
            'trained_model_used':bool(is_installed()),'model_error':model_error,
            'policy':'image prompt agreement + pixel evidence + protected people; no automatic flags/smoke/eyes/crowds',
            'user_feedback_examples':{k:len(v) for k,v in learned_library.items()},
            'scenes':[], 'saved':0,'skipped':0}
    pending=[]
    priority={'water':0,'fire':1,'clouds':2,'foliage':3}
    for index,(p,context) in enumerate(zip(images,contexts)):
        item={'scene':p.name,'regions':[],'skipped':[]}
        report['scenes'].append(item)
        if living.has_masks(p):
            item['skipped'].append('user-saved or previous auto mask already exists; no overwrite')
            continue
        if context is None:
            item['skipped'].append('missing scene plan; cannot cross-check visual class')
            continue
        try:
            proposals=analyze_scene(p,context=context,learned_library=learned_library)
            for candidate in proposals:
                if candidate.effect not in priority:
                    continue
                candidate_area=float(np.count_nonzero(candidate.mask))/max(1,candidate.mask.size)
                if candidate_area<=.001 or candidate_area>=.48:
                    item['skipped'].append('proposal area failed safety bounds')
                    continue
                pending.append((index,p,candidate,candidate_area))
            if not proposals:
                item['skipped'].append('no scene-grounded, visually supported motion class')
        except Exception as exc:
            item['skipped'].append(f'region detector failed: {type(exc).__name__}: {str(exc)[:90]}')
    # Score *all* scenes before allocating the five-shot budget; otherwise a
    # dubious early fire can crowd out a clear river later in the video.
    # Cap each class at two scenes to keep the video varied.
    pending.sort(key=lambda v:(priority[v[2].effect],-v[2].confidence,-min(v[3],.20),v[0]))
    max_count=max(0,minimum_int(maximum_scenes,default=MAX_SCENES))
    selected_effects={}
    selected_scenes=set()
    for index,p,prop,coverage in pending:
        item=report['scenes'][index]
        if index in selected_scenes:
            item['skipped'].append('only one animated class per scene')
            continue
        if len(selected_scenes)>=max_count:
            item['skipped'].append('automatic motion budget reached')
            continue
        if selected_effects.get(prop.effect,0)>=2:
            item['skipped'].append('visual variety: at most two automatic scenes per effect')
            continue
        if save:
            try:
                living.write_mask(p,prop.effect,prop.mask,source='auto')
            except (OSError,ValueError,RuntimeError) as exc:
                item['skipped'].append(f'mask could not be saved: {type(exc).__name__}')
                continue
            report['saved']+=1
        item['regions'].append({'effect':prop.effect,
                                'score':round(float(prop.confidence),3),
                                'note':'Scores are heuristics, not calibrated detection probabilities',
                                'method':prop.method,'explanation':prop.explanation,
                                'scene_prompt_agrees':True,
                                'coverage':round(coverage,4),'saved':bool(save)})
        selected_scenes.add(index)
        selected_effects[prop.effect]=selected_effects.get(prop.effect,0)+1
    report['skipped']=sum(not item['regions'] for item in report['scenes'])
    report['elapsed_seconds']=round(time.monotonic()-began,2)
    if images:
        root=images[0].parent.parent
        if save:
            try:
                report['preview']=str(create_mask_storyboard(images,root/'auto_motion_preview.jpg'))
            except (OSError,ValueError,RuntimeError) as exc:
                report['preview_error']=str(exc)[:150]
        (root/'auto_motion_report.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf8')
    return report


def create_mask_storyboard(images: list[Path], dest: Path) -> Path:
    """Show transparent colored mask overlays, never burn labels into the final MP4."""
    from PIL import Image, ImageDraw
    cols=3
    w,h=166,295
    rows=(len(images)+cols-1)//cols
    board=Image.new("RGB", (cols*w,max(1,rows)*h), "#141a21")
    draw=ImageDraw.Draw(board)
    for i,src in enumerate(images):
        im=cv2.imread(str(src))
        if im is None:
            continue
        panel=living.cover_crop(im,148,264)
        labels=[]
        for effect,mask_path in living.list_masks(src).items():
            m=cv2.imread(str(mask_path),cv2.IMREAD_GRAYSCALE)
            if m is None:
                continue
            m=cv2.resize(m,(148,264),interpolation=cv2.INTER_NEAREST)>35
            color=living.COLORS[effect].lstrip('#')
            BGR=(int(color[4:6],16),int(color[2:4],16),int(color[0:2],16))
            panel[m]=np.clip(panel[m]*.50+np.array(BGR)*.50,0,255).astype(np.uint8)
            labels.append(effect)
        x=(i%cols)*w+9; y=(i//cols)*h+6
        board.paste(Image.fromarray(cv2.cvtColor(panel,cv2.COLOR_BGR2RGB)),(x,y))
        draw.text((x+2,y+265),f"Scene {i+1}: {', '.join(labels) if labels else 'still / safe'}",fill='#f4f4f4')
    dest.parent.mkdir(parents=True,exist_ok=True)
    board.save(dest,quality=86)
    return dest


def minimum_int(value,default=5):
    try:
        return max(0,int(value))
    except (ValueError,TypeError):
        return default
