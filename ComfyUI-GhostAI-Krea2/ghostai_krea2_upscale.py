"""GhostAI Krea2 Upscaler: makes a finished photo bigger (2x, 1.5x or 1x) and sharper, with an eye and a hand detailer.

Rebuilt from the GhostAI Realism Upscaler (2026-12-08) for the Krea2 Image Master: it renders with the workflow's own
Krea 2 model (Krea 2 Turbo since 2026-12-21, earlier Krea2 Realism Fusion) instead of Muse + Realistic Snapshot, and
finds faces and hands with MediaPipe only (no YOLO model):
  1. Overall: RealESRGAN x2 (half and half with a plain resize), then Krea 2 redraws the photo tile by tile at the new
     size, only where it is in focus (focus_map): hair strands, fabric, skin on the body.
  2. Face skin: the face is cut out (enlarged when small) and redrawn for fine, natural skin texture.
  3. Eye detailer: both eyes are cut out, enlarged and redrawn for crisper lashes and lids; inside the eyes the photo's own
     iris, catchlights and whites are kept (never softened), then lifted a little: iris texture, catchlights, whites.
  4. Hand detailer: every hand the pose model finds is cut out, enlarged and redrawn: knuckles, nails, crisp fingers.
Every pass is "detail only": shapes and colours (the face, the eye colour, birthmarks, the light) come from the photo
itself (low-pass from the photo, high-pass from the redraw), so the character stays who she is.
"""

import ctypes
import math
import os
import re
import time

import cv2
import numpy as np
import torch
from PIL import Image, ImageOps

import comfy.model_management
import comfy.utils
import folder_paths
import nodes

HERE = os.path.dirname(os.path.abspath(__file__))
ESRGAN = "RealESRGAN_x2.pth"
STEPS = 8
LEVELS = ["off", "subtle", "natural", "strong"]
STRENGTHS = ["subtle", "natural", "strong"]
# per pass and level: (redraw strength = denoise, detail lock = how fine the detail taken from the redraw must be, as a
# share of the pass's own size: smaller keeps more of the photo, larger lets more of the redraw through)
PASSES = {
    "overall": {"subtle": (0.12, 0.0012), "natural": (0.17, 0.0016), "strong": (0.22, 0.0022)},
    "skin":    {"subtle": (0.14, 0.0030), "natural": (0.20, 0.0040), "strong": (0.26, 0.0055)},
    "eyes":    {"subtle": (0.18, 0.0045), "natural": (0.24, 0.0060), "strong": (0.30, 0.0080)},
    "hands":   {"subtle": (0.20, 0.0050), "natural": (0.28, 0.0075), "strong": (0.36, 0.0105)},
}
# below lo (share of the photo's sharpest edges) the overall pass adds only `floor` of its detail, above hi all of it:
# out-of-focus backgrounds stay soft instead of getting cracked, flaky textures and drops
FOCUS = (0.12, 0.40, 0.12)
# pure ESRGAN turns soft areas into flat painted patches whose hard edges Krea 2 redraws as flakes and drops
ESRGAN_MIX = 0.5
SHARPEN = (1.0, 0.25)   # unsharp mask: sigma px, amount (like ImageSharpen 1 / 0.23 on the render)
GRAIN = 0.004   # just enough that the bigger photo doesn't look too clean (0.010+ veils the new skin texture)
# Calm wording: "pores", "imperfections", "fine lines" made Krea 2 paint dotted pore grids, bumps and wrinkles
PROMPTS = {
    "overall": ("a real, unretouched photo taken with a phone camera, natural true-to-life texture everywhere: natural "
                "matte skin, individual strands of hair, real fabric, natural light"),
    "skin": ("close-up of a young woman's face in a real, unretouched photo: natural soft skin with a fine, subtle skin "
             "texture, matte skin, eyebrows with individual hairs, no makeup smoothing, no beauty filter, no airbrushing"),
    "eyes": ("close-up of a young woman's eyes in a real phone photo: bright, clear, alive eyes, a detailed iris with fine "
             "radial texture, a crisp bright catchlight from the light source, "
             "clean whites of the eyes, a wet glossy waterline, fine individual eyelashes, sharp focus"),
    "hands": ("close-up of a young woman's hand in a real, unretouched photo: natural hand with five fingers, natural "
              "knuckles and fingernails, real soft skin with a fine natural texture, crisp finger edges, sharp focus"),
}
# Eye lift, per strength, after the eye redraw (all subtle: glowing, over-sharp eyes are an AI tell):
# iris = extra iris texture (unsharp amount), light = how much the catchlights already there are brightened,
# white = how much the whites of the eyes are lifted. No darker iris ring: the renders already have one, and the
# iris landmarks are a few px off on small faces, so a drawn ring landed on the whites as a hard outline (12-19).
EYE_LIFT = {"subtle": {"iris": 0.30, "light": 0.08, "white": 0.03},
            "natural": {"iris": 0.45, "light": 0.12, "white": 0.045},
            "strong": {"iris": 0.65, "light": 0.18, "white": 0.06}}
IRIS_L, IRIS_R = [468, 469, 470, 471, 472], [473, 474, 475, 476, 477]   # centre + 4 points on the iris edge
# MediaPipe face mesh contours
FACE_OVAL = [10, 338, 297, 332, 284, 251, 389, 356, 454, 323, 361, 288, 397, 365, 379, 378, 400, 377, 152, 148, 176,
             149, 150, 136, 172, 58, 132, 93, 234, 127, 162, 21, 54, 103, 67, 109]
EYE_L = [33, 7, 163, 144, 145, 153, 154, 155, 133, 173, 157, 158, 159, 160, 161, 246]
EYE_R = [362, 382, 381, 380, 374, 373, 390, 249, 263, 466, 388, 387, 386, 385, 384, 398]
BROW_L = [70, 63, 105, 66, 107, 55, 65, 52, 53, 46]
BROW_R = [300, 293, 334, 296, 336, 285, 295, 282, 283, 276]
MAX_LONG = 6144   # the output's long side never goes past this
SKIN_MAX = 1100   # the face crop (in the bigger photo) must be at most this big for the skin close-up
_CACHE = {}


