from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import yaml



@dataclass
class Detection:
    cls_id: int
    name: str
    conf: float
    bbox: tuple[float, float, float, float]
    text: str = ""

    @property
    def center(self) -> tuple[float, float]:
        x0, y0, x1, y1 = self.bbox
        return (x0 + x1) / 2, (y0 + y1) / 2

    @property
    def area(self) -> float:
        x0, y0, x1, y1 = self.bbox
        return max(0.0, x1 - x0) * max(0.0, y1 - y0)


@dataclass
class Observation:
    scene_id: str
    scene_score: float
    candidates: list[tuple[str, float]] = field(default_factory=list)
    detections: list[Detection] = field(default_factory=list)
    texts: dict[str, str] = field(default_factory=dict)
    healthy: bool = True
    notes: list[str] = field(default_factory=list)

    def find(self, name: str, text_contains: str | None = None) -> Detection | None:
        cands = [d for d in self.detections if d.name == name]
        if text_contains:
            cands = [d for d in cands if text_contains in d.text]
        return max(cands, key=lambda d: d.area) if cands else None

    def count(self, name: str) -> int:
        return sum(1 for d in self.detections if d.name == name)



class Detector:

    def __init__(self, weights: str | Path, imgsz: int = 640, conf: float = 0.25,
                 device: str = "0", names: list[str] | None = None):
        from ultralytics import YOLO

        self.model = YOLO(str(weights))
        self.imgsz = imgsz
        self.conf = conf
        self.device = device
        self.names = names or list(self.model.names.values())

    def detect(self, image: np.ndarray | str) -> list[Detection]:
        r = self.model.predict(image, imgsz=self.imgsz, conf=self.conf,
                               device=self.device, verbose=False)[0]
        out = []
        for b in r.boxes:
            cid = int(b.cls[0])
            out.append(Detection(
                cls_id=cid,
                name=self.names[cid] if cid < len(self.names) else str(cid),
                conf=float(b.conf[0]),
                bbox=tuple(float(v) for v in b.xyxy[0]),
            ))
        return out

    def attach_text(self, dets: list[Detection], ocr_items: list[dict]) -> None:
        for d in dets:
            x0, y0, x1, y1 = d.bbox
            hits = []
            for it in ocr_items:
                cx, cy = it["center"]
                if x0 <= cx <= x1 and y0 <= cy <= y1:
                    hits.append(it)
            if hits:
                hits.sort(key=lambda i: -float(i.get("conf", 0)))
                d.text = " ".join(h["text"] for h in hits)



@dataclass
class _Rule:
    all_of: list[dict] = field(default_factory=list)
    any_of: list[dict] = field(default_factory=list)
    none_of: list[dict] = field(default_factory=list)


class SceneLibrary:

    def __init__(self, scenes: dict[str, Any]):
        self.rules: dict[str, _Rule] = {}
        for name, spec in (scenes or {}).items():
            self.rules[name] = _Rule(
                all_of=spec.get("all_of", []) or [],
                any_of=spec.get("any_of", []) or [],
                none_of=spec.get("none_of", []) or [],
            )

    @classmethod
    def from_yaml(cls, path: str | Path) -> "SceneLibrary":
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
        return cls(data.get("scenes", {}))


    @staticmethod
    def _check(cond: dict, obs_dets: list[Detection]) -> bool:
        name = cond.get("exists") or cond.get("count")
        if name is None:
            return False
        min_conf = float(cond.get("min_conf", 0.0))
        hits = [d for d in obs_dets if d.name == name and d.conf >= min_conf]

        if "text_contains" in cond:
            hits = [d for d in hits if cond["text_contains"] in (d.text or "")]
        if "text_regex" in cond:
            rgx = re.compile(cond["text_regex"])
            hits = [d for d in hits if rgx.search(d.text or "")]

        if isinstance(name, str) and "count" in cond:
            n = len(hits)
            if "gte" in cond and n < int(cond["gte"]):
                return False
            if "lte" in cond and n > int(cond["lte"]):
                return False
            return True
        return len(hits) > 0

    def match(self, dets: list[Detection]) -> list[tuple[str, float]]:
        out = []
        for name, rule in self.rules.items():
            conds = rule.all_of + rule.any_of + rule.none_of
            if not conds:
                continue
            total = len(conds)
            ok = True
            passed = 0
            for c in rule.all_of:
                if self._check(c, dets):
                    passed += 1
                else:
                    ok = False
                    break
            if ok:

                if rule.any_of:
                    a = sum(1 for c in rule.any_of if self._check(c, dets))
                    passed += a
                    if a == 0:
                        ok = False

                if ok and rule.none_of:
                    n = sum(1 for c in rule.none_of if not self._check(c, dets))
                    passed += n
                    if n != len(rule.none_of):
                        ok = False
            if ok:
                out.append((name, passed / total))
        out.sort(key=lambda x: -x[1])
        return out



def observe(dets: list[Detection], lib: SceneLibrary,
            scene_history: list[str] | None = None) -> Observation:
    cands = lib.match(dets)
    if not cands:
        return Observation("UNKNOWN", 0.0, [], dets, healthy=True)

    top, score = cands[0]
    margin = score - (cands[1][1] if len(cands) > 1 else 0.0)
    notes = []
    if margin < 0.08 and len(cands) > 1:
        notes.append(f"margin 过低({margin:.3f})，场景歧义：{cands[:2]}")


    if scene_history and scene_history[-1] == top:
        notes.append("scene stable")

    return Observation(top, score, cands, dets, healthy=True, notes=notes)
