from __future__ import annotations

import shutil
import struct
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
import yaml

LOGICAL_W, LOGICAL_H = 1280, 720


COMMON_ADB = [
    r"F:\leidian\LDPlayer14\adb.exe",
    r"D:\leidian\LDPlayer9\adb.exe",
    r"C:\LDPlayer\LDPlayer9\adb.exe",
    r"C:\Program Files\Netease\MuMuPlayer-12.0\shell\adb.exe",
    r"C:\Program Files\BlueStacks_nxt\HD-Adb.exe",
]


def load_settings(path: str | Path = "config/settings.yaml") -> dict:
    p = Path(path)
    if not p.exists():
        return {}
    return yaml.safe_load(p.read_text(encoding="utf-8")) or {}


def resolve_adb(settings: dict | None = None) -> str:
    settings = settings or {}
    explicit = settings.get("adb_path")
    if explicit and Path(explicit).exists():
        return explicit
    found = shutil.which("adb")
    if found:
        return found
    for c in COMMON_ADB:
        if Path(c).exists():
            return c
    raise FileNotFoundError("未找到 adb.exe，请在 config/settings.yaml 填写 adb_path")


@dataclass
class Frame:
    image: np.ndarray
    raw_size: tuple[int, int]
    ms: float


class AdbDevice:
    def __init__(self, adb_path: str, serial: str | None = None,
                 logical: tuple[int, int] = (LOGICAL_W, LOGICAL_H),
                 timeout: float = 8.0, mode: str = "raw"):
        self.adb = adb_path
        self.serial = serial
        self.lw, self.lh = logical
        self.timeout = timeout
        self.mode = mode
        self._raw_size: tuple[int, int] | None = None

    @classmethod
    def from_settings(cls, path: str | Path = "config/settings.yaml") -> "AdbDevice":
        st = load_settings(path)
        return cls(resolve_adb(st), st.get("serial"),
                   tuple(st.get("logical_size", [LOGICAL_W, LOGICAL_H])),
                   mode=st.get("capture", {}).get("mode", "raw"))


    def _run(self, args: list[str], timeout: float | None = None) -> bytes:
        cmd = [self.adb] + (["-s", self.serial] if self.serial else []) + args
        r = subprocess.run(cmd, capture_output=True, timeout=timeout or self.timeout)
        if r.returncode != 0:
            raise RuntimeError(f"adb 失败: {r.stderr.decode('utf-8', 'ignore')[:200]}")
        return r.stdout

    def size(self, refresh: bool = False) -> tuple[int, int]:
        if self._raw_size is None or refresh:
            out = self._run(["shell", "wm", "size"]).decode()
            val = out.strip().splitlines()[-1].split(":")[-1].strip()
            w, h = val.lower().split("x")
            self._raw_size = (int(w), int(h))
        return self._raw_size


    def grab(self) -> Frame:
        t0 = time.time()
        if self.mode == "raw":
            img = self._grab_raw()
        else:
            img = self._grab_png()
        if img is None:
            raise RuntimeError("截图解码失败（screencap 返回异常）")
        rh, rw = img.shape[:2]
        self._raw_size = (rw, rh)
        if (rw, rh) != (self.lw, self.lh):
            img = cv2.resize(img, (self.lw, self.lh), interpolation=cv2.INTER_AREA)
        return Frame(img, (rw, rh), (time.time() - t0) * 1000)

    def _grab_raw(self) -> np.ndarray | None:
        raw = self._run(["exec-out", "screencap"])
        if len(raw) < 16:
            return None
        w, h, fmt = struct.unpack("<III", raw[:12])
        hdr = len(raw) - w * h * 4
        if hdr <= 0 or hdr > 64:
            return None
        buf = np.frombuffer(raw[hdr:], np.uint8).reshape(h, w, 4)



        if fmt == 1:
            return cv2.cvtColor(buf, cv2.COLOR_RGBA2BGR)
        return cv2.cvtColor(buf, cv2.COLOR_BGRA2BGR)

    def _grab_png(self) -> np.ndarray | None:
        import os, tempfile
        remote = "/sdcard/_wb_shot.png"
        self._run(["shell", "screencap", "-p", remote])
        fd, local = tempfile.mkstemp(suffix=".png"); os.close(fd)
        try:
            self._run(["pull", remote, local], timeout=20)
            img = cv2.imread(local, cv2.IMREAD_COLOR)
        finally:
            try: os.remove(local)
            except OSError: pass
        return img


    def _to_device(self, x: float, y: float) -> tuple[int, int]:
        rw, rh = self.size()
        return int(round(x * rw / self.lw)), int(round(y * rh / self.lh))

    def tap(self, x: float, y: float, wait: float = 0.0) -> None:
        dx, dy = self._to_device(x, y)
        self._run(["shell", "input", "tap", str(dx), str(dy)])
        if wait:
            time.sleep(wait)

    def swipe(self, x0: float, y0: float, x1: float, y1: float, ms: int = 400,
              timeout: float | None = None) -> None:
        a = self._to_device(x0, y0)
        b = self._to_device(x1, y1)

        self._run(["shell", "input", "swipe",
                   str(a[0]), str(a[1]), str(b[0]), str(b[1]), str(ms)],
                  timeout=timeout or (ms / 1000.0 + 8.0))

    def back(self, wait: float = 0.0) -> None:
        self._run(["shell", "input", "keyevent", "4"])
        if wait:
            time.sleep(wait)


    def wait_stable(self, settle: int = 2, interval: float = 0.45,
                    max_frames: int = 8, thresh: float = 1.2) -> Frame:
        prev, stable, last = None, 0, None
        for _ in range(max_frames):
            f = self.grab()
            last = f
            if prev is not None:
                d = float(np.mean(np.abs(f.image.astype(np.int16) -
                                         prev.image.astype(np.int16))))
                stable = stable + 1 if d < thresh else 0
                if stable >= settle:
                    return f
            prev = f
            time.sleep(interval)
        return last
