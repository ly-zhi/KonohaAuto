from __future__ import annotations
import json
from pathlib import Path
import cv2, numpy as np
ROOT = Path(__file__).resolve().parents[1]
TDIR = ROOT/"config/atlas/_global/rare_tasks"
_cache = None

def _tpls():
    global _cache
    if _cache is not None: return _cache
    names = json.loads((TDIR/"names.json").read_text(encoding="utf-8"))
    out = {}
    for k, cn in names.items():
        p = TDIR/f"{k}.png"
        if not p.exists(): continue
        arr = np.frombuffer(p.read_bytes(), np.uint8)
        im = cv2.imdecode(arr, cv2.IMREAD_GRAYSCALE)
        if im is not None: out[cn] = im
    _cache = out
    return out

def identify(im, bx, by, x0=0, x1=340, pad=85, scales=(0.55,0.65,0.75,0.85,1.0,1.2,1.4)):
    H, W = im.shape[:2]
    ya, yb = max(0, by-pad), min(H, by+pad)
    roi = cv2.cvtColor(im[ya:yb, x0:x1], cv2.COLOR_BGR2GRAY)
    if roi.size == 0: return ("UNKNOWN", 0.0)
    best = ("UNKNOWN", -1.0)
    for cn, t in _tpls().items():
        for s in scales:
            tt = cv2.resize(t, None, fx=s, fy=s)
            if tt.shape[0] >= roi.shape[0]+2 or tt.shape[1] >= roi.shape[1]+2: continue
            sc = float(cv2.minMaxLoc(cv2.matchTemplate(roi, tt, cv2.TM_CCOEFF_NORMED))[1])
            if sc > best[1]: best = (cn, sc)
    return best

def accept_buttons(texts):
    return [(int(t[1]), int(t[2])) for t in texts if t[0].strip() in ("接取","接受","接 取")]
