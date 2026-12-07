from __future__ import annotations

import time

from src.landing import boxes, resolve
from src.textmap import read, scene


_GCLOSE = None


def _global_close(frame):
    global _GCLOSE
    import cv2
    from pathlib import Path as _P
    if _GCLOSE is None:
        p = _P(__file__).resolve().parents[1] / "config/atlas/_global/close_x.png"
        _GCLOSE = cv2.imread(str(p), cv2.IMREAD_GRAYSCALE) if p.exists() else False
    if _GCLOSE is False:
        return None
    g = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    res = cv2.matchTemplate(g, _GCLOSE, cv2.TM_CCOEFF_NORMED)
    _, mx, _, loc = cv2.minMaxLoc(res)
    if mx < 0.50:
        return None
    h, w = _GCLOSE.shape
    return loc[0] + w // 2, loc[1] + h // 2, float(mx)


def _close_points(frame):
    out = []
    for name, box, cf in boxes(frame):
        if name != "close":
            continue
        x0, y0, x1, y1 = box
        out.append(((x1 - x0) * (y1 - y0), (x0 + x1) / 2, (y0 + y1) / 2, cf))
    out.sort()
    return out


def back_to_city(dev, max_steps: int = 10, settle: float = 1.8):
    path = []
    for _ in range(max_steps):
        im = dev.grab().image
        ts = read(im)
        page = scene(ts)[0]
        path.append(page)
        if page == "main_city":
            return True, path


        done = False
        for kw in ("返回", "关闭"):
            r = resolve(im, ts, kw)
            if r:
                dev.tap(r[0], r[1])
                time.sleep(settle)
                done = True
                break
        if done:
            continue


        cs = _close_points(im)
        if cs:
            _area, x, y, _cf = cs[0]
            dev.tap(int(x), int(y))
            time.sleep(settle)
            continue


        gc = _global_close(im)
        if gc:
            dev.tap(int(gc[0]), int(gc[1]))
            time.sleep(settle)
            continue


        time.sleep(1.2)
        if scene(read(dev.grab().image))[0] == "main_city":
            path.append("main_city")
            return True, path
        return False, path
    return False, path


def open_scene(dev, keyword: str, max_pans: int = 4, settle: float = 2.8):
    from src.city_nav import find_in_city
    hit = find_in_city(dev, keyword, max_pans=max_pans)
    if not hit:
        return False, "NOT_FOUND"
    dev.tap(hit[0], hit[1])
    time.sleep(settle)
    return True, scene(read(dev.grab().image))[0]


def open_target(dev, keyword: str, card_keyword: str | None = None,
                max_pans: int = 4, max_swipes: int = 4, settle: float = 2.8):
    from src.city_nav import find_in_city
    from src.landing import resolve
    from src.textmap import read, scene

    hit = find_in_city(dev, keyword, max_pans=max_pans)
    if hit:
        dev.tap(hit[0], hit[1]); time.sleep(settle)
        return True, scene(read(dev.grab().image))[0]


    im = dev.grab().image
    r = resolve(im, read(im), "奖励")
    if not r:
        return False, "NOT_FOUND"
    dev.tap(r[0], r[1]); time.sleep(2.6)

    target = card_keyword or keyword
    for _ in range(max_swipes + 1):
        ts = read(dev.grab().image)
        cards = [t for t in ts if target in t.text and 300 <= t.cy <= 360]
        btns = [t for t in ts if "前往" in t.text and 415 <= t.cy <= 470]
        for c in cards:
            near = [b for b in btns if abs(b.cx - c.cx) < 120]
            if near:
                b = min(near, key=lambda z: abs(z.cx - c.cx))
                dev.tap(int(b.cx), int(b.cy)); time.sleep(settle)
                return True, scene(read(dev.grab().image))[0]
        dev.swipe(950, 330, 300, 330, 500); time.sleep(1.4)
    return False, "PANEL_NO_CARD"


def open_scene_tiered(dev, keyword, card_keyword=None, city_attempts: int = 3,
                      max_pans: int = 4, log=print):
    from src.city_nav import find_in_city
    from src.landing import resolve
    from src.textmap import read, scene

    for attempt in range(1, city_attempts + 1):
        hit = find_in_city(dev, keyword, max_pans=max_pans)
        if hit:
            dev.tap(hit[0], hit[1])
            time.sleep(2.8)
            page = scene(read(dev.grab().image))[0]
            if page != "main_city":
                return True, page, "city"
            log(f"[WARN][open_scene] 主界面第{attempt}次点击未跳转 keyword={keyword} at={hit[:2]}")
        else:
            log(f"[WARN][open_scene] 主界面第{attempt}次未定位到入口 keyword={keyword}")


    log(f"[WARN][open_scene] 主界面累计失败{city_attempts}次，降级奖励面板 keyword={keyword}")
    im = dev.grab().image
    r = resolve(im, read(im), "奖励")
    if not r:
        return False, "NO_PANEL", "none"
    dev.tap(r[0], r[1]); time.sleep(2.6)
    target = card_keyword or keyword
    for _ in range(5):
        ts = read(dev.grab().image)
        cards = [t for t in ts if target in t.text and 300 <= t.cy <= 360]
        btns = [t for t in ts if "前往" in t.text and 415 <= t.cy <= 470]
        for c in cards:
            near = [b for b in btns if abs(b.cx - c.cx) < 120]
            if near:
                b = min(near, key=lambda z: abs(z.cx - c.cx))
                dev.tap(int(b.cx), int(b.cy)); time.sleep(2.8)
                return True, scene(read(dev.grab().image))[0], "panel"
        dev.swipe(950, 330, 300, 330, 500); time.sleep(1.4)
    return False, "PANEL_NO_CARD", "panel"