# ---------- detectors (MediaPipe, models bundled in models/)
def _mp(kind):
    if kind not in _CACHE:
        _CACHE[kind] = None
        try:
            for name in ("libGLdispatch.so.0", "libEGL.so.1", "libGLESv2.so.2"):   # for pods without GL libraries
                p = os.path.join(HERE, "lib", name)
                if os.path.exists(p):
                    try:
                        ctypes.CDLL(p, mode=ctypes.RTLD_GLOBAL)
                    except OSError:
                        pass
            from mediapipe.tasks.python import BaseOptions, vision
            n = {"pose": 3, "pose8": 8, "poseseg": 4, "face": 1, "faces": 3, "faces10": 10}[kind]
            if kind.startswith("pose"):
                o = vision.PoseLandmarkerOptions(base_options=BaseOptions(
                    model_asset_path=os.path.join(HERE, "models", "pose_landmarker_heavy.task")), num_poses=n,
                    output_segmentation_masks=kind == "poseseg")
                _CACHE[kind] = vision.PoseLandmarker.create_from_options(o)
            else:
                o = vision.FaceLandmarkerOptions(base_options=BaseOptions(
                    model_asset_path=os.path.join(HERE, "models", "face_landmarker.task")), num_faces=n)
                _CACHE[kind] = vision.FaceLandmarker.create_from_options(o)
        except Exception as e:
            print(f"[GhostAI Krea2] upscaler: {kind} detector unavailable ({e})")
    return _CACHE[kind]


def _mpimg(rgb):
    import mediapipe as mp
    return mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray((np.clip(rgb, 0, 1) * 255).astype(np.uint8)))


# BlazePose points: head (nose, eyes, ears, mouth) and per hand (wrist, pinky, index, thumb)
HEAD_POINTS = (0, 2, 5, 7, 8, 9, 10)
HAND_POINTS = ((15, 17, 19, 21), (16, 18, 20, 22))
HAND_MIN = 40   # px: a smaller hand (far away) is left as it is


def find_people(rgb, kind="pose"):
    """Heads [(cx, cy, size)] and hands [(cx, cy, size)] of up to 3 people (8 with kind "pose8"), in rgb's pixels."""
    det = _mp(kind)
    if det is None:
        return [], []
    try:
        res = det.detect(_mpimg(rgb))
    except Exception as e:
        print(f"[GhostAI Krea2] upscaler: pose failed ({e})")
        return [], []
    H, W = rgb.shape[:2]
    heads, hands = [], []
    for lms in (res.pose_landmarks or []):
        hp = np.array([[lms[i].x * W, lms[i].y * H] for i in HEAD_POINTS], np.float32)
        if min(getattr(lms[i], "visibility", 1.0) or 0 for i in (0, 2, 5)) >= 0.5:
            c = hp.mean(0)
            heads.append((float(c[0]), float(c[1]), float(max(np.ptp(hp, 0).max() * 2.2, 48))))
        for idx in HAND_POINTS:
            pts = [lms[i] for i in idx]
            if min(getattr(p, "visibility", 1.0) or 0 for p in pts[:3]) < 0.5:
                continue
            xy = np.array([[p.x * W, p.y * H] for p in pts], np.float32)
            wrist, fingers = xy[0], xy[1:].mean(0)
            v = fingers - wrist
            L = float(np.hypot(*v))
            if L < 4:
                continue
            c = wrist + 0.85 * v   # the middle of the hand lies past the knuckle points
            size = max(3.2 * L, float(np.ptp(xy, 0).max()) * 1.6)
            if size >= HAND_MIN and 0 <= c[0] < W and 0 <= c[1] < H:
                hands.append((float(c[0]), float(c[1]), size))
    return heads, hands


def _face_in(rgb, cx, cy, size):
    """The 478 face landmarks of the face around (cx, cy), found in a crop enlarged to 640 px (small faces too)."""
    det = _mp("face")
    if det is None:
        return None
    H, W = rgb.shape[:2]
    x, y, w, h = _crop_box(cx, cy, size * 1.7, size * 1.7, W, H)
    if w < 16 or h < 16:
        return None
    k = 640.0 / max(w, h)
    crop = cv2.resize(rgb[y:y + h, x:x + w], (max(1, round(w * k)), max(1, round(h * k))),
                      interpolation=cv2.INTER_CUBIC if k > 1 else cv2.INTER_AREA)
    try:
        r = det.detect(_mpimg(crop))
    except Exception:
        return None
    if not r.face_landmarks:
        return None
    ch, cw = crop.shape[:2]
    return np.array([[p.x * cw / k + x, p.y * ch / k + y] for p in r.face_landmarks[0]], np.float32)


def find_faces(rgb, heads):
    """Face landmarks (478 x 2, rgb's pixels) of up to 3 faces, biggest first."""
    faces = [lm for lm in (_face_in(rgb, *hd) for hd in heads) if lm is not None]
    if not faces:   # a close-up the pose model doesn't read: look at the whole photo
        det = _mp("faces")
        if det is not None:
            try:
                H, W = rgb.shape[:2]
                faces = [np.array([[p.x * W, p.y * H] for p in f], np.float32) for f in det.detect(_mpimg(rgb)).face_landmarks]
            except Exception:
                faces = []
    faces.sort(key=lambda f: float(np.ptp(f, 0).prod()), reverse=True)
    return faces[:3]


# ---------- rendering
def _t(a):   # HxWx3 float32 0..1 -> 1xHxWx3 tensor
    return torch.from_numpy(np.ascontiguousarray(a, np.float32))[None,]


def _a(t):
    return t[0].cpu().numpy().astype(np.float32)


def _esrgan(t):
    from comfy_extras.nodes_upscale_model import ImageUpscaleWithModel, UpscaleModelLoader
    if "esrgan" not in _CACHE:
        r = UpscaleModelLoader.execute(ESRGAN) if hasattr(UpscaleModelLoader, "execute") else UpscaleModelLoader().load_model(ESRGAN)
        _CACHE["esrgan"] = r[0] if isinstance(r, tuple) else r.result[0]
    r = ImageUpscaleWithModel.execute(_CACHE["esrgan"], t) if hasattr(ImageUpscaleWithModel, "execute") else ImageUpscaleWithModel().upscale(_CACHE["esrgan"], t)
    return (r[0] if isinstance(r, tuple) else r.result[0]).clamp(0, 1)


class Renderer:
    """Krea 2 img2img at low strength, with the workflow's own model, text encoder and VAE."""
    def __init__(self, model, clip, vae, sampler=("euler", "simple")):
        self.model, self.clip, self.vae, self.conds, self.texts = model, clip, vae, {}, {}
        self.sampler = sampler

    def cond(self, key):
        if key not in self.conds:
            self.conds[key] = nodes.CLIPTextEncode().encode(self.clip, self.texts.get(key) or PROMPTS[key])[0]
        return self.conds[key]

    def redraw(self, a, key, denoise, seed):
        comfy.model_management.throw_exception_if_processing_interrupted()
        latent = {"samples": self.vae.encode(_t(a))}
        c = self.cond(key)
        s = nodes.common_ksampler(self.model, seed, STEPS, 1.0, self.sampler[0], self.sampler[1], c, c, latent, denoise=denoise)[0]
        out = self.vae.decode(s["samples"])
        if out.ndim == 5:
            out = out[:, 0]
        out = _a(out.clamp(0, 1))
        if out.shape[:2] != a.shape[:2]:
            out = cv2.resize(out, (a.shape[1], a.shape[0]), interpolation=cv2.INTER_LANCZOS4)
        return out


