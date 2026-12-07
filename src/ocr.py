from __future__ import annotations

_ENGINE = None


def _engine():
    global _ENGINE
    if _ENGINE is None:
        try:
            from rapidocr_onnxruntime import RapidOCR
            _ENGINE = RapidOCR()
        except Exception:
            _ENGINE = False
    return _ENGINE or None


def all_text(frame):
    eng = _engine()
    if eng is None:
        return []
    res, _ = eng(frame)
    out = []
    for item in res or []:
        box, txt, conf = item[0], item[1], float(item[2])
        xs = [p[0] for p in box]
        ys = [p[1] for p in box]
        out.append((txt, (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, conf,
                    (min(xs), min(ys), max(xs), max(ys))))
    return out


def find_text(frame, needle: str, min_conf: float = 0.5):
    cands = [t for t in all_text(frame) if needle in t[0] and t[3] >= min_conf]
    if not cands:
        return None

    cands.sort(key=lambda t: (-t[3], len(t[0])))
    _, x, y, conf, _ = cands[0]
    return int(x), int(y), conf
