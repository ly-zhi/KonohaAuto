from __future__ import annotations

import hashlib
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.device import load_settings, resolve_adb

LOCAL_BIN = ROOT / ".tmp/mt/mt_x86_64"
DEV_BIN = "/data/local/tmp/minitouch"
SHA_FILE = ROOT / "config/minitouch.sha256"


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    h.update(path.read_bytes())
    return h.hexdigest()


def ensure(adb: str | None = None) -> str:
    adb = adb or resolve_adb(load_settings())
    if not LOCAL_BIN.exists():
        raise SystemExit(f"缺少二进制：{LOCAL_BIN}（需自行下载 x86_64 版）")
    digest = sha256_of(LOCAL_BIN)
    if SHA_FILE.exists():
        want = SHA_FILE.read_text(encoding="utf-8").strip().split()[0]
        if want != digest:
            raise SystemExit(f"校验失败：本地 {digest[:16]}… ≠ 记录 {want[:16]}…")
    else:
        SHA_FILE.parent.mkdir(parents=True, exist_ok=True)
        SHA_FILE.write_text(f"{digest}  minitouch-x86_64 (bbsvip/minicap_minitouch_prebuilt)\n",
                            encoding="utf-8")
    subprocess.run([adb, "push", str(LOCAL_BIN), DEV_BIN], capture_output=True, check=True)
    subprocess.run([adb, "shell", "chmod", "755", DEV_BIN], capture_output=True)
    return digest


class Touch:
    def __init__(self, adb: str | None = None, autostart: bool = True):
        self.adb = adb or resolve_adb(load_settings())
        self.p = None
        self.max_x = 1599
        self.max_y = 899
        self.max_pressure = 255
        if autostart:
            self.start()


    def start(self) -> dict:
        ensure(self.adb)
        self.p = subprocess.Popen([self.adb, "shell", f"{DEV_BIN} -i"],
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT, text=True, bufsize=1)
        info = {}
        for _ in range(4):
            line = self.p.stdout.readline().strip()
            if not line:
                break
            m = re.search(r"\((\d+)x(\d+) with", line)
            if m:
                self.max_x, self.max_y = int(m.group(1)), int(m.group(2))
                info["device"] = line
            m = re.search(r"max_pressure (\d+)", line, re.I)
            if m:
                self.max_pressure = int(m.group(1))
            if line.startswith("v "):
                break
        return info

    def close(self) -> None:
        try:
            if self.p:
                self.p.stdin.write(f"u 0\nc\n")
                self.p.stdin.flush()
                time.sleep(0.05)
                self.p.kill()
        except Exception:
            pass
        self.p = None

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


    def _send(self, *lines: str) -> None:
        if not self.p:
            raise RuntimeError("minitouch 未启动")
        self.p.stdin.write("\n".join(lines) + "\n")
        self.p.stdin.flush()

    def down(self, x: int, y: int, pressure: int = 50) -> None:
        self._send(f"d 0 {int(x)} {int(y)} {pressure}", "c")

    def move_to(self, x: int, y: int, pressure: int = 50) -> None:
        self._send(f"m 0 {int(x)} {int(y)} {pressure}", "c")

    def up(self) -> None:
        self._send("u 0", "c")

    def hold(self, seconds: float) -> None:
        time.sleep(seconds)


    @staticmethod
    def to_device(x_logical: float, y_logical: float) -> tuple[int, int]:
        return int(round(x_logical * 1.25)), int(round(y_logical * 1.25))

    def push(self, base: tuple[float, float], offset_logical: tuple[float, float],
             seconds: float = 1.0) -> None:
        bx, by = self.to_device(*base)
        tx, ty = self.to_device(base[0] + offset_logical[0], base[1] + offset_logical[1])
        self.down(bx, by)
        time.sleep(0.05)
        self.move_to(tx, ty)
        time.sleep(seconds)
        self.up()