def _blur(a, sigma):
    return cv2.GaussianBlur(a, (0, 0), sigmaX=max(0.3, sigma), sigmaY=max(0.3, sigma))


def detail_only(ref, redrawn, sigma):
    """Shapes and colours (everything coarser than sigma px) from `ref`, the finer detail from `redrawn`."""
    return np.clip(_blur(ref, sigma) + (redrawn - _blur(redrawn, sigma)), 0, 1)


def focus_map(src, size):
    """0..1 per pixel: how sharp (in focus) the photo is there; blurred backgrounds come out low and stay soft."""
    g = cv2.cvtColor(src, cv2.COLOR_RGB2GRAY)
    k = min(1.0, 1536.0 / max(g.shape))
    if k < 1:
        g = cv2.resize(g, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
    gm = np.hypot(cv2.Sobel(g, cv2.CV_32F, 1, 0, ksize=3), cv2.Sobel(g, cv2.CV_32F, 0, 1, ksize=3))
    r = max(3, int(0.012 * max(g.shape)))
    gm = _blur(cv2.dilate(gm, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))), r)
    t = np.clip((gm / max(1e-4, float(np.percentile(gm, 95))) - FOCUS[0]) / (FOCUS[1] - FOCUS[0]), 0, 1)
    w = FOCUS[2] + (1 - FOCUS[2]) * t * t * (3 - 2 * t)
    return cv2.resize(w, size, interpolation=cv2.INTER_LINEAR)[..., None]


def _r16(v):
    return max(16, int(round(v / 16.0)) * 16)


