from __future__ import annotations

import time

import cv2
import numpy as np

OFF_TPL = "config/atlas/_global/auto_off.png"


def _read(frame):
    from src.ocr import all_text
    try:
        return all_text(frame)
    except Exception:
        return []


def locate_auto(frame, texts=None):
    from src.ocr import all_text
    try:
        for txt, cx, cy, conf, box in all_text(frame):
            if "自动" in txt and conf > 0.45:
                w = (box[2] - box[0])
                h = (box[3] - box[1])

                return int(cx), int(cy - h * 1.6), int(max(w, h) * 1.2)
    except Exception:
        pass

    tpl = cv2.imread(OFF_TPL, cv2.IMREAD_GRAYSCALE)
    if tpl is not None:
        g = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        res = cv2.matchTemplate(g, tpl, cv2.TM_CCOEFF_NORMED)
        _, mx, _, loc = cv2.minMaxLoc(res)
        if mx >= 0.5:
            h, w = tpl.shape
            return loc[0] + w // 2, loc[1] + h // 2, max(w, h)
    return None


def _roi(frame, cx, cy, r):
    h, w = frame.shape[:2]
    return frame[max(0, cy - r):min(h, cy + r), max(0, cx - r):min(w, cx + r)]


def _star_mask(roi, inner: float = 0.78):
    g = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
    thr = max(120, int(np.percentile(g, 78)))
    binm = (g >= thr).astype(np.uint8)
    h, w = binm.shape
    yy, xx = np.ogrid[:h, :w]
    cyc, cxc = h / 2, w / 2
    rad = inner * min(h, w) / 2
    circle = ((yy - cyc) ** 2 + (xx - cxc) ** 2) <= rad ** 2
    return (binm & circle.astype(np.uint8))


def _iou(a, b):
    inter = int(np.logical_and(a, b).sum())
    union = int(np.logical_or(a, b).sum())
    return inter / union if union else 1.0


def is_auto_on(dev, n: int = 3, interval: float = 0.25,
               thr_rot: float = 8.0, thr_static: float = 3.0):
    im0 = dev.grab().image
    ts = [(t[0] if isinstance(t, (tuple, list)) else t.text) for t in _read(im0)]
    if any("资源加载" in t for t in ts) or any("等待结算" in t for t in ts):
        return "unknown", {"reason": "非战斗画面", "texts": ts[:6]}
    if any("自动战斗中" in t for t in ts):
        return "on", {"evidence": "文字：自动战斗中"}
    frames = []
    for i in range(n):
        frames.append(dev.grab().image)
        if i < n - 1:
            time.sleep(interval)

    loc = locate_auto(frames[0])
    if not loc:
        return "unknown", {"reason": "未找到自动按钮"}

    cx, cy, size = loc
    r = max(24, size // 2)
    rois = [_roi(f, cx, cy, r) for f in frames]
    rois = [r_ for r_ in rois if r_.size > 0 and r_.shape == rois[0].shape]

    masks = [_star_mask(r_) for r_ in rois]
    ious = []
    for i in range(len(masks)):
        for j in range(i + 1, len(masks)):
            ious.append(_iou(masks[i], masks[j]))

    motion = (1.0 - min(ious)) * 100 if ious else 0.0
    diffs = [round((1 - v) * 100, 2) for v in ious]

    tpl_score = None
    tpl = cv2.imread(OFF_TPL, cv2.IMREAD_GRAYSCALE)
    if tpl is not None:
        g = cv2.cvtColor(frames[0], cv2.COLOR_BGR2GRAY)
        x0, y0 = max(0, cx - r * 2), max(0, cy - r * 2)
        roi = g[y0:y0 + tpl.shape[0] + 40, x0:x0 + tpl.shape[1] + 40]
        if roi.shape[0] >= tpl.shape[0] and roi.shape[1] >= tpl.shape[1]:
            tpl_score = float(cv2.minMaxLoc(cv2.matchTemplate(roi, tpl, cv2.TM_CCOEFF_NORMED))[1])

    metrics = {"center": (cx, cy), "r": r, "motion": round(motion, 2),
               "pair_diffs": [round(d, 2) for d in diffs], "tpl_off": tpl_score}

    if motion >= thr_rot:
        return "on", metrics
    if motion <= thr_static:
        return "off", metrics
    return "unknown", metrics


def enable_auto(dev, tries: int = 3) -> bool:
    for _ in range(tries):
        state, m = is_auto_on(dev)
        if state == "on":
            return True
        if state == "unknown":
            continue
        loc = locate_auto(dev.grab().image)
        if not loc:
            return False
        dev.tap(loc[0], loc[1])
        time.sleep(1.0)
    return is_auto_on(dev)[0] == "on"
