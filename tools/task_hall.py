from __future__ import annotations

import argparse
import json
import os
import sys
import time

import cv2
import numpy as np
import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

RARE_DIR = os.path.join(ROOT, "config", "atlas", "_global", "rare_tasks")
PRIORITY = os.path.join(ROOT, "config", "task_priority.yaml")


DX_LEFT = -570
DY_UP = -38
ICON_W = 80
ICON_H = 80


def load_rare_templates() -> dict[str, list[np.ndarray]]:
    names_p = os.path.join(RARE_DIR, "names.json")
    names = json.loads(open(names_p, encoding="utf-8").read()) if os.path.exists(names_p) else {}
    out: dict[str, list[np.ndarray]] = {}
    if not os.path.isdir(RARE_DIR):
        return out
    for fn in sorted(os.listdir(RARE_DIR)):
        if not fn.endswith(".png"):
            continue
        img = cv2.imdecode(np.fromfile(os.path.join(RARE_DIR, fn), np.uint8), cv2.IMREAD_COLOR)
        if img is None:
            continue
        key = fn[:-4]
        c = cv2.resize(img, (64, 64), interpolation=cv2.INTER_AREA)
        out.setdefault(names.get(key, key), []).append(c)
    return out


def tier_of(label: str, cfg: dict) -> int:
    for t in cfg.get("tiers", []):
        if t.get("tier") == 1:
            if label in t.get("items", []) or label in t.get("rare_types", []):
                return 1
    return 2


def _hsv_hist(bgr):
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    h = cv2.calcHist([hsv], [0, 1], None, [18, 8], [0, 180, 0, 256])
    cv2.normalize(h, h, 0, 1, cv2.NORM_MINMAX)
    return h


def classify(frame, anchor_xy, tpls, thr=0.55):
    ax, ay = anchor_xy
    x0, y0 = ax + DX_LEFT, ay + DY_UP
    roi = frame[max(0, y0):max(0, y0 + ICON_H), max(0, x0):max(0, x0 + ICON_W)]
    if roi.size == 0:
        return None, 0.0
    roi_c = cv2.resize(roi, (64, 64), interpolation=cv2.INTER_AREA)
    g = cv2.cvtColor(roi_c, cv2.COLOR_BGR2GRAY)
    h_roi = _hsv_hist(roi_c)
    best, lb = 0.0, None
    for name, plist in tpls.items():
        for tpl in plist:
            g_t = cv2.cvtColor(tpl, cv2.COLOR_BGR2GRAY)
            res = cv2.matchTemplate(g, g_t, cv2.TM_CCOEFF_NORMED)
            _, shape, _, _ = cv2.minMaxLoc(res)
            color = cv2.compareHist(h_roi, _hsv_hist(tpl), cv2.HISTCMP_CORREL)
            score = 0.35 * float(shape) + 0.65 * max(0.0, float(color))
            if score > best:
                best, lb = score, name
    return (lb, best) if best >= thr else (None, best)


TOP_REWARD_XY = (735, 154)


def refresh_state(d):
    from tools.daily_all import read_fast
    ts = read_fast(d.grab().image)
    j = " ".join(t.text for t in ts)
    if "超影免费" in j:
        return "free"
    if "换一组" in j and any(x.text.strip().startswith("10") for x in ts):
        return "paid"
    if "免费刷新" in j:
        return "cooldown"
    return "unknown"

def is_chaoying(d) -> bool:
    from tools.daily_all import read_fast
    j = " ".join(t.text for t in read_fast(d.grab().image))


    if "超影免费" in j or "超影特权" in j:
        return True

    for v in ("超彭免费", "起影免费", "越影免费"):
        if v in j:
            return True
    return False

