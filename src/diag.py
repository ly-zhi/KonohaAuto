from __future__ import annotations

import time
from pathlib import Path

import cv2

ROOT = Path(__file__).resolve().parents[1]
COUNTS: dict[str, int] = {}


def log(level: str, stage: str, msg: str, **kv) -> None:
    kv_s = " ".join(f"{k}={v}" for k, v in kv.items())
    print(f"[{level}][{stage}] {msg}" + (f" | {kv_s}" if kv_s else ""), flush=True)
    COUNTS[level] = COUNTS.get(level, 0) + 1


def ok(stage: str, msg: str, **kv) -> None:
    log("OK", stage, msg, **kv)


def fail(stage: str, msg: str, **kv) -> None:
    log("FAIL", stage, msg, **kv)


def warn(stage: str, msg: str, **kv) -> None:
    log("WARN", stage, msg, **kv)


def dump(dev, tag: str) -> str:
    p = ROOT / "data/raw/_fail" / f"{tag}_{int(time.time())}.png"
    p.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(p), dev.grab().image)
    return str(p.relative_to(ROOT))


def capture_verified(dev, page: str, n: int = 5, expect: set[str] | None = None) -> int:
    from src.textmap import read, scene
    expect = expect or {page}
    out = ROOT / "data/raw" / page
    out.mkdir(parents=True, exist_ok=True)
    got = 0
    for i in range(n):
        im = dev.grab().image
        p = scene(read(im))[0]
        if p not in expect:
            fail("capture", "页面不符，拒存该帧", want="/".join(sorted(expect)), got=p, idx=i)
            if i == 0:
                dump(dev, f"{page}_mismatch")
                return 0
            break
        cv2.imwrite(str(out / f"capture_{got:02d}.png"), im)
        got += 1
        time.sleep(0.8)
    (ok if got == n else warn)("capture", f"已存 {got}/{n} 帧", page=page)
    return got
