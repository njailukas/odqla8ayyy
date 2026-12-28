"""The Image Master's Upscale section (2026-12-27): the user's own "2b. Image Upscaler", step by step the same: the eye step of
Impact Pack with their settings, the hair detailer (both on the model linked as "model": Muse + Snapshot LoRA), RealESRGAN 2x
(at least 4K), then the hand detailer (Krea 2) and the skin detailer (Krea 2 with a skin LoRA). Same settings and seeds as 2b, so
the same photo gives the same result. The user: "I built the upscaler to be used in the premium. I need the whole thing"."""
import time

import comfy.model_management
import comfy.utils
import cv2
import nodes
import numpy as np

from .ghostai_krea2v2_hair import GhostAIKrea2V2Hair, GhostAIKrea2V2Size4K, _soft_box, keep_colours
from .ghostai_krea2v2_upscale import EYE_L, EYE_R, _a, _blur, _crop_box, _esrgan, _feather, _load, _poly, _t, _work_size, find_faces, find_people, out_name, step_prompts

LONG = 3840              # at least 4K on the long side
EYES, HAIR, HANDS, SKIN = 0.19, 0.22, 0.30, 0.25  # redraw strength when the panel sends none
STEPS = 6
SEED = 1                 # fixed, as in 2b
# 2b's eye step: Impact Pack's detector and detailer with the user's own settings and words
EYE_WORDS = "sharpen the image, give it a clean Iphone look"
EYE_FIND = dict(threshold=0.35, dilation=10, crop_factor=3, drop_size=10, labels="all")
EYE_DRAW = dict(guide_size=512, guide_size_for=True, max_size=1024, seed=565889291078076, steps=5, sampler_name="euler", scheduler="simple",
                feather=5, noise_mask=True, force_inpaint=True, wildcard="", cycle=1, inpaint_model=True, noise_mask_feather=20,
                tiled_encode=False, tiled_decode=False)
EYE_MIN = 26             # px from corner to corner of both eyes: smaller (far away) eyes stay as they are
EYE_PROMPT = ("close-up of a person's eyes in a real, unretouched phone photo: a detailed iris with fine radial texture, "
              "clear whites, separate natural eyelashes, sharp focus")


def stronger(a, b, sigma, lean=1.0):
    """Per spot whichever of a, b has more fine detail (finer than sigma px); everything coarser comes from b. lean > 1: a wins more."""
    ga, gb = cv2.GaussianBlur(a, (0, 0), sigma), cv2.GaussianBlur(b, (0, 0), sigma)
    ha, hb = a - ga, b - gb
    ea, eb = (cv2.GaussianBlur(np.abs(h).mean(2), (0, 0), sigma * 1.5) for h in (ha * lean, hb))
    w = np.clip((ea - eb) / (ea + eb + 1e-4) * 3 + 0.5, 0, 1)[..., None]
    return np.clip(gb + w * ha + (1 - w) * hb, 0, 1)


def own_eyes(t, model, clip, vae, strength, more="", avoid=""):
    """2b's eye step. Without Impact Pack (or its eye finder file) the built-in eye pass takes over. Returns (image, how many)."""
    M = nodes.NODE_CLASS_MAPPINGS
    node = lambda name, **kw: getattr(M[name](), M[name].FUNCTION)(**kw)
    try:
        finder = node("UltralyticsDetectorProvider", model_name="bbox/Eyes.pt")[0]
        M["BboxDetectorSEGS"], M["DetailerForEach"]
    except Exception as e:
        print(f"[GhostAI Krea2] upscale: Impact Pack or bbox/Eyes.pt not found ({e}): using the built-in eye pass", flush=True)
        src = _a(t)
        img, n = detail_eyes(src, find_faces(src, find_people(src)[0]), model, clip, vae, strength, SEED, more, avoid)
        return _t(img), n
    segs = node("BboxDetectorSEGS", bbox_detector=finder, image=t, **EYE_FIND)[0]
    if not segs[1]:
        return t, 0
    pos, neg, cfg = step_prompts(clip, EYE_WORDS, more, avoid)
    return node("DetailerForEach", image=t, segs=segs, model=model, clip=clip, vae=vae, positive=pos, negative=neg, cfg=cfg, denoise=strength, **EYE_DRAW)[0], len(segs[1])


