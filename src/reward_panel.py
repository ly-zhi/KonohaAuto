from __future__ import annotations
import re

import time

from src.device import AdbDevice
from src.landing import resolve
from src.textmap import read, scene

BOX_LABELS = {"10", "40", "80", "100"}




BOX_CENTERS = {"10": (512, 569), "40": (731, 569), "80": (1043, 569), "100": (1209, 569)}
BOX_Y_RANGE = (575, 640)
CARD_Y_RANGE = (300, 360)
BTN_Y_RANGE = (415, 470)


def _digits(texts, y0, y1):
    out = []
    for t in texts:
        s = t.text.strip().replace(" ", "")
        if s in BOX_LABELS and y0 <= t.cy <= y1:
            out.append(t)
    return sorted(out, key=lambda z: z.cx)


def read_panel(dev) -> dict:
    im = dev.grab().image
    ts = read(im)
    page = scene(ts)[0]


    act = None
    for t in ts:
        s = t.text.replace(" ", "")
        if "/" in s and len(s) <= 10 and 660 <= t.cy <= 706:
            act = s
            break
    if act is None:
        for t in ts:
            s = t.text.replace(" ", "")
            if "活跃" in s and "/" in s:
                act = s

    cards = []
    for c in [t for t in ts if CARD_Y_RANGE[0] <= t.cy <= CARD_Y_RANGE[1]]:
        near = [b for b in ts if "前往" in b.text and abs(b.cx - c.cx) < 120
                and BTN_Y_RANGE[0] <= b.cy <= BTN_Y_RANGE[1]]
        cards.append({"title": c.text, "x": int(c.cx), "has_button": bool(near)})

    boxes = _digits(ts, *BOX_Y_RANGE)
    return {"page": page, "active": act, "cards": cards,
            "boxes": [{"label": b.text, "x": int(b.cx), "y": int(b.cy)} for b in boxes],
            "texts": [t.text for t in ts]}


def _confirm_if_any(dev, wait: float = 1.6) -> bool:
    time.sleep(wait)
    im = dev.grab().image
    ts = read(im)
    for kw in ("确定", "确认", "领取"):
        r = resolve(im, ts, kw)
        if r:
            dev.tap(r[0], r[1])
            time.sleep(1.4)
            return True
    return False


BOX_TPL_DIR = "_global/boxes"


def box_state(dev_or_frame, label: str, x: int, y: int):
    import cv2
    from pathlib import Path as _P
    import numpy as _np
    frame = dev_or_frame if isinstance(dev_or_frame, _np.ndarray) else dev_or_frame.grab().image
    g = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    base = _P(__file__).resolve().parents[1] / "config/atlas"
    best = ("unknown", 0.0)
    for state in ("claimed", "unclaimed", "locked"):
        p = base / BOX_TPL_DIR / f"{label}_{state}.png"
        if not p.exists():
            continue
        tpl = cv2.imread(str(p), cv2.IMREAD_GRAYSCALE)
        if tpl is None:
            continue
        x0, y0 = max(0, x - 60), max(0, y - 95)
        roi = g[y0:y0 + tpl.shape[0] + 40, x0:x0 + tpl.shape[1] + 40]
        if roi.shape[0] < tpl.shape[0] or roi.shape[1] < tpl.shape[1]:
            continue
        sc = float(cv2.minMaxLoc(cv2.matchTemplate(roi, tpl, cv2.TM_CCOEFF_NORMED))[1])
        if sc > best[1]:
            best = (state, sc)
    return best


def claim_boxes(dev, info: dict | None = None, limit: int = 4) -> list[dict]:
    import numpy as np
    info = info or read_panel(dev)
    done = []
    for b in info["boxes"][:limit]:
        im0 = dev.grab().image
        y0, y1 = b["y"] - 85, b["y"] - 15
        x0, x1 = b["x"] - 45, b["x"] + 45
        crop0 = im0[y0:y1, x0:x1].astype(np.int16)

        dev.tap(b["x"], b["y"] - 45)
        time.sleep(2.0)
        im1 = dev.grab().image
        ts = read(im1)
        popup = any(("×" in t.text or "x" in t.text.lower()) and any(ch.isdigit() for ch in t.text)
                    for t in ts)
        crop1 = im1[y0:y1, x0:x1]
        diff = float(np.mean(np.abs(crop0 - crop1.astype(np.int16)))) if crop1.shape == crop0.shape else 0.0
        ok = popup or diff > 5.0
        done.append({"label": b["label"], "claimed": ok, "diff": round(diff, 1), "popup": popup})

        dev.tap(200, 120)
        time.sleep(1.2)
    return done


def goto_card(dev, keyword: str, x_tol: int = 120, max_swipes: int = 4) -> bool:
    for _ in range(max_swipes + 1):
        im = dev.grab().image
        ts = read(im)
        cards = [t for t in ts if keyword in t.text and CARD_Y_RANGE[0] <= t.cy <= CARD_Y_RANGE[1]]
        btns = [t for t in ts if "前往" in t.text and BTN_Y_RANGE[0] <= t.cy <= BTN_Y_RANGE[1]]
        for c in cards:
            near = [b for b in btns if abs(b.cx - c.cx) < x_tol]
            if near:
                b = min(near, key=lambda z: abs(z.cx - c.cx))
                dev.tap(int(b.cx), int(b.cy))
                time.sleep(2.8)
                return True
        dev.swipe(950, 330, 300, 330, 500)
        time.sleep(1.4)
    return False


def claim_all_boxes(dev, min_active: int = 100, wait: float = 1.9):
    from src.textmap import read
    info = read_panel(dev)
    act = info.get("active") or ""
    try:
        cur = int(act.split("/")[0])
    except Exception:
        return False, act, []
    if cur < min_active:
        return False, act, []

    results = []
    for lab, (x, y) in BOX_CENTERS.items():
        dev.tap(x, y)
        time.sleep(wait)

        dev.tap(240, 140)
        time.sleep(0.8)
        results.append({"box": lab, "at": (x, y)})
    return True, act, results










ACTIVE_TOTAL = 500


def daily_active(texts):
    for t in texts:
        s = getattr(t, "text", str(t)).replace(" ", "")
        m = re.search(r"(\d{1,3})/(\d{2,4})", s)
        if not m:
            continue
        num, den = int(m.group(1)), int(m.group(2))
        if den == ACTIVE_TOTAL or "活跃度" in s:
            return num, den, s
    return None


def card_button(texts, card_kw, y_min=400, y_max=480, x_tol=60):
    cards = [t for t in texts if card_kw in getattr(t, "text", "") and 290 <= t.cy <= 345]
    btns = [t for t in texts if "前往" in getattr(t, "text", "") and y_min <= t.cy <= y_max]
    if not cards or not btns:
        return None
    c = cards[0]
    near = [b for b in btns if abs(b.cx - c.cx) <= x_tol]
    if not near:
        return None
    b = min(near, key=lambda z: abs(z.cx - c.cx))
    return int(b.cx), int(b.cy), getattr(c, "text", "")
