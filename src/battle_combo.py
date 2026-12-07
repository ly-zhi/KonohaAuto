from __future__ import annotations

import time


HUD = {
    "attack": (1114, 598),
    "skill1": (990, 640),
    "skill2": (1013, 492),
    "sub":    (901, 646),
    "ult":    (1144, 438),
}

PEIN_NAME = ("佩恩", "天道")

LEAD_IN = 2.0
PEIN_SEQUENCE = [
    ("skill2", 4.5),
    ("skill1", 6.0),
    ("__tap_attack__", 11.0),
    ("__idle__", 3.0),
]
GENERIC_KEYS = ("skill1", "skill2", "ult", "attack")
GENERIC_INTERVAL = 0.15


def hold(dev, xy, seconds):
    x, y = xy
    t = time.time()
    dev.swipe(x, y, x, y, ms=int(seconds * 1000))
    return time.time() - t


def is_pein(texts) -> str:
    j = "".join(getattr(t, "text", str(t)) for t in texts)
    for kw in ("佩恩天道", "佩恩·天道", "佩恩", "天道"):
        if kw in j:
            return kw

    for kw in ("佩", "恩", "道", "天"):
        if kw in j:
            return kw + "(单字)"
    return ""


def run_pein(dev, is_over, max_sec=180.0, log=print):
    t0 = time.time()
    time.sleep(LEAD_IN)
    rounds = 0
    while time.time() - t0 < max_sec:
        if is_over():
            log(f"   战斗结束，{rounds}轮，{time.time()-t0:.0f}s"); return True
        rounds += 1
        for name, sec in PEIN_SEQUENCE:
            if is_over():
                log(f"   战斗结束（第{rounds}轮中断），{time.time()-t0:.0f}s"); return True
            if name == "__idle__":
                time.sleep(sec); continue
            if name == "__tap_attack__":
                xy=HUD.get("attack"); t0a=time.time()
                while time.time()-t0a<sec and not is_over():
                    dev.tap(xy[0],xy[1]); time.sleep(0.15)
                continue
            xy = HUD.get(name)
            if not xy or xy == (0, 0):
                log(f"   键位 {name} 未配置"); continue
            hold(dev, xy, sec)
        log(f"   第 {rounds} 轮完成 ({time.time()-t0:.0f}s)")
    log(f"   超时 {max_sec}s"); return False


def run_generic(dev, is_over, max_sec=180.0, log=print):
    t0 = time.time()
    time.sleep(LEAD_IN)
    taps = 0
    while time.time() - t0 < max_sec:
        for name in GENERIC_KEYS:
            if is_over():
                log(f"   战斗结束，点击 {taps} 次，{time.time()-t0:.0f}s"); return True
            xy = HUD.get(name)
            if not xy or xy == (0, 0):
                continue
            dev.tap(xy[0], xy[1])
            taps += 1
            time.sleep(GENERIC_INTERVAL)
        if taps % 40 < len(GENERIC_KEYS):
            log(f"   已点 {taps} 次 ({time.time()-t0:.0f}s)")
    log(f"   超时 {max_sec}s"); return False