def _span(n, tile, overlap):
    """Tile starts and size along one side: about `tile` px, overlapping, size a multiple of 16, covering n."""
    if n <= tile:
        s = n // 16 * 16
        return [0] if s == n else [0, n - s], s
    k = math.ceil((n - overlap) / (tile - overlap))
    size = min(n // 16 * 16, _r16((n + (k - 1) * overlap) / k + 8))
    return [round(i * (n - size) / (k - 1)) for i in range(k)], size


def tiled_redraw(R, a, key, denoise, seed, tile=1280, overlap=192, tick=None):
    H, W = a.shape[:2]
    xs, tw = _span(W, tile, overlap)
    ys, th = _span(H, tile, overlap)
    acc = np.zeros_like(a)
    wsum = np.zeros((H, W, 1), np.float32)
    ramp = lambda n: np.clip(np.minimum(np.arange(n) + 1, n - np.arange(n)) / (overlap / 2), 0, 1).astype(np.float32)
    wt = (ramp(th)[:, None] * ramp(tw)[None, :])[..., None] + 1e-4
    i = 0
    for y in ys:
        for x in xs:
            acc[y:y + th, x:x + tw] += R.redraw(a[y:y + th, x:x + tw], key, denoise, seed + i) * wt
            wsum[y:y + th, x:x + tw] += wt
            i += 1
            if tick:
                tick()
    return acc / np.maximum(wsum, 1e-6)


def _tiles(n, tile=1280, overlap=192):
    return len(_span(n, tile, overlap)[0])


def _poly(pts, shape):
    m = np.zeros(shape[:2], np.uint8)
    cv2.fillPoly(m, [np.round(pts).astype(np.int32)], 255)
    return m.astype(np.float32) / 255.0


def _feather(m, px):
    return np.clip(_blur(m, px), 0, 1)


def _crop_box(cx, cy, w, h, W, H):
    """A box of about w x h around (cx, cy), inside the image."""
    w, h = min(w, W), min(h, H)
    x1 = int(round(min(max(cx - w / 2, 0), W - w)))
    y1 = int(round(min(max(cy - h / 2, 0), H - h)))
    return x1, y1, int(round(w)), int(round(h))


def _work_size(w, h, lo, hi):
    """Size a close-up works at: the crop's own size, raised to `lo` / capped at `hi` on its long side."""
    k = min(max(lo / max(w, h), 1.0), hi / max(w, h))
    return _r16(w * k), _r16(h * k)


def close_up(R, img, box, key, denoise, lock, seed, lo, hi):
    """Cuts box out of img, enlarges it, redraws it, and returns it at the crop's size (detail only)."""
    x, y, w, h = box
    crop = img[y:y + h, x:x + w]
    ww, wh = _work_size(w, h, lo, hi)
    big = cv2.resize(crop, (ww, wh), interpolation=cv2.INTER_LANCZOS4 if ww > w else cv2.INTER_AREA)
    red = detail_only(big, R.redraw(big, key, denoise, seed), lock * max(ww, wh))
    return cv2.resize(red, (w, h), interpolation=cv2.INTER_AREA if ww > w else cv2.INTER_LANCZOS4)


def _eye_masks(lm, shape, ew):
    """Eye openings (exactly the lids) and the eyes with their lash line, both soft, in the image's pixels."""
    opening = np.zeros(shape[:2], np.float32)
    lashes = np.zeros(shape[:2], np.float32)
    for idx in (EYE_L, EYE_R):
        p = lm[idx]
        c = p.mean(0)
        opening = np.maximum(opening, _poly(p, shape))
        lashes = np.maximum(lashes, _poly(c + (p - c) * np.array([1.25, 2.1], np.float32), shape))
    return _feather(opening, max(0.8, 0.012 * ew)), _feather(lashes, 0.06 * ew)


def _iris_disks(lm, shape):
    """Both irises as soft disks (iris landmarks), in the image's pixels."""
    m = np.zeros(shape[:2], np.float32)
    for idx in (IRIS_L, IRIS_R):
        c = lm[idx[0]]
        r = float(np.mean(np.linalg.norm(lm[idx[1:]] - c, axis=1)))
        if r >= 3:
            cv2.circle(m, (int(round(c[0])), int(round(c[1]))), int(round(r * 1.25)), 1.0, -1, cv2.LINE_AA)   # landmarks are a few px off
    return _feather(m, 1.0)


def keep_eye_detail(before, after, mask, sigma, iris=None):
    """In the eyes, whichever has the stronger fine detail per pixel wins: the photo's own catchlights, iris ring and
    lash line can't be lost to a softer redraw, and the redraw's new detail stays where it is crisper."""
    hb, ha = before - _blur(before, sigma), after - _blur(after, sigma)
    eb, ea = _blur(np.abs(hb).sum(2), sigma * 0.5), _blur(np.abs(ha).sum(2), sigma * 0.5)
    w = np.clip((eb - ea) / (eb + ea + 1e-4) * 3 + 0.5, 0, 1)
    if iris is not None:   # here the photo's own detail always wins: its catchlights, no extra ones, no drawn lines
        w = np.maximum(w, iris)
    w = w[..., None]
    kept = _blur(after, sigma) + w * hb + (1 - w) * ha
    return after * (1 - mask) + np.clip(kept, 0, 1) * mask


def eye_lift(img, lm, opening, level):
    """Subtle life for the eyes, placed with the iris landmarks: more iris texture, brighter catchlights (only ones
    already there) and slightly cleaner whites. Colours and shapes stay."""
    L = EYE_LIFT[level]
    H, W = img.shape[:2]
    out = img.copy()
    yy, xx = None, None
    irises = np.zeros((H, W), np.float32)
    for idx in (IRIS_L, IRIS_R):
        c = lm[idx[0]]
        r = float(np.mean(np.linalg.norm(lm[idx[1:]] - c, axis=1)))
        if r < 3:
            continue
        x1, y1 = int(max(0, c[0] - 1.6 * r)), int(max(0, c[1] - 1.6 * r))
        x2, y2 = int(min(W, c[0] + 1.6 * r + 1)), int(min(H, c[1] + 1.6 * r + 1))
        if x2 - x1 < 4 or y2 - y1 < 4:
            continue
        yy, xx = np.mgrid[y1:y2, x1:x2].astype(np.float32)
        d = np.hypot(xx - c[0], yy - c[1]) / r                       # 0 centre .. 1 iris edge
        vis = opening[y1:y2, x1:x2][..., None]                       # the lids cover part of the iris
        patch = out[y1:y2, x1:x2]
        soft = lambda v: np.clip(v, 0, 1)
        disk = soft((1.02 - d) / 0.12)[..., None]                    # the iris, soft edge
        inner = (soft((0.86 - d) / 0.10) * soft((d - 0.28) / 0.08))[..., None]   # iris without pupil and edge
        sig = max(0.6, 0.07 * r)
        patch = patch + L["iris"] * inner * vis * (patch - _blur(patch, sig))      # iris texture
        lum = patch.mean(2)
        inside = (disk[..., 0] * vis[..., 0]) > 0.5
        if inside.sum() > 12:
            p95, top = np.percentile(lum[inside], 95), float(lum[inside].max())
            if top - p95 > 0.04:                                     # a real catchlight is there: brighten it
                hl = soft((lum - p95) / (top - p95 + 1e-4))[..., None] * disk * vis
                patch = patch + L["light"] * hl * (1 - patch)
        out[y1:y2, x1:x2] = np.clip(patch, 0, 1)
        irises[y1:y2, x1:x2] = np.maximum(irises[y1:y2, x1:x2], disk[..., 0])
    white = (opening * (1 - irises))[..., None]                      # the whites: lift a little, take off a grey/red cast
    g = out.mean(2, keepdims=True)
    lifted = out + L["white"] * (1 - out) * 1.2
    lifted = lifted * (1 - L["white"] * 2) + (g + L["white"] * (1 - g)) * (L["white"] * 2)
    return np.clip(out * (1 - white) + lifted * white, 0, 1)


def face_passes(R, img, faces, skin, eyes, seed, info, tick=None, ref=None):
    """The skin and eye close-ups for each face (landmarks in img's pixels)."""
    H, W = img.shape[:2]
    out = img.copy()
    for n, lm in enumerate(faces):
        (x1, y1), (x2, y2) = lm.min(0), lm.max(0)
        fw, fh = x2 - x1, y2 - y1
        if max(fw, fh) < 0.03 * max(W, H) or fh < 48:
            continue
        rec = {"box": [int(x1), int(y1), int(x2), int(y2)]}
        if skin:
            d, lock = PASSES["skin"][skin]
            bx = _crop_box((x1 + x2) / 2, (y1 + y2) / 2, fw * 1.6, fh * 1.6, W, H)
            x, y, w, h = bx
            # never shrink a big face to redraw it (a birthmark turned to coral): big faces at their own size, in tiles
            if max(w, h) <= SKIN_MAX:
                red = close_up(R, out, bx, "skin", d, lock, seed + 101 + n, 1280, 1792)
            else:
                crop = out[y:y + h, x:x + w]
                red = detail_only(crop, tiled_redraw(R, crop, "skin", d, seed + 101 + n), lock * max(w, h) * 0.5)
            oval = _poly(lm[FACE_OVAL], (H, W))
            r = int(max(3, 0.035 * fh))   # a little past the face's edge (jawline, hairline), soft
            oval = cv2.dilate(oval, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1)))
            mm = _feather(oval, 0.03 * fh)
            if eyes:   # the eye detailer does the eyes: the skin pass would only soften them first
                ew0 = float(np.ptp(lm[EYE_L][:, 0]) + np.ptp(lm[EYE_R][:, 0])) / 2
                mm = mm * (1 - _eye_masks(lm, (H, W), ew0)[1])
            mm = mm[y:y + h, x:x + w][..., None]
            out[y:y + h, x:x + w] = out[y:y + h, x:x + w] * (1 - mm) + red * mm
            rec["skin"] = d
            if tick:
                tick()
        if eyes:
            d, lock = PASSES["eyes"][eyes]
            pts = np.concatenate([lm[EYE_L], lm[EYE_R], lm[BROW_L], lm[BROW_R]])
            (ex1, ey1), (ex2, ey2) = pts.min(0), pts.max(0)
            ew, eh = ex2 - ex1, ey2 - ey1
            ebx = _crop_box((ex1 + ex2) / 2, (ey1 + ey2) / 2 + 0.1 * eh, ew * 1.35, max(eh * 2.0, ew * 0.45), W, H)
            red = close_up(R, out, ebx, "eyes", d, lock, seed + 201 + n, 1024, 1536)
            x, y, w, h = ebx
            em = np.zeros((H, W), np.float32)
            for idx in (EYE_L, EYE_R):
                p = lm[idx]
                c = p.mean(0)
                em = np.maximum(em, _poly(c + (p - c) * np.array([1.25, 2.1], np.float32), (H, W)))   # eye + lashes
            em = _feather(em, 0.12 * ew / 2)[y:y + h, x:x + w][..., None]
            out[y:y + h, x:x + w] = out[y:y + h, x:x + w] * (1 - em) + red * em
            # keep the photo's own catchlights / iris ring / lash line, then the eye lift
            eye_w = float(np.ptp(lm[EYE_L][:, 0]) + np.ptp(lm[EYE_R][:, 0])) / 2
            opening, lash = _eye_masks(lm, (H, W), eye_w)
            if ref is not None:
                # inside the eye opening (iris + whites) the photo's own detail always wins: the redraw draws a hard
                # dark line around the iris, and the iris landmarks are too rough to protect just the iris (12-19)
                out = keep_eye_detail(ref, out, lash[..., None], max(1.0, 0.06 * eye_w),
                                      np.maximum(_iris_disks(lm, (H, W)), opening))
            out = eye_lift(out, lm, opening, eyes)
            rec["eyes"] = d
            if tick:
                tick()
        info.setdefault("faces", []).append(rec)
    return out


