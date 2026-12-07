from __future__ import annotations

import time

import time

import cv2

from src.ocr import find_text, all_text

PAN_Y = 600
PAN_FROM, PAN_TO = 1000, 380
PAN_ALT_FROM, PAN_ALT_TO = 380, 1000


def dismiss_exit_dialog(dev) -> bool:
    from src.ocr import all_text
    for t in all_text(dev.grab().image):
        if "是否退出游戏" in t[0]:
            for u in all_text(dev.grab().image):
                if u[0].strip() == "取消":
                    dev.tap(int(u[1]), int(u[2]))
                    time.sleep(1.2)
                    return True
    return False


def pan(dev, forward: bool = True, dwell: float = 2.0) -> None:
    x0, x1 = (PAN_FROM, PAN_TO) if forward else (PAN_ALT_FROM, PAN_ALT_TO)
    dev.swipe(x0, PAN_Y, x1, PAN_Y, 600)
    time.sleep(dwell)


def find_in_city(dev, label: str, max_pans: int = 4, min_conf: float = 0.5):
    for attempt in range(max_pans + 1):
        im = dev.grab().image
        hit = find_text(im, label, min_conf=min_conf)
        if hit:
            return hit

        big = cv2.resize(im, None, fx=1.6, fy=1.6, interpolation=cv2.INTER_CUBIC)
        r = find_text(big, label, min_conf=min_conf)
        if r:
            return int(r[0] / 1.6), int(r[1] / 1.6), r[2]
        if attempt < max_pans:
            pan(dev, forward=(attempt % 2 == 0))
    return None


def tap_in_city(dev, label: str, max_pans: int = 4, wait: float = 2.8) -> bool:
    hit = find_in_city(dev, label, max_pans=max_pans)
    if not hit:
        return False
    dev.tap(hit[0], hit[1])
    time.sleep(wait)
    return True


def pan_search(dev, locate_fn, max_steps: int = 4, y: int = 420):
    d1 = (900, 300)
    d2 = (300, 900)
    for k in range(max_steps):
        hit = locate_fn(dev.grab().image)
        if hit:
            return hit
        x0, x1 = d1
        dev.swipe(x0, y, x1, y, 500)
        time.sleep(1.6)
    for k in range(max_steps * 2):
        hit = locate_fn(dev.grab().image)
        if hit:
            return hit
        x0, x1 = d2
        dev.swipe(x0, y, x1, y, 500)
        time.sleep(1.6)
    return None
