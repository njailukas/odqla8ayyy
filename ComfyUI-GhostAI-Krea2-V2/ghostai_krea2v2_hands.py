"""Hand detailer (2026-12-27): every hand is cut out, enlarged, redrawn as its own close-up and faded back in along the hand's
own outline (a little past it, so hard drawn edges around the fingers go too). Runs after the enlarge and before the skin
detailer. Sleeves, objects and background away from the hand stay the photo's own pixels, and so do the colours."""
import os

import cv2
import numpy as np

import comfy.model_management
import comfy.utils
import nodes

from .ghostai_krea2v2_hair import _soft_box, clean_spots, keep_colours
from .ghostai_krea2v2_skin import SPOT, keep_moles
from .ghostai_krea2v2_upscale import _CACHE, HAND_MIN, HERE, _a, _crop_box, _feather, _mp, _mpimg, _t, _work_size, find_people, step_prompts

STEPS = 8
MOST = 6         # hands per photo
FIND = 2048      # px, long side of the copy the hands are looked for in
HAND_PROMPT = ("unretouched close-up phone photo of a person's hand, natural hand with five fingers, natural knuckles and finger "
               "joints, real fingernails, soft natural edges, fine skin texture, natural light, sharp focus")


def _finder():
    """Google's hand finder (MediaPipe, models/hand_landmarker.task): 21 points per hand. None when it can't be loaded."""
    if _CACHE.get("hands") is None:
        path = os.path.join(HERE, "models", "hand_landmarker.task")
        if not os.path.isfile(path):
            print("[GhostAI Krea2] no hand detailer: models/hand_landmarker.task is missing", flush=True)
            return None
        _mp("face")   # loads the GL libraries first
        try:
            from mediapipe.tasks.python import BaseOptions, vision
            _CACHE["hands"] = vision.HandLandmarker.create_from_options(vision.HandLandmarkerOptions(
                base_options=BaseOptions(model_asset_path=path), num_hands=MOST, min_hand_detection_confidence=0.5,
                min_hand_presence_confidence=0.5))
        except Exception as e:
            print(f"[GhostAI Krea2] no hand detailer ({e})", flush=True)
    return _CACHE.get("hands")


def _look(det, rgb, ox=0.0, oy=0.0, k=1.0):
    h, w = rgb.shape[:2]
    try:
        r = det.detect(_mpimg(rgb))
    except Exception as e:
        print(f"[GhostAI Krea2] hands not found ({e})", flush=True)
        return []
    return [np.array([[p.x * w / k + ox, p.y * h / k + oy] for p in lm], np.float32) for lm in r.hand_landmarks]


def _size(p):
    return float(np.ptp(p, 0).max())


def find_hands(rgb):
    """Every hand as its 21 points in rgb's pixels, biggest first: looked for in the whole photo, close to where the body pose
    says hands are, and in overlapping tiles (small hands)."""
    det = _finder()
    if det is None:
        return []
    H, W = rgb.shape[:2]
    k = min(1.0, FIND / max(H, W))
    small = cv2.resize(rgb, (round(W * k), round(H * k)), interpolation=cv2.INTER_AREA) if k < 1 else rgb
    h, w = small.shape[:2]
    boxes = [_crop_box(x, y, 2.2 * s, 2.2 * s, w, h) for x, y, s in find_people(small)[1]]
    t = int(max(w, h) / 2.2)
    boxes += [(min(x, max(0, w - t)), min(y, max(0, h - t)), min(t, w), min(t, h)) for y in range(0, h, t // 2) for x in range(0, w, t // 2)
              if x < w - t // 3 and y < h - t // 3]
    found = []
    for x, y, bw, bh in boxes:
        q = min(4.0, 640.0 / max(bw, bh))
        c = small[y:y + bh, x:x + bw]
        found += _look(det, cv2.resize(c, (round(bw * q), round(bh * q)), interpolation=cv2.INTER_CUBIC if q > 1 else cv2.INTER_AREA), x, y, q)
    found += _look(det, small)
    out = []
    for p in found:   # the close-ups come first: their points are the most exact
        c, s = p.mean(0), _size(p)
        if s >= HAND_MIN and all(np.hypot(*(c - o.mean(0))) > 0.35 * max(s, _size(o)) for o in out):
            out.append(p)
    return [p / k for p in sorted(out, key=lambda p: -_size(p))[:MOST]]


def hand_area(p, shape):
    """0..1: palm and every finger, a little past their outline."""
    m = np.zeros(shape, np.uint8)
    palm = max(float(np.hypot(*(p[5] - p[17]))), 0.75 * float(np.hypot(*(p[0] - p[9]))))
    q = np.round(p).astype(np.int32)
    cv2.fillConvexPoly(m, cv2.convexHull(q[[0, 1, 2, 5, 9, 13, 17]]), 1)
    for f in ((0, 1, 2, 3, 4), (0, 5, 6, 7, 8), (9, 10, 11, 12), (13, 14, 15, 16), (0, 17, 18, 19, 20), (5, 9, 13, 17)):
        cv2.polylines(m, [q[list(f)]], False, 1, max(3, int(0.36 * palm)), cv2.LINE_8)
    tips = p[[4, 8, 12, 16, 20]] + 0.35 * (p[[4, 8, 12, 16, 20]] - p[[3, 7, 11, 15, 19]])   # the nails lie past the last point
    for a, b in zip(q[[4, 8, 12, 16, 20]], np.round(tips).astype(np.int32)):
        cv2.line(m, tuple(int(v) for v in a), tuple(int(v) for v in b), 1, max(3, int(0.30 * palm)))
    r = max(2, int(0.05 * palm))
    m = cv2.dilate(m, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1)))
    return _feather(m.astype(np.float32), 0.04 * palm)


