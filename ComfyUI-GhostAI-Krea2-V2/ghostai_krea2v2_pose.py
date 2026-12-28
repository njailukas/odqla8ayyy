"""ControlNet: the pose photo as a figure of lines (body, fingers and face points), which is all Krea 2 gets to see of it, and
what the same points say in words. The figure has no body shape, no hair, no clothes and no room in it (12-28)."""
import colorsys
import math

import cv2
import numpy as np


def _find(rgb, metres=False):
    """The biggest person in rgb [H,W,3] 0-1: points [33,3] (x, y in pixels, how sure) and outline [H,W]; or None."""
    from .ghostai_krea2v2_upscale import _mp, _mpimg
    det = _mp("poseseg")
    r = det.detect(_mpimg(rgb)) if det is not None else None
    if r is None or not r.pose_landmarks or not r.segmentation_masks:
        return None
    h, w = rgb.shape[:2]
    i = int(np.argmax([np.ptp([p.y for p in lm]) * np.ptp([p.x for p in lm]) for lm in r.pose_landmarks]))
    P = np.array([[p.x * w, p.y * h, p.visibility or 0] for p in r.pose_landmarks[i]])
    mask = np.squeeze(r.segmentation_masks[i].numpy_view()) > .5
    if metres:
        return P, mask, np.array([[p.x, p.y, p.z] for p in r.pose_world_landmarks[i]])
    return P, mask


def lying_words(rgb):
    """Which way she lies, in words (for the photo reader)."""
    try:
        f = _find(rgb)
        if f is None:
            return ""
        P, w = f[0], rgb.shape[1]
        v = P[[11, 12], :2].mean(0) - P[[23, 24], :2].mean(0)
        if abs(v[0]) < abs(v[1]) * 1.2 or abs(v[0]) < .08 * w:
            return ""
        a, b = ("right", "left") if v[0] > 0 else ("left", "right")
        return f"her head on the {a} side of the photo, her legs toward the {b} side"
    except Exception as e:
        print(f"[GhostAI Krea2] ControlNet: couldn't tell which way she lies ({e})")
        return ""


def _seat_legs(rgb):
    """Sitting with a foot up on the seat, in words, else "". The photo reader mixes up her legs, and with its words every
    second photo had both feet up (12-26)."""
    f = _find(rgb)
    if f is None or min(f[0][[25, 26, 27, 28], 2]) < .5:
        return ""
    P = f[0]
    neck, hips = P[[11, 12], :2].mean(0), P[[23, 24], :2].mean(0)
    torso = float(np.hypot(*(neck - hips))) or 1.
    (knee, foot), (knee2, foot2) = sorted((((P[k, 1] - hips[1]) / torso, (P[a, 1] - hips[1]) / torso) for k, a in ((25, 27), (26, 28))), key=lambda x: x[1])
    if knee > -.2 or foot > .55 or foot2 > .95:
        return ""
    if foot2 - foot > .2:
        return "one knee up with that foot on the seat, her other leg hanging down with the foot on the ground"
    return "both knees pulled up, both feet on the seat" if knee2 < -.2 else ""