def hand_passes(R, img, hands, level, seed, info, tick=None):
    """Each hand cut out, enlarged, redrawn (detail only) and faded back in with a soft round mask."""
    H, W = img.shape[:2]
    out = img.copy()
    d, lock = PASSES["hands"][level]
    for n, (cx, cy, size) in enumerate(hands[:6]):
        bx = _crop_box(cx, cy, size * 1.25, size * 1.25, W, H)
        red = close_up(R, out, bx, "hands", d, lock, seed + 301 + n, 768, 1280)
        x, y, w, h = bx
        m = np.zeros((h, w), np.float32)
        cv2.ellipse(m, (int(cx - x), int(cy - y)), (int(size * 0.5), int(size * 0.5)), 0, 0, 360, 1.0, -1)
        m = _feather(m, 0.08 * size)[..., None]
        out[y:y + h, x:x + w] = out[y:y + h, x:x + w] * (1 - m) + red * m
        info.setdefault("hands", []).append([int(cx), int(cy), int(size)])
        if tick:
            tick()
    return out


def film_grain(a, amount, seed=0):
    """Fine, even luma grain, a little stronger in the midtones (like a phone sensor)."""
    if amount <= 0:
        return a
    g = _blur(np.random.default_rng(seed).normal(0, 1, a.shape[:2]).astype(np.float32), 0.65)
    g /= g.std() + 1e-6
    y = a.mean(2, keepdims=True)
    return np.clip(a + g[..., None] * amount * (0.45 + 0.55 * (4 * y * (1 - y))), 0, 1)


def upscale(R, src, scale=2.0, overall="natural", skin=None, eyes=None, hands=None, seed=1, pbar=None):
    """src: HxWx3 float32 0..1. skin / eyes / hands: a strength ("subtle"...) or None (off). Returns (image, info)."""
    H, W = src.shape[:2]
    k = min(scale, MAX_LONG / max(H, W))
    W2, H2 = int(round(W * k)), int(round(H * k))
    info = {"in": [W, H], "out": [W2, H2]}
    t0 = time.time()
    ref = cv2.resize(src, (W2, H2), interpolation=cv2.INTER_LANCZOS4 if k > 1 else cv2.INTER_AREA)   # shapes, colours
    heads, hand_list = find_people(src) if (skin or eyes or hands) else ([], [])
    faces = [lm * k for lm in find_faces(src, heads)] if (skin or eyes) else []
    hand_list = [(x * k, y * k, s * k) for x, y, s in hand_list] if hands else []
    info["found"] = {"faces": len(faces), "hands": len(hand_list)}
    n_total = 1 + (_tiles(W2) * _tiles(H2) if overall != "off" else 0) + (bool(skin) + bool(eyes)) * len(faces) + min(6, len(hand_list))
    done = [0]

    def tick():
        done[0] += 1
        if pbar:
            pbar.update_absolute(min(done[0], n_total), n_total)

    if overall != "off":
        up = _a(_esrgan(_t(src)))
        if up.shape[:2] != (H2, W2):
            up = cv2.resize(up, (W2, H2), interpolation=cv2.INTER_AREA if up.shape[1] > W2 else cv2.INTER_LANCZOS4)
        tick()
        up = ESRGAN_MIX * up + (1 - ESRGAN_MIX) * ref
        d, lock = PASSES["overall"][overall]
        red = tiled_redraw(R, up, "overall", d, seed, tick=tick)
        img = ref + focus_map(src, (W2, H2)) * (detail_only(ref, red, lock * max(W2, H2)) - ref)
    else:
        img = ref
        tick()
    if faces and (skin or eyes):
        img = face_passes(R, img, faces, skin, eyes, seed, info, tick, ref=ref)
    if hand_list:
        img = hand_passes(R, img, hand_list, hands, seed, info, tick)
    img = np.clip(img + SHARPEN[1] * (img - _blur(img, SHARPEN[0])), 0, 1)   # the light sharpen Fusion's renders get too
    img = film_grain(img, GRAIN if overall != "off" else 0.0, seed)
    info["t"] = round(time.time() - t0, 1)
    return img, info


def _load(ref):
    p = folder_paths.get_annotated_filepath(ref)
    if not p or not os.path.isfile(p):
        raise ValueError(f"GhostAI Upscaler: can't find the photo '{ref}'.")
    im = ImageOps.exif_transpose(Image.open(p)).convert("RGB")
    return np.asarray(im).astype(np.float32) / 255.0


def out_name(ref):
    """'imagemaster_prompt/M1ra_3.png [output]' -> 'M1ra_3' (the photo's own name)."""
    base = os.path.splitext(os.path.basename(re.sub(r"\s*\[(input|output|temp)\]$", "", ref or "")))[0]
    base = re.sub(r"[^A-Za-z0-9_\-]", "-", base).strip("_-")[:60]
    return base or "photo"


SEEDVR_HELP = ("GhostAI Upscaler needs the SeedVR2 nodes: install ComfyUI-SeedVR2_VideoUpscaler (by numz, Apache-2.0) "
               "from the ComfyUI Manager, restart ComfyUI, and keep its two loaders linked to the Upscaler.")