def detail_eyes(img, faces, model, clip, vae, strength, seed, more="", avoid=""):
    """Both eyes of every face redrawn as one close-up, so they stay a pair. Returns (image, how many)."""
    H, W = img.shape[:2]
    img, cond, n = img.copy(), None, 0
    for f in faces:
        e = np.concatenate([f[EYE_L], f[EYE_R]])
        (x1, y1), (x2, y2) = e.min(0), e.max(0)
        span = float(max(x2 - x1, 1.0))
        if span < EYE_MIN:
            continue
        x, y, w, h = _crop_box((x1 + x2) / 2, (y1 + y2) / 2, 1.5 * span, max(0.85 * span, 1.6 * (y2 - y1)), W, H)
        if cond is None:
            cond = step_prompts(clip, EYE_PROMPT, more, avoid)
        comfy.model_management.throw_exception_if_processing_interrupted()
        crop = img[y:y + h, x:x + w]
        ww, wh = _work_size(w, h, 1344, 1536)
        big = np.clip(cv2.resize(crop, (ww, wh), interpolation=cv2.INTER_LANCZOS4 if ww > w else cv2.INTER_AREA), 0, 1)
        lat = nodes.common_ksampler(model, seed + n, STEPS, cond[2], "euler", "simple", cond[0], cond[1], {"samples": vae.encode(_t(big))}, denoise=strength)[0]
        red = vae.decode(lat["samples"])
        red = _a((red[:, 0] if red.ndim == 5 else red).clamp(0, 1))
        if red.shape[:2] != big.shape[:2]:
            red = cv2.resize(red, (ww, wh), interpolation=cv2.INTER_LANCZOS4)
        red = keep_colours(big, red, 0.010 * ww)
        # her eye colour is the photo's own: only light and dark (lashes, iris lines) come from the redraw
        a, b = cv2.cvtColor(red.astype(np.float32), cv2.COLOR_RGB2YCrCb), cv2.cvtColor(big.astype(np.float32), cv2.COLOR_RGB2YCrCb)
        red = np.clip(cv2.cvtColor(np.dstack([a[..., :1], _blur(b[..., 1:], 1.2)]), cv2.COLOR_YCrCb2RGB), 0, 1)
        red = stronger(big, red, 0.004 * ww)
        y0 = big.mean(2)
        glint = _feather(np.clip((y0 - _blur(y0, 0.02 * ww)) / 0.12 - 0.5, 0, 1), 1.0)[..., None]   # her catchlights: the photo's own
        red = red * (1 - glint) + np.maximum(red, big) * glint
        red = cv2.resize(red, (w, h), interpolation=cv2.INTER_AREA if ww > w else cv2.INTER_LANCZOS4)
        m = np.zeros((h, w), np.float32)
        for idx in (EYE_L, EYE_R):   # the eye with its lashes and lids, not the skin around it
            p = f[idx] - np.array([x, y], np.float32)
            c, ew = p.mean(0), float(np.ptp(p[:, 0]))
            r = np.array([0.72 * ew, max(0.42 * ew, 0.95 * float(np.ptp(p[:, 1])))])
            t = np.linspace(0, 2 * np.pi, 40, endpoint=False)
            m = np.maximum(m, _poly((c + np.stack([np.cos(t), np.sin(t)], 1) * r).astype(np.float32), (h, w)))
        m = _feather(m, max(1.0, 0.03 * span))[..., None] * _soft_box(w, h, 0.05 * min(w, h))
        img[y:y + h, x:x + w] = np.clip(crop * (1 - m) + red * m, 0, 1)
        n += 1
    return img, n


