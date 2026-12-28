"""Detail redraw of the enlarged photo (2026-12-27): RealESRGAN only makes a photo bigger (cloth goes smooth, prints get drawn
outlines, fine stripes change colour). This step first gives the big photo its own texture and colours back, then redraws it
lightly in overlapping tiles for real detail: clothes, hair, room. Faces and skin are left out on purpose, that is where a
redraw puts moles and pores (the skin detailer does those afterwards)."""
import time

import cv2
import numpy as np

import comfy.model_management
import comfy.utils
import nodes

from .ghostai_krea2v2_hair import hair_mask, keep_colours
from .ghostai_krea2v2_skin import _segment
from .ghostai_krea2v2_up2x import stronger
from .ghostai_krea2v2_upscale import _CACHE, FACE_OVAL, _a, _crop_box, _feather, _poly, _span, _t, find_faces, find_people, her_mask

STEPS = 6
TILE, OVERLAP = 1536, 192


def skin_area(rgb):
    """0..1: faces (whole, with the eyes) and all skin of the main person; zeros when nobody is in the photo."""
    H, W = rgb.shape[:2]
    out = np.zeros((H, W), np.float32)
    faces = find_faces(rgb, find_people(rgb)[0])
    for f in faces:
        (x1, y1), (x2, y2) = f.min(0), f.max(0)
        fw, fh = x2 - x1, y2 - y1
        r = int(max(3, 0.04 * fh))
        k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
        out = np.maximum(out, _feather(cv2.dilate(_poly(f[FACE_OVAL], (H, W)), k), 0.02 * fh))
    if faces:
        hair_mask(rgb, faces[0])   # loads the model _segment uses
    if _CACHE.get("hair") is None:
        return out
    boxes = [_crop_box((f[:, 0].min() + f[:, 0].max()) / 2, (f[:, 1].min() + f[:, 1].max()) / 2, 3.2 * np.ptp(f[:, 0]), 3.0 * np.ptp(f[:, 1]), W, H)
             for f in faces]
    p = her_mask(rgb)
    if p is not None and (p > 0.5).any():
        ys, xs = np.nonzero(p > 0.5)
        boxes.append((int(xs.min()), int(ys.min()), int(xs.max() + 1 - xs.min()), int(ys.max() + 1 - ys.min())))
    for x, y, w, h in boxes:
        m = _segment(rgb[y:y + h, x:x + w])
        if m is not None:
            out[y:y + h, x:x + w] = np.maximum(out[y:y + h, x:x + w], m)
    return out


class GhostAIKrea2V2Redraw:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "image": ("IMAGE", {"tooltip": "The enlarged photo."}),
            "photo": ("IMAGE", {"tooltip": "The same photo before the enlarge: its texture and colours are kept."}),
            "model": ("MODEL",), "positive": ("CONDITIONING",), "vae": ("VAE",),
            "strength": ("FLOAT", {"default": 0.15, "min": 0.0, "max": 0.6, "step": 0.01,
                                   "tooltip": "How much is drawn new. 0.15: more detail, same photo. 0 = off."}),
            "seed": ("INT", {"default": 1, "min": 0, "max": 2**32 - 1}),
        }}

    RETURN_TYPES = ("IMAGE",)
    FUNCTION = "run"
    CATEGORY = "GhostAI/Krea2 v2"
    DESCRIPTION = "Redraws the enlarged photo lightly for real detail in clothes, hair and background. Faces and skin are left alone."

    def run(self, image, photo, model, positive, vae, strength=0.15, seed=1):
        if strength <= 0:
            return (image,)
        t0, out = time.time(), image.clone()
        for i in range(image.shape[0]):
            big, small = _a(image[i:i + 1]), _a(photo[min(i, photo.shape[0] - 1)][None])
            H, W = big.shape[:2]
            plain = small
            if small.shape[:2] != (H, W):
                plain = np.clip(cv2.resize(small, (W, H), interpolation=cv2.INTER_LANCZOS4), 0, 1)
            k = max(1.0, W / small.shape[1])
            base = stronger(plain, keep_colours(plain, big, 3.0 * k), 1.1 * k, 1.35)   # the photo's own texture and colours
            skin = skin_area(small)
            if small.shape[:2] != (H, W):
                skin = np.clip(cv2.resize(skin, (W, H), interpolation=cv2.INTER_LINEAR), 0, 1)
            xs, tw = _span(W, TILE, OVERLAP)
            ys, th = _span(H, TILE, OVERLAP)
            tiles = [(x, y) for y in ys for x in xs if float(skin[y:y + th, x:x + tw].min()) < 0.98]   # all skin: nothing to do
            acc, wsum = np.zeros_like(base), np.zeros((H, W, 1), np.float32)
            ramp = lambda n: np.clip(np.minimum(np.arange(n) + 1, n - np.arange(n)) / (OVERLAP / 2), 0, 1).astype(np.float32)
            wt = (ramp(th)[:, None] * ramp(tw)[None, :])[..., None] + 1e-4
            for n, (x, y) in enumerate(tiles):
                comfy.model_management.throw_exception_if_processing_interrupted()
                crop = base[y:y + th, x:x + tw]
                lat = nodes.common_ksampler(model, (seed + n) % 2**32, STEPS, 1.0, "euler", "simple", positive, positive,
                                            {"samples": vae.encode(_t(crop))}, denoise=strength)[0]
                red = vae.decode(lat["samples"])
                red = _a((red[:, 0] if red.ndim == 5 else red).clamp(0, 1))
                if red.shape[:2] != crop.shape[:2]:
                    red = cv2.resize(red, (tw, th), interpolation=cv2.INTER_LANCZOS4)
                acc[y:y + th, x:x + tw] += red * wt
                wsum[y:y + th, x:x + tw] += wt
                print(f"[GhostAI Krea2] redraw: tile {n + 1} of {len(tiles)}, {time.time() - t0:.0f} s", flush=True)
            red = np.where(wsum > 0, acc / np.maximum(wsum, 1e-6), base).astype(np.float32)
            red = keep_colours(plain, red, 5.0 * k)              # shapes, prints and colours stay the photo's
            red = stronger(base, red, 1.1 * k, 0.9)              # and it never gets smoother than the photo
            m = skin[..., None]
            out[i:i + 1] = _t(np.clip(base * m + red * (1 - m), 0, 1)).to(out)
        return (out,)


NODE_CLASS_MAPPINGS = {"GhostAIKrea2V2Redraw": GhostAIKrea2V2Redraw}
NODE_DISPLAY_NAME_MAPPINGS = {"GhostAIKrea2V2Redraw": "GhostAI Detail Redraw"}
