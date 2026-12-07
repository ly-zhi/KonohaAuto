from __future__ import annotations

import json
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

PER_TASK_TIMEOUT = 900
_LOG_FH = None


class _Tee:
    def __init__(self, *streams):
        self._s = [s for s in streams if s is not None]
    def write(self, s):
        for st in self._s:
            try:
                st.write(s)
            except Exception:
                pass
        return len(s)
    def flush(self):
        for st in self._s:
            try:
                st.flush()
            except Exception:
                pass
    def isatty(self):
        return False


def install_log(name: str = "run_last.log") -> None:
    global _LOG_FH
    from pathlib import Path
    p = Path(ROOT) / "data" / name
    p.parent.mkdir(parents=True, exist_ok=True)
    _LOG_FH = open(p, "w", encoding="utf-8", newline="\n")
    sys.stdout = _Tee(sys.__stdout__, _LOG_FH)
    sys.stderr = _Tee(sys.__stderr__, _LOG_FH)
    print(f"== 日志文件：{p} ==", flush=True)


def order_names():
    import tools.daily_all as D
    return [n for n, _ in D.ORDER]


def run_one(name: str) -> dict:
    t0 = time.time()
    res = None
    buf: list[str] = []
    try:
        p = subprocess.Popen(
            [sys.executable, "-u", os.path.join(ROOT, "tools", "run_one.py"), name],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="replace", cwd=ROOT, bufsize=1,
        )
        for line in p.stdout:
            line = line.rstrip()
            buf.append(line)
            if line.startswith("{") and line.endswith("}"):
                continue
            print("    " + line, flush=True)
        p.wait(timeout=PER_TASK_TIMEOUT)
    except subprocess.TimeoutExpired:
        p.kill()
        return {"task": name, "ok": False, "sec": round(time.time() - t0, 1),
                "err": f"子进程超时 {PER_TASK_TIMEOUT}s"}

    for line in reversed(buf):
        line = line.strip()
        if line.startswith("{") and line.endswith("}"):
            try:
                res = json.loads(line)
                break
            except json.JSONDecodeError:
                continue
    if res is None:
        res = {"task": name, "ok": False, "sec": round(time.time() - t0, 1),
               "err": (p.stderr or p.stdout or "子进程无输出")[-300:]}
    return res


def boot_guard() -> bool:
    try:
        import tools.daily_all as D
        d = D.AdbDevice.from_settings()
        ok = D.boot_clear(d)
        print(f"  [开屏] 主城就绪={ok}", flush=True)
        return ok
    except Exception as e:
        print(f"  [开屏] 处理异常，跳过：{e}", flush=True)
        return False


def main(argv: list[str]) -> int:
    only = None
    stop_on_fail = "--stop-on-fail" in argv
    delay = 3.0
    for i, a in enumerate(argv):
        if a == "--only" and i + 1 < len(argv):
            only = [x.strip() for x in argv[i + 1].split(",") if x.strip()]
        if a == "--delay" and i + 1 < len(argv):
            delay = float(argv[i + 1])

    names = only or order_names()
    install_log("run_last.log")
    print(f"== 共 {len(names)} 项 ==", flush=True)
    boot_guard()

    results = []
    for i, name in enumerate(names, 1):
        print(f"\n[{i}/{len(names)}] {name}", flush=True)
        r = run_one(name)
        results.append(r)
        flag = "OK " if r.get("ok") else "FAIL"
        extra = f" | {r['err']}" if r.get("err") else ""
        print(f"  → {flag} {r.get('sec', '?')}s{extra}", flush=True)
        if not r.get("ok") and stop_on_fail:
            print("  已按 --stop-on-fail 停止", flush=True)
            break
        if i < len(names):
            time.sleep(delay)

    ok_n = sum(1 for r in results if r.get("ok"))
    print(f"\n== 完成 {ok_n}/{len(results)} ==", flush=True)
    for r in results:
        print(f"  {'✅' if r.get('ok') else '❌'} {r['task']:<18} {r.get('sec','?')}s"
              + (f"  {r['err']}" if r.get("err") else ""), flush=True)
    return 0 if ok_n == len(results) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
