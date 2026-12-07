from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SIG = ROOT / "config/text_scenes.yaml"

_ENGINE = None
_SIG_CACHE: dict | None = None


def _engine():
    global _ENGINE
    if _ENGINE is None:
        try:
            from rapidocr_onnxruntime import RapidOCR
            _ENGINE = RapidOCR()
        except Exception:
            _ENGINE = False
    return _ENGINE or None


@dataclass
class Text:
    text: str
    cx: float
    cy: float
    w: float
    h: float
    conf: float
    angle: int = 0

    @property
    def box(self):
        return (self.cx - self.w / 2, self.cy - self.h / 2,
                self.cx + self.w / 2, self.cy + self.h / 2)


def _ocr(img) -> list[tuple[str, float, float, float, float, float]]:
    eng = _engine()
    if eng is None:
        return []
    res, _ = eng(img)
    out = []
    for item in res or []:
        box, txt, conf = item[0], str(item[1]), float(item[2])
        xs = [p[0] for p in box]
        ys = [p[1] for p in box]
        out.append((txt, (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2,
                    max(xs) - min(xs), max(ys) - min(ys), conf))
    return out


def _keep_cjk(s: str) -> str:
    return "".join(ch for ch in s if "\u4e00" <= ch <= "\u9fff" or ch.isalnum())


def read(frame: np.ndarray, vertical_retry: bool = True) -> list[Text]:
    base = _ocr(frame)
    texts: list[Text] = []
    for txt, cx, cy, w, h, conf in base:
        texts.append(Text(txt.strip(), cx, cy, w, h, conf))

    if vertical_retry:
        for t in list(texts):
            if not (t.h > 1.9 * max(1, t.w) and t.h > 26):
                continue
            pad = 6
            x0, y0 = int(max(0, t.cx - t.w / 2 - pad)), int(max(0, t.cy - t.h / 2 - pad))
            x1, y1 = int(min(frame.shape[1], t.cx + t.w / 2 + pad)), int(min(frame.shape[0], t.cy + t.h / 2 + pad))
            crop = frame[y0:y1, x0:x1]
            if crop.size == 0:
                continue
            best = (t.text, t.conf, t.angle)
            for ang, code in ((90, cv2.ROTATE_90_CLOCKWISE), (-90, cv2.ROTATE_90_COUNTERCLOCKWISE)):
                rot = cv2.rotate(crop, code)
                r = _ocr(rot)
                if not r:
                    continue
                txt2 = max(r, key=lambda z: z[5])
                if txt2[5] > best[1] + 0.05:
                    best = (txt2[0].strip(), txt2[5], ang)
            if best[2] != 0:
                t.text, t.conf, t.angle = best
                if best[2] == 90:
                    t.w, t.h = t.h, t.w
    return [t for t in texts if _keep_cjk(t.text)]


def render(texts: list[Text], size=(1280, 720)) -> np.ndarray:
    canvas = np.full((size[1], size[0], 3), 24, np.uint8)
    for t in texts:
        x0, y0, x1, y1 = [int(v) for v in t.box]
        cv2.rectangle(canvas, (x0, y0), (x1, y1), (60, 180, 90), 1)
        cv2.putText(canvas, t.text[:12], (x0, max(12, y0 - 3)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.42, (230, 230, 230), 1, cv2.LINE_AA)
    return canvas


def load_sig(path: Path | None = None) -> dict:
    global _SIG_CACHE
    if _SIG_CACHE is not None and path is None:
        return _SIG_CACHE
    p = path or SIG
    data = {"scenes": {}}
    if p.exists():
        raw = p.read_text(encoding="utf-8")
        try:
            import yaml as _y
            data = _y.safe_load(raw) or data
        except Exception:
            data = json.loads(raw)
    if path is None:
        _SIG_CACHE = data
    return data


def _hit(key: str, texts: list[Text], thr: float = 0.72) -> bool:
    from difflib import SequenceMatcher
    for t in texts:
        if key in t.text:
            return True
    for t in texts:
        if len(t.text) >= 2 and SequenceMatcher(None, key, t.text).ratio() >= thr:
            return True
    return False


def scene(texts: list[Text], sig: dict | None = None) -> tuple[str, float, dict]:
    sig = sig or load_sig()
    best = ("UNKNOWN", 0.0, {})
    for name, spec in sig.get("scenes", {}).items():
        req = spec.get("required", [])
        anyk = spec.get("required_any", [])
        opt = spec.get("optional", [])
        forb = spec.get("forbidden", [])
        if any(_hit(k, texts) for k in forb):
            continue
        hit_req = [k for k in req if _hit(k, texts)]
        if len(hit_req) < len(req):
            continue
        hit_any = [k for k in anyk if _hit(k, texts)]
        if len(hit_any) < int(spec.get("required_any_min", 0 if not anyk else 1)):
            continue
        hit_opt = [k for k in opt if _hit(k, texts)]
        score = 1.0 + 0.6 * (len(req) + len(hit_any)) + 0.4 * (len(hit_opt) / max(1, len(opt)))
        if score > best[1]:
            best = (name, score, {"required": hit_req, "any": hit_any, "optional": hit_opt})
    return best


def find(texts: list[Text], keyword: str, prefer: str = "longest"):
    cands = [t for t in texts if keyword in t.text]
    if not cands:
        return None
    if prefer == "top":
        t = min(cands, key=lambda z: z.cy)
    elif prefer == "conf":
        t = max(cands, key=lambda z: z.conf)
    else:
        t = max(cands, key=lambda z: len(z.text))
    return int(t.cx), int(t.cy), t.conf


def click(dev, texts: list[Text], keyword: str, prefer: str = "longest") -> bool:
    hit = find(texts, keyword, prefer)
    if not hit:
        return False
    dev.tap(hit[0], hit[1])
    return True


def read_vertical_bands(frame, bands=None, scale: float = 2.0):
    import cv2 as _cv
    H, W = frame.shape[:2]
    bands = bands or [(0, 100, int(W * 0.28), 560), (int(W * 0.72), 60, W, 420)]
    out = []
    for (x0, y0, x1, y1) in bands:
        band = frame[y0:y1, x0:x1]
        if band.size == 0:
            continue
        for code, rot_kind in ((_cv.ROTATE_90_COUNTERCLOCKWISE, "ccw"), (_cv.ROTATE_90_CLOCKWISE, "cw")):
            rot = _cv.rotate(band, code)
            up = _cv.resize(rot, None, fx=scale, fy=scale, interpolation=_cv.INTER_CUBIC)
            for txt, cx, cy, w, h, conf in _ocr(up):
                cx, cy = cx / scale, cy / scale
                rh, rw = rot.shape[:2]
                if rot_kind == "ccw":
                    ox, oy = x0 + cy, y1 - cx
                else:
                    ox, oy = x0 + (rh - cy), y0 + cx
                out.append((txt, ox, oy, conf))
    return out