def seedvr_upscale(src, dit, vae, scale, seed):
    """src: HxWx3 float32 0..1. The whole photo upscaled by SeedVR2 (one step, made for real photos: real lashes, hair,
    fabric and skin, no new things drawn in), colours matched to the photo. Returns (image, info).
    Tested 12-23 against the old Krea 2 redraw passes (RealESRGAN + tiles + face / eye / hand close-ups): those
    smoothed the skin, drew things that weren't there (a '7' on bread, smeared windows) and took 4x as long."""
    up = nodes.NODE_CLASS_MAPPINGS.get("SeedVR2VideoUpscaler")
    if up is None or dit is None or vae is None:
        raise RuntimeError(SEEDVR_HELP)
    H, W = src.shape[:2]
    k = min(scale, MAX_LONG / max(H, W))
    W2, H2 = int(round(W * k)), int(round(H * k))
    t0 = time.time()
    # the photo's models (Krea 2, text encoder) out of VRAM first: SeedVR2 loads its own, outside ComfyUI's memory
    # management, and the two together don't fit on 24 GB
    comfy.model_management.unload_all_models()
    comfy.model_management.soft_empty_cache()
    r = up.execute(image=_t(src), dit=dit, vae=vae, seed=int(seed) % 2**32, resolution=int(round(min(W2, H2) / 2) * 2),
                   max_resolution=int(round(max(W2, H2) / 2) * 2) + 2, batch_size=1, uniform_batch_size=False,
                   color_correction="lab")
    res = getattr(r, "result", None) or getattr(r, "args", None) or r
    img = _a(res[0] if isinstance(res, (tuple, list)) else res)
    if img.shape[:2] != (H2, W2):   # SeedVR2 rounds the size to its own grid: back to exactly scale x the photo
        img = cv2.resize(img, (W2, H2), interpolation=cv2.INTER_AREA if img.shape[1] > W2 else cv2.INTER_LANCZOS4)
    torch.cuda.empty_cache() if torch.cuda.is_available() else None
    return np.clip(img, 0, 1), {"in": [W, H], "out": [W2, H2], "t": round(time.time() - t0, 1)}


class GhostAIKrea2Upscale:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "image": ("STRING", {"default": "", "tooltip": "The photo to upscale, e.g. 'imagemaster_prompt/M1ra_1.png [output]'. "
                                 "The gallery's Upscale button fills it in."}),
            "scale": (["2x", "1.5x", "1x"], {"default": "2x", "tooltip": "1x: the same size, sharper and cleaner."}),
            "take": ("INT", {"default": 1, "min": 0, "max": 2**50, "tooltip": "The panel sets a new one on every Upscale."}),
        }, "optional": {
            "dit": ("SEEDVR2_DIT", {"tooltip": "SeedVR2 (Down)Load DiT Model: 7B fp8 is the tested one. Under 16 GB VRAM pick 3B or set blocks_to_swap."}),
            "vae": ("SEEDVR2_VAE", {"tooltip": "SeedVR2 (Down)Load VAE Model, tiled encode / decode on."}),
        }}

    RETURN_TYPES = ("IMAGE", "IMAGE", "STRING")
    RETURN_NAMES = ("image", "before", "name")
    FUNCTION = "run"
    CATEGORY = "GhostAI/Krea2"
    DESCRIPTION = "Upscales a photo 2x with SeedVR2: real lashes, hair strands, fabric and skin texture, nothing new drawn in."

    def run(self, image, scale="2x", take=1, dit=None, vae=None):
        if not (image or "").strip():   # nothing picked: skip quietly (the result node waits), never stop a render
            try:
                from comfy_execution.graph import ExecutionBlocker
                return (ExecutionBlocker(None),) * 3
            except ImportError:
                raise ValueError("GhostAI Upscaler: press Upscale image in the gallery (or drop a photo in) first.")
        src = _load(image)
        out, info = seedvr_upscale(src, dit, vae, float(scale.rstrip("x")), take)
        print(f"[GhostAI Krea2] upscale {image}: {info}")
        return (_t(out), _t(src), out_name(image))


# ---------- background faces: a character LoRA pulls every face in the picture toward her ("LoRA bleed"), so the
# people around her come out as copies. Every face but hers (the biggest) is redrawn without the LoRA.
STRANGERS = [
    "a person with short light brown hair", "a person with blond hair", "a person with short curly red hair",
    "a person with dark curly hair and a rounder face", "a person with light brown hair and freckles",
    "a person with grey hair and an older face", "a person with short black hair and a wider face",
    "a person with dirty blond wavy hair",
]
OTHER_DENOISE = {"subtle": 0.45, "natural": 0.55, "strong": 0.65}
BACK_DENOISE = {"subtle": 0.35, "natural": 0.45, "strong": 0.55}   # the whole background, without the LoRA


def her_mask(rgb):
    """0..1 mask of the main person (the one with the biggest head) from the pose model, grown a little; None if no one."""
    det = _mp("poseseg")
    if det is None:
        return None
    try:
        res = det.detect(_mpimg(rgb))
    except Exception as e:
        print(f"[GhostAI Krea2] background: person mask failed ({e})")
        return None
    if not res.pose_landmarks or not res.segmentation_masks:
        return None
    H, W = rgb.shape[:2]
    size = lambda l: np.ptp(np.array([[l[i].x * W, l[i].y * H] for i in HEAD_POINTS]), 0).max()
    i = max(range(len(res.pose_landmarks)), key=lambda j: size(res.pose_landmarks[j]))
    m = np.asarray(res.segmentation_masks[i].numpy_view(), np.float32)
    m = m[..., 0] if m.ndim == 3 else m
    m = cv2.resize(m, (W, H), interpolation=cv2.INTER_LINEAR)
    m = (m > 0.35).astype(np.float32)
    r = max(3, int(0.012 * max(H, W)))   # a little past her edge: stray hair, the phone in her hand
    m = cv2.dilate(m, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1)))
    return _feather(m, 0.006 * max(H, W))


def scene_text(prompt):
    """The scene prompt without the trigger word at the start ('M1ra, At night...' -> 'At night...')."""
    t = (prompt or "").strip()
    t = re.sub(r"^[A-Za-z0-9_\-]{2,40},\s*", "", t)
    return t + " The people in the background are ordinary strangers who look different from each other."


def _faces_lm(rgb, det, ox=0, oy=0, k=1.0):
    try:
        r = det.detect(_mpimg(rgb))
    except Exception:
        return []
    h, w = rgb.shape[:2]
    return [np.array([[p.x * w / k + ox, p.y * h / k + oy] for p in f], np.float32) for f in r.face_landmarks]


