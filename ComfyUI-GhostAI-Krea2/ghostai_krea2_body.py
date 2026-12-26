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


def _capsule(yy, xx, a, b, ra, rb):
    ab = b - a; t = np.clip(((xx - a[0]) * ab[0] + (yy - a[1]) * ab[1]) / max(float(ab @ ab), 1e-6), 0, 1)
    dist = np.hypot(xx - a[0] - t * ab[0], yy - a[1] - t * ab[1]); r = ra + (rb - ra) * t
    return t, np.clip(1 - (dist / np.maximum(r, 1e-6)) ** 2, 0, None), dist <= r


def neutral(d, P, W, mask, grow=.03, arm=1., leg=1., calf=1., hip=1., waist=1.):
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
        k = np.interp(t, [0, .3, .65, 1], [.92, .72, .60, .95]); rad = np.interp(t, [0, .3, .65, 1], [.055, .092, .078 * waist, .088 * hip])
        zt = (z(11) + z(12)) / 2 * (1 - t) + (z(23) + z(24)) / 2 * t
        cap(c + (l - c) * k, c + (r - c) * k, rad, rad, zt, zt)
    head = (P[7, :2] + P[8, :2]) / 2; neck = sh.mean(0); up = (head - neck) / max(np.linalg.norm(head - neck), 1e-6)
    zh = z(0) if known[0] is not None else z(7); q = head_scale(P, W, s) / s   # the head keeps the size it has in the photo (close to the camera in a selfie)
    cap(neck, head, .050, .050 * q, (z(11) + z(12)) / 2, zh); cap(head - up * .03 * s * q, head + up * .05 * s * q, .085 * q, .092 * q, zh, zh)
    fig = np.max(parts, 0); on = fig >= 0
    out = np.where(on, np.clip(fig, 0, 1), out).astype(np.float32)
    return out.astype(np.float32), on



BUILD=dict(arm=.93,leg=1.02,calf=1.02,hip=1.02,waist=.86)   # measured on her finished photos (12-26)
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
def ratios(mask,fig,d,P,W,s,jump=.05):
    """per part: (points along its bone, half widths in the photo, half widths she'd have)"""
    out=[]
    def seen(i): 
        h,w=mask.shape; x,y=P[i,:2]; return 0<=x<w and 0<=y<h and (P[i,2]>.35 or mask[int(y),int(x)])
    ka=dict(arm=("arm","arm"),fore=("arm","arm"),leg=("leg","calf"),calf=("calf","calf"))
    for name,a,b in PARTS:
        if not(seen(a) and seen(b)): continue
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
        ra,rb=SEG[(a,b)]; k1,k2=(BUILD.get(x,1.) for x in ka[name]); want=(ra*k1+rb*k2)/2*s*UNDER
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
def reshape(depth,rgb,lo=.55,hi=1.15,full=True):
    from .ghostai_krea2_pose import _find
    f=_find(rgb,True)
    if f is None: return depth,"no pose"
    P,mask,W=f; s=scale_px(P,W)
    if s is None: return depth,"no scale"
    _,fig=neutral(depth,P,W,mask,**BUILD)
    R=ratios(mask,fig,depth,P,W,s); h,w=mask.shape; yy,xx=np.mgrid[0:h,0:w].astype(np.float32)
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
            k=float(np.clip(r[4]/r[3],lo,hi)); K=np.full((h,w),k,np.float32); Ro=np.full((h,w),r[3],np.float32); note.append(f"{r[0]} {k:.2f}")
        Rn=Ro*K; au=np.abs(U); far=2.4*np.maximum(Rn,Ro)
        src=np.where(au<=Rn,au/K,np.where(au<far,Ro+(au-Rn)*(far-Ro)/(far-Rn),au)); du=np.sign(U)*(src-au)
        end=np.hypot(U,(T-t)*L)/np.maximum(Rn,1); q=1/(.15+end)**4   # the nearest part decides
        fade=np.clip(1-np.abs(T-t)*L/(1.2*np.maximum(Rn,1)),0,1)
        dx+=q*du*n[0]*fade; dy+=q*du*n[1]*fade; ws+=q
    for i,rad in ((0,.13),(19,.09),(20,.09),(31,.10),(32,.10)):   # head, hands and feet stay as they are
        if P[i,2]>.35:
            q=np.clip(1.6-np.hypot(xx-P[i,0],yy-P[i,1])/(rad*s*(1.6 if i==0 else 1)),0,1)*60; ws+=q
    g=max(3,.03*s); dx=cv2.GaussianBlur(dx/ws,(0,0),g); dy=cv2.GaussianBlur(dy/ws,(0,0),g)
    out=cv2.remap(depth.astype(np.float32),xx+dx,yy+dy,cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE)
    return out,", ".join(note)
