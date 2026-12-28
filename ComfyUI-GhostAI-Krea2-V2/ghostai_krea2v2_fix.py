"""GhostAI Krea2 v2 Fix: change one thing in a finished photo (a mug, a sign's text, a logo...) with Qwen Image Edit 2511
(Lightning, 4 steps, Apache-2.0) and keep everything else as it was.

Qwen Edit redraws the whole picture, and its faces and skin are softer than Krea 2's. So only what really changed is
pasted back into the original: the edit is compared with the photo, small differences (Qwen's colour drift, softer
skin) are ignored, and her head (face and hair) is kept as it was unless the request is about it. A box drawn on the photo
limits the fix to that area, and that area is then edited as a close-up (more detail for small things like text)."""

import math
import os
import re

import cv2
import numpy as np
import torch

import comfy.model_management
import comfy.model_sampling
import comfy.utils
import folder_paths
import node_helpers
import nodes

from .ghostai_krea2v2_upscale import _load, out_name, _mp, _faces_lm, _t

WORK_PX = int(1024 * 1024 * 1.25)   # Qwen Edit's working size (it is trained around 1 MP)
STEPS, SHIFT = 4, 3.1                # the Lightning 4-step model, AuraFlow shift as in ComfyUI's 2511 template
KEEP = " Keep everything else in the photo exactly the same."
FACE_WORDS = re.compile(r"\b(face|faces|smile|smiling|eyes?|eyelashes|lashes|mouth|lips?|lipstick|teeth|nose|expression|"
                        r"make-?up|freckles?|eyebrows?|brows?|cheeks?|chin|glasses|sunglasses|look(?:ing)? at|head|hair|hairstyle|"
                        r"fringe|bangs|ponytail|braids?|hat|cap|beanie|hood|headband|earrings?|ears?|headphones|earbuds)\b", re.I)


def _out(r):
    return r[0] if isinstance(r, (tuple, list)) else r.result[0]


def _encode(clip, text, image):
    """The 2511 instruction with the photo as Picture 1 (vision tokens only; the reference latent is added after)."""
    from comfy_extras.nodes_qwen import TextEncodeQwenImageEditPlus as T
    fn = getattr(T, "execute", None)
    r = fn(clip=clip, prompt=text, vae=None, image1=image) if fn else T().encode(clip=clip, prompt=text, vae=None, image1=image)
    return _out(r)


def _shifted(model):
    """ModelSamplingAuraFlow(shift 3.1), done here so it works on every ComfyUI version."""
    m = model.clone()

    class MS(comfy.model_sampling.ModelSamplingDiscreteFlow, comfy.model_sampling.CONST):
        pass

    ms = MS(model.model.model_config)
    ms.set_parameters(shift=SHIFT, multiplier=1.0)
    m.add_object_patch("model_sampling", ms)
    return m


def _size(w, h, total=WORK_PX):
    k = min(1.0, math.sqrt(total / float(w * h)))
    return max(256, int(round(w * k / 16)) * 16), max(256, int(round(h * k / 16)) * 16)