def claim_top(d) -> bool:
    from tools.daily_all import read_fast, txt
    j0 = txt(d.grab().image)
    if "可领取" not in j0:
        print("   顶部无可领取"); return False
    d.tap(*TOP_REWARD_XY); time.sleep(2.6)
    for _ in range(4):
        ts = read_fast(d.grab().image)
        hit = [t for t in ts if t.text.strip() in ("确定", "领取", "关闭", "知道了")]
        if not hit:
            break
        d.tap(int(hit[0].cx), int(hit[0].cy)); time.sleep(1.8)

    for _ in range(3):
        jj = txt(d.grab().image)
        if "恭喜" not in jj and "获得" not in jj:
            break
        d.tap(640, 430); time.sleep(1.6)
    ok = "可领取" not in txt(d.grab().image)
    print(f"   顶部一键领取: {'完成' if ok else '仍显示可领取（需人工确认）'}")
    return ok

def scan(d, tpls, cfg):
    from tools.daily_all import read_fast
    texts = read_fast(d.grab().image)
    anchors = [(t.text, int(t.cx), int(t.cy)) for t in texts if t.text.strip() == "接取"]
    frame = d.grab().image
    rows = []
    for txt_, cx, cy in anchors:
        lb, sc = classify(frame, (cx, cy), tpls)
        rows.append({"anchor": (cx, cy), "label": lb or "未识别", "score": round(sc, 3),
                     "tier": tier_of(lb, cfg) if lb else 2})
    rows.sort(key=lambda r: (r["tier"], -r["score"]))
    return rows


PICK_SCREEN = ("任务需要", "推荐小队", "返回")
RECOMMEND_XY = (940, 578)
NON_CHAOYING_SLOTS = 3
FIRST_NINJA_XY = (890, 145)
START_XY = (1185, 600)
START_XY_ALT = (1185, 640)



def _picker_state(d) -> tuple[bool, str]:
    from tools.daily_all import txt
    j = txt(d.grab().image)
    return (("返回" in j) and ("会所" in j) and ("接取" not in j)), j


def _wait_picker(d, timeout=7.5):
    import time as _t
    from tools.daily_all import txt
    j = ""
    t0 = _t.time()
    while _t.time() - t0 < timeout:
        on_pick, j = _picker_state(d)
        if on_pick: return True, j
        _t.sleep(0.9)
    return False, j


def accept(d, row, tpls) -> bool:
    from tools.daily_all import txt, read_fast
    cx, cy = row["anchor"]
    d.tap(cx, cy)
    on_pick, j = _wait_picker(d)
    if on_pick or any(k in j for k in PICK_SCREEN):
        if "推荐小队" in j:
            b = [t for t in read_fast(d.grab().image) if t.text.strip() == "推荐小队"]
            xy = (int(b[0].cx), int(b[0].cy)) if b else RECOMMEND_XY
            d.tap(*xy); time.sleep(1.8); print(f"    点「推荐小队」@{xy}")
        else:
            d.tap(*FIRST_NINJA_XY); time.sleep(1.8)
        fired = False
        for xy in (START_XY, START_XY_ALT):
            d.tap(*xy); time.sleep(2.6)
            still, jj = _picker_state(d)
            if not still:
                fired = True
                print(f"    「出发」提交成功 @{xy}"); break
            print(f"    「出发」@{xy} 仍在选人界面 → 换点重试")
        if not fired:
            print("    ⚠ 出发两次未生效 → 判定未接取（不盲点列表区）")
            return False
    j2 = txt(d.grab().image)
    ok = ("已接取" in j2) or ("接取中" in j2) or not any(k in j2 for k in PICK_SCREEN)
    if not ok:
        try:
            import cv2 as _c
            fn=f"data/raw/_live/hall_fail_{cx}_{cy}.png"
            _c.imwrite(fn, d.grab().image)
            print(f"    留证: {fn} | 屏上文字: {j2[:50]}")
        except Exception: pass
    return bool(ok)


def _leave_picker(d):
    from tools.daily_all import txt as _t, read_fast as _rf
    j = _t(d.grab().image)
    if any(k in j for k in ("任务需要", "推荐小队")) or (("会所" in j) and ("接取" not in j)):
        back = [t for t in _rf(d.grab().image) if t.text.strip() in ("返回", "可返回")]
        if back:
            d.tap(int(back[0].cx), int(back[0].cy)); time.sleep(2.2)
        else:
            d.tap(137, 675); time.sleep(2.2)