def find_all_faces(rgb):
    """Every face (cx, cy, size = face height in px), biggest first: the whole photo, overlapping tiles enlarged to
    640 px (small faces in the background), and the heads the pose model finds."""
    H, W = rgb.shape[:2]
    lms = []
    det = _mp("faces10")
    if det is not None:
        lms += _faces_lm(rgb, det)
        t = int(max(W, H) / 2.6)
        for y in range(0, max(1, H - t // 3), t * 2 // 3):
            for x in range(0, max(1, W - t // 3), t * 2 // 3):
                x0, y0 = min(x, max(0, W - t)), min(y, max(0, H - t))
                crop = rgb[y0:y0 + t, x0:x0 + t]
                k = 640.0 / max(crop.shape[:2])
                big = cv2.resize(crop, (round(crop.shape[1] * k), round(crop.shape[0] * k)), interpolation=cv2.INTER_CUBIC)
                lms += _faces_lm(big, det, x0, y0, k)
    faces = []
    for lm in lms:
        (x1, y1), (x2, y2) = lm.min(0), lm.max(0)
        faces.append(((x1 + x2) / 2, (y1 + y2) / 2, float(max(x2 - x1, y2 - y1))))
    heads, _ = find_people(rgb, "pose8")
    faces += [(cx, cy, s / 1.4) for cx, cy, s in heads]   # a pose head box is about 1.4 faces tall
    out = []
    for f in sorted(faces, key=lambda f: -f[2]):   # one entry per face (the tiles and the pose find the same ones)
        if all(np.hypot(f[0] - g[0], f[1] - g[1]) > 0.6 * max(f[2], g[2]) for g in out):
            out.append(f)
    return out


def fix_background(R, img, level, seed, info):
    """Everything but her, redrawn once without the character LoRA (her hair and clothes no longer copied into the
    crowd); she is kept exactly as she was."""
    m = her_mask(img)
    if m is None or "scene" not in R.texts:
        info["background"] = "skipped"
        return img
    H, W = img.shape[:2]
    w2, h2 = W // 16 * 16, H // 16 * 16
    red = R.redraw(np.ascontiguousarray(img[:h2, :w2]), "scene", BACK_DENOISE[level], seed + 7)
    full = img.copy()
    full[:h2, :w2] = red
    info["background"] = round(float(1 - m.mean()), 2)
    return img * m[..., None] + full * (1 - m[..., None])


def fix_other_faces(R, img, level="natural", seed=1):
    """Redraws every face but the biggest (hers) without the character LoRA, each as a different stranger."""
    H, W = img.shape[:2]
    info = {}
    img = fix_background(R, img, level, seed, info)
    faces = find_all_faces(img)
    info.update({"faces": len(faces), "fixed": []})
    if len(faces) < 2:
        return img, info
    out = img.copy()
    d = OTHER_DENOISE[level]
    for n, (cx, cy, fs) in enumerate(faces[1:12]):
        if fs < 14:
            continue
        bx = _crop_box(cx, cy - 0.1 * fs, fs * 2.4, fs * 2.4, W, H)
        x, y, w, h = bx
        ww, wh = _work_size(w, h, 768, 1024)
        crop = out[y:y + h, x:x + w]
        big = cv2.resize(crop, (ww, wh), interpolation=cv2.INTER_CUBIC if ww > w else cv2.INTER_AREA)
        key = f"stranger{n % len(STRANGERS)}"
        PROMPTS.setdefault(key, f"close-up of {STRANGERS[n % len(STRANGERS)]} in a real, unretouched phone photo, an "
                                f"ordinary face that looks nothing like a model, natural skin, the same light and focus as "
                                f"the rest of the photo")
        red = cv2.resize(R.redraw(big, key, d, seed + 401 + n), (w, h), interpolation=cv2.INTER_AREA if ww > w else cv2.INTER_LANCZOS4)
        m = np.zeros((h, w), np.float32)   # the head: face and hairline, soft edge
        cv2.ellipse(m, (int(cx - x), int(cy - 0.1 * fs - y)), (int(fs * 0.62), int(fs * 0.8)), 0, 0, 360, 1.0, -1)
        m = _feather(m, 0.12 * fs)[..., None]
        out[y:y + h, x:x + w] = crop * (1 - m) + red * m
        info["fixed"].append([int(cx), int(cy), int(fs)])
    return out, info


class GhostAIKrea2OtherFaces:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "image": ("IMAGE",), "model": ("MODEL", {"tooltip": "Krea 2 WITHOUT your character LoRA."}),
            "clip": ("CLIP",), "vae": ("VAE",),
            "fix": ("BOOLEAN", {"default": True, "tooltip": "Off: keep the background people as they are."}),
            "strength": (["subtle", "natural", "strong"], {"default": "natural",
                         "tooltip": "How much the background people change. Strong makes them most different."}),
        }, "optional": {"prompt": ("STRING", {"forceInput": True, "tooltip": "The photo's prompt: the background is redrawn with it."})}}

    RETURN_TYPES = ("IMAGE",)
    FUNCTION = "run"
    CATEGORY = "GhostAI/Krea2"
    DESCRIPTION = ("Background people often come out looking like your character (the LoRA pulls every face toward her). "
                   "This redraws every face but hers without the LoRA, so they become different people.")

    def run(self, image, model, clip, vae, fix=True, strength="natural", prompt=None):
        if not fix:
            return (image,)
        R = Renderer(model, clip, vae)
        if (prompt or "").strip():
            R.texts["scene"] = scene_text(prompt)
        outs = []
        for i in range(image.shape[0]):
            a = _a(image[i:i + 1])
            seed = int(float(a[::16, ::16].sum()) * 1000) % 2**31
            o, info = fix_other_faces(R, a, strength, seed)
            print(f"[GhostAI Krea2] background faces: {info}")
            outs.append(_t(o))
        return (torch.cat(outs, 0),)


def put_her_face(R, img, denoise, seed, grow=1.0, P=None, skin=0.0, lock=3.0, pad=2.6):
    """Her face, redrawn as a close-up with the character LoRA and pasted back (soft oval over face and hairline):
    the photo itself (framing, light, skin of the rest) stays the Famegrid render."""
    H, W = img.shape[:2]
    faces = find_all_faces(img)
    if not faces:
        return img, {"face": None}
    cx, cy, fs = faces[0]
    if fs < 24:
        return img, {"face": "too small", "size": int(fs)}
    x, y, w, h = _crop_box(cx, cy - 0.12 * fs, fs * pad, fs * pad, W, H)
    ww, wh = _work_size(w, h, 1024, 1024)
    crop = img[y:y + h, x:x + w]
    big = cv2.resize(crop, (ww, wh), interpolation=cv2.INTER_CUBIC if ww > w else cv2.INTER_AREA)
    red = R.redraw(big, "her", denoise, seed)
    if P is not None and skin > 0:
        # skin: her face redrawn lightly with the photo's own model (Famegrid, no character); only the fine detail
        # (pores, texture, small light) is kept, her features stay from the character redraw
        plain = P.redraw(red, "her_plain", skin, seed + 3)
        red = detail_only(red, plain, lock * max(ww, wh) / 1024.0) if lock > 0 else plain
    red = cv2.resize(red, (w, h), interpolation=cv2.INTER_AREA if ww > w else cv2.INTER_LANCZOS4)
    m = np.zeros((h, w), np.float32)
    cv2.ellipse(m, (int(cx - x), int(cy - 0.12 * fs - y)), (int(fs * 0.66 * grow), int(fs * 0.86 * grow)), 0, 0, 360, 1.0, -1)
    m = _feather(m, 0.14 * fs)[..., None]
    out = img.copy()
    out[y:y + h, x:x + w] = crop * (1 - m) + red * m
    return out, {"face": [int(cx), int(cy), int(fs)], "work": [ww, wh]}


class GhostAIKrea2CharacterFace:
    """Famegrid workflow: the photo is rendered without the character LoRA (her LoRA would also change the framing and
    pose to its training sheet); this puts her face in afterwards, as a close-up redraw with the LoRA."""
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "image": ("IMAGE",), "model": ("MODEL", {"tooltip": "Krea 2 WITH your character LoRA."}),
            "clip": ("CLIP",), "vae": ("VAE",),
            "enabled": ("BOOLEAN", {"default": True}),
            "strength": ("FLOAT", {"default": 0.6, "min": 0.2, "max": 0.95, "step": 0.05,
                         "tooltip": "How much of the face is redrawn: higher = more like your character, lower = more of the photo."}),
        }, "optional": {"prompt": ("STRING", {"forceInput": True}), "trigger": ("STRING", {"forceInput": True}),
                        "photo_model": ("MODEL", {"tooltip": "The photo's model WITHOUT the character (Famegrid): gives her face the photo's skin."}),
                        "skin": ("FLOAT", {"default": 0.0, "min": 0.0, "max": 0.7, "step": 0.05,
                                 "tooltip": "Photo skin on her face (needs photo_model). 0 = off."}),
                        "skin_lock": ("FLOAT", {"default": 3.0, "min": 0.0, "max": 12.0, "step": 0.5,
                                      "tooltip": "Only detail finer than this (px at 1024) is taken from the skin pass. 0 = take all of it."}),
                        "pad": ("FLOAT", {"default": 2.6, "min": 1.8, "max": 4.0, "step": 0.1}),
                        "sampler": (["euler", "er_sde"], {"default": "euler",
                                    "tooltip": "er_sde = the photo's own sampler (more skin texture)."})}}

    RETURN_TYPES = ("IMAGE",)
    FUNCTION = "run"
    CATEGORY = "GhostAI/Krea2"

    def run(self, image, model, clip, vae, enabled=True, strength=0.6, prompt=None, trigger=None, photo_model=None,
            skin=0.0, skin_lock=3.0, pad=2.6, sampler="euler"):
        t = (trigger or "").strip()
        if not enabled or not t:
            return (image,)
        R = Renderer(model, clip, vae, ("er_sde", "beta") if sampler == "er_sde" else ("euler", "simple"))
        rest = re.sub(r"^famegrid,\s*", "", (prompt or "").strip())
        R.texts["her"] = (f"close-up photo of {t}'s face, {t}, " + rest).strip(", ")
        P = None
        if photo_model is not None and skin > 0:
            P = Renderer(photo_model, clip, vae)
            P.texts["her_plain"] = "famegrid, close-up photo of a young woman's face, " + re.sub(rf"\b{re.escape(t)}\b,?\s*", "", rest)
        outs = []
        for i in range(image.shape[0]):
            a = _a(image[i:i + 1])
            seed = int(float(a[::16, ::16].sum()) * 1000) % 2**31
            o, info = put_her_face(R, a, float(strength), seed, P=P, skin=float(skin), lock=float(skin_lock), pad=float(pad))
            print(f"[GhostAI Krea2] character face: {info}")
            outs.append(_t(o))
        return (torch.cat(outs, 0),)


