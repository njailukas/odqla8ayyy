"""Three extra steps for an upscale workflow (2026-12-26): a hair detailer (after the face and eyes detailer, before the
upscale), a step that makes the photo at least 4K, and a cleaner for the dark spots that upscaling puts on skin (at the very end). All take and give an image."""
import math
import os

import cv2
import numpy as np

import comfy.utils
import nodes

from .ghostai_krea2v2_upscale import _CACHE, _a, _blur, _crop_box, _mp, _mpimg, _t, _work_size, find_faces, find_people, step_prompts

HERE = os.path.dirname(os.path.abspath(__file__))
HAIR_MODEL = "selfie_multiclass_256x256.tflite"   # MediaPipe, Apache-2.0: background, hair, body skin, face skin, clothes, other
HAIR_PROMPT = ("close-up of a person's hair in a real, unretouched phone photo: separate natural hair strands, a few loose "
               "flyaway hairs, soft natural shine")
STEPS = 6
# a dark spot = this much darker than the skin around it (0..255); a mark that is in the photo may get SPOT_KEEP x stronger
SPOT, SPOT_KEEP, SPECK = 9.0, 1.4, 14.0


def keep_colours(ref, red, sigma):
    """The redraw, with the photo's own colours and light (everything coarser than sigma px): no colour drift."""
    return np.clip(red + _blur(ref, sigma) - _blur(red, sigma), 0, 1)


def _fit_edges(m, guide, r, eps=1e-3):
    """Guided filter: the coarse mask m follows the edges of the photo (single strands at the hair's edge)."""
    b = lambda a: cv2.blur(a, (2 * r + 1, 2 * r + 1))
    g = guide.mean(2)
    mg, mm = b(g), b(m)
    a = (b(g * m) - mg * mm) / (b(g * g) - mg * mg + eps)
    return np.clip(b(a) * g + b(mm - a * mg), 0, 1)


def _soft_box(w, h, edge):
    f = lambda n: np.clip(np.minimum(np.arange(n) + 0.5, n - np.arange(n) - 0.5) / max(1.0, edge), 0, 1)
    m = (f(h)[:, None] * f(w)[None, :]).astype(np.float32)
    return (m * m * (3 - 2 * m))[..., None]


def hair_net():
    """MediaPipe's multiclass segmenter (background, hair, body skin, face skin, clothes, other), or None without its file."""
    if "hair" not in _CACHE:
        _CACHE["hair"] = None
        path = os.path.join(HERE, "models", HAIR_MODEL)
        try:
            if not os.path.isfile(path):
                raise FileNotFoundError(f"models/{HAIR_MODEL} is missing")
            _mp("face")   # loads the GL libraries first
            from mediapipe.tasks.python import BaseOptions, vision
            _CACHE["hair"] = vision.ImageSegmenter.create_from_options(vision.ImageSegmenterOptions(
                base_options=BaseOptions(model_asset_path=path), output_confidence_masks=True, output_category_mask=False))
        except Exception as e:
            print(f"[GhostAI Krea2] no hair detailer ({e})")
    return _CACHE["hair"]


def hair_mask(rgb, lm):
    """(box, 0..1 mask) of the hair around one face; None without the hair model or without hair."""
    if hair_net() is None:
        return None
    H, W = rgb.shape[:2]
    (x1, y1), (x2, y2) = lm.min(0), lm.max(0)
    fw, fh = x2 - x1, y2 - y1
    x, y, w, h = _crop_box((x1 + x2) / 2, y1 + 0.95 * fh, max(3.6 * fw, 3.4 * fh), 3.6 * fh, W, H)   # long hair too
    crop = rgb[y:y + h, x:x + w]
    try:
        m = np.asarray(_CACHE["hair"].segment(_mpimg(crop)).confidence_masks[1].numpy_view(), np.float32)
    except Exception as e:
        print(f"[GhostAI Krea2] hair not found ({e})")
        return None
    m = cv2.resize(m[..., 0] if m.ndim == 3 else m, (w, h), interpolation=cv2.INTER_LINEAR)
    m = _fit_edges(m, crop, max(4, int(0.03 * fh)))
    ys, xs = np.nonzero(m > 0.4)
    if len(xs) < 0.02 * w * h:
        return None
    p = int(0.12 * fh)   # only the part with hair in it, with a little room
    a, b, c, d = max(0, xs.min() - p), max(0, ys.min() - p), min(w, xs.max() + p), min(h, ys.max() + p)
    m = m[b:d, a:c] * _soft_box(c - a, d - b, 0.08 * min(c - a, d - b))[..., 0]
    return (int(x + a), int(y + b), int(c - a), int(d - b)), m[..., None]


def _dots(y, k):
    """How much darker than its surroundings each pixel is, only for round marks up to k px: a lash, a hair or a fold is
    a line, and a line is not filled by a closing along its own direction."""
    best = None
    for i in range(8):
        a = math.pi * i / 8
        m = np.zeros((k, k), np.uint8)
        c, d = k // 2, (k // 2) * np.array([math.cos(a), math.sin(a)])
        cv2.line(m, (int(round(c - d[0])), int(round(c - d[1]))), (int(round(c + d[0])), int(round(c + d[1]))), 1)
        f = cv2.morphologyEx(y, cv2.MORPH_CLOSE, m, borderType=cv2.BORDER_REPLICATE)
        best = f if best is None else np.minimum(best, f)
    return best - y