def qwen_edit(model, clip, vae, rgb, text, seed):
    """rgb HxWx3 0..1 -> the edited picture at Qwen's working size (and that size's copy of the input)."""
    w, h = _size(rgb.shape[1], rgb.shape[0])
    work = cv2.resize(rgb, (w, h), interpolation=cv2.INTER_AREA)
    img = _t(work)
    pos = _encode(clip, text, img)
    ref = vae.encode(img[:, :, :, :3])
    pos = node_helpers.conditioning_set_values(pos, {"reference_latents": [ref]}, append=True)
    pos = node_helpers.conditioning_set_values(pos, {"reference_latents_method": "index_timestep_zero"})
    neg = [[torch.zeros_like(c[0]), dict(c[1])] for c in pos]   # CFG 1: never used, the sampler needs one
    latent = {"samples": torch.zeros([1, 16, h // 8, w // 8], device=comfy.model_management.intermediate_device())}
    s = nodes.common_ksampler(_shifted(model), seed, STEPS, 1.0, "euler", "simple", pos, neg, latent, denoise=1.0)[0]
    out = vae.decode(s["samples"])
    if out.ndim == 5:
        out = out[:, 0]
    return out[0, :, :, :3].clamp(0, 1).cpu().numpy().astype(np.float32), work


def _k(px):
    px = max(3, int(px) | 1)
    return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (px, px))


def _fill_holes(m, most):
    """Fills the enclosed gaps of a 0/1 mask smaller than `most` px (e.g. the dark inside of a logo's letters):
    left out, the soft edge around them lets a trace of the old thing back in."""
    n, lab, st, _ = cv2.connectedComponentsWithStats((m == 0).astype(np.uint8), 4)
    h, w = m.shape
    x, y, bw, bh, a = (st[:, i] for i in range(5))
    fill = (a < most) & (x > 0) & (y > 0) & (x + bw < w) & (y + bh < h)
    fill[0] = False
    m[fill[lab]] = 1
    return m


def changed(work, edit, thresh=0.085):
    """0..1 mask of what the edit really changed (work size). Qwen's overall colour drift is taken out first, then
    small differences are ignored, the gaps inside a changed thing are filled, and the edge is feathered OUTWARD
    only: every changed pixel gets all of the edit (a soft edge reaching into it let a faint ghost of a white logo
    show on a black shirt, 2026-12-23 test)."""
    drift = np.median((edit - work).reshape(-1, 3), axis=0)
    edit = np.clip(edit - drift, 0, 1)
    d = np.linalg.norm(cv2.GaussianBlur(edit, (0, 0), 1.6) - cv2.GaussianBlur(work, (0, 0), 1.6), axis=-1)
    m = (d > thresh).astype(np.uint8)
    s = min(work.shape[:2])
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, _k(s * 0.006))
    n, lab, st, _ = cv2.connectedComponentsWithStats(m, 8)
    small = st[:, cv2.CC_STAT_AREA] < m.size * 0.00012   # specks only: a small ® or a letter still counts
    small[0] = False
    m[small[lab]] = 0
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, _k(s * 0.03))
    m = _fill_holes(m, m.size * 0.03)
    sig = s * 0.006
    m = cv2.dilate(m, _k(2 * (3 * sig + s * 0.004))).astype(np.float32)   # grown by 3 x the feather, so 1.0 inside
    return np.clip(cv2.GaussianBlur(m, (0, 0), sig), 0, 1), edit


def head_mask(rgb):
    """0..1 masks of her head (the biggest face and the hair around it) and of her face alone, from the face landmarks,
    and the face centre; Nones if no face. Qwen redraws her head a little softer even when asked to change something else (2026-12-23 test: a mug
    fix softened her hair line and face edges), so it is kept as it was."""
    det = _mp("faces10")
    lms = _faces_lm(rgb, det) if det is not None else []
    if not lms:
        return None, None, None
    lm = max(lms, key=lambda p: float(np.ptp(p[:, 1])))
    fw, fh = float(np.ptp(lm[:, 0])), float(np.ptp(lm[:, 1]))
    cx, cy = float(lm[:, 0].mean()), float(lm[:, 1].mean())
    m = np.zeros(rgb.shape[:2], np.float32)
    cv2.ellipse(m, (int(cx), int(cy - 0.2 * fh)), (int(0.75 * fw), int(0.8 * fh)), 0, 0, 360, 1.0, -1)
    face = np.zeros(rgb.shape[:2], np.uint8)
    cv2.fillConvexPoly(face, cv2.convexHull(lm.astype(np.int32)), 1)
    face = cv2.erode(face, _k(fh * 0.1)).astype(np.float32)
    blur = lambda a: np.clip(cv2.GaussianBlur(a, (0, 0), fh * 0.05 + 1), 0, 1)
    return blur(m), blur(face), (cx, cy)


