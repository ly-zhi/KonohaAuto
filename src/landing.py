from __future__ import annotations

from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
_MODEL = None


def _model():
    global _MODEL
    if _MODEL is None:
        try:
            from ultralytics import YOLO
            p = ROOT / "models/detector.pt"
            _MODEL = YOLO(str(p)) if p.exists() else False
        except Exception:
            _MODEL = False
    return _MODEL or None


def boxes(frame) -> list[tuple[str, tuple[float, float, float, float], float]]:
    m = _model()
    if m is None:
        return []
    r = m.predict(frame, imgsz=512, conf=0.40, verbose=False)[0]
    out = []
    for xyxy, cls, cf in zip(r.boxes.xyxy.tolist(), r.boxes.cls.tolist(), r.boxes.conf.tolist()):
        out.append((m.names[int(cls)], tuple(xyxy), float(cf)))
    return out


def _contains(outer, inner, tol: int = 4) -> bool:
    ox0, oy0, ox1, oy1 = outer
    ix0, iy0, ix1, iy1 = inner
    return ox0 - tol <= ix0 and oy0 - tol <= iy0 and ox1 + tol >= ix1 and oy1 + tol >= iy1


def resolve(frame, texts, keyword: str, prefer: str = "auto"):
    cands = [t for t in texts if keyword in t.text]
    if not cands:
        return None
    bs = [b for b in boxes(frame) if b[0] == "btn_primary"]

    if prefer == "auto":
        inside = []
        for t in cands:
            for _n, box, cf in bs:
                if _contains(box, t.box):
                    inside.append((t.conf + cf, t, box))
                    break
        if inside:
            _score, t, box = max(inside, key=lambda z: z[0])
            x0, y0, x1, y1 = box
            return int((x0 + x1) / 2), int((y0 + y1) / 2), "box"
        t = max(cands, key=lambda z: z.conf)
        return int(t.cx), int(t.cy), "text"

    from src.textmap import find
    hit = find(texts, keyword, prefer)
    tx, ty, _c = hit
    for _n, box, _cf in bs:
        x0, y0, x1, y1 = box
        if x0 - 10 <= tx <= x1 + 10 and y0 - 10 <= ty <= y1 + 10:
            return int((x0 + x1) / 2), int((y0 + y1) / 2), "box"
    return tx, ty, "text"


def open_card(dev, keyword: str, max_swipes: int = 4, card_y: int = 330,
              btn_words: tuple[str, ...] = ("立刻前往", "立即前往"), x_tol: int = 120):
    from src.textmap import read
    for i in range(max_swipes + 1):
        im = dev.grab().image
        ts = read(im)
        cards = [t for t in ts if keyword in t.text and abs(t.cy - card_y) < 60]
        btns = [t for t in ts if any(w in t.text for w in btn_words) and abs(t.cy - card_y) < 140]
        for c in cards:
            near = [b for b in btns if abs(b.cx - c.cx) < x_tol]
            if near:
                b = min(near, key=lambda z: abs(z.cx - c.cx))
                dev.tap(int(b.cx), int(b.cy))
                return ts, True
        dev.swipe(950, card_y, 300, card_y, 500)
        import time as _t; _t.sleep(1.4)
    return read(dev.grab().image), False









FORBIDDEN = [
    ("bottom_bar", 0, 600, 1280, 720),
    ("left_edge", 0, 0, 90, 720),
]


def safe_to_tap(x: int, y: int):
    for name, x0, y0, x1, y1 in FORBIDDEN:
        if x0 <= x <= x1 and y0 <= y <= y1:
            return False, name
    return True, ""


def safe_tap(dev, x: int, y: int):
    ok, why = safe_to_tap(int(x), int(y))
    if not ok:
        print(f"[guard] 拒绝点击 ({x},{y}) —— 位于禁区 {why}", flush=True)
        return False
    dev.tap(int(x), int(y))
    return True
