from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
ATLAS = ROOT / "config/atlas"
INDEX = ATLAS / "index.json"


class Atlas:
    def __init__(self, atlas_dir: Path | None = None):
        self.dir = atlas_dir or ATLAS
        self.index = json.loads(INDEX.read_text(encoding="utf-8")) if INDEX.exists() else {}
        self._tpl: dict[str, np.ndarray] = {}


    def _load(self, rel: str) -> np.ndarray | None:
        if rel not in self._tpl:
            p = self.dir / rel
            if not p.exists():
                return None
            self._tpl[rel] = cv2.imread(str(p), cv2.IMREAD_GRAYSCALE)
        return self._tpl[rel]

    @staticmethod
    def _match(img: np.ndarray, tpl: np.ndarray, search: tuple[int, int, int, int] | None):
        if search:
            x0, y0, x1, y1 = search
            x0, y0 = max(0, x0), max(0, y0)
            roi = img[y0:y1, x0:x1]
        else:
            x0, y0, roi = 0, 0, img
        if roi.shape[0] < tpl.shape[0] or roi.shape[1] < tpl.shape[1]:
            return None
        res = cv2.matchTemplate(roi, tpl, cv2.TM_CCOEFF_NORMED)
        _, mx, _, loc = cv2.minMaxLoc(res)
        h, w = tpl.shape
        return x0 + loc[0] + w // 2, y0 + loc[1] + h // 2, float(mx)


    def page(self, name: str, frame: np.ndarray, vote: int | None = None) -> tuple[bool, float]:
        spec = self.index.get("pages", {}).get(name)
        if not spec:
            return False, 0.0
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        scores = []
        for anchor in spec.get("anchors", []):
            tpl = self._load(anchor["tpl"])
            if tpl is None:
                continue
            m = self._match(gray, tpl, tuple(anchor["search"]) if anchor.get("search") else None)
            if m is None:
                continue
            scores.append(m[2] if m[2] >= anchor.get("thr", 0.86) else 0.0)
        if not scores:
            return False, 0.0
        need = len(scores) if vote is None else max(1, vote)
        return sum(1 for x in scores if x > 0) >= need, max(scores)

    def find(self, page: str, element: str, frame: np.ndarray):
        spec = self.index.get("pages", {}).get(page, {}).get("elements", {}).get(element)
        if not spec:
            return None
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        tpl = self._load(spec["tpl"])
        if tpl is None:
            return None
        m = self._match(gray, tpl, tuple(spec["search"]) if spec.get("search") else None)
        if m is None or m[2] < spec.get("thr", 0.80):
            return None
        return m

    def tap(self, page: str, element: str, frame: np.ndarray, dev=None):
        hit = self.find(page, element, frame)
        if not hit:
            return False
        x, y, _ = hit
        if dev is None:
            from src.device import AdbDevice
            dev = AdbDevice.from_settings()
        dev.tap(int(x), int(y))
        return True


def save_index(pages: dict) -> None:
    INDEX.parent.mkdir(parents=True, exist_ok=True)
    INDEX.write_text(json.dumps({"pages": pages}, ensure_ascii=False, indent=2), encoding="utf-8")