class GhostAIKrea2UpscaleResult:
    """Saves the upscaled photo as '<photo>_upscaled.png' (no metadata) and shows a before/after slider."""
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"before": ("IMAGE",), "after": ("IMAGE",), "name": ("STRING", {"forceInput": True}),
                             "folder": ("STRING", {"default": "imagemaster_prompt"})}}

    RETURN_TYPES = ()
    FUNCTION = "run"
    OUTPUT_NODE = True
    CATEGORY = "GhostAI/Krea2"
    DESCRIPTION = "Saves the upscaled photo (plain PNG, no metadata) and shows before / after."

    def run(self, before, after, name, folder="imagemaster_prompt"):
        sub = re.sub(r"[^A-Za-z0-9_\-]", "", folder or "") or "upscaled"
        full = os.path.join(folder_paths.get_output_directory(), sub)
        os.makedirs(full, exist_ok=True)
        base = f"{name}_upscaled"
        fn, n = f"{base}.png", 2
        while os.path.exists(os.path.join(full, fn)):
            fn, n = f"{base}_{n}.png", n + 1
        Image.fromarray(np.clip(after[0].cpu().numpy() * 255.0, 0, 255).astype(np.uint8)).save(os.path.join(full, fn), compress_level=4)
        saved = [{"filename": fn, "subfolder": sub, "type": "output"}]
        prev = nodes.PreviewImage().save_images(before[:1])["ui"]["images"]
        return {"ui": {"gx_after": saved, "gx_before": prev,
                       "gx_size": [f"{after.shape[2]}x{after.shape[1]}", f"{before.shape[2]}x{before.shape[1]}"]}}


NODE_CLASS_MAPPINGS = {"GhostAIKrea2Upscale": GhostAIKrea2Upscale, "GhostAIKrea2UpscaleResult": GhostAIKrea2UpscaleResult,
                       "GhostAIKrea2OtherFaces": GhostAIKrea2OtherFaces,
                       "GhostAIKrea2CharacterFace": GhostAIKrea2CharacterFace}
NODE_DISPLAY_NAME_MAPPINGS = {"GhostAIKrea2Upscale": "GhostAI Krea2 Upscaler", "GhostAIKrea2UpscaleResult": "GhostAI Krea2 Upscale Result",
                              "GhostAIKrea2OtherFaces": "GhostAI Krea2 Background Faces",
                              "GhostAIKrea2CharacterFace": "GhostAI Krea2 Character Face"}
