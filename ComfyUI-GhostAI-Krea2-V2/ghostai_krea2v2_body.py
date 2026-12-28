"""ControlNet: the pose photo's own depth map, with its person reshaped to the character's build (12-26).
The map carries pose, hands, crossed legs, furniture and place, but also the other person's outline, so the character took
over her body. Here every part (torso, arms, legs) is measured against a plain figure of the character's build in the same
pose and made slimmer or wider; hands, feet, head and the place stay where they are.
Sizes are in metres (MediaPipe's world landmarks), so the figure is the same woman in every photo."""
import cv2
import numpy as np

SEG = {  # joints -> radius in metres at each end (a slim adult woman, light clothes)
 (11, 13): (.047, .038), (12, 14): (.047, .038), (13, 15): (.037, .026), (14, 16): (.037, .026),
 (23, 25): (.082, .056), (24, 26): (.082, .056), (25, 27): (.055, .036), (26, 28): (.055, .036),
 (15, 19): (.028, .020), (16, 20): (.028, .020), (27, 31): (.036, .030), (28, 32): (.036, .030), (27, 29): (.036, .032), (28, 30): (.036, .032)}


def scale_px(P, W):
    """Pixels per metre: the bones that lie flat to the camera decide (foreshortened ones say too little)."""
    r = []
    for a, b in list(SEG)[:8] + [(11, 12), (23, 24), (11, 23), (12, 24)]:
        w = np.linalg.norm(W[a, :2] - W[b, :2])
        if w > .08 and min(P[a, 2], P[b, 2]) > .5: r.append(np.linalg.norm(P[a, :2] - P[b, :2]) / w)
    return float(np.median(r)) if r else None


def head_scale(P, W, s):
    r = [np.linalg.norm(P[a, :2] - P[b, :2]) / np.linalg.norm(W[a, :2] - W[b, :2]) for a, b in ((7, 8), (0, 7), (0, 8), (2, 5), (3, 7), (6, 8))
         if np.linalg.norm(W[a, :2] - W[b, :2]) > .04]
    return float(np.clip(np.median(r), .8 * s, 2.2 * s)) if r else s


def _blur(x, k):
    k = 2 * max(1, int(k)) + 1
    return cv2.blur(cv2.blur(np.asarray(x, np.float32), (k, k), borderType=cv2.BORDER_REPLICATE), (k, k), borderType=cv2.BORDER_REPLICATE)


