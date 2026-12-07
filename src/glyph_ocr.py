from __future__ import annotations
import pickle
from pathlib import Path
import cv2, numpy as np

ROOT = Path(__file__).resolve().parents[1]
_BANK = None; _LAB = None; _F = None; _OWN = None; _LEX = None
MIN_SCORE = 0.95

def _load():
    global _BANK, _LAB, _F, _OWN, _LEX
    if _BANK is not None: return
    _BANK = pickle.load(open(ROOT/"config/glyphs/bank_v2.pkl","rb"))
    _LAB = [l for l in _BANK if len(_BANK[l]) >= 3]
    def feat(img):
        g = img.astype(np.float32); g -= g.mean(); n = np.linalg.norm(g)
        return (g/n).ravel() if n > 1e-6 else None
    mats = []
    for l in _LAB:
        arr = [feat(s) for s in _BANK[l][:10]]
        arr = [a for a in arr if a is not None]
        mats.append(np.stack(arr)); 
    _F = np.vstack(mats)
    _OWN = np.concatenate([[l]*len(m) for l, m in zip(_LAB, mats)])
    p = ROOT/"config/glyphs/lexicon.txt"
    _LEX = [w.strip() for w in p.read_text(encoding="utf-8").splitlines() if w.strip()] if p.exists() else []

def _bin(g):
    _, b = cv2.threshold(cv2.GaussianBlur(g,(3,3),0),0,255,cv2.THRESH_BINARY+cv2.THRESH_OTSU)
    return 255-b if (b>0).mean() > 0.55 else b

def segment(gray, scale=3.0):
    g = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    b = _bin(g); H = b.shape[0]
    proj = (b>0).sum(0).astype(np.float32)
    if proj.max() == 0: return []
    on = proj > max(1.0, proj.max()*0.05)
    segs, s = [], None
    for i, v in enumerate(on):
        if v and s is None: s = i
        elif not v and s is not None:
            if i-s >= 3: segs.append((s,i))
            s = None
    if s is not None: segs.append((s,len(on)))
    out = []
    for a,c in segs:
        if c-a < 3 or c-a > H*1.8: continue
        sub = b[:,a:c]; ys = np.nonzero((sub>0).any(1))[0]
        if len(ys) == 0 or ys[-1]-ys[0] < 8: continue
        out.append(cv2.resize(sub[ys[0]:ys[-1]+1,:],(32,32),interpolation=cv2.INTER_AREA))
    return out

def _char(img):
    def feat(g):
        g = g.astype(np.float32); g -= g.mean(); n = np.linalg.norm(g)
        return (g/n).ravel() if n > 1e-6 else None
    f = feat(img)
    if f is None: return "?", 0.0
    v = _F @ f; j = int(np.argmax(v))
    return _OWN[j], float(v[j])

def read_line(img, box, ocr_text: str, rot=False):
    _load()
    fixed = _lexicon_fix(ocr_text)
    if fixed in (_LEX or []):
        return fixed
    ocr_text = fixed
    x0,y0,x1,y1 = [int(v) for v in box]
    g = cv2.cvtColor(img[max(0,y0):y1, max(0,x0):x1], cv2.COLOR_BGR2GRAY)
    if g.size == 0: return ocr_text
    if rot: g = cv2.rotate(g, cv2.ROTATE_90_CLOCKWISE)
    segs = segment(g)
    if len(segs) != len(ocr_text): return ocr_text
    out = []
    for i,(s,ch) in enumerate(zip(segs, ocr_text)):
        if not ('\u4e00' <= ch <= '\u9fff'): out.append(ch); continue
        gc, sc = _char(s)
        out.append(gc if (sc >= MIN_SCORE and gc != "?") else ch)
    res = "".join(out)
    return _lexicon_fix(res)

def _lexicon_fix(s: str) -> str:
    if not _LEX or len(s) < 2: return s
    if s in _LEX: return s
    best, bd = s, 99
    for w in _LEX:
        if len(w) != len(s): continue
        d = _edit(s, w)
        if d < bd: best, bd = w, d
    return best if bd <= 1 else s

def _edit(a: str, b: str) -> int:
    prev = list(range(len(b)+1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j]+1, cur[j-1]+1, prev[j-1]+(ca != cb)))
        prev = cur
    return prev[-1]
