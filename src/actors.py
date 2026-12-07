from __future__ import annotations

import cv2
import numpy as np

SELF_RANGE = ((85, 130, 140), (112, 255, 255))
FOE_RANGE = ((0, 150, 160), (22, 255, 255))


def _blobs(img: np.ndarray, rng, y0: int = 380):
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    lo, hi = rng
    m = cv2.inRange(hsv, lo, hi)
    m[:y0, :] = 0
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
    n, _, st, ce = cv2.connectedComponentsWithStats(m)
    out = []
    for i in range(1, n):
        x, y, w, h, a = st[i]
        out.append({"cx": int(ce[i][0]), "cy": int(ce[i][1]), "w": int(w), "h": int(h), "area": int(a)})
    return out


def find_self(img: np.ndarray):
    h, w = img.shape[:2]
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    blue = cv2.inRange(hsv, (85, 130, 140), (112, 255, 255))
    cands = []
    for b in _blobs(img, SELF_RANGE, 500):
        if not (500 <= b["cy"] and 2000 <= b["area"] <= 9000):
            continue
        if not (1.4 <= b["w"] / max(1, b["h"]) <= 3.6):
            continue
        if b["cx"] >= w * 0.62:
            continue
        x0 = int(b["cx"] - b["w"] / 2); y0 = int(b["cy"] - b["h"] / 2)
        patch = blue[max(0, y0):y0 + b["h"], max(0, x0):x0 + b["w"]]
        if patch.size == 0 or (patch > 0).mean() < 0.22:
            continue
        if b["w"] < 120:
            continue
        b["blue_ratio"] = round(float((patch > 0).mean()), 2)
        cands.append(b)
    if not cands:
        return None
    return max(cands, key=lambda b: b["cy"])


def find_foe(img: np.ndarray):
    cands = [b for b in _blobs(img, FOE_RANGE, 460)
             if 1500 <= b["area"] and b["w"] / max(1, b["h"]) >= 1.4 and 480 <= b["cy"] <= 700]
    if not cands:
        return None
    return max(cands, key=lambda b: b["area"])


def locate(img: np.ndarray) -> dict:
    s, f = find_self(img), find_foe(img)
    return {"self": (s["cx"], s["cy"]) if s else None,
            "foe": (f["cx"], f["cy"]) if f else None,
            "self_area": s["area"] if s else 0,
            "foe_area": f["area"] if f else 0}