def pose_words(rgb):
    """What the depth map can't say, worked out from the same points: how much of her is in the picture, which way she is
    turned and what her hands touch. Without them Krea lets the map lose folded arms
    and hands (12-26).
    -> {"full": all of her is in it, "close": how big her head is (part of the height), "words": [...]} or None."""
    try:
        f = _find(rgb)
    except Exception:
        return None
    if f is None:
        return None
    P, (h, w) = f[0], rgb.shape[:2]
    xy, sure = P[:, :2], P[:, 2]
    dist = lambda a, b: float(np.hypot(*(np.asarray(a) - np.asarray(b))))
    seen = lambda i, low=.98: sure[i] >= .5 and 0 <= xy[i, 0] < w and 0 <= xy[i, 1] < h * low
    mouth, neck, hips = xy[[9, 10]].mean(0), xy[[11, 12]].mean(0), xy[[23, 24]].mean(0)
    head = max(dist(xy[7], xy[8]), 4 * dist(xy[0], mouth), 1.)
    close, words = head / h, []
    # how much of her is in the picture
    full = seen(27, .97) or seen(28, .97)
    if full:
        words.append("her whole body in the picture")
    elif close > .18:
        words.append("close to the camera, only her head and shoulders in the picture")
    elif seen(25, .93) or seen(26, .93):
        words.append("framed from the knees up")
    elif seen(23, .95) or seen(24, .95):
        words.append("framed from the thighs up")
    else:
        words.append("framed from the waist up")
    # which way she is turned (upright only: lying_words has the rest)
    torso, across = dist(neck, hips), xy[11, 0] - xy[12, 0]
    if abs(neck[1] - hips[1]) > abs(neck[0] - hips[0]) * 1.2 and close <= .18:
        if abs(across) < .25 * torso:
            words.append("seen from the side")
        elif across < 0:
            words.append("seen from behind, her back to the camera")
            if abs(xy[0, 0] - xy[[7, 8], 0].mean()) > .3 * head:
                words.append("her head turned to look back over her shoulder")
        elif across > .5 * torso:
            words.append("seen from the front, her chest and stomach facing the camera")
    # her hands: fingertip if it's sure and in the picture, else the wrist
    every = [(xy[t] if sure[t] >= .5 and 0 <= xy[t, 0] < w and 0 <= xy[t, 1] < h else xy[r], e, k, a, max(sure[t], sure[r])) for t, r, e, k, a in ((19, 15, 13, 25, 27), (20, 16, 14, 26, 28))]
    hands = [x for x in every if x[4] >= .5]
    hands = [x for x in hands if 0 <= x[0][0] < w and 0 <= x[0][1] < h]
    face = [x for x in hands if min(dist(x[0], q) for q in (mouth, xy[7], xy[8])) < .75 * head and xy[x[1], 1] > x[0][1]]
    rest = [x for x in hands if not any(x is y for y in face)]
    if len(face) == 2:
        words.append("both hands touching her face")
    elif face:
        words.append("resting her cheek on her hand")
    foot = [x for x in rest if sure[x[3]] >= .25 and xy[x[3], 1] < xy[x[2], 1] and dist(x[0], xy[x[3]]) < .8 * head]
    knee = [x for x in rest if not foot and min(dist(x[0], xy[i]) if sure[i] >= .5 else 1e9 for i in (25, 26)) < .8 * head]
    up = [x for x in rest if x[0][1] < min(xy[2, 1], xy[5, 1]) - .6 * head]
    if foot:
        words.append("one hand holding her lifted foot")
    elif not face and min(x[4] for x in every) >= .2 and max(x[4] for x in every) >= .5 and dist(every[0][0], every[1][0]) < .5 * head \
            and neck[1] + .3 * torso < (every[0][0][1] + every[1][0][1]) / 2 < hips[1] + .1 * torso:   # one hand often hides the other
        words.append("her forearms folded in front of her waist")
    elif knee:
        words.append("her hands resting on her knees" if len(knee) == 2 else "one hand resting on her knee")
    # an arm held straight out: the figure alone left it bent or raised
    out = [x for x in rest if not any(x is y for y in up) and abs(x[0][0] - xy[x[1] - 2, 0]) > .7 * torso and abs(x[0][1] - xy[x[1] - 2, 1]) < .5 * abs(x[0][0] - xy[x[1] - 2, 0])
           and dist(xy[x[1] - 2], x[0]) > .93 * (dist(xy[x[1] - 2], xy[x[1]]) + dist(xy[x[1]], x[0]))] if close <= .18 else []
    if out:
        words.append("both arms stretched straight out to the sides" if len(out) == 2 else "one arm stretched straight out to the side at shoulder height")
    if up:
        words.append("both arms raised above her head" if len(up) == 2 else "one arm raised above her head")
    lying = abs(neck[0] - hips[0]) > 1.2 * abs(neck[1] - hips[1])
    legs = ""
    if full and not lying:
        for k in (.8, .625, .5):   # the points are surest on a small copy (.85 against .3 at full size, 12-26)
            legs = legs or _seat_legs(cv2.resize(rgb, None, fx=k, fy=k, interpolation=cv2.INTER_AREA))
    if legs:
        words.append(legs)
    return {"full": full, "close": close, "words": words, "arms": bool(face or foot or knee or up or out or any("forearms" in x for x in words)),
            "legs_said": bool(legs), "legs": full or seen(25, .93) or seen(26, .93), "lying": bool(lying)}