class GhostAIKrea2V2Upscale:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "image": ("STRING", {"default": "", "tooltip": "The photo to upscale, e.g. 'imagemaster_famegrid/M1ra_1.png [output]'. "
                                 "The gallery's Upscale button fills it in."}),
            "eyes": ("BOOLEAN", {"default": True, "tooltip": "Eye detailer: sharper eyes and lashes."}),
            "hair": ("BOOLEAN", {"default": True, "tooltip": "Hair detailer: separate strands. Hairstyle and colour stay."}),
            "take": ("INT", {"default": 1, "min": 0, "max": 2**50, "tooltip": "The panel changes it on every Upscale so ComfyUI runs it again; the result does not depend on it."}),
            "skin": ("BOOLEAN", {"default": True, "tooltip": "Skin detailer: real skin texture on face and body, after the enlarge."}),
            "hands": ("BOOLEAN", {"default": True, "tooltip": "Hand detailer: natural finger edges, knuckles and nails. Pose and colours stay."}),
            "eyes_strength": ("FLOAT", {"default": EYES, "min": 0.05, "max": 0.6, "step": 0.01}),
            "hair_strength": ("FLOAT", {"default": HAIR, "min": 0.05, "max": 0.6, "step": 0.01}),
            "hands_strength": ("FLOAT", {"default": HANDS, "min": 0.05, "max": 0.7, "step": 0.01}),
            "skin_strength": ("FLOAT", {"default": SKIN, "min": 0.05, "max": 0.6, "step": 0.01}),
            "positive": ("STRING", {"default": "", "tooltip": "Optional: what you want more of. Added to the prompt of every detailer that is on."}),
            "negative": ("STRING", {"default": "", "tooltip": "Optional: what you don't want. The detailers take about twice as long with it."}),
        }, "optional": {
            "model": ("MODEL", {"tooltip": "The model for eyes and hair: Muse with the Snapshot LoRA."}), "clip": ("CLIP",), "vae": ("VAE",),
            "skin_model": ("MODEL", {"tooltip": "Krea 2 with the skin LoRA."}),
            "hand_model": ("MODEL", {"tooltip": "Krea 2 without her LoRA."}),
        }}

    RETURN_TYPES = ("IMAGE", "IMAGE", "STRING")
    RETURN_NAMES = ("image", "before", "name")
    FUNCTION = "run"
    CATEGORY = "GhostAI/Krea2 v2"
    DESCRIPTION = "Eyes and hair each get their own close-up pass, then the photo is made 2x larger (at least 4K), and hands and skin are redrawn at full size."

    def run(self, image, eyes=True, hair=True, take=1, skin=True, hands=True, eyes_strength=EYES, hair_strength=HAIR, hands_strength=HANDS,
            skin_strength=SKIN, positive="", negative="", model=None, clip=None, vae=None, skin_model=None, hand_model=None):
        if not (image or "").strip():   # nothing picked: skip quietly (the result node waits), never stop a render
            try:
                from comfy_execution.graph import ExecutionBlocker
                return (ExecutionBlocker(None),) * 3
            except ImportError:
                raise ValueError("GhostAI Upscaler: press Upscale in the gallery (or drop a photo in) first.")
        if (eyes or hair) and None in (model, clip, vae):
            raise ValueError("GhostAI Upscaler: link the model, text encoder and VAE, or switch the eye and hair detailer off.")
        if skin and None in (skin_model, clip, vae):   # a workflow from before the skin detailer
            print("[GhostAI Krea2] upscale: no skin model linked, the skin stays as it is", flush=True)
            skin = False
        if hands and None in (hand_model, clip, vae):   # a workflow from before the hand detailer
            print("[GhostAI Krea2] upscale: no hand model linked, the hands stay as they are", flush=True)
            hands = False
        t0, src, n = time.time(), _load(image), 0
        t = _t(src)
        bar = comfy.utils.ProgressBar(4)
        if eyes:
            t, n = own_eyes(t, model, clip, vae, eyes_strength, positive, negative)
        bar = comfy.utils.ProgressBar(4)   # every step has its own bar
        bar.update_absolute(1)
        if hair:
            t = GhostAIKrea2V2Hair().run(t, model, clip, vae, hair_strength, SEED, None, positive, negative)[0]
        bar = comfy.utils.ProgressBar(4)
        bar.update_absolute(2)
        t = GhostAIKrea2V2Size4K().run(_esrgan(t), LONG)[0]   # a small photo still comes out as 4K
        bar = comfy.utils.ProgressBar(4)
        bar.update_absolute(3)
        if hands:
            from .ghostai_krea2v2_hands import HAND_PROMPT, GhostAIKrea2V2Hands
            t = GhostAIKrea2V2Hands().run(t, hand_model, clip, vae, hands_strength, SEED, HAND_PROMPT, positive, negative)[0]
        if skin:
            from .ghostai_krea2v2_skin import SKIN_PROMPT, GhostAIKrea2V2Skin   # here: that file uses stronger() from this one
            t = GhostAIKrea2V2Skin().run(t, skin_model, clip, vae, skin_strength, SEED, True, SKIN_PROMPT, positive, negative)[0]
        bar = comfy.utils.ProgressBar(4)   # hands and skin have their own bars
        bar.update_absolute(4)
        print(f"[GhostAI Krea2] upscale {image}: {n} eye area(s), {src.shape[1]}x{src.shape[0]} -> {t.shape[2]}x{t.shape[1]}, {time.time() - t0:.0f} s", flush=True)
        return (t.cpu(), _t(src), out_name(image))


NODE_CLASS_MAPPINGS = {"GhostAIKrea2V2Upscale": GhostAIKrea2V2Upscale}
NODE_DISPLAY_NAME_MAPPINGS = {"GhostAIKrea2V2Upscale": "GhostAI Krea2 v2 Upscaler"}