def _box(area, W, H):
    """'x0,y0,x1,y1' (0..1, from the panel) -> pixel box, or None."""
    try:
        x0, y0, x1, y1 = [float(v) for v in (area or "").split(",")]
    except ValueError:
        return None
    x0, x1 = sorted((max(0.0, min(1.0, x0)), max(0.0, min(1.0, x1))))
    y0, y1 = sorted((max(0.0, min(1.0, y0)), max(0.0, min(1.0, y1))))
    if (x1 - x0) * W < 16 or (y1 - y0) * H < 16:
        return None
    return int(x0 * W), int(y0 * H), int(math.ceil(x1 * W)), int(math.ceil(y1 * H))


def fix(model, clip, vae, src, text, area="", seed=1):
    """The fixed photo (same size as src) and a short note of what happened."""
    H, W = src.shape[:2]
    prompt = text.strip().rstrip(".") + "." + KEEP
    box = _box(area, W, H)
    if box:   # a close-up of the marked area (with room around it, so Qwen sees what it is)
        bx0, by0, bx1, by1 = box
        bw, bh = bx1 - bx0, by1 - by0
        least = min(W, H) * 0.35
        cw, ch = min(W, int(max(bw * 1.8, least))), min(H, int(max(bh * 1.8, least)))
        cx0 = int(min(max(0, (bx0 + bx1) / 2 - cw / 2), W - cw))
        cy0 = int(min(max(0, (by0 + by1) / 2 - ch / 2), H - ch))
        crop = (cx0, cy0, cx0 + cw, cy0 + ch)
    else:
        crop = (0, 0, W, H)
    X0, Y0, X1, Y1 = crop
    part = src[Y0:Y1, X0:X1]
    edit, work = qwen_edit(model, clip, vae, part, prompt, seed)
    m, edit = changed(work, edit)
    wh, ww = work.shape[:2]
    if box:   # only inside the box (feathered); if Qwen's change there was faint, the whole box
        bm = np.zeros((wh, ww), np.float32)
        kx, ky = ww / (X1 - X0), wh / (Y1 - Y0)
        bm[int((box[1] - Y0) * ky):int((box[3] - Y0) * ky), int((box[0] - X0) * kx):int((box[2] - X0) * kx)] = 1
        bm = cv2.GaussianBlur(bm, (0, 0), min(ww, wh) * 0.01 + 1)
        inside = m * bm
        m = inside if inside.sum() > 0.03 * bm.sum() else bm
    head, face, fc = (None, None, None) if FACE_WORDS.search(text) else head_mask(work)
    if head is not None and not (box and bm[int(fc[1]), int(fc[0])] > 0.5):
        # her head stays as it was (unless the request is about her face or hair, or the box is on her face); with a
        # box elsewhere only her face itself: the box says where to change, even close to her hair
        m = m * (1 - (face if box else head))
    cover = float(m.mean())
    whole = not box and cover > 0.6
    if whole:   # a change to the whole photo ("make it night"): take all of it
        m = np.ones_like(m)
    if cover < 0.0004:
        return None, "No visible change. Say it another way (e.g. 'remove the white mug from the table'), or draw a box around it."
    big = cv2.resize(edit, (X1 - X0, Y1 - Y0), interpolation=cv2.INTER_CUBIC)
    mb = cv2.resize(m, (X1 - X0, Y1 - Y0), interpolation=cv2.INTER_LINEAR)[..., None]
    out = src.copy()
    out[Y0:Y1, X0:X1] = np.clip(part * (1 - mb) + big * mb, 0, 1)
    share = mb.sum() / float(W * H) * 100
    note = "The whole photo changed (a change to all of it)." if whole else f"Changed {share:.1f}% of the photo; the rest is your original."
    return out, note


def _ref(ref):
    m = re.match(r"^(.*?)(?:\s*\[(input|output|temp)\])?$", ref or "")
    path, typ = m.group(1).strip(), m.group(2) or "input"
    sub, fn = os.path.split(path)
    return {"filename": fn, "subfolder": sub, "type": typ}


