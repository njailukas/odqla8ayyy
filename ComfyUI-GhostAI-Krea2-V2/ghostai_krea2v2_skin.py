"""Skin detailer (2026-12-27): redraws only the skin, a close-up for the face and one for the rest of the body, with whatever
skin LoRA is on the model. Eyes, brows, lips, hair, clothes and background stay the photo's own pixels, and so do all colours
and shapes: only the fine texture is new. Dark spots the redraw adds are taken out again; moles that are in the photo stay."""
import cv2
import numpy as np

import comfy.model_management
import comfy.utils
import nodes

from .ghostai_krea2v2_hair import _dots, _fit_edges, _soft_box, clean_spots, hair_mask, keep_colours
from .ghostai_krea2v2_upscale import (_CACHE, BROW_L, BROW_R, EYE_L, EYE_R, FACE_OVAL, _a, _blur, _crop_box, _eye_masks, _feather, _mpimg, _poly, _t,
                                    _work_size, find_faces, find_people, her_mask, step_prompts)
from .ghostai_krea2v2_up2x import stronger

STEPS = 6
SPOT = 15.0      # new dark spots stronger than this are taken out; finer pores may stay
MOLE = 12.0      # a mole = this much darker than the skin around it (0..255)
FACE_MIN = 48   # px, face height: smaller faces stay as they are
LIPS = [61, 185, 40, 39, 37, 0, 267, 269, 270, 409, 291, 375, 321, 405, 314, 17, 84, 181, 91, 146]
SKIN_PROMPT = ("inline-skin-lora, detailed skin texture, unretouched close-up photo of a person's skin, visible fine pores, "
               "natural micro-texture, soft peach fuzz, no beauty filter")   # the first two are the Inline skin LoRA's trigger words


def _segment(rgb):
    """0..1 skin of the body and the face in this crop (the hair detailer's model: class 2 body skin, 3 face skin)."""
    try:
        cm = _CACHE["hair"].segment(_mpimg(np.ascontiguousarray(rgb))).confidence_masks
        m = [np.asarray(cm[i].numpy_view(), np.float32) for i in (2, 3)]
    except Exception as e:
        print(f"[GhostAI Krea2] skin not found ({e})")
        return None
    m = sum(x[..., 0] if x.ndim == 3 else x for x in m)
    h, w = rgb.shape[:2]
    m = cv2.resize(np.clip(m, 0, 1), (w, h), interpolation=cv2.INTER_LINEAR)
    m = _fit_edges(m, rgb, max(4, int(0.008 * max(h, w))))
    return np.clip((m - 0.35) / 0.4, 0, 1)