# ------------------------------------------------------------------------------------------------------------ the figure
# Drawn the way the pose LoRA's training pictures were (DWPose: body, hands and face on black). 12-25's figure had the body
# only, so fingers and the turn of the head were never followed.
# OpenPose's 18 body points in MediaPipe's numbers: nose, neck (between the shoulders), right arm, left arm, right leg, left leg, eyes, ears
POINTS = (0, None, 12, 14, 16, 11, 13, 15, 24, 26, 28, 23, 25, 27, 5, 2, 8, 7)
BONES = ((2, 3), (2, 6), (3, 4), (4, 5), (6, 7), (7, 8), (2, 9), (9, 10), (10, 11), (2, 12), (12, 13), (13, 14), (2, 1),
         (1, 15), (15, 17), (1, 16), (16, 18))
COLOURS = ((255, 0, 0), (255, 85, 0), (255, 170, 0), (255, 255, 0), (170, 255, 0), (85, 255, 0), (0, 255, 0), (0, 255, 85),
           (0, 255, 170), (0, 255, 255), (0, 170, 255), (0, 85, 255), (0, 0, 255), (85, 0, 255), (170, 0, 255),
           (255, 0, 255), (255, 0, 170), (255, 0, 85))
FINGERS = ((0, 1), (1, 2), (2, 3), (3, 4), (0, 5), (5, 6), (6, 7), (7, 8), (0, 9), (9, 10), (10, 11), (11, 12), (0, 13), (13, 14),
           (14, 15), (15, 16), (0, 17), (17, 18), (18, 19), (19, 20))
# the 68 face points of the training figures, in MediaPipe's face numbers: jaw, brows, nose, eyes, lips
FACE68 = (127, 234, 93, 132, 58, 136, 150, 176, 152, 400, 379, 365, 288, 361, 323, 454, 356, 70, 63, 105, 66, 107, 336, 296, 334, 293,
          300, 168, 197, 5, 4, 75, 97, 2, 326, 305, 33, 160, 158, 133, 153, 144, 362, 385, 387, 263, 373, 380, 61, 39, 37, 0, 267, 269,
          291, 405, 314, 17, 84, 181, 78, 82, 13, 312, 308, 317, 14, 87)


def _her_hands(rgb, P, mask):
    """The main person's hands (at most two) as 21 points each, in rgb's pixels: those on her outline, the ones nearest her wrists first."""
    from .ghostai_krea2v2_hands import find_hands
    h, w = mask.shape
    r = max(3, round(.03 * h))
    near = cv2.dilate(mask.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))) > 0
    out = []
    for p in find_hands(rgb):
        c = p.mean(0)
        if 0 <= c[0] < w and 0 <= c[1] < h and near[int(c[1]), int(c[0])]:
            out.append((min(float(np.hypot(*(p[0] - P[i, :2]))) for i in (15, 16)), p))
    return [p for _, p in sorted(out, key=lambda x: x[0])[:2]]


def _draw(pt, hands, face, size, s, thick=1.0):
    """The figure [h,w,3] 0-1 on black: 18 body points (None = not seen), hands of 21 points each, face points; all times s."""
    w, h = size
    k = min(h, w) / 512 * thick   # the training figures were drawn 512 px wide
    out, wide = np.zeros((h, w, 3), np.uint8), max(3, round(4 * k))
    at = lambda p: None if p is None else (float(p[0]) * s, float(p[1]) * s)
    pt = [at(p) for p in pt]
    for (a, b), col in zip(BONES, COLOURS):
        p, q = pt[a - 1], pt[b - 1]
        if p is None or q is None:
            continue
        mid, half = (int((p[0] + q[0]) / 2), int((p[1] + q[1]) / 2)), int(math.dist(p, q) / 2)
        turn = int(math.degrees(math.atan2(q[1] - p[1], q[0] - p[0])))
        cv2.fillConvexPoly(out, cv2.ellipse2Poly(mid, (half, wide), turn, 0, 360, 1), [int(v * .6) for v in col])
    for p, col in zip(pt, COLOURS):
        if p is not None:
            cv2.circle(out, (int(p[0]), int(p[1])), wide, col, -1)
    for hand in hands:
        g = [at(p) for p in hand]
        for n, (a, b) in enumerate(FINGERS):
            if g[a] is None or g[b] is None:
                continue
            col = [int(255 * v) for v in colorsys.hsv_to_rgb(n / len(FINGERS), 1., 1.)]
            cv2.line(out, (int(round(g[a][0])), int(round(g[a][1]))), (int(round(g[b][0])), int(round(g[b][1]))), col, max(1, round(2 * k)), cv2.LINE_AA)
        for p in g:   # as big as the body's points: a smaller one left a green ring at the wrist, which came out as a glowing bead
            if p is not None:
                cv2.circle(out, (int(round(p[0])), int(round(p[1]))), wide, (0, 0, 255), -1)
    seen = 0
    for x, y in np.asarray(face, np.float32).reshape(-1, 2) * s:
        if 0 <= x < w and 0 <= y < h:
            cv2.circle(out, (int(round(x)), int(round(y))), max(1, round(2.2 * k)), (255, 255, 255), -1)
            seen += 1
    return out.astype(np.float32) / 255, seen