def fill(d, m):
    """The background's depth carried on behind the person (normalised blur, wide first, then finer)."""
    keep = (~m).astype(np.float32); out = np.where(m, 0, d).astype(np.float32); L = max(d.shape); res = None
    for k in (L // 6, L // 14, L // 40):
        w = _blur(keep, k); v = _blur(np.where(m, 0, d), k) / np.maximum(w, 1e-4)
        res = v if res is None else np.where(w > .12, v, res)
    return np.where(m, res, d)


def fill_soft(d, m):
    """Like fill, for colours: the scales run into each other, so no bands of colour are left where the person was (12-28)."""
    keep = (~m).astype(np.float32); L = max(d.shape); res = None
    for k in (L // 4, L // 8, L // 16, L // 32, L // 64):
        w = _blur(keep, max(1, k)); v = _blur(np.where(m, 0, d), max(1, k)) / np.maximum(w, 1e-4); a = np.clip((w - .08) / .35, 0, 1)
        res = v if res is None else res * (1 - a) + v * a
    return np.where(m, res, d)


def _capsule(yy, xx, a, b, ra, rb):
    ab = b - a; t = np.clip(((xx - a[0]) * ab[0] + (yy - a[1]) * ab[1]) / max(float(ab @ ab), 1e-6), 0, 1)
    dist = np.hypot(xx - a[0] - t * ab[0], yy - a[1] - t * ab[1]); r = ra + (rb - ra) * t
    return t, np.clip(1 - (dist / np.maximum(r, 1e-6)) ** 2, 0, None), dist <= r


def neutral(d, P, W, mask, grow=.03, arm=1., leg=1., calf=1., hip=1., waist=1., chest=1.):
    """d [H,W] 0-1 near=bright; P [33,3] pixel x, y, visibility; W [33,3] metres; mask [H,W] bool person."""
    s = scale_px(P, W)
    if s is None: return d, None
    H, Wd = d.shape; g = max(2, int(grow * s)); m = _blur(mask.astype(np.float32), g // 2 + 1) > .02
    bg = fill(d, m); out = bg.copy(); yy, xx = np.mgrid[0:H, 0:Wd].astype(np.float32)
    def at(i, j=None):   # the real depth at a joint: median of the person's pixels around it
        p = P[i, :2] if j is None else (P[i, :2] + P[j, :2]) / 2; r = .05 * s
        q = (np.hypot(xx - p[0], yy - p[1]) < r) & mask
        return float(np.median(d[q])) if q.sum() > 5 else None
    known = {i: at(i) for i in range(33)}; ok = [v for v in known.values() if v is not None]
    mid = float(np.median(ok)) if ok else .7
    z = lambda i: known[i] if known[i] is not None else mid
    parts = []
    def cap(a, b, ra, rb, za, zb):
        t, prof, on = _capsule(yy, xx, np.asarray(a, np.float32), np.asarray(b, np.float32), ra * s, rb * s)
        parts.append((np.where(on, za + (zb - za) * t + .025 * np.sqrt(prof), -1)))
    def seen(i):   # a joint the detector isn't sure of counts when it lies on the person
        x, y = int(P[i, 0]), int(P[i, 1]); return P[i, 2] > .35 or (0 <= x < Wd and 0 <= y < H and bool(mask[y, x]))
    ws = max(np.linalg.norm(W[11] - W[12]), .1); wh = max(np.linalg.norm(W[23] - W[24]), .08); ks, kh = min(1.1, .32 / ws), min(1.15, .20 / wh)
    P = P.copy()   # a wide person's joints sit further apart: bring shoulders and hips to the figure's own width
    for i, j, q in ((11, 12, ks), (23, 24, kh)):
        c = (P[i, :2] + P[j, :2]) / 2; P[i, :2] = c + (P[i, :2] - c) * q; P[j, :2] = c + (P[j, :2] - c) * q
    for (a, b), (ra, rb) in SEG.items():
        k = arm if a in (11, 12, 13, 14) else leg if a in (23, 24) else calf if a in (25, 26) else 1.
        kb = calf if a in (23, 24) else k
        if seen(a) and seen(b): cap(P[a, :2], P[b, :2], ra * k, rb * kb, z(a), z(b))
    sh, hp = P[[11, 12], :2], P[[23, 24], :2]
    for t in np.linspace(0, 1, 25):   # torso: slices from the shoulders over a waist to the hips
        l, r = sh[0] + (hp[0] - sh[0]) * t, sh[1] + (hp[1] - sh[1]) * t; c = (l + r) / 2
        k = np.interp(t, [0, .3, .65, 1], [.92, .72, .60, .95]); rad = np.interp(t, [0, .3, .65, 1], [.055, .092 * chest, .078 * waist, .088 * hip])
        zt = (z(11) + z(12)) / 2 * (1 - t) + (z(23) + z(24)) / 2 * t
        cap(c + (l - c) * k, c + (r - c) * k, rad, rad, zt, zt)
    head = (P[7, :2] + P[8, :2]) / 2; neck = sh.mean(0); up = (head - neck) / max(np.linalg.norm(head - neck), 1e-6)
    zh = z(0) if known[0] is not None else z(7); q = head_scale(P, W, s) / s   # the head keeps the size it has in the photo (close to the camera in a selfie)
    cap(neck, head, .050, .050 * q, (z(11) + z(12)) / 2, zh); cap(head - up * .03 * s * q, head + up * .05 * s * q, .085 * q, .092 * q, zh, zh)
    fig = np.max(parts, 0); on = fig >= 0
    out = np.where(on, np.clip(fig, 0, 1), out).astype(np.float32)
    return out.astype(np.float32), on



BUILD=dict(arm=.93,leg=1.02,calf=1.02,hip=1.02,waist=.86,chest=1.)   # a slim woman: only when a character couldn't be measured (measure)
UNDER=.92   # Krea fills a body in ~15% fuller than the map shows it
PARTS=[("arm",11,13),("arm",12,14),("fore",13,15),("fore",14,16),("leg",23,25),("leg",24,26),("calf",25,27),("calf",26,28)]


def reach(mask,d,c,n,lim,jump):
    """how far the part reaches from the point c along n: to the outline's edge or a clear step in depth"""
    h,w=mask.shape; last=None; r=0
    for r in range(int(lim)):
        x,y=int(c[0]+n[0]*r),int(c[1]+n[1]*r)
        if not(0<=x<w and 0<=y<h): return None
        if not mask[y,x]: return r
        if last is not None and abs(d[y,x]-last)>jump: return r
        last=d[y,x]
    return None
def ratios(mask,fig,d,P,W,s,build,jump=.05):
    """per part: (points along its bone, half widths in the photo, half widths she'd have)"""
    out=[]
    def seen(i): 
        h,w=mask.shape; x,y=P[i,:2]; return 0<=x<w and 0<=y<h and (P[i,2]>.35 or mask[int(y),int(x)])
    ka=dict(arm=("arm","arm"),fore=("arm","arm"),leg=("leg","calf"),calf=("calf","calf"))
    for name,a,b in PARTS:
        # a thigh counts with the knee below the picture's edge too: seated close-ups kept the pose person's thighs (12-28)
        if not(seen(a) and (seen(b) or name=="leg")): continue
        A,B=P[a,:2],P[b,:2]; L=np.linalg.norm(B-A)
        if L<.05*s: continue
        n=np.array([-(B-A)[1],(B-A)[0]])/L; got=[]
        for t in np.linspace(.2,.85,8):
            c=A+(B-A)*t; q=[reach(mask,d,c,m,.3*s,jump) for m in (n,-n)]
            if name=='leg':   # the thighs touch: the outer side tells
                o=P[{23:24,24:23}[a],:2]; q=[q[0] if (A-o)@n>0 else q[1]]
            q=[v for v in q if v]
            if len(q)==2: got.append(sum(q)/2)
            elif q: got.append(q[0])
        if len(got)<3: continue
        ra,rb=SEG[(a,b)]; k1,k2=(build.get(x,1.) for x in ka[name]); want=(ra*k1+rb*k2)/2*s*UNDER
        out.append([name,A,B,float(np.median(got)),want])
    if all(seen(i) for i in (11,12,23,24)):
        S,H=P[[11,12],:2].mean(0),P[[23,24],:2].mean(0); L=np.linalg.norm(H-S)
        if L>.15*s:
            n=np.array([-(H-S)[1],(H-S)[0]])/L; row=[]
            for t in np.linspace(.15,1.15,11):
                c=S+(H-S)*t; o=[]
                for M,dd in ((mask,d),(fig,np.zeros_like(d))):
                    q=[reach(M,dd,c,m,.5*s,jump) for m in (n,-n)]; q=[v for v in q if v]; o.append((min(q) if M is mask and len(q)==2 and max(q)>1.5*min(q) else np.mean(q))*(1 if M is mask else UNDER) if q else np.nan)
                row.append([t]+o)
            out.append(["torso",S,H,np.array(row)])
    return out
def measure(depth,rgb):
    """A character's build (the numbers in BUILD) from one plain photo of her: standing, seen from the front, fitted clothes, head to
    feet. None when she isn't all in it. Every character used to get the same slim figure (12-26)."""
    from .ghostai_krea2v2_pose import _find
    f=_find(rgb,True)
    if f is None: return None
    P,mask,W=f; s=scale_px(P,W); one=dict.fromkeys(BUILD,1.)
    if s is None or min(P[[11,12,23,24,25,26,27,28],2])<.5: return None
    _,fig=neutral(depth,P,W,mask); got={}; out={}
    for r in ratios(mask,fig,depth,P,W,s,one):
        got.setdefault(r[0],[]).append(r[3] if r[0]=="torso" else r[3]/s)
    avg=lambda k:float(np.mean(got[k])); r=SEG
    if "torso" not in got or "leg" not in got: return None
    arms=[v/np.mean(r[k]) for n,k in (("arm",(11,13)),("fore",(13,15))) for v in got.get(n,[])]
    if arms: out["arm"]=np.median(arms)
    if "calf" in got: out["calf"]=avg("calf")/np.mean(r[(25,27)])
    out["leg"]=(2*avg("leg")-r[(23,25)][1]*out.get("calf",1.))/r[(23,25)][0]
    row=got["torso"][0]; row=row[np.isfinite(row).all(1)]
    if len(row)<5: return None
    more=(row[:,1]-row[:,2]/UNDER)/s   # how much wider than the plain figure, in metres
    for k,t,rad in (("chest",.3,.092),("waist",.65,.078),("hip",1.,.088)): out[k]=1+np.interp(t,row[:,0],more)/rad
    return {k:float(np.clip(v,.6,2.4)) for k,v in out.items()}


# ---- her own hair and chest (12-28). The map still carried the pose person's hair (a character with a bun got long hair, and odd
# objects filled the room the hair left) and the relief of their chest (her bust grew or shrank with every pose photo).
TUNE = dict(bald=True, flat=True, soft=0., hi=1.5)   # test switches; the defaults are what ships


def _gauss(x, s):
    return cv2.GaussianBlur(np.asarray(x, np.float32), (0, 0), max(.6, float(s)), borderType=cv2.BORDER_REPLICATE)


def head_of(P):
    """centre, width in pixels and up direction of the head, from the pose points"""
    ear, nose, mouth, neck = (P[7, :2] + P[8, :2]) / 2, P[0, :2], (P[9, :2] + P[10, :2]) / 2, (P[11, :2] + P[12, :2]) / 2
    hw = max(np.linalg.norm(P[7, :2] - P[8, :2]), 4 * np.linalg.norm(nose - mouth), 1.)
    up = ear - neck; n = np.linalg.norm(up); up = up / n if n > 1e-3 else np.array([0., -1.])
    return (ear + nose) / 2 + up * .12 * hw, float(hw), up


def hair_and_face(rgb, P, mask):
    """hair and face skin (0..1, the photo's size) around this person, or None without the hair model"""
    from .ghostai_krea2v2_hair import hair_net
    from .ghostai_krea2v2_upscale import _mpimg
    net = hair_net()
    if net is None: return None
    H, W = mask.shape; c, hw, up = head_of(P); out = np.zeros((2, H, W), np.float32); ys, xs = np.nonzero(mask)
    boxes = [(*(c - up * hw), 2.8 * hw)]   # around the head and chest: fine; around all of her: hair down to the waist
    if len(xs): boxes.append(((xs.min() + xs.max()) / 2, (ys.min() + ys.max()) / 2, .58 * max(np.ptp(xs), np.ptp(ys)) + 8))
    for cx, cy, r in boxes:
        x0, y0, x1, y1 = (int(max(0, v)) for v in (cx - r, cy - r, min(W, cx + r), min(H, cy + r)))
        if x1 - x0 < 16 or y1 - y0 < 16: continue
        try:
            res = net.segment(_mpimg(rgb[y0:y1, x0:x1])).confidence_masks
        except Exception as e:
            print(f"[GhostAI Krea2] ControlNet: hair not read ({e})"); continue
        for k, i in enumerate((1, 3)):
            m = np.asarray(res[i].numpy_view(), np.float32); m = m[..., 0] if m.ndim == 3 else m
            out[k, y0:y1, x0:x1] = np.maximum(out[k, y0:y1, x0:x1], cv2.resize(m, (x1 - x0, y1 - y0), interpolation=cv2.INTER_LINEAR))
    return out


def _parts(P, mask, k=1.):
    """rough areas from the pose points: (torso, arms and hands, thighs, calves, torso length in pixels); k makes them slimmer"""
    H, W = mask.shape; yy, xx = np.mgrid[0:H, 0:W].astype(np.float32); c, hw, up = head_of(P)
    S, Hp = P[[11, 12], :2].mean(0), P[[23, 24], :2].mean(0); tl = max(float(np.linalg.norm(S - Hp)), 2.5 * hw)
    sw = max(float(np.linalg.norm(P[11, :2] - P[12, :2])), .5 * tl)
    quad = np.zeros((H, W), np.uint8); cv2.fillConvexPoly(quad, cv2.convexHull(np.int32(np.round(P[[11, 12, 24, 23], :2]))), 1)
    r = max(2, int(.2 * sw * k)); torso = cv2.dilate(quad, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))) > 0
    def caps(js, rad):
        o = np.zeros((H, W), bool)
        for a, b in js: o |= _capsule(yy, xx, P[a, :2].astype(np.float32), P[b, :2].astype(np.float32), rad * tl * k, rad * tl * k)[2]
        return o
    hands = [(15, 19), (16, 20), (15, 17), (16, 18), (15, 21), (16, 22)]
    arms = caps([(11, 13), (12, 14)], .11) | caps([(13, 15), (14, 16)], .09) | caps(hands, .1)
    return torso, arms, caps([(23, 25), (24, 26)], .19), caps([(25, 27), (26, 28)], .12), tl


def head_shape(P, mask):
    """a plain head and neck from the pose points (booleans the photo's size)"""
    H, W = mask.shape; yy, xx = np.mgrid[0:H, 0:W].astype(np.float32); c, hw, up = head_of(P)
    u, v = (xx - c[0]) * -up[1] + (yy - c[1]) * up[0], (xx - c[0]) * up[0] + (yy - c[1]) * up[1]
    head = (u / (.58 * hw)) ** 2 + (v / (.80 * hw)) ** 2 <= 1
    neck = _capsule(yy, xx, P[[11, 12], :2].mean(0).astype(np.float32), c.astype(np.float32), .36 * hw, .32 * hw)[2]
    return head, neck


def hair_of(rgb, P, mask):
    """The pose person's hair [H,W] bool and their face skin, or None without the hair model. The hair model alone misses dark hair on
    dark clothes, so what hangs loose beside head, neck and torso and touches the hair it found counts too (seen from the front)."""
    hf = hair_and_face(rgb, P, mask)
    if hf is None: return None
    H, W = mask.shape; yy, xx = np.mgrid[0:H, 0:W].astype(np.float32); c, hw, up = head_of(P)
    near = cv2.dilate(mask.astype(np.uint8), np.ones((3, 3), np.uint8), iterations=max(2, int(.03 * H))) > 0
    hair = (_gauss(hf[0], 1.2) > .4) & near
    face = (hf[1] > .5) & (np.hypot(xx - c[0], yy - c[1]) < 1.3 * hw)
    S, Hp = P[[11, 12], :2].mean(0), P[[23, 24], :2].mean(0); ax = Hp - S; L2 = float(ax @ ax)
    if hair.any() and L2 > 1 and np.linalg.norm(P[11, :2] - P[12, :2]) > .45 * np.sqrt(L2):
        torso, arms, thighs, calves, tl = _parts(P, mask); head, neck = head_shape(P, mask)
        t = ((xx - S[0]) * ax[0] + (yy - S[1]) * ax[1]) / L2
        loose = mask & ~(torso | arms | thighs | calves | head | neck | face) & ~hair & (t < .95)
        n, lab = cv2.connectedComponents(loose.astype(np.uint8))
        r = max(2, int(.04 * tl)); seed = cv2.dilate(hair.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))) > 0
        ids = np.unique(lab[seed & loose]); hair = hair | np.isin(lab, ids[ids > 0])
    return hair, face


