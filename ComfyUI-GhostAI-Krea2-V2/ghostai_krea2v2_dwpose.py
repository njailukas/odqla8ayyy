"""ControlNet: the pose photo's body, hands and face points read by DWPose (IDEA-Research, Apache-2.0), the reader the pose
LoRA's own figures were made with. MediaPipe, used until 12-28, misread legs that point at the camera (a raised knee drawn as
a straight leg), and the lines are all Krea 2 gets of the pose.

Needs one file: dw-ll_ucoco_384_bs5.torchscript.pt (135 MB, huggingface.co/hr16/DWPose-TorchScript-BatchSize5), in this
pack's models folder or in a "dwpose" folder next to ComfyUI's other models. Without it the pack reads the pose with
MediaPipe as before. Runs on the CPU (a second or two per photo), so it never competes with Krea 2 for the graphics card."""
import os

import cv2
import numpy as np
import torch

import folder_paths

HERE = os.path.dirname(os.path.abspath(__file__))
FILE = "dw-ll_ucoco_384_bs5.torchscript.pt"
W, H, BATCH = 288, 384, 5                       # what the model takes: 288 x 384 crops, five at a time
MEAN, STD = np.array([123.675, 116.28, 103.53], np.float32), np.array([58.395, 57.12, 57.375], np.float32)
SURE = 0.3                                      # below this a point isn't drawn (the same as in the LoRA's training figures)
_net = {}


def _path():
    places = [os.path.join(HERE, "models"), os.path.join(folder_paths.models_dir, "dwpose")]
    for d in folder_paths.get_folder_paths("diffusion_models"):   # ... or dwpose next to the volume's other Krea 2 models
        places.append(os.path.join(os.path.dirname(os.path.normpath(d)), "dwpose"))
    return next((f for f in (os.path.join(d, FILE) for d in places) if os.path.isfile(f)), None)


def ready():
    return _path() is not None


def _model():
    if "m" not in _net:
        f = _path()
        _net["m"] = torch.jit.load(f, map_location="cpu").eval() if f else None
    return _net["m"]


def _box(mask, shape):
    """The person's box (x0, y0, x1, y1) from their outline, or the whole picture."""
    h, w = shape[:2]
    if mask is not None and mask.any():
        ys, xs = np.where(mask)
        return float(xs.min()), float(ys.min()), float(xs.max()), float(ys.max())
    return 0., 0., float(w), float(h)


def read(rgb, mask=None):
    """rgb [H,W,3] 0-1, mask: the person's outline if known -> (points [133,2] in rgb's pixels, how sure [133]) in COCO
    whole-body order (17 body, 6 feet, 68 face, 21 left hand, 21 right hand), or None without the model file."""
    net = _model()
    if net is None:
        return None
    x0, y0, x1, y1 = _box(mask, rgb.shape)
    cx, cy, bw, bh = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) * 1.25, (y1 - y0) * 1.25
    if bw > bh * W / H:   # the crop keeps the model's shape
        bh = bw * H / W
    else:
        bw = bh * W / H
    m = np.array([[W / bw, 0, W / 2 - cx * W / bw], [0, H / bh, H / 2 - cy * H / bh]], np.float32)
    bgr = np.ascontiguousarray((np.clip(rgb[..., ::-1], 0, 1) * 255).astype(np.uint8))   # the model was exported for cv2's channel order
    crop = (cv2.warpAffine(bgr, m, (W, H), flags=cv2.INTER_LINEAR).astype(np.float32) - MEAN) / STD
    x = torch.zeros(BATCH, 3, H, W)
    x[0] = torch.from_numpy(crop).permute(2, 0, 1)
    with torch.inference_mode(False), torch.no_grad():
        sx, sy = net(x)
    sx, sy = sx[0].float().numpy(), sy[0].float().numpy()
    px, py = sx.argmax(1), sy.argmax(1)
    sure = np.minimum(sx.max(1), sy.max(1))
    pts = np.stack([px / 2. / W * bw + cx - bw / 2, py / 2. / H * bh + cy - bh / 2], 1).astype(np.float32)   # simcc bins are half pixels
    return pts, sure.astype(np.float32)


# COCO body points in OpenPose's order: nose, neck (between the shoulders), right arm, left arm, right leg, left leg, eyes, ears
BODY = (0, None, 6, 8, 10, 5, 7, 9, 12, 14, 16, 11, 13, 15, 2, 1, 4, 3)


def parts(rgb, mask=None):
    """-> {"body": 18 points or None each, "hands": [21 x 2 arrays, None where unsure], "face": [n,2]} in rgb's pixels, or None."""
    r = read(rgb, mask)
    if r is None:
        return None
    p, s = r
    h, w = rgb.shape[:2]
    ok = lambda i: s[i] >= SURE and 0 <= p[i, 0] < w and 0 <= p[i, 1] < h
    body = [tuple(p[i]) if i is not None and ok(i) else None for i in BODY]
    if ok(5) and ok(6):
        body[1] = tuple((p[5] + p[6]) / 2)
    hands = []
    for a in (91, 112):
        pts = [tuple(p[i]) if ok(i) else None for i in range(a, a + 21)]
        if sum(x is not None for x in pts) >= 8:   # a hand with a few stray points drew a spray of dots
            hands.append(pts)
    face = np.array([p[i] for i in range(23, 91) if ok(i)], np.float32).reshape(-1, 2)
    return {"body": body, "hands": hands, "face": face}