def _skin(a, sigma):
    """0..1: skin-coloured areas."""
    r, g, b = cv2.split(_blur(a, sigma) * 255)
    y = 0.299 * r + 0.587 * g + 0.114 * b
    cb, cr = 128 + 0.564 * (b - y), 128 + 0.713 * (r - y)
    m = ((cr > 137) & (cr < 182) & (cb > 80) & (cb < 127) & (y > 60)).astype(np.float32)
    return np.clip(_blur(m, sigma) * 1.6 - 0.3, 0, 1)


def _people_mask(rgb, size):
    """0..1: everyone in the photo (pose model), a little past their edge; None when nobody is found."""
    det = _mp("poseseg")
    try:
        res = det.detect(_mpimg(rgb)) if det is not None else None
        ms = [np.asarray(m.numpy_view(), np.float32) for m in (res.segmentation_masks or [])] if res else []
    except Exception as e:
        print(f"[GhostAI Krea2] spot cleaner: person mask failed ({e})")
        ms = []
    if not ms:
        return None
    m = np.maximum.reduce([x[..., 0] if x.ndim == 3 else x for x in ms])
    m = (cv2.resize(m, size, interpolation=cv2.INTER_LINEAR) > 0.3).astype(np.uint8)
    r = max(3, int(0.01 * max(size)))
    return cv2.dilate(m, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))).astype(np.float32)


def clean_specks(ref, img, hair):
    """The same for white specks in hair (0..1 mask `hair`): glints along a strand are lines, so they stay."""
    out, n = clean_spots(1 - ref, 1 - img, area=hair, limit=SPECK)
    return (1 - out, n) if n else (img, 0)


def clean_spots(ref, img, people=None, area=None, limit=SPOT):
    """Takes the dark spots out of the skin that `img` has and the photo `ref` (same size) doesn't: her real moles,
    freckles, lashes and nostrils are in both, so they stay. Returns (image, how many)."""
    W = img.shape[1]
    k = max(9, int(round(21 * W / 2496))) | 1
    w = np.array([0.299, 0.587, 0.114], np.float32)
    yi, yr = _blur((img * w).sum(2) * 255, 1.0), _blur((ref * w).sum(2) * 255, 1.0)
    dark = _dots(yi, k)
    had = cv2.dilate(_dots(yr, (k + 4) | 1), np.ones((9, 9), np.uint8))   # a mark may sit a few px off after the redraw
    if area is None:
        area = _skin(ref, k * 0.6)
    if people is not None:
        area = area * people
    core = ((dark - SPOT_KEEP * had) * area > limit).astype(np.uint8)
    n = cv2.connectedComponents(cv2.dilate(core, np.ones((3, 3), np.uint8)))[0] - 1
    if n < 1:
        return img, 0
    r = max(3, k // 3)
    whole = cv2.dilate(core, np.ones((2 * r + 1, 2 * r + 1), np.uint8)) * (dark > limit * 0.25)
    m = np.clip(_blur(whole.astype(np.float32), 1.5) * 1.6, 0, 1)
    free = 1 - np.clip(m * 1.5, 0, 1)[..., None]
    fill = _blur(img * free, k * 0.45) / np.maximum(_blur(free[..., 0], k * 0.45), 1e-3)[..., None]   # the skin around it
    grain = np.clip(np.roll(img - _blur(img, 2.5), (2 * k, k), (0, 1)), -0.024, 0.024)                # and its fine texture
    m = m[..., None]
    return np.clip(img * (1 - m) + (fill + grain) * m, 0, 1), n


class GhostAIKrea2V2Hair:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "image": ("IMAGE",), "model": ("MODEL",), "clip": ("CLIP",), "vae": ("VAE",),
            "strength": ("FLOAT", {"default": 0.22, "min": 0.0, "max": 0.6, "step": 0.01,
                                   "tooltip": "How much of the hair is drawn new. 0.22: separate strands, same hairstyle. 0 = off."}),
            "seed": ("INT", {"default": 1, "min": 0, "max": 2**32 - 1}),
        }}

    RETURN_TYPES = ("IMAGE",)
    FUNCTION = "run"
    CATEGORY = "GhostAI/Krea2 v2"
    DESCRIPTION = "Redraws only the hair as its own close-up. Face, eyes, skin and hair colour stay as they are."

    def run(self, image, model, clip, vae, strength=0.22, seed=1, faces=None, more="", avoid=""):
        if strength <= 0:
            return (image,)
        cond, out = None, image.clone()
        for i in range(image.shape[0]):
            src = _a(image[i:i + 1])
            img = src.copy()
            faces_ = [f for f in (find_faces(src, find_people(src)[0]) if faces is None else faces) if np.ptp(f[:, 1]) >= 48]
            found = [h for h in (hair_mask(src, f) for f in faces_) if h is not None]
            bar = comfy.utils.ProgressBar(max(1, len(found)))
            for n, ((x, y, w, h), mask) in enumerate(found):
                if cond is None:
                    cond = step_prompts(clip, HAIR_PROMPT, more, avoid)
                crop = img[y:y + h, x:x + w]
                ww, wh = _work_size(w, h, 1280, 1792)
                big = cv2.resize(crop, (ww, wh), interpolation=cv2.INTER_LANCZOS4 if ww > w else cv2.INTER_AREA)
                lat = nodes.common_ksampler(model, seed + n, STEPS, cond[2], "euler", "simple", cond[0], cond[1],
                                            {"samples": vae.encode(_t(big))}, denoise=strength)[0]
                red = vae.decode(lat["samples"])
                red = _a((red[:, 0] if red.ndim == 5 else red).clamp(0, 1))
                if red.shape[:2] != big.shape[:2]:
                    red = cv2.resize(red, (ww, wh), interpolation=cv2.INTER_LANCZOS4)
                red = keep_colours(big, red, 0.02 * max(ww, wh))
                red = clean_specks(big, red, cv2.resize(mask[..., 0].astype(np.float32), (ww, wh)))[0]
                red = cv2.resize(red, (w, h), interpolation=cv2.INTER_AREA if ww > w else cv2.INTER_LANCZOS4)
                img[y:y + h, x:x + w] = np.clip(crop * (1 - mask) + red * mask, 0, 1)
                bar.update(1)
            print(f"[GhostAI Krea2] hair detailer: {len(faces_)} face(s), {len(found)} with hair", flush=True)
            if found:
                out[i:i + 1] = _t(img).to(out)
        return (out,)