def own_head(d, rgb, P, mask):
    """The map without the pose person's hair: a plain head, the place carried on where their hair hung. -> (map, outline, note)"""
    hf = hair_of(rgb, P, mask)
    if hf is None: return d, mask, "hair kept (no hair model)"
    hair, face = hf; H, W = mask.shape; c, hw, up = head_of(P)
    if hair.sum() < .002 * H * W: return d, mask, "no hair found"
    head, neck = head_shape(P, mask)
    torso, arms, thighs, calves, tl = _parts(P, mask, .8)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32); S, ax = P[[11, 12], :2].mean(0), P[[23, 24], :2].mean(0) - P[[11, 12], :2].mean(0)
    below = ((xx - S[0]) * ax[0] + (yy - S[1]) * ax[1]) / max(float(ax @ ax), 1.) > -.06   # from the shoulders down
    keep = (mask & ~hair) | head | face | (neck & (mask | hair))
    gone = (mask | hair) & ~keep
    # hair lying on her chest or back: her body goes on under it. Hair beside her neck and arms is not her body: counted as body
    # it left a band of "her" where a wall had to be drawn (12-28)
    body = gone & ((torso & below) | arms | thighs | calves)
    k = keep & ~head   # the hair's own depth on the skull is fine; around it the body's
    fb = _gauss(np.where(k, d, 0), .07 * tl) / np.maximum(_gauss(k.astype(np.float32), .07 * tl), 1e-3)
    wide = cv2.dilate((mask | hair).astype(np.uint8), np.ones((3, 3), np.uint8), iterations=max(2, int(.01 * H))) > 0
    bg = fill(d, wide)
    new = keep | body
    w = _gauss(new.astype(np.float32), 1.)   # soft outline, as a depth map has it
    inside = np.where(keep, d, fb)
    out = inside * w + bg * (1 - w)
    out = np.where(wide | new, out, d)
    return out.astype(np.float32), new, f"hair off ({100 * hair.sum() / max(1, mask.sum()):.0f}% of her outline)"