def save_fixed(img, ref, info=None):
    """'<photo>_fix.png' (then _fix_2...) next to the photo when it is in the output folder, else in output/fixed.
    Without info: pixels only, no metadata."""
    from PIL import Image
    r = _ref(ref)
    sub = r["subfolder"] if r["type"] == "output" else "fixed"
    sub = re.sub(r"[^A-Za-z0-9_\-/]", "", sub).strip("/") or "fixed"
    full = os.path.join(folder_paths.get_output_directory(), sub)
    os.makedirs(full, exist_ok=True)
    base = re.sub(r"_fix(_\d+)?$", "", out_name(ref)) + "_fix"
    fn, n = f"{base}.png", 2
    while os.path.exists(os.path.join(full, fn)):
        fn, n = f"{base}_{n}.png", n + 1
    Image.fromarray((np.clip(img, 0, 1) * 255 + 0.5).astype(np.uint8)).save(os.path.join(full, fn), pnginfo=info, compress_level=4)
    return {"filename": fn, "subfolder": sub, "type": "output"}


class GhostAIKrea2V2Fix:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "model": ("MODEL", {"tooltip": "Qwen Image Edit 2511 (Lightning 4 steps)."}),
            "clip": ("CLIP", {"tooltip": "Qwen 2.5 VL 7B (type qwen_image)."}),
            "vae": ("VAE", {"tooltip": "Qwen Image VAE."}),
            "image": ("STRING", {"default": "", "tooltip": "The photo to fix, e.g. 'imagemaster_famegrid/M1ra_3.png [output]'. "
                                 "The gallery's 'Fix this' button fills it in."}),
            "instruction": ("STRING", {"default": "", "multiline": True, "tooltip": "What to change, e.g. 'remove the mug from the table'."}),
            "area": ("STRING", {"default": "", "tooltip": "Optional box 'x0,y0,x1,y1' (0..1): only fix inside it. The panel draws it."}),
            "take": ("INT", {"default": 1, "min": 0, "max": 2**50, "tooltip": "The panel sets a new one on every Fix."}),
        }, "optional": {
            "remove_metadata": ("BOOLEAN", {"default": True, "tooltip": "On: a plain PNG, nothing inside but the picture. Off: the prompt and the workflow are saved inside the photo."}),
        }, "hidden": {"prompt": "PROMPT", "extra_pnginfo": "EXTRA_PNGINFO"}}

    RETURN_TYPES = ("IMAGE",)
    FUNCTION = "run"
    OUTPUT_NODE = True
    CATEGORY = "GhostAI/Krea2 v2"
    DESCRIPTION = "Fix one thing in a photo (remove a mug, change a sign's text, take off a logo) and keep the rest."

    def run(self, model, clip, vae, image, instruction, area="", take=1, remove_metadata=True, prompt=None, extra_pnginfo=None):
        if not (image or "").strip() or not (instruction or "").strip():
            try:   # nothing to do: skip quietly, never stop a render
                from comfy_execution.graph import ExecutionBlocker
                return {"ui": {"g2x_info": ["Pick a photo and say what to fix."]}, "result": (ExecutionBlocker(None),)}
            except ImportError:
                raise ValueError("GhostAI Fix: press 'Fix this' on a photo in the gallery and say what to change.")
        src = _load(image)
        out, note = fix(model, clip, vae, src, instruction, area, int(take) % 2**31)
        print(f"[GhostAI Krea2] fix {image}: '{instruction.strip()}' area={area or '-'}: {note}")
        if out is None:
            return {"ui": {"g2x_info": [note], "g2x_before": [_ref(image)]}, "result": (_t(src),)}
        from .ghostai_krea2v2_gallery import png_info
        saved = save_fixed(out, image, None if remove_metadata else png_info(prompt, extra_pnginfo))
        return {"ui": {"g2x_after": [saved], "g2x_before": [_ref(image)], "g2x_size": [f"{src.shape[1]}x{src.shape[0]}"],
                       "g2x_info": [note]}, "result": (_t(out),)}


NODE_CLASS_MAPPINGS = {"GhostAIKrea2V2Fix": GhostAIKrea2V2Fix}
NODE_DISPLAY_NAME_MAPPINGS = {"GhostAIKrea2V2Fix": "GhostAI Krea2 v2 Fix (Qwen Edit)"}