def figure(rgb, size=None, hands=True, face=True, thick=1.0, reader="auto"):
    """rgb [H,W,3] 0-1 (the pose photo as the frame crops it, as big as it is) -> (the figure [h,w,3] 0-1 on black, what is in
    it in words), or (None, why) when no pose can be read (nobody found, or no shoulders in the picture).
    size (w, h): the size it is drawn at. It has to be the size that is sampled: a bigger one makes her too big in the frame.
    The points come from DWPose when its file is there (the reader the pose LoRA was trained with; it gets legs that point at the
    camera right), else from MediaPipe."""
    H, W = rgb.shape[:2]
    w, h = size or (W, H)
    f = None
    try:   # MediaPipe: the person's outline (which of several people, and where), and the fallback reader
        q = min(1., 832 / max(H, W))
        small = cv2.resize(rgb, (round(W * q), round(H * q)), interpolation=cv2.INTER_AREA) if q < 1 else rgb
        f = _find(np.ascontiguousarray(small))
    except Exception as e:
        print(f"[GhostAI Krea2] ControlNet: pose not read by MediaPipe ({e})")
    mask = cv2.resize(f[1].astype(np.uint8), (W, H), interpolation=cv2.INTER_NEAREST) > 0 if f is not None else None
    if reader != "mediapipe":
        try:
            from . import ghostai_krea2v2_dwpose as dw
            d = dw.parts(np.ascontiguousarray(rgb), mask) if dw.ready() else None
            if d is not None and d["body"][1] is not None:
                out, seen = _draw(d["body"], d["hands"] if hands else [], d["face"] if face else [], (w, h), w / W, thick)
                n = len(d["hands"]) if hands else 0
                return out, f"DWPose, body {sum(p is not None for p in d['body'])}/18 points, {n} hand{'s' if n != 1 else ''}, face {'yes' if seen else 'no'}"
        except Exception as e:
            print(f"[GhostAI Krea2] ControlNet: pose not read by DWPose, MediaPipe reads it ({e})")
    if f is None:
        return None, "nobody found"
    P = f[0].copy()
    P[:, :2] /= q

    def ok(i):   # in the picture, and the detector is sure or the point lies on the person
        x, y = P[i, 0], P[i, 1]
        return 0 <= x < W and 0 <= y < H and (P[i, 2] > .35 or bool(mask[int(y), int(x)]))

    if not (ok(11) and ok(12)):
        return None, "no shoulders in the picture"
    got = []
    if hands:
        try:
            got = _her_hands(rgb, P, mask)
        except Exception as e:
            print(f"[GhostAI Krea2] ControlNet: hands not read ({e})")
    for p in got:   # the arm ends where the hand starts
        i = min((15, 16), key=lambda i: float(np.hypot(*(p[0] - P[i, :2]))))
        if np.hypot(*(p[0] - P[i, :2])) < 1.2 * float(np.ptp(p, 0).max()):
            P[i, :2], P[i, 2] = p[0], 1.
    pt = [tuple(P[i, :2]) if i is not None and ok(i) else None for i in POINTS]
    pt[1] = tuple((P[11, :2] + P[12, :2]) / 2)
    fp = []
    if face and ok(0):
        try:
            from .ghostai_krea2v2_upscale import _face_in
            big = max(float(np.hypot(*(P[7, :2] - P[8, :2]))), 4 * float(np.hypot(*(P[0, :2] - P[[9, 10], :2].mean(0)))), 24.)
            found = _face_in(rgb, float(P[0, 0]), float(P[0, 1]), big * 1.3)
            fp = np.asarray(found)[list(FACE68), :2] if found is not None else []
        except Exception as e:
            print(f"[GhostAI Krea2] ControlNet: face points not read ({e})")
    out, seen = _draw(pt, [list(map(tuple, p)) for p in got], fp, (w, h), w / W, thick)
    return out, f"body {sum(p is not None for p in pt)}/18 points, {len(got)} hand{'s' if len(got) != 1 else ''}, face {'yes' if seen else 'no'}"
