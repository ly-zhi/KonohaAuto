from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np


@dataclass
class Panel:
    x0: int
    y0: int
    x1: int
    y1: int

    @property
    def w(self) -> int:
        return self.x1 - self.x0

    @property
    def h(self) -> int:
        return self.y1 - self.y0


def find_modal_panel(img: np.ndarray,
                     min_area_ratio: float = 0.10,
                     bright: int = 232) -> Panel | None:
    H, W = img.shape[:2]
    b, g, r = cv2.split(img)
    mask = ((r > bright) & (g > bright) & (b > bright)).astype(np.uint8) * 255
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    cnts, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    best = None
    for c in cnts:
        x, y, w, h = cv2.boundingRect(c)
        area = w * h
        if area < H * W * min_area_ratio or area > H * W * 0.70:
            continue
        if not 1.2 <= w / max(1, h) <= 5.0:
            continue
        cx, cy = x + w / 2, y + h / 2
        if not (0.15 * W < cx < 0.85 * W and 0.15 * H < cy < 0.85 * H):
            continue


        roi = img[y:y + h, x:x + w]
        white_ratio = float(((roi[:, :, 0] > bright) & (roi[:, :, 1] > bright)
                             & (roi[:, :, 2] > bright)).mean())
        if white_ratio < 0.75:
            continue
        if best is None or area > best[0]:
            best = (area, Panel(x, y, x + w, y + h))
    return best[1] if best else None


def find_action_buttons(img: np.ndarray, p: Panel,
                        dark: int = 170, min_area: int = 60) -> list[tuple[int, int]]:
    x0, y0 = p.x0 + int(0.45 * p.w), p.y0 + int(0.45 * p.h)
    x1, y1 = p.x1 - 4, p.y1 - 2
    roi = img[max(0, y0):y1, max(0, x0):x1]
    if roi.size == 0:
        return []
    g = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
    mask = (g < dark).astype(np.uint8) * 255
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
    n, _lab, stats, cent = cv2.connectedComponentsWithStats(mask)

    blobs = []
    for i in range(1, n):
        if stats[i, cv2.CC_STAT_AREA] < min_area:
            continue

        if stats[i, cv2.CC_STAT_HEIGHT] > 0.5 * p.h:
            continue
        blobs.append((int(max(0, x0) + cent[i][0]), int(max(0, y0) + cent[i][1])))
    blobs.sort(key=lambda b: b[0])
    return blobs[-2:] if len(blobs) >= 2 else blobs


def is_exit_dialog(img: np.ndarray) -> tuple[bool, list[tuple[int, int]]]:
    p = find_modal_panel(img)
    if p is None:
        return False, []
    return True, find_action_buttons(img, p)


def dismiss_modal(dev, prefer_left: bool = True, tries: int = 2) -> bool:
    for _ in range(tries):
        f = dev.grab()
        ok, pts = is_exit_dialog(f.image)
        if not ok:
            return True
        if not pts:
            dev.back(wait=0.8)
            continue
        x, y = pts[0] if prefer_left else pts[-1]
        dev.tap(x, y, wait=1.0)
    f = dev.grab()
    return not is_exit_dialog(f.image)[0]


if __name__ == "__main__":
    import sys
    path = sys.argv[1] if len(sys.argv) > 1 else "data/raw/_live/now.png"
    im = cv2.imread(path)
    p = find_modal_panel(im)
    print("panel:", p)
    if p:
        print("buttons:", find_action_buttons(im, p))







def exit_scene(dev, tries: int = 3, settle: float = 1.0) -> bool:
    import time
    import numpy as np

    lw, lh = 1280, 720

    def changed(a, b) -> float:
        return float(np.mean(np.abs(a.astype(np.int16) - b.astype(np.int16))))

    for _ in range(tries):
        f = dev.grab()
        if is_exit_dialog(f.image)[0]:
            dismiss_modal(dev)
            continue

        before = f.image

        dev.tap(lw * 0.945, lh * 0.055, wait=settle)
        if changed(before, dev.grab().image) > 12:
            return True

        dev.tap(lw * 0.075, lh * 0.93, wait=settle)
        if changed(before, dev.grab().image) > 12:
            return True

        dev.back(wait=settle)
        if changed(before, dev.grab().image) > 12:
            return True
    return False
