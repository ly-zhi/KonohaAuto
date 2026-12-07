from __future__ import annotations

import ctypes
import time
from ctypes import wintypes

u32 = ctypes.windll.user32




try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    try:
        u32.SetProcessDPIAware()
    except Exception:
        pass

MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004


def find_window(keyword: str = "雷电") -> int:
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(hwnd, _):
        n = u32.GetWindowTextLengthW(hwnd)
        if n:
            buf = ctypes.create_unicode_buffer(n + 1)
            u32.GetWindowTextW(hwnd, buf, n + 1)
            if keyword in buf.value and u32.IsWindowVisible(hwnd):
                found.append((hwnd, buf.value))
        return True

    u32.EnumWindows(cb, 0)
    if not found:
        raise RuntimeError(f"未找到窗口: {keyword}")
    return found[0][0]


class WindowDrag:
    def __init__(self, hwnd: int, game_size: tuple[int, int] = (1600, 900),
                 bottom_margin: int = 13):
        self.hwnd = hwnd
        r = wintypes.RECT()
        u32.GetClientRect(hwnd, ctypes.byref(r))
        p = wintypes.POINT(0, 0)
        u32.ClientToScreen(hwnd, ctypes.byref(p))
        self.ox, self.oy = p.x, p.y
        self.cw, self.ch = r.right, r.bottom - bottom_margin
        self.gw, self.gh = game_size

    def to_screen(self, x: float, y: float) -> tuple[int, int]:
        return (self.ox + int(x * self.cw / self.gw),
                self.oy + int(y * self.ch / self.gh))

    def focus(self):
        u32.ShowWindow(self.hwnd, 9)
        u32.BringWindowToTop(self.hwnd)
        u32.SetForegroundWindow(self.hwnd)
        time.sleep(0.35)

    def drag(self, x0: float, y0: float, x1: float, y1: float,
             hold_ms: int = 250, move_ms: int = 500, steps: int = 16):
        sx, sy = self.to_screen(x0, y0)
        ex, ey = self.to_screen(x1, y1)
        u32.SetCursorPos(sx, sy)
        time.sleep(0.12)
        u32.mouse_event(MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
        time.sleep(hold_ms / 1000.0)
        for i in range(1, steps + 1):
            dx = int(round((ex - sx) * i / steps)) - int(round((ex - sx) * (i - 1) / steps))
            dy = int(round((ey - sy) * i / steps)) - int(round((ey - sy) * (i - 1) / steps))
            u32.mouse_event(MOUSEEVENTF_MOVE, dx, dy, 0, 0)
            time.sleep(move_ms / 1000.0 / steps)
        time.sleep(0.06)
        u32.mouse_event(MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)

    def click(self, x: float, y: float):
        sx, sy = self.to_screen(x, y)
        u32.SetCursorPos(sx, sy)
        time.sleep(0.1)
        u32.mouse_event(MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
        time.sleep(0.08)
        u32.mouse_event(MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)


if __name__ == "__main__":
    h = find_window()
    d = WindowDrag(h)
    print(f"hwnd={h} client={d.cw}x{d.ch} origin=({d.ox},{d.oy})")
    print("screen(0,0)=", d.to_screen(0, 0), " screen(1600,900)=", d.to_screen(1600, 900))
