from __future__ import annotations

import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def main(name: str) -> int:
    from src.device import AdbDevice
    import tools.daily_all as D

    table = dict(D.ORDER)
    if name not in table:
        print(json.dumps({"task": name, "ok": False, "err": "任务名不存在",
                          "known": list(table)}, ensure_ascii=False))
        return 2

    d = AdbDevice.from_settings()
    D._D[0] = d

    t0 = time.time()
    try:
        ok = table[name](d)
        print(json.dumps({"task": name, "ok": bool(ok),
                          "sec": round(time.time() - t0, 1)}, ensure_ascii=False))
        return 0 if ok else 1
    except Exception as e:
        print(json.dumps({"task": name, "ok": False,
                          "sec": round(time.time() - t0, 1),
                          "err": f"{type(e).__name__}: {e}"}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("用法: python tools/run_one.py <任务名>")
        sys.exit(2)
    sys.exit(main(sys.argv[1]))
