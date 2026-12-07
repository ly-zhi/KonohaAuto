from __future__ import annotations

import re

import cv2
import numpy as np


PALETTES = {
    "orange": [(8, 30, 150, 160)],
    "red": [(0, 8, 150, 150), (170, 180, 150, 150)],
    "gold": [(18, 35, 120, 180)],
}

_OCR = None


def _ocr():
    global _OCR
    if _OCR is None:
        try:
            from rapidocr_onnxruntime import RapidOCR
            _OCR = RapidOCR()
        except Exception:
            _OCR = False
    return _OCR or None


def _blocks(frame: np.ndarray, colors: str, y_min: int = 0):
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    mask = np.zeros(frame.shape[:2], np.uint8)
    for (h0, h1, s0, v0) in PALETTES.get(colors, PALETTES["orange"]):
        mask |= cv2.inRange(hsv, (h0, s0, v0), (h1, 255, 255))
    if y_min:
        mask[:y_min, :] = 0
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    n, _, st, ce = cv2.connectedComponentsWithStats(mask)
    out = []
    for i in range(1, n):
        x, y, w, h, area = st[i]
        if area < 3000 or w < 70 or h < 26:
            continue
        ratio = w / max(1, h)
        if not (1.6 <= ratio <= 6.5):
            continue
        fill = area / float(w * h)
        if fill < 0.55:
            continue
        out.append((x, y, w, h, area, float(fill)))
    out.sort(key=lambda r: -r[4])
    return out


def find_button(frame: np.ndarray, text: str | None = None, colors: str = "orange",
                y_min: int = 0, min_score: float = 0.5):
    blocks = _blocks(frame, colors, y_min)
    if not blocks:
        return None
    engine = _ocr() if text else None
    if engine is not None:
        results, _ = engine(frame)
        words = []
        for item in results or []:
            box, txt, conf = item[0], item[1], float(item[2])
            xs = [p[0] for p in box]
            ys = [p[1] for p in box]
            words.append((txt, min(xs), min(ys), max(xs), max(ys), conf))
        for bx, by, bw, bh, area, _fill in blocks:
            cx, cy = bx + bw / 2, by + bh / 2
            for txt, x0, y0, x1, y1, conf in words:
                if text and text in txt and conf >= min_score:
                    tx, ty = (x0 + x1) / 2, (y0 + y1) / 2
                    if bx - 10 <= tx <= bx + bw + 10 and by - 10 <= ty <= by + bh + 10:
                        return int(tx), int(ty), conf
    bx, by, bw, bh, area, _fill = blocks[0]
    return int(bx + bw / 2), int(by + bh / 2), 0.0


def list_buttons(frame: np.ndarray, colors: str = "orange", y_min: int = 0):
    return [{"x": x, "y": y, "w": w, "h": h, "area": area, "fill": round(f, 2)}
            for x, y, w, h, area, f in _blocks(frame, colors, y_min)]