class GhostAIKrea2V2Hands:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "image": ("IMAGE",), "model": ("MODEL",), "clip": ("CLIP",), "vae": ("VAE",),
            "strength": ("FLOAT", {"default": 0.3, "min": 0.0, "max": 0.7, "step": 0.01,
                                   "tooltip": "How much of the hand is drawn new. 0.3: same hand, more real. 0.45+: can repair fingers, can also change them. 0 = off."}),
            "seed": ("INT", {"default": 1, "min": 0, "max": 2**32 - 1}),
            "prompt": ("STRING", {"default": HAND_PROMPT, "multiline": True}),
        }}

    RETURN_TYPES = ("IMAGE",)
    FUNCTION = "run"
    CATEGORY = "GhostAI/Krea2 v2"
    DESCRIPTION = "Redraws only the hands, each as its own close-up: natural finger edges, knuckles, nails. Pose and colours stay."

    def run(self, image, model, clip, vae, strength=0.3, seed=1, prompt=HAND_PROMPT, more="", avoid=""):
        if strength <= 0:
            return (image,)
        cond, out = None, image.clone()
        for i in range(image.shape[0]):
            img = _a(image[i:i + 1]).copy()
            H, W = img.shape[:2]
            hands = find_hands(img)
            bar = comfy.utils.ProgressBar(max(1, len(hands)))
            for n, p in enumerate(hands):
                (cx, cy), size = (p.min(0) + p.max(0)) / 2, 1.2 * _size(p)
                comfy.model_management.throw_exception_if_processing_interrupted()
                if cond is None:
                    cond = step_prompts(clip, prompt, more, avoid)
                x, y, w, h = _crop_box(cx, cy, 1.4 * size, 1.4 * size, W, H)
                crop = img[y:y + h, x:x + w].copy()
                ww, wh = _work_size(w, h, 1152, 1408)
                big = np.clip(cv2.resize(crop, (ww, wh), interpolation=cv2.INTER_LANCZOS4 if ww > w else cv2.INTER_AREA), 0, 1)
                lat = nodes.common_ksampler(model, (seed + n) % 2**32, STEPS, cond[2], "euler", "simple", cond[0], cond[1],
                                            {"samples": vae.encode(_t(big))}, denoise=strength)[0]
                red = vae.decode(lat["samples"])
                red = _a((red[:, 0] if red.ndim == 5 else red).clamp(0, 1))
                if red.shape[:2] != big.shape[:2]:
                    red = cv2.resize(red, (ww, wh), interpolation=cv2.INTER_LANCZOS4)
                red = keep_colours(big, red, 0.03 * max(ww, wh))   # coarse on purpose: finger edges may move a little without a ghost
                red, _ = clean_spots(big, red, limit=SPOT)
                red = keep_moles(big, red)
                red = cv2.resize(red.astype(np.float32), (w, h), interpolation=cv2.INTER_AREA if ww > w else cv2.INTER_LANCZOS4)
                m = hand_area(p - (x, y), (h, w))[..., None]
                edge = 0.04 * min(w, h)
                box = _soft_box(w, h, edge)   # soft box edge, but not where the photo itself ends
                e = int(edge) + 1
                if x == 0:
                    box[:, :e] = box[:, e:e + 1]
                if x + w == W:
                    box[:, -e:] = box[:, -e - 1:-e]
                if y == 0:
                    box[:e] = box[e:e + 1]
                if y + h == H:
                    box[-e:] = box[-e - 1:-e]
                m = m * box
                img[y:y + h, x:x + w] = np.clip(crop * (1 - m) + red * m, 0, 1)
                bar.update(1)
            print(f"[GhostAI Krea2] hand detailer: {len(hands)} hand(s), {[int(_size(p)) for p in hands]} px", flush=True)
            out[i:i + 1] = _t(img).to(out)
        return (out,)


NODE_CLASS_MAPPINGS = {"GhostAIKrea2V2Hands": GhostAIKrea2V2Hands}
NODE_DISPLAY_NAME_MAPPINGS = {"GhostAIKrea2V2Hands": "GhostAI Hand Detailer"}