def keep_moles(ref, red):
    """Her own moles: a dark mark that is in the photo and got lost in the redraw comes back as the photo's own pixels."""
    k = max(9, int(round(0.018 * max(ref.shape[:2])))) | 1
    w = np.array([0.299, 0.587, 0.114], np.float32)
    a, b = (_dots(_blur((i * w).sum(2) * 255, 1.0), k) for i in (ref, red))
    m = ((a > MOLE) & (a > 1.4 * b)).astype(np.uint8)
    m = cv2.dilate(m, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k // 2 | 1, k // 2 | 1))).astype(np.float32)
    m = np.clip(_blur(m, 0.15 * k) * 1.3, 0, 1)[..., None]
    return ref * m + red * (1 - m)


def _redraw(crop, model, cond, vae, strength, seed, lo, hi):
    h, w = crop.shape[:2]
    ww, wh = _work_size(w, h, lo, hi)
    big = np.clip(cv2.resize(crop, (ww, wh), interpolation=cv2.INTER_LANCZOS4 if ww > w else cv2.INTER_AREA), 0, 1)
    lat = nodes.common_ksampler(model, seed, STEPS, cond[2], "euler", "simple", cond[0], cond[1], {"samples": vae.encode(_t(big))}, denoise=strength)[0]
    red = vae.decode(lat["samples"])
    red = _a((red[:, 0] if red.ndim == 5 else red).clamp(0, 1))
    if red.shape[:2] != big.shape[:2]:
        red = cv2.resize(red, (ww, wh), interpolation=cv2.INTER_LANCZOS4)
    red = keep_colours(big, red, 0.008 * max(ww, wh))
    red, n = clean_spots(big, red, limit=SPOT)
    red = keep_moles(big, red)
    red = stronger(big, red, 0.0016 * max(ww, wh))   # never smoother than the photo: where it has more texture, it stays
    return cv2.resize(red.astype(np.float32), (w, h), interpolation=cv2.INTER_AREA if ww > w else cv2.INTER_LANCZOS4), n


class GhostAIKrea2V2Skin:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "image": ("IMAGE",), "model": ("MODEL", {"tooltip": "Krea 2 with the skin LoRA on it."}), "clip": ("CLIP",), "vae": ("VAE",),
            "strength": ("FLOAT", {"default": 0.25, "min": 0.0, "max": 0.6, "step": 0.01, "tooltip": "How much of the skin is drawn new. 0 = off."}),
            "seed": ("INT", {"default": 1, "min": 0, "max": 2**32 - 1}),
            "body": ("BOOLEAN", {"default": True, "tooltip": "Also neck, arms and hands. Off = only the face (faster)."}),
            "prompt": ("STRING", {"default": SKIN_PROMPT, "multiline": True, "tooltip": "Start with the skin LoRA's trigger words, if it has any."}),
        }}

    RETURN_TYPES = ("IMAGE",)
    FUNCTION = "run"
    CATEGORY = "GhostAI/Krea2 v2"
    DESCRIPTION = "Redraws only the skin, for real skin texture. Eyes, lips, hair, clothes and background stay as they are."

    def run(self, image, model, clip, vae, strength=0.25, seed=1, body=True, prompt=SKIN_PROMPT, more="", avoid=""):
        if strength <= 0:
            return (image,)
        cond, out = None, image.clone()
        for i in range(image.shape[0]):
            src = _a(image[i:i + 1])
            img, (H, W), spots, jobs = src.copy(), src.shape[:2], 0, []
            faces = [f for f in find_faces(src, find_people(src)[0]) if np.ptp(f[:, 1]) >= FACE_MIN]
            if not faces:
                continue
            hair_mask(src, faces[0])   # loads the model
            if _CACHE.get("hair") is None:
                continue
            keep = np.zeros((H, W), np.float32)   # eyes, brows and lips
            facem = np.zeros((H, W), np.float32)  # already done as a face
            for f in faces:
                (x1, y1), (x2, y2) = f.min(0), f.max(0)
                fw, fh = x2 - x1, y2 - y1
                ew = float(np.ptp(f[EYE_L][:, 0]) + np.ptp(f[EYE_R][:, 0])) / 2
                keep = np.maximum(keep, _eye_masks(f, (H, W), ew)[1])
                for idx in (LIPS, BROW_L, BROW_R):
                    p = f[idx]
                    keep = np.maximum(keep, _feather(_poly(cv2.convexHull(p.astype(np.float32))[:, 0], (H, W)), max(1.0, 0.012 * fh)))
                x, y, w, h = _crop_box((x1 + x2) / 2, (y1 + y2) / 2, 3.2 * fw, 3.0 * fh, W, H)
                seg = _segment(src[y:y + h, x:x + w])
                if seg is None:
                    continue
                s = np.zeros((H, W), np.float32)
                s[y:y + h, x:x + w] = seg
                r = int(max(3, 0.05 * fh))
                oval = _feather(cv2.dilate(_poly(f[FACE_OVAL], (H, W)), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))), 0.03 * fh)
                facem = np.maximum(facem, oval)
                jobs.append((_crop_box((x1 + x2) / 2, (y1 + y2) / 2, 1.5 * fw, 1.45 * fh, W, H), oval * s, 1280, 2048))
            if body:
                p = her_mask(src)
                if p is not None:
                    ys, xs = np.nonzero(p > 0.5)
                    x, y, x2, y2 = xs.min(), ys.min(), xs.max() + 1, ys.max() + 1
                    seg = _segment(src[y:y2, x:x2])
                    if seg is not None:
                        s = np.zeros((H, W), np.float32)
                        s[y:y2, x:x2] = seg
                        s *= p * (1 - facem)
                        ys, xs = np.nonzero(s > 0.4)
                        if len(xs) > 0.004 * H * W:
                            a, b, c, d = max(0, xs.min() - 24), max(0, ys.min() - 24), min(W, xs.max() + 24), min(H, ys.max() + 24)
                            jobs.append(((int(a), int(b), int(c - a), int(d - b)), s, 1280, 2304))
            bar = comfy.utils.ProgressBar(max(1, len(jobs)))
            for n, ((x, y, w, h), m, lo, hi) in enumerate(jobs):
                comfy.model_management.throw_exception_if_processing_interrupted()
                if cond is None:
                    cond = step_prompts(clip, prompt, more, avoid)
                crop = src[y:y + h, x:x + w]
                red, k = _redraw(crop, model, cond, vae, strength, seed + n, lo, hi)
                spots += k
                mm = (m * (1 - keep))[y:y + h, x:x + w][..., None] * _soft_box(w, h, 0.03 * min(w, h))
                img[y:y + h, x:x + w] = np.clip(img[y:y + h, x:x + w] * (1 - mm) + red * mm, 0, 1)
                bar.update(1)
            print(f"[GhostAI Krea2] skin detailer: {len(faces)} face(s), {len(jobs)} close-up(s), {spots} new spots taken out", flush=True)
            if jobs:
                out[i:i + 1] = _t(img).to(out)
        return (out,)


NODE_CLASS_MAPPINGS = {"GhostAIKrea2V2Skin": GhostAIKrea2V2Skin}
NODE_DISPLAY_NAME_MAPPINGS = {"GhostAIKrea2V2Skin": "GhostAI Skin Detailer"}
