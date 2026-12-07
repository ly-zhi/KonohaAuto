from __future__ import annotations

import json
import subprocess
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

LOG = Path("logs/input_broker.jsonl")


@dataclass
class Result:
    ok: bool
    ms: float
    channel: str
    detail: str = ""


class InputBroker:
    def __init__(self, adb: str | None = None, serial: str | None = None,
                 logical: tuple[int, int] = (1280, 720), prefer: str = "auto",
                 dry: bool = False):
        from src.device import load_settings, resolve_adb, LOGICAL_W, LOGICAL_H
        st = load_settings()
        self.adb = adb or resolve_adb(st)
        self.serial = serial or st.get("serial")
        self.lw, self.lh = logical or (LOGICAL_W, LOGICAL_H)
        self.prefer = prefer
        self.dry = dry
        self._dev: tuple[int, int] | None = None


    def _cmd(self, args: list[str], timeout: float = 8.0) -> subprocess.CompletedProcess:
        cmd = [self.adb] + (["-s", self.serial] if self.serial else []) + args
        return subprocess.run(cmd, capture_output=True, timeout=timeout)

    def device_size(self, refresh: bool = False) -> tuple[int, int]:
        if self._dev is None or refresh:
            out = self._cmd(["shell", "wm", "size"]).stdout.decode("utf-8", "ignore")
            val = out.strip().splitlines()[-1].split(":")[-1].strip()
            w, h = val.lower().split("x")
            self._dev = (int(w), int(h))
        return self._dev

    def to_device(self, x: float, y: float) -> tuple[int, int]:
        dw, dh = self.device_size()
        return int(round(x * dw / self.lw)), int(round(y * dh / self.lh))

    def _log(self, rec: dict) -> None:
        try:
            LOG.parent.mkdir(parents=True, exist_ok=True)
            with open(LOG, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        except OSError:
            pass

    def _emit(self, action: str, args: dict, r: Result) -> Result:
        self._log({"ts": datetime.now().isoformat(timespec="milliseconds"),
                   "action": action, **args, "channel": r.channel,
                   "ms": round(r.ms, 1), "ok": r.ok, "detail": r.detail})
        return r


    def tap(self, x: float, y: float) -> Result:
        dx, dy = self.to_device(x, y)
        if self.dry:
            return self._emit("tap", {"x": x, "y": y}, Result(True, 0, "dry"))
        t0 = time.time()
        r = self._cmd(["shell", "input", "tap", str(dx), str(dy)])
        return self._emit("tap", {"x": x, "y": y},
                          Result(r.returncode == 0, (time.time() - t0) * 1000, "adb"))

    def hold(self, x: float, y: float, ms: int = 500) -> Result:
        return self.drag(x, y, x, y, ms)

    def drag(self, x0: float, y0: float, x1: float, y1: float,
             ms: int = 300, channel: str | None = None) -> Result:
        a = self.to_device(x0, y0)
        b = self.to_device(x1, y1)
        ch = channel or ("win" if self.prefer == "win" else "adb")
        if self.dry:
            return self._emit("drag", {"from": (x0, y0), "to": (x1, y1)}, Result(True, 0, "dry"))
        t0 = time.time()
        if ch == "win":
            try:
                from src.wininput import drag_logical
                drag_logical(x0, y0, x1, y1, ms)
                return self._emit("drag", {"from": (x0, y0), "to": (x1, y1)},
                                  Result(True, (time.time() - t0) * 1000, "win"))
            except Exception as e:
                ch = "adb"
        r = self._cmd(["shell", "input", "swipe",
                       str(a[0]), str(a[1]), str(b[0]), str(b[1]), str(int(ms))])
        return self._emit("drag", {"from": (x0, y0), "to": (x1, y1)},
                          Result(r.returncode == 0, (time.time() - t0) * 1000, "adb"))

    def key(self, code: int = 4) -> Result:
        t0 = time.time()
        r = self._cmd(["shell", "input", "keyevent", str(code)])
        return self._emit("key", {"code": code},
                          Result(r.returncode == 0, (time.time() - t0) * 1000, "adb"))


    def _band_diff(self, a, b) -> float:
        import numpy as np
        Y0, Y1, X0, X1 = 150, 330, 240, 1000
        A = a[Y0:Y1, X0:X1].astype(np.int16)
        B = b[Y0:Y1, X0:X1].astype(np.int16)
        return float(np.mean(np.abs(A - B)))

    def pan(self, direction: str = "left", px: int = 700, ms: int = 600,
            max_tries: int = 2, thresh: float = 3.0) -> dict:
        from src.device import AdbDevice
        dev = AdbDevice.from_settings()
        for i in range(max_tries):
            a = dev.grab().image
            if direction == "left":
                x0, x1 = 1200, max(160, 1200 - px)
            else:
                x0, x1 = 160, min(1180, 160 + px)
            self.drag(x0, 700, x1, 700, ms)
            time.sleep(1.4)
            d = self._band_diff(a, dev.grab().image)
            if d >= thresh:
                return {"moved": True, "dir": direction, "diff": round(d, 1), "tries": i + 1}
            direction = "right" if direction == "left" else "left"
        return {"moved": False, "dir": direction, "diff": 0.0, "tries": max_tries}






    STICK = (213, 547)
    STICK_R = 110
    TOUCH_DEV = "/dev/input/event4"

    def _ev(self, cmds: list[str]) -> None:
        body = ";".join(f"sendevent {self.TOUCH_DEV} {c}" for c in cmds)
        self._cmd(["shell", body])

    def _pt(self, vx: float, vy: float) -> tuple[int, int]:
        x = self.STICK[0] + max(-1.0, min(1.0, vx)) * self.STICK_R
        y = self.STICK[1] + max(-1.0, min(1.0, vy)) * self.STICK_R
        return self.to_device(x, y)

    def stick_press(self, vx: float = 0.0, vy: float = 0.0) -> Result:
        if self.dry:
            return self._emit("stick_press", {"v": (vx, vy)}, Result(True, 0, "dry"))
        bx, by = self.to_device(*self.STICK)
        x, y = self._pt(vx, vy)
        t0 = time.time()


        self._ev(["3 47 0", f"3 53 {bx}", f"3 54 {by}", "0 0 0"])
        time.sleep(0.05)
        self._ev([f"3 53 {x}", f"3 54 {y}", "0 0 0"])
        self._stick_held = True
        return self._emit("stick_press", {"v": (vx, vy)}, Result(True, (time.time()-t0)*1000, "evdev"))

    def stick_aim(self, vx: float, vy: float = 0.0) -> Result:
        if self.dry:
            return self._emit("stick_aim", {"v": (vx, vy)}, Result(True, 0, "dry"))
        x, y = self._pt(vx, vy)
        t0 = time.time()
        self._ev([f"3 53 {x}", f"3 54 {y}", "0 0 0"])
        return self._emit("stick_aim", {"v": (vx, vy)}, Result(True, (time.time()-t0)*1000, "evdev"))

    def stick_release(self) -> Result:
        if self.dry:
            return self._emit("stick_release", {}, Result(True, 0, "dry"))
        x, y = self.to_device(*self.STICK)
        t0 = time.time()
        self._ev([f"3 53 {x}", f"3 54 {y}", "0 0 0"])
        self._cmd(["shell", "input", "motionevent", "UP", str(x), str(y)])
        self._stick_held = False
        return self._emit("stick_release", {}, Result(True, (time.time()-t0)*1000, "evdev"))

    def stick_stream(self, vx: float, vy: float, ms: int, hz: int = 20) -> Result:
        x, y = self._pt(vx, vy)
        n = max(1, int(ms / 1000 * hz))
        delay = 1.0 / hz
        script = (f"sendevent {self.TOUCH_DEV} 3 47 0;"
                  f"sendevent {self.TOUCH_DEV} 3 53 {x};sendevent {self.TOUCH_DEV} 3 54 {y};"
                  f"sendevent {self.TOUCH_DEV} 0 0 0;"
                  f"i=0; while [ $i -lt {n} ]; do "
                  f"sendevent {self.TOUCH_DEV} 3 53 {x};sendevent {self.TOUCH_DEV} 3 54 {y};"
                  f"sendevent {self.TOUCH_DEV} 0 0 0; sleep {delay:.3f}; i=$((i+1)); done")
        if self.dry:
            return self._emit("stick_stream", {"v": (vx, vy), "ms": ms}, Result(True, 0, "dry"))
        t0 = time.time()
        self._cmd(["shell", script], timeout=max(20, ms / 1000 * 8 + 8))
        return self._emit("stick_stream", {"v": (vx, vy), "ms": ms},
                          Result(True, (time.time()-t0)*1000, "evdev"))


    def burst(self, points: list[tuple[float, float]], times: int = 10,
              gap_ms: int = 0) -> Result:
        if not points:
            return self._emit("burst", {"points": [], "times": 0}, Result(False, 0, "noop"))
        dev = [self.to_device(x, y) for x, y in points]
        body = " ".join(f"input tap {x} {y}{'' if gap_ms else ';'}" for x, y in dev)
        if gap_ms:
            body = " ".join(f"input tap {x} {y}; sleep {gap_ms/1000:.3f};" for x, y in dev)
        script = f"i=0; while [ $i -lt {times} ]; do {body} i=$((i+1)); done"
        if self.dry:
            return self._emit("burst", {"points": points, "times": times}, Result(True, 0, "dry"))
        t0 = time.time()
        r = self._cmd(["shell", script], timeout=max(10, times * len(points) * 0.15 + 10))
        ms = (time.time() - t0) * 1000
        return self._emit("burst", {"points": points, "times": times},
                          Result(r.returncode == 0, ms, "burst",
                                 f"{times*len(points)} taps / {ms:.0f}ms"))


def _selftest() -> None:
    b = InputBroker()
    print(f"设备分辨率 {b.device_size()}, 逻辑 {b.lw}x{b.lh}")
    r1 = b.tap(1100, 600)
    print(f"tap      {r1.ms:7.1f} ms  {r1.channel}")
    r2 = b.burst([(1100, 600), (1120, 610)], times=10)
    n = 20
    print(f"burst    {r2.ms:7.1f} ms  {r2.channel}  → {n / (r2.ms/1000):.1f} taps/s")
    r3 = b.drag(1100, 600, 1110, 600, 200)
    print(f"drag     {r3.ms:7.1f} ms  {r3.channel}")


if __name__ == "__main__":
    _selftest()