def _accept_remaining(d, rounds=3) -> int:
    from tools.daily_all import read_fast
    got = 0
    for _ in range(rounds):
        ts = read_fast(d.grab().image)
        btns = [t for t in ts if t.text.strip() == "接取"]
        if not btns: break
        progressed = False
        for b in btns:
            x, y = int(b.cx), int(b.cy)
            d.tap(x, y)
            on_pick, j = _wait_picker(d)
            if not on_pick:
                print(f"    补接 @({x},{y}) 未进选人页"); continue
            if "推荐小队" in j:
                r=[t for t in read_fast(d.grab().image) if t.text.strip()=="推荐小队"]
                d.tap(*((int(r[0].cx),int(r[0].cy)) if r else RECOMMEND_XY)); time.sleep(1.8)
            else:
                d.tap(*FIRST_NINJA_XY); time.sleep(1.8)
            ok = False
            for xy in (START_XY, START_XY_ALT):
                d.tap(*xy); time.sleep(2.4)
                still, _ = _picker_state(d)
                if not still: ok = True; break
            if ok:
                got += 1; progressed = True
                print(f"    补接成功 @({x},{y})")
                break
            print(f"    补接失败 @({x},{y})")
        if not progressed: break
    return got


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry", action="store_true", help="只识别，不接取")
    ap.add_argument("--chaoying", action="store_true", help="超影模式（9 名额，可刷新）")
    ap.add_argument("--refresh-limit", type=int, default=0)
    ap.add_argument("--no-claim", action="store_true",
                    help="跳过顶部已完成任务奖励领取（首日无已完成任务时避免卡住）")
    a = ap.parse_args(argv)

    from src.device import AdbDevice
    d = AdbDevice.from_settings()
    tpls = load_rare_templates()
    cfg = yaml.safe_load(open(PRIORITY, encoding="utf-8"))
    print(f"模板 {sum(len(v) for v in tpls.values())} 张 / {len(tpls)} 类")

    from tools.daily_all import enter_via_reward, txt as _txt
    enter_via_reward(d, "集会所")
    _j = _txt(d.grab().image)
    if not any(k in _j for k in ("接取","免费刷新","可接受任务","集会所")):
        print(f"   未进入集会所 | {_j[:60]}"); return 1
    cy = is_chaoying(d)
    rs = refresh_state(d)
    label = {"free": "超影免费（可刷）", "paid": "10 换一组（非超影或次数已尽）",
             "cooldown": "免费刷新冷却中", "unknown": "未识别"}[rs]
    print(f"账号类型: {'超影' if cy else '非超影'} | 刷新按钮: {label}")
    if rs == "paid":
        print("   → 不刷新（刷新需 10，规则禁止）")
    if a.no_claim:
        print("   顶部领取: 已按 --no-claim 跳过")
    else:
        claim_top(d)
    rows = scan(d, tpls, cfg)
    if not rows:
        print("屏上未找到「接取」按钮 → 可能不在集会所页面")
        return 1
    print(f"识别到 {len(rows)} 张卡：")
    for i, r in enumerate(rows, 1):
        print(f"  {i}. {r['label']:<8} 档{r['tier']}  conf={r['score']}  @{r['anchor']}")

    if not cy or rs != "free":

        rows = sorted(rows, key=lambda r: r["anchor"][1])[:NON_CHAOYING_SLOTS]
        print(f"接取策略: 非超影 → 最多接 {NON_CHAOYING_SLOTS} 个，不刷新")
    else:
        rows = sorted(rows, key=lambda r: (r["tier"], r["anchor"][1]))
        print("接取策略: 按优先级（档1 优先），可免费刷新")

    if a.dry:
        print("--dry：不做任何点击")
        return 0
    limit = len(rows)
    bad = 0
    for r in rows[:limit]:
        ok = accept(d, r, tpls)
        print(f"  接取 {r['label']}: {'成功' if ok else '未确认'}")
        if not ok: bad += 1
        _leave_picker(d)
    if bad:
        got = _accept_remaining(d)
        if got:
            print(f"   补接 {got} 个（主流程锚点漏接）")
            bad = max(0, bad - got)
    _leave_picker(d)
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
