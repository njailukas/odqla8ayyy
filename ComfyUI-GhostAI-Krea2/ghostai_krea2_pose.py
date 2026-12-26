"""ControlNet: what the pose photo's body points say in words (a map has no words for a hand on a cheek)."""
import cv2
import numpy as np


def _find(rgb, metres=False):
    """The biggest person in rgb [H,W,3] 0-1: points [33,3] (x, y in pixels, how sure) and outline [H,W]; or None."""
    from .ghostai_krea2_upscale import _mp, _mpimg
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