class GhostAIKrea2V2Size4K:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"image": ("IMAGE",),
                             "long_side": ("INT", {"default": 3840, "min": 1024, "max": 8192, "step": 16,
                                                   "tooltip": "3840 = 4K. A photo that is bigger already stays as it is."})}}

    RETURN_TYPES = ("IMAGE",)
    FUNCTION = "run"
    CATEGORY = "GhostAI/Krea2 v2"
    DESCRIPTION = "Makes sure the photo is at least 4K on its long side."

    def run(self, image, long_side=3840):
        H, W = image.shape[1:3]
        k = long_side / max(H, W)
        if k <= 1:
            return (image,)
        w, h = (max(16, round(v * k / 16) * 16) for v in (W, H))
        return (comfy.utils.common_upscale(image.movedim(-1, 1), w, h, "lanczos", "disabled").movedim(1, -1),)


class GhostAIKrea2V2Spots:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"image": ("IMAGE", {"tooltip": "The upscaled photo."}),
                             "before": ("IMAGE", {"tooltip": "Your photo before the upscale: marks that are in it stay."})}}

    RETURN_TYPES = ("IMAGE",)
    FUNCTION = "run"
    CATEGORY = "GhostAI/Krea2 v2"
    DESCRIPTION = "Takes out the dark spots an upscale puts on skin and the white specks it puts in hair. Moles and freckles that are in the photo stay."

    def run(self, image, before):
        out = image.clone()
        for i in range(image.shape[0]):
            img, src = _a(image[i:i + 1]), _a(before[min(i, before.shape[0] - 1)][None])
            H, W = img.shape[:2]
            ref = np.clip(cv2.resize(src, (W, H), interpolation=cv2.INTER_LANCZOS4), 0, 1)
            img, n = clean_spots(ref, img, _people_mask(src, (W, H)))
            hair, specks = np.zeros((H, W), np.float32), 0
            for f in find_faces(src, find_people(src)[0]):
                found = hair_mask(src, f) if np.ptp(f[:, 1]) >= 48 else None
                if found:
                    (x, y, w, h), m = found
                    kx, ky = W / src.shape[1], H / src.shape[0]
                    x1, y1, x2, y2 = round(x * kx), round(y * ky), min(W, round((x + w) * kx)), min(H, round((y + h) * ky))
                    hair[y1:y2, x1:x2] = np.maximum(hair[y1:y2, x1:x2], cv2.resize(m[..., 0].astype(np.float32), (x2 - x1, y2 - y1)))
            if hair.any():
                img, specks = clean_specks(ref, img, hair)
            print(f"[GhostAI Krea2] taken out: {n} dark spots on skin, {specks} white specks in hair", flush=True)
            out[i:i + 1] = _t(img).to(out)
        return (out,)


NODE_CLASS_MAPPINGS = {"GhostAIKrea2V2Hair": GhostAIKrea2V2Hair, "GhostAIKrea2V2Spots": GhostAIKrea2V2Spots,
                       "GhostAIKrea2V2Size4K": GhostAIKrea2V2Size4K}
NODE_DISPLAY_NAME_MAPPINGS = {"GhostAIKrea2V2Hair": "GhostAI Hair Detailer", "GhostAIKrea2V2Spots": "GhostAI Spot Cleaner",
                              "GhostAIKrea2V2Size4K": "GhostAI 4K Size"}