def own_chest(d, P, mask, soft=0.):
    """The map without the relief of the pose person's chest and stomach: a smooth torso, arms and hands in front of it kept.
    soft: also blurs the outline of torso and thighs by this part of the torso's length, so her own build fills it in."""
    torso, arms, thighs, calves, tl = _parts(P, mask)
    A = cv2.dilate(arms.astype(np.uint8), np.ones((3, 3), np.uint8), iterations=2) > 0
    T = torso & mask & ~A
    if T.sum() < 50: return d
    B = mask & ~A   # smoothed over all of her (arms in front left out), so the torso has no step to shoulders and hips
    sm = _gauss(np.where(B, d, 0), .15 * tl) / np.maximum(_gauss(B.astype(np.float32), .15 * tl), 1e-3)
    w = np.clip(_gauss(T.astype(np.float32), .05 * tl), 0, 1) * B
    w = np.minimum(w, np.clip(_gauss(B.astype(np.float32), 1.5) * 2 - 1, 0, 1))   # her outline and the arms' edges stay crisp
    d = d * (1 - w) + sm * w
    if soft > 0:
        r = max(2, int(.06 * tl)); B = cv2.dilate(((torso | thighs) & mask).astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))) > 0
        w = _gauss((B & ~A).astype(np.float32), .02 * tl)
        d = d * (1 - w) + _gauss(d, soft * tl) * w
    return d.astype(np.float32)


def reshape(depth,rgb,build=None,lo=.6,hi=1.5,limb=.8,full=True,found=None,out=None):
    # limb: arms and legs that come toward the camera look thick; at .55 they were shrunk away and lost her feet (12-26)
    from .ghostai_krea2v2_pose import _find
    f=found or _find(rgb,True)
    if f is None: return depth,"no pose"
    P,mask,W=f; s=scale_px(P,W)
    if s is None: return depth,"no scale"
    # widths can only be trusted when she is upright, not leaning toward the camera and not close to it: seen from above or in a
    # selfie the far end of the body measures small, and the map was widened up to 1.5x there (12-28)
    Sm,Hm=P[[11,12],:2].mean(0),P[[23,24],:2].mean(0); hw=head_of(P)[1]
    sure=bool(np.linalg.norm(Sm-Hm)>.8*s*np.linalg.norm(W[[11,12]].mean(0)-W[[23,24]].mean(0)) and hw<.16*mask.shape[0] and abs(Sm[1]-Hm[1])>1.2*abs(Sm[0]-Hm[0]))
    if not sure: lo,hi=max(lo,.8),min(hi,1.05)
    build={**BUILD,**(build or {})}; _,fig=neutral(depth,P,W,mask,**build)
    R=ratios(mask,fig,depth,P,W,s,build); h,w=mask.shape; yy,xx=np.mgrid[0:h,0:w].astype(np.float32)
    dx=np.zeros((h,w),np.float32); dy=dx.copy(); ws=np.full((h,w),1e-3,np.float32); note=[]
    for r in R:
        A,B=r[1],r[2]; ab=B-A; L=np.linalg.norm(ab); u=ab/L; n=np.array([-u[1],u[0]])
        T=((xx-A[0])*u[0]+(yy-A[1])*u[1])/L; U=(xx-A[0])*n[0]+(yy-A[1])*n[1]; t=np.clip(T,0,1)
        if r[0]=="torso":
            row=r[3]; ok=np.isfinite(row).all(1)
            if ok.sum()<4: continue
            tt,ro,rn=row[ok].T; k=np.clip(rn/ro,lo,hi); k=np.convolve(np.pad(k,1,"edge"),[.25,.5,.25],"valid"); ro=np.convolve(np.pad(ro,1,"edge"),[.25,.5,.25],"valid")
            K=np.interp(T,tt,k).astype(np.float32); Ro=np.interp(T,tt,ro).astype(np.float32); t=np.clip(T,0,1.2); note.append("torso "+"/".join(f"{x:.2f}" for x in k[[0,len(k)//2,-1]]))
        else:
            k=float(np.clip(r[4]/r[3],limb,hi)); K=np.full((h,w),k,np.float32); Ro=np.full((h,w),r[3],np.float32); note.append(f"{r[0]} {k:.2f}")
        Rn=Ro*K; au=np.abs(U); far=2.4*np.maximum(Rn,Ro)
        src=np.where(au<=Rn,au/K,np.where(au<far,Ro+(au-Rn)*(far-Ro)/(far-Rn),au)); du=np.sign(U)*(src-au)
        end=np.hypot(U,(T-t)*L)/np.maximum(Rn,1); q=1/(.15+end)**4   # the nearest part decides
        fade=np.clip(1-np.abs(T-t)*L/(1.2*np.maximum(Rn,1)),0,1)
        dx+=q*du*n[0]*fade; dy+=q*du*n[1]*fade; ws+=q
    for i,rad in ((0,.13),(19,.09),(20,.09),(31,.10),(32,.10)):   # head, hands and feet stay as they are
        if P[i,2]>.35:
            q=np.clip(1.6-np.hypot(xx-P[i,0],yy-P[i,1])/(rad*s*(1.6 if i==0 else 1)),0,1)*60; ws+=q
    g=max(3,.03*s); dx=cv2.GaussianBlur(dx/ws,(0,0),g); dy=cv2.GaussianBlur(dy/ws,(0,0),g)
    # only the person changes shape: the place keeps its own lines (fences and benches used to bend along)
    d=depth.astype(np.float32); m=cv2.dilate(mask.astype(np.uint8),np.ones((3,3),np.uint8),iterations=max(2,int(.012*h)))
    warp=lambda x:cv2.remap(x,xx+dx,yy+dy,cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE)
    on=cv2.GaussianBlur(warp(m.astype(np.float32)),(0,0),1.2); was=cv2.GaussianBlur(m.astype(np.float32),(0,0),1.2)
    back=d*(1-was)+fill(d,m>0)*was
    if out is not None: out["outline"]=on>.5   # where she is in the new map
    return warp(d)*on+back*(1-on),", ".join(note)+("" if sure else " (angled view: small changes only)")


def her_map(depth, rgb, build=None):
    """The pose photo's depth map made hers: their hair off, the body reshaped to her build, their chest smoothed.
    -> (map, note, her outline in the new map or None)"""
    from .ghostai_krea2v2_pose import _find
    f = _find(rgb, True)
    if f is None: return depth, "no pose found: the photo's own outline", None
    P, mask, W = f; d = depth.astype(np.float32); notes = []; out = {}
    if TUNE["bald"]:
        try:
            d, mask, n = own_head(d, rgb, P, mask); notes.append(n)
        except Exception as e:
            notes.append(f"hair kept ({e})")
    try:
        d, n = reshape(d, rgb, build, hi=TUNE["hi"], found=(P, mask, W), out=out); notes.append(n)
    except Exception as e:
        notes.append(f"build kept ({e})")
    if TUNE["flat"]:
        try:
            d = own_chest(d, P, mask, TUNE["soft"]); notes.append("chest smoothed")
        except Exception as e:
            notes.append(f"chest kept ({e})")
    return d, " | ".join(notes), out.get("outline", mask)
