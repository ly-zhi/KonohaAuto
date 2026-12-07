from __future__ import annotations
import sys, time, json, argparse, cv2, numpy as np, re
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]; sys.path.insert(0,str(ROOT))
from src.device import AdbDevice
from src.textmap import read, scene
from src.landing import resolve
from src.reward_panel import card_button, claim_all_boxes, daily_active

STATE=ROOT/'data/daily_state.json'

CITY={"activity":(1233,65),"recruit":(1209,178),"shop":(1221,273),
      "reward":(1221,373),"ninja_book":(1221,468)}
WAIT={"recruit":5.5,"page":3.0,"anim":2.4}

import time as _t0, functools as _ft
_T0=_t0.time()
_CALLS={}
def timed(fn):
    @_ft.wraps(fn)
    def w(*a, **k):
        t=_t0.time()
        try: return fn(*a, **k)
        finally:
            dt=_t0.time()-t; n=fn.__name__
            _CALLS[n]=_CALLS.get(n,(0,0.0)); _CALLS[n]=(_CALLS[n][0]+1,_CALLS[n][1]+dt)
            if dt>1.0: print(f"      ·{n} {dt:.1f}s", flush=True)
    return w
def timing_report():
    print("  --- 耗时汇总 ---", flush=True)
    for n,(c,tt) in sorted(_CALLS.items(), key=lambda x:-x[1][1]):
        print(f"    {n:<22} {c:>3}次 {tt:>6.1f}s  均{tt/c:.2f}s", flush=True)
def log(*a): print(f"[{_t0.time()-_T0:6.1f}s]", *a, flush=True)
@timed
def grab(d):
    im=d.grab().image
    return cv2.resize(im,(1280,720)) if im.shape[1]!=1280 else im
_OCR_CACHE={}
def _h(im):
    return hash(im[::16,::16].tobytes())
@timed
def read_fast(im=None, vertical=False):
    from src.textmap import read as _r
    if im is None: im=grab(_D[0])
    key=(_h(im), vertical)
    if key in _OCR_CACHE: return _OCR_CACHE[key]
    ts=_r(im, vertical_retry=vertical)
    _OCR_CACHE.clear()
    _OCR_CACHE[key]=ts
    return ts
def txt(im=None, vertical=False):
    return " ".join(t.text for t in read_fast(im, vertical))

_D=[None]
@timed
def wait_for(d, kw, timeout=6.0, poll=0.6):
    t0=time.time()
    while time.time()-t0<timeout:
        if kw in txt(grab(d)): return True
        time.sleep(poll)
    return False

@timed
def tap_wait(d,xy,w=1.6):
    prev=grab(d); d.tap(*xy); time.sleep(w); cur=grab(d)
    return float(np.mean(np.abs(prev.astype(np.int16)-cur.astype(np.int16)))), cur
def dismiss_exit_dialog(d):
    ts=read_fast(grab(d))
    j=" ".join(t.text for t in ts)
    if "是否退出游戏" not in j: return False
    for kw in ("取消","关闭"):
        b=[t for t in ts if t.text.strip()==kw]
        if b:
            d.tap(int(b[0].cx),int(b[0].cy)); time.sleep(1.8)
            log("   检测到「是否退出游戏」→ 已点取消")
            return True
    return False

def _back_key(d):
    ts=read_fast(grab(d))
    for kw in ("返回","关闭","取消","退出"):
        b=[t for t in ts if t.text.strip()==kw]
        if b:
            d.tap(int(b[0].cx), int(b[0].cy)); time.sleep(1.8)
            return 0.0, grab(d)
    for xy in ((98,674),(117,675),(130,674)):
        prev=grab(d); d.tap(*xy); time.sleep(1.6)
        cur=grab(d)
        import numpy as _np
        if float(_np.mean(_np.abs(prev.astype(_np.int16)-cur.astype(_np.int16))))>8:
            return 0.0, cur
    log("   页内无返回入口，放弃退出（不使用系统返回键）")
    return 0.0, grab(d)

def close_top(d, im=None):
    import numpy as _np
    if dismiss_exit_dialog(d): im=None
    im=im or grab(d); ts=read_fast(im)
    for kw in ("返回","关闭","取消"):
        b=[t for t in ts if t.text.strip()==kw]
        if b:
            prev=im; d.tap(int(b[0].cx),int(b[0].cy)); time.sleep(1.5); cur=grab(d)
            if float(_np.mean(_np.abs(prev.astype(_np.int16)-cur.astype(_np.int16))))>6:
                return 0.0, cur
    jj=" ".join(t.text for t in ts)
    if not any(k in jj for k in ("公告","系统提示","恭喜","获得","可领取","提示","确认","取消","关闭","返回",
                                     "已领","签到","福利","第二天","领取","奖励",
                                     "倒计时","可返回","一乐","活动")):
        log("   画面无弹窗特征 → 不再点候选（避免误入其他界面）")
        return 0.0, im
    cands=()
    cands=cands+((1209,30),(98,674),(117,675))
    for xy in cands:
        prev=grab(d); d.tap(*xy); time.sleep(1.4); cur=grab(d)
        df=float(_np.mean(_np.abs(prev.astype(_np.int16)-cur.astype(_np.int16))))
        if df>8: return df, cur
    log("   无可用关闭点（不使用系统返回键）")
    return 0.0, grab(d)


BOOT_X_NOTICE=(1058,91)
BOOT_X_OVERLAY=(1199,56)


PROMO_KW=("限时上架","立即前往","限时售卖")
PROMO_X=(1209,30)

def is_promo(j: str) -> bool:
    return any(k in j for k in PROMO_KW)

@timed
def boot_clear(d, rounds=6):
    for _ in range(rounds):
        ts=read_fast(grab(d)); j=" ".join(t.text for t in ts)
        if is_city(d):
            log("   开屏：已在主城"); return True
        b=[t for t in ts if t.text.strip() in ("领取","領取")]
        if b and any(k in j for k in ("登录","第","奖励")):
            xy=(int(b[0].cx), int(b[0].cy)); d.tap(*xy); time.sleep(2.2)
            log(f"   开屏：识别到领取按钮 → 点击 {xy}")
            continue
        d.tap(*BOOT_X_NOTICE); time.sleep(1.8)
        log(f"   开屏：未见领取按钮 → 点公告红叉 {BOOT_X_NOTICE}")
    if not is_city(d):
        d.tap(*BOOT_X_OVERLAY); time.sleep(2.0)
        log(f"   开屏：未回主城 → 点直播浮层红叉 {BOOT_X_OVERLAY}")
        return is_city(d)
    return True

_BOOT={"on":True}
CITY_MARK=("战斗力","招募","排行榜","商城","积分赛")

def is_city(d):
    j=txt(grab(d))
    return ("战斗力" in j) or (sum(1 for k in CITY_MARK if k in j)>=4)

@timed
def _phash(d):
    import cv2 as _c
    _g=grab(d); im=getattr(_g,"image",_g)
    small=_c.resize(_c.cvtColor(im,_c.COLOR_BGR2GRAY),(32,18))
    return small.tobytes()

def _pre(d):
    try:
        if page_of(d)[0]=="daily_panel":
            log("   已在奖励面板 → 直接开始（不回城）"); return True
    except Exception:
        pass
    if not to_city(d):
        log("   回城失败 → 跳过本项（避免误点）"); return False
    return True

def to_city(d):
    if is_city(d):
        _BOOT["on"]=False; return True
    route=""
    try:
        from src.nav import back_to_city
        ok, path = back_to_city(d, max_steps=6)
        route="→".join(dict.fromkeys(path))
        if ok or is_city(d):
            _BOOT["on"]=False; log(f"   回城：OK（{route}）"); return True
        log(f"   回城：X/返回未命中（{route}）")
    except Exception as e:
        log(f"   回城：back_to_city 异常 {e}")
    close_top(d)
    if is_city(d):
        _BOOT["on"]=False; return True
    _p=_phash(d); d.tap(94,711); time.sleep(2.0)
    if _phash(d)==_p:
        log("   回城失败：左下无响应 → 停止（不再重试）"); return False
    if is_city(d):
        _BOOT["on"]=False; return True
    log("   回城失败：画面已变但非主城 → 停止"); return False


def _stamina_raw(d):
    for t in read_fast(grab(d)):
        m=re.search(r"(\d{1,4})/(\d{2,4})", t.text.replace(" ",""))
        if m and 100<=int(m.group(2))<=300: return int(m.group(1))
    return None

def _stamina(d, retries=3):
    if not is_city(d): to_city(d)
    for _ in range(retries):
        v=_stamina_raw(d)
        if v is not None: return v
        time.sleep(1.2); to_city(d)
    return None

def _gold(d):
    for t in read_fast(grab(d)):
        if (abs(t.cx-910)<40 or abs(t.cx-1070)<50) and t.cy<60:
            v=t.text.strip()
            if v.isdigit(): return int(v)
    return None

def snapshot(d):
    j=txt(grab(d)); out={}
    for k in KEYS:
        m=re.search(k+r"[^0-9]{0,4}(\d{1,4})(?:\s*/\s*(\d{1,4}))?", j)
        if m: out[k]=(int(m.group(1)), int(m.group(2)) if m.group(2) else None)
    return out

def changed(before, after, key=None):
    diffs=[]
    for k in (KEYS if key is None else (key,)):
        if before.get(k)!=after.get(k): diffs.append(k)
    return diffs

def _snap_city(d):
    try:
        to_city(d)
    except Exception:
        pass
    return snapshot(d)

class Ev:
    def __init__(self,d,key=None): self.d=d; self.key=key; self.ok=False; self.diffs=[]
    def __enter__(self):
        self.before=_snap_city(self.d); return self
    def __exit__(self,*a):
        self.after=_snap_city(self.d); self.diffs=changed(self.before,self.after,self.key)
        self.ok=bool(self.diffs); self.unknown=(not self.before or not self.after)
        if self.unknown:
            log("   [凭证] 快照不完整 → 结论未知（不判失败）")
        else:
            log(f"   [凭证] {'变化: '+','.join(self.diffs) if self.ok else '无数值变化 → 判为未执行'}")
        return False




PAGE_SIG={
 "main_city":      (("战斗力",), ("招募","活动","排行榜")),
 "daily_panel":    (("每日任务",), ("奖励中心","立刻前往","活跃")),
 "plenty":         (("丰饶之间","丰绕之间","丰烧之间"), ("剩余次数","一键完成","挑战")),
 "elite_list":     (("精英",), ("剩余次数","便捷扫荡","扫荡")),
 "adventure":      (("冒险副本","昌险副本","昌险制本","昌险"), ("可返回","恢复时间","体力")),
 "survival":       (("生存挑战",), ("扫荡券","开始扫荡","重置次数")),
 "recruit":        (("高级招募",), ("普通招募","免费","奖池")),
 "org_list":       (("组织列表","组织名"), ("战力要求","成员")),
 "org_home":       (("祈福",), ("组织","成员")),
 "sweep_dialog":   (("便捷扫荡",), ("一键全选","扫荡")),
 "chat":           (("点击输入",), ("发送","私聊")),
 "gold":           (("招财","本轮招满"), ("累积投币","免费一次")),
 "bond":           (("羁绊",), ("接取","剩余次数")),
 "squad":          (("通关奖励",), ("玩法说明","时光宝箱")),
 "mijing_lobby":   (("秘境探险",), ("召唤上线","创建房间","开始匹配","好友")),
 "trial":          (("悠行之缘","试炼之地"), ("生存挑战","可返回")),
 "ninja_challenge":(("忍者挑战",), ("秘境","生存","可返回")),
 "secret":         (("秘境探险",), ("挑战","进入","剩余")),
}

@timed
def page_of(d, im=None):
    j=txt(im if im is not None else grab(d)); best=("unknown",0.0)
    for name,(must,alts) in PAGE_SIG.items():
        if not all(any(k in j for k in grp) for grp in (must,alts)): continue
        hit=sum(1 for k in must+alts if k in j); conf=hit/len(must+alts)
        if conf>best[1]: best=(name,conf)
    return best

@timed
def goto_daily(d):
    if page_of(d)[0]=="daily_panel": return True
    to_city(d)
    r=resolve(grab(d), read(grab(d)), "奖励")
    if not r: log("   未找到奖励入口"); return False
    d.tap(*r[:2]); time.sleep(3.0)
    if page_of(d)[0]!="daily_panel":
        r=resolve(grab(d), read(grab(d)), "每日任务")
        if r: d.tap(*r[:2]); time.sleep(2.6)
    ok=page_of(d)[0]=="daily_panel"
    log(f"   每日任务面板: {ok}")
    return ok

CARD_KW={"丰饶之间":"挑战丰饶之间","精英副本":("冒险副本挑战","昌险副本挑战","昌险制本挑战","副本挑战","冒险副本","昌险副本"),"生存挑战":("完成1关生存挑战","生存挑战"),"集会所":("完成任务集会所任务","集会所"),
         "组织祈福":"组织祈福","金币招财":"招财","忍者招募":"忍者招募",
         "秘境探险":"完成秘境探险","小队突袭":"小队突装","任务集会所":"集会所"}

ONCE_A_DAY={"小队突袭","秘境探险","生存挑战"}

@timed
def enter_via_reward(d, task):
    if not goto_daily(d): return False
    scan=CARD_KW.get(task, task)
    kws=scan if isinstance(scan,(list,tuple)) else (scan,)
    st,b,why=card_state(d,kws)
    if st=="unknown": log(f"   卡片状态不明（{why}），按需进入")
    if st=="done":
        log(f"   面板显示「已完成」→ 跳过"); return "done"
    if not b:
        if task in ONCE_A_DAY:
            log("   面板未找到该卡片 → 视为今日不可用，跳过"); return "done"
        log("   拖动后仍无对应卡片"); return False
    d.tap(*b); time.sleep(3.8)
    p=page_of(d); log(f"   落地页: {p[0]} ({p[1]:.2f})")
    return p[0] not in ("unknown","main_city","daily_panel")


def _vertical_locate(d, kw, steps=3):
    from src.ocr import all_text
    from src.city_nav import pan_search
    def loc(im):
        H,W=im.shape[:2]
        for code,kind in ((cv2.ROTATE_90_COUNTERCLOCKWISE,'ccw'),(cv2.ROTATE_90_CLOCKWISE,'cw')):
            rot=cv2.rotate(im,code)
            for t in all_text(rot):
                if kw not in t[0]: continue
                ox,oy=(W-1-t[2],t[1]) if kind=='ccw' else (t[2],H-1-t[1])
                return int(ox), int(oy)+30
        return None
    try: return pan_search(d, loc, max_steps=steps)
    except Exception: return None

@timed
def task_entry(d, name):
    to_city(d)
    xy=CITY_ENTRY.get(name)
    if xy:
        delta,_=tap_wait(d,xy,WAIT["page"])
        if delta>15: return "ok", delta
        to_city(d)
    ts=read_fast(grab(d)); b=[t for t in ts if name in t.text]
    if b:
        delta,_=tap_wait(d,(int(b[0].cx),int(b[0].cy)+30),WAIT["page"])
        if delta>15: return "ok", delta
        to_city(d)
    hit=_vertical_locate(d, name)
    if hit:
        delta,_=tap_wait(d,hit,WAIT["page"])
        if delta>15: return "ok", delta
    return "fail", 0.0

def open_reward(d):
    to_city(d)
    tap_wait(d,CITY["reward"],WAIT["page"])
    return True



def card_state(d, kws, max_drag=9):
    if isinstance(kws,str): kws=(kws,)
    def scan():
        ts=read_fast(grab(d))
        cards=[t for t in ts if any(k in t.text for k in kws) and 295<=t.cy<=350]
        if not cards: return None,None,None
        c=cards[0]; cx=int(c.cx)
        row=[t for t in ts if 398<=t.cy<=478 and abs(t.cx-cx)<=70]
        for t in row:
            if any(k in t.text for k in ("已完成","已领取","已签到")): return "done",None,"按钮已完成"
            if "前往" in t.text: return "todo",(int(t.cx),int(t.cy)),"按钮立刻前往"
        st=[t for t in ts if 352<=t.cy<=380 and abs(t.cx-cx)<=45]
        for t in st:
            j=t.text.replace(" ","")
            m=re.search(r"活跃[:：]?(\d+)/(\d+)", j)
            if m and int(m.group(1))>=int(m.group(2)): return "done",None,f"活跃{m.group(1)}/{m.group(2)}"
            m2=re.search(r"次数[:：]?0/\d+", j)
            if m2: return "done",None,m2.group(0)
        return "unknown",None,"无按钮/无状态"

    prev=None
    for _ in range(10):
        cards=[t.text for t in read_fast(grab(d)) if 295<=t.cy<=350]
        if cards==prev: break
        prev=cards
        d.swipe(750,330,1000,330,300); time.sleep(1.1)
    prev=None
    for i in range(max_drag+1):
        st,xy,why=scan()
        if st in ("todo","done"): return st,xy,why
        cards=[t.text for t in read_fast(grab(d)) if 295<=t.cy<=350]
        if cards==prev: break
        prev=cards
        d.swipe(1000,330,750,330,300); time.sleep(1.2)
    prev=None
    for i in range(9):
        st,xy,why=scan()
        if st in ("todo","done"): return st,xy,why
        cards=[t.text for t in read_fast(grab(d)) if 295<=t.cy<=350]
        if cards==prev: break
        prev=cards
        d.swipe(750,330,1000,330,300); time.sleep(1.2)
    return None,None,"未找到"


CARD_POS_CACHE={}
_POS_FILE=None

@timed
def find_card_by_drag(d, kw, max_drag=9):
    def hit():
        ts=read_fast(grab(d))
        card=[t for t in ts if kw in t.text and 300<=t.cy<=345]
        btns=[(int(t.cx),int(t.cy)) for t in ts if "前往" in t.text]
        if card and btns:
            cx=int(card[0].cx); near=[b for b in btns if abs(b[0]-cx)<80]
            if near: return min(near,key=lambda z:abs(z[0]-cx)), card[0].text
        return None, None
    card_seen=False
    for i in range(max_drag+1):
        b,txtc=hit()
        if b: log(f"   找到「{txtc}」(第{i}屏)"); return b
        if any(kw in t.text for t in read_fast(grab(d)) if 300<=t.cy<=345): card_seen=True
        prev_cards=[t.text for t in read_fast(grab(d)) if 300<=t.cy<=345]
        d.swipe(1000,330,750,330,300); time.sleep(1.2)
        now_cards=[t.text for t in read_fast(grab(d)) if 300<=t.cy<=345]
        if now_cards==prev_cards:
            log(f"   已到列表末端（第{i}屏）"); break
    for i in range(2):
        b,txtc=hit()
        if b: log(f"   回拖找到「{txtc}」(第{i}次)"); return b
        d.swipe(750,330,1000,330,300); time.sleep(1.5)
    if card_seen:
        log(f"   「{kw}」卡片存在但「立刻前往」已消失 → 今日已完成"); return "done"
    log(f"   未找到「{kw}」"); return None

PLENTY_BTN={"challenge":(531,641),"onekey":(746,642),"adjust":(1183,684)}
CITY_ENTRY={"小队突袭":(1062,421),"试炼之地":(993,282),"丰饶之间":(491,520)}




DONE_RULES={
 "好友体力":  (r"已领次数[:：]?\s*(\d+)\s*/\s*(\d+)", lambda *v: len(v)>=2 and v[0]>=v[1]),
 "活动体力":  (None, None),
 "每月签到":  (None, None),
 "丰饶之间":  (r"剩余次数[:：]?\s*(\d+)", lambda *v: len(v)>=1 and v[0]<=0),
 "小队突袭":  (r"今日可收益次数[:：]?\s*(\d+)", lambda *v: len(v)>=1 and v[0]<=0),
 "组织祈福":  (r"剩余次数[:：]?\s*(\d+)", lambda *v: len(v)>=1 and v[0]<=0),
 "生存挑战":  (r"重置次数[:：]?\s*(\d+)", None),
}

def is_done(d, task):
    j=txt(grab(d)).replace(" ","")
    if "今日已完成" in j: return True,"今日已完成"
    if task=="活动体力":
        if "领完了" in j or "明天记得再来" in j: return True,"拉面已领完"
        return False,""
    if task=="每月签到":
        if "已签到" in j: return True,"已签到"
        return False,""
    rule=DONE_RULES.get(task)
    if not rule or not rule[0]: return False,""
    m=re.search(rule[0], j)
    if not m: return False,""
    vals=[int(x) for x in m.groups() if x]
    ok=rule[1](*vals) if rule[1] else False
    return ok, m.group(0)


def _on_act_page(j: str) -> bool:
    return any(ch in j for ch in "一易乐外卖")

ACT_CLOSE_XY=(1232,53)


def open_activity(d, tries=3):
    for _ in range(tries):
        if _on_act_page(txt(grab(d))): return True
        if not is_city(d):
            to_city(d); continue
        b=[t for t in read_fast(grab(d)) if t.text.strip()=="活动" and t.cx>1100 and t.cy<120]
        xy=(int(b[0].cx),int(b[0].cy)) if b else CITY["activity"]
        d.tap(*xy); time.sleep(3.0)
    return _on_act_page(txt(grab(d)))


TRAIN_X=(1219,25)
TRAIN_RESET_XY=(764,689)
TRAIN_OK_XY=(639,451)
TRAIN_SWEEP_XY=(639,546)

def _panel_find_card(d, kw, max_swipe=8):
    for i in range(max_swipe+1):
        ts=read_fast(grab(d))
        cards=[t for t in ts if kw in t.text and 250<t.cy<400]
        if cards:
            c=cards[0]
            btns=[t for t in ts if "立刻前往" in t.text and abs(t.cx-c.cx)<95 and 400<t.cy<480]
            return c, ((int(btns[0].cx),int(btns[0].cy)) if btns else None), ts
        d.swipe(1150,330,250,330,300); time.sleep(1.5)
    return None, None, read_fast(grab(d))


def task_training(d):
    if not goto_daily(d): return False
    c, xy, ts = _panel_find_card(d, "修行")
    if c is None:
        log("   滑到尽头仍未找到「修行之路」卡片"); close_top(d); to_city(d); return False
    m=None; col=[]
    for t in ts:
        if abs(t.cx-c.cx)<110: col.append(t.text)
        if "次数" in t.text and abs(t.cx-c.cx)<95:
            m=re.search(r"(\d+)\s*[/Vv]\s*(\d+)", t.text)
    if m and int(m.group(1))>=int(m.group(2)):
        log(f"   修行之路次数 {m.group(1)}/{m.group(2)} → 本周已完成，跳过"); close_top(d); to_city(d); return True
    if any(("已完成" in s) or ("已领取" in s) for s in col):
        log(f"   卡片显示已完成（{col[:3]}）→ 跳过"); close_top(d); to_city(d); return True
    if xy is None:
        log("   卡片无「立刻前往」→ 已完成/无法进入，跳过"); close_top(d); to_city(d); return True
    d.tap(*xy); time.sleep(4.2)
    j=txt(grab(d)).replace(" ","")
    if not any(k in j for k in ("修行","重置次数","通关奖励")):
        log(f"   未进入修行之路 | {j[:50]}"); close_top(d); to_city(d); return False
    if "正在扫荡" in j:
        log("   已在扫荡中 → 直接退出，不重复触发")
        d.tap(*TRAIN_X); time.sleep(2.5); to_city(d); return True
    if "重置次数" in j:
        b=[t for t in read_fast(grab(d)) if t.text.strip()=="重置"]
        xy=(int(b[0].cx),int(b[0].cy)) if b else TRAIN_RESET_XY
        d.tap(*xy); time.sleep(2.6)
        log(f"   点「重置」@{xy}")
        for _ in range(2):
            cb=[t for t in read_fast(grab(d)) if t.text.strip()=="确定" and t.cy>400]
            oky=(int(cb[0].cx),int(cb[0].cy)) if cb else TRAIN_OK_XY
            if not cb and "确定" not in txt(grab(d)).replace(" ",""): break
            d.tap(*oky); time.sleep(2.6)
            log(f"   重置确认 @{oky}")
    j=txt(grab(d)).replace(" ","")
    if "可以扫荡" in j or "预计时间" in j:

        b=[t for t in read_fast(grab(d)) if t.text.strip() in ("扫荡","超影免费","免费完成")
           and 500<t.cy<600]
        sxy=(int(b[0].cx),int(b[0].cy)) if b else TRAIN_SWEEP_XY
        log(f"   点「{b[0].text.strip() if b else '扫荡(坐标兜底)'}」@{sxy}")
        d.tap(*sxy); time.sleep(3.0)
    j=txt(grab(d)).replace(" ","")
    if "正在扫荡" not in j:
        log(f"   扫荡未启动 | {j[:60]}"); d.tap(*TRAIN_X); time.sleep(2.0); to_city(d); return False
    log("   扫荡已启动 → 直接退出（后台继续）")
    d.tap(*TRAIN_X); time.sleep(2.5); to_city(d); return True


def task_activity(d):
    _pre(d); v0=_stamina(d)
    if not open_activity(d):
        log("   未进活动页"); return False
    j0=txt(grab(d))
    if not _on_act_page(j0) and not any(k in j0 for k in ("一乐外卖","外卖体力")):
        log(f"   未进活动页 | {j0[:50]}"); close_top(d); return False

    got=0
    box=[t for t in read_fast(grab(d)) if "一乐" in t.text]
    if box:
        d.tap(int(box[0].cx),int(box[0].cy)); time.sleep(2.8)





    trio=[(274,362),(562,362),(849,362)]
    row=[]
    if len(row)==3:
        trio=sorted([(int(t.cx),366) for t in row], key=lambda p:p[0])
        log(f"   按识别修正领取点: {trio}")
    log(f"   外卖卡位置: {trio}")
    try:
        import cv2 as _cv2
        _cv2.imwrite("data/raw/_live/ramen_before.png", grab(d))
    except Exception: pass

    _j0=txt(grab(d))
    _skip = ("拉面都领完了" in _j0)
    if _skip:
        log("   页面已提示「拉面都领完了」→ 今日已领，跳过一切点击")
    elif not _on_act_page(_j0):
        log(f"   不在外卖页（{_j0[:40]}）→ 重新打开活动页")
        if not open_activity(d):
            log("   打开活动页失败"); return False
        _skip = ("拉面都领完了" in txt(grab(d)))



    if _skip:
        log("   跳过点击（已领完，不点任何坐标）")
    else:
        for cx,cy in trio:
            d.tap(cx,cy); time.sleep(2.2)
    _j1=txt(grab(d))
    log("   页面提示「拉面都领完了」→ 三份均已领取" if "拉面都领完了" in _j1
        else "   点完未见「领完了」提示（体力增量末尾核对）")

    if not _on_act_page(_j1):
        log("   已离开活动页 → 重新打开")
        if not open_activity(d):
            log("   重新打开失败 → 跳过签到"); close_top(d); to_city(d); return True
    log("   已在活动页，开始下滑找签到")

    sg=None
    for i in range(8):
        ts=read_fast(grab(d))
        sg=[t for t in ts if "签到" in t.text]
        if sg:
            log(f"   第{i}屏找到「{sg[0].text}」@({int(sg[0].cx)},{int(sg[0].cy)})"); break
        if i==0: log("   本屏无签到项，候选：" + "/".join(t.text for t in ts if t.cx<260)[:60])
        d.swipe(90,640,90,240,300); time.sleep(1.5)
    if sg:
        d.tap(int(sg[0].cx),int(sg[0].cy)); time.sleep(3.0)
        if "已签到" in txt(grab(d)): log("   今日已签到")
        else:
            d.tap(1188,578); time.sleep(2.6)
            for kw in ("确定","领取","关闭"):
                x=[t for t in read_fast(grab(d)) if t.text.strip()==kw]
                if x: d.tap(int(x[0].cx),int(x[0].cy)); time.sleep(2.0); break
            log(f"   签到结果: {'已签到' in txt(grab(d))}")
    else:
        log("   下滑 6 屏仍未找到每月签到")
    close_top(d); to_city(d)
    v1=_stamina(d)
    log(f"   体力 {v0} → {v1} (Δ{(v1-v0) if (v0 is not None and v1 is not None) else '?'})")
    return True

def task_stamina(d):
    to_city(d); v0=_stamina(d)
    tap_wait(d,CITY["activity"],4.0)
    j=txt(grab(d))
    if "领完了" in j: log("   今日体力已领完，跳过"); return True
    for i,xy in enumerate(((278,373),(533,356),(948,379)),1):
        d.tap(*xy); time.sleep(2.4)
        if "领完了" in txt(grab(d)): log(f"   木牌{i} 后提示已领完"); break
    to_city(d); v1=_stamina(d)
    total=(v1-v0) if (v0 is not None and v1 is not None) else None
    log(f"   体力 {v0} → {v1} (Δ{total})")
    return True

def task_signin(d):
    to_city(d); tap_wait(d,CITY["activity"],4.0)
    d.swipe(90,620,90,260,300); time.sleep(1.8)
    b=[t for t in read_fast(grab(d)) if "每月签到" in t.text and t.cx<220]
    if not b: log("   未见每月签到"); return False
    d.tap(int(b[0].cx),int(b[0].cy)); time.sleep(3.4)
    j=txt(grab(d))
    if "已签到" in j: log("   今日已签到"); close_top(d); return True
    d.tap(1188,578); time.sleep(3.0)
    for kw in ("确定","领取","关闭"):
        x=[t for t in read_fast(grab(d)) if t.text.strip()==kw]
        if x: d.tap(int(x[0].cx),int(x[0].cy)); time.sleep(2.4); break
    ok="已签到" in txt(grab(d)); log(f"   签到结果: {ok}")
    close_top(d); return ok

def task_elite_sweep(d):
    _pre(d); v0=_stamina(d)
    sc=enter_via_reward(d,"精英副本")
    if sc=="done": log("   面板已完成 → 跳过"); return True
    j=txt(grab(d))
    if "故事简介" in j or "进场了" in j:
        log("   卡片跳到剧情详情页 → 返回上一层")
        close_top(d); time.sleep(1.6); j=txt(grab(d))
    if not any(k in j for k in ("冒险","昌险","可返回")):
        log(f"   落地非冒险页 | {j[:60]}"); close_top(d); return False
    log("   已进入冒险页（按文字认定）")
    tap_wait(d,(250,90),3.0)
    if "精英" not in txt(grab(d)): log("   精英页签未切成功"); close_top(d); return False
    r=resolve(grab(d), read_fast(grab(d)), "便捷扫荡")
    if not r: log("   无便捷扫荡按钮"); close_top(d); return False
    d.tap(*r[:2]); time.sleep(2.6)
    d.tap(567,597); time.sleep(1.2)
    d.tap(1031,593); time.sleep(2.8)
    for t in read_fast(grab(d)):
        if "继续扫荡" in t.text and t.cy>350:
            d.tap(int(t.cx),int(t.cy)); time.sleep(2.4); break
    t0=time.time()
    while time.time()-t0<180:
        j=txt(grab(d)).replace(" ","")
        if "体力不足" in j or "停止扫荡" not in j: break
        time.sleep(4)
    for kw in ("取消","关闭"):
        x=[t for t in read_fast(grab(d)) if t.text.strip()==kw]
        if x: d.tap(int(x[0].cx),int(x[0].cy)); time.sleep(2.0); break
    close_top(d); to_city(d)
    v1=_stamina(d)
    cost=(v0-v1) if (v0 is not None and v1 is not None) else None
    log(f"   体力 {v0} → {v1} (消耗 {cost})")
    return bool(cost and cost>0)

def _battle_over(d):
    j=txt(grab(d)).replace(" ","")
    if any(k in j for k in ("获得奖励","挑战失败","战斗失败","胜利","结算")):
        return True
    if "确定" in j and "剩余次数" not in j and "挑战" not in j:
        return True
    return False

def detect_pein(d):
    from src.battle_combo import is_pein
    for mode,tag in ((True,"竖排"),(False,"横排")):
        hit=is_pein(read_fast(grab(d), vertical=mode))
        if hit: return hit, tag
    im=grab(d); h,w=im.shape[:2]
    for x0,x1,tag in ((0,int(w*0.45),"左区"),(int(w*0.55),w,"右区")):
        crop=im[int(h*0.10):int(h*0.80), x0:x1]
        for code,nm in ((cv2.ROTATE_90_CLOCKWISE,"顺90"),(cv2.ROTATE_90_COUNTERCLOCKWISE,"逆90")):
            hit=is_pein(read_fast(cv2.rotate(crop,code), vertical=False))
            if hit: return hit, f"{tag}{nm}"
    return "", "未命中"

def task_plenty(d):
    from src.battle_combo import HUD, is_pein, run_pein, run_generic
    sc=enter_via_reward(d,"丰饶之间")
    if sc=="done": log("   面板已完成 → 跳过"); return True
    if not sc:
        log("   奖励面板无丰饶卡片；主城坐标各账号不一致，已禁用盲点回退 → 跳过")
        return False
    if "丰饶" not in txt(grab(d)): log("   非丰饶页"); close_top(d); return False
    done,why=is_done(d,"丰饶之间")
    if done: log(f"   {why} → 次数已用尽，跳过"); close_top(d); return True

    g0=_gold(d)
    d.tap(*PLENTY_BTN["onekey"]); time.sleep(2.6)
    ts=read_fast(grab(d)); j=" ".join(t.text for t in ts)
    price=[t.text for t in ts if t.text.strip().isdigit() and 400<=t.cy<=520]
    if "确认快速完成" in j:
        if price:
            log(f"   一键完成标价 {price[0]} → 非超影，改打战斗")
            d.tap(200,150); time.sleep(1.8)
        else:



            cand=[t for t in ts if t.text.strip() in ("确定","确认","立即完成")
                  or ("超影免费" in t.text and "扫荡" not in t.text)]
            cand=[t for t in cand if 330<=t.cy<=600 and 240<=t.cx<=1040]
            if not cand:
                log("   ⚠ 超影弹窗未见确认按钮 → 不猜坐标，本项判失败")
                d.tap(200,150); time.sleep(1.6); close_top(d); return False
            xy=(int(cand[0].cx),int(cand[0].cy))
            d.tap(*xy); log(f"   超影：点「{cand[0].text}」免费完成 {xy}"); time.sleep(4.2)
            for kw in ("确定","关闭","领取"):
                b=[t for t in read_fast(grab(d)) if t.text.strip()==kw]
                if b: d.tap(int(b[0].cx),int(b[0].cy)); time.sleep(2.0); break
            _dn,_why=is_done(d,"丰饶之间")
            log(f"   完成后复核：{_why or '未读到次数'}")
            close_top(d); return True


    d.tap(*PLENTY_BTN["adjust"]); time.sleep(2.6)
    hit,tag=detect_pein(d); pein=bool(hit)
    log(f"   阵容判定：{'佩恩·天道（命中「'+hit+'」/通道 '+tag+'）' if pein else '非佩恩'} → {'长按连招' if pein else '通用轮点'}")

    for kw in ("确认","确定","返回","关闭"):
        b=[t for t in read_fast(grab(d)) if t.text.strip()==kw]
        if b: d.tap(int(b[0].cx),int(b[0].cy)); time.sleep(2.0); break
    jb=txt(grab(d))
    if not any(k in jb for k in ("丰饶","剩余次数","一键完成","调整阵容","挑战")):
        log(f"   未回到丰饶页 | {jb[:60]}"); close_top(d); return False
    log("   已回到丰饶页")


    ch=[t for t in read_fast(grab(d)) if t.text.strip()=="挑战"]
    if not ch:
        log("   未找到「挑战」按钮，放弃（不盲点）"); close_top(d); return False
    d.tap(int(ch[0].cx),int(ch[0].cy)); log(f"   点「挑战」({int(ch[0].cx)},{int(ch[0].cy)})，开始连招")
    time.sleep(2.0)
    if pein: run_pein(d, lambda: _battle_over(d), max_sec=180, log=log)
    else:    run_generic(d, lambda: _battle_over(d), max_sec=180, log=log)

    for kw in ("确定","关闭","领取"):
        b=[t for t in read_fast(grab(d)) if t.text.strip()==kw]
        if b: d.tap(int(b[0].cx),int(b[0].cy)); time.sleep(2.2); break
    close_top(d); to_city(d)
    g1=_gold(d)
    if g0 is not None and g1 is not None and g1<g0: log(f"   ⚠ 金币减少 {g0-g1}")
    return g0 is None or g1 is None or g1>=g0

def task_gold(d):
    if not enter_via_reward(d,"金币招财"): return False
    n=0
    for i in range(2):
        fr=[t for t in read_fast(grab(d)) if "免费一次" in t.text]
        if not fr: break
        d.tap(int(fr[0].cx),int(fr[0].cy)); time.sleep(3.0); n+=1
    j=txt(grab(d)); log(f"   免费{n}次")
    close_top(d); return n>0

CHEST_X=(512,725,1033,1197)





CHEST_X=(512,725,1033,1197)





CHEST_X=(512,725,1033,1197)

def tap_until(d, xy, ok_fn, tries=3, wait=2.4, backoff=3.0, tag=""):
    import cv2 as _cv2
    for i in range(tries):
        d.tap(*xy); time.sleep(wait)
        if ok_fn(): return True
        try: _cv2.imwrite(f"data/raw/_live/retry_{tag or 'tap'}_{i+1}.png", grab(d))
        except Exception: pass
        log(f"   入口未生效（第 {i+1} 次，疑似半透明 HUD 挡点击）→ {backoff:.0f}s 后重试")
        time.sleep(backoff)
    return False


def task_friend(d):
    to_city(d); v0=_stamina(d)
    if not tap_until(d,(52,212), lambda: "一键领取" in txt(grab(d)), tag="friend"):
        log("   未进好友页"); close_top(d); return False
    done,why=is_done(d,"好友体力")
    if done: log(f"   {why} → 今日已领满，跳过"); close_top(d); to_city(d); return True
    for tab,xy in (("游戏好友",None),("QQ好友",(148,367))):
        if xy: d.tap(*xy); time.sleep(2.4)
        d.tap(506,597); time.sleep(2.8)
        for kw in ("确定","确认"):
            b=[t for t in read_fast(grab(d)) if t.text.strip()==kw]
            if b: d.tap(int(b[0].cx),int(b[0].cy)); time.sleep(2.2); break
        d.tap(328,596); time.sleep(2.4)
        log(f"   {tab}: 领取+赠送完成")
    v1=_stamina(d)
    log(f"   体力 {v0} → {v1}")
    close_top(d); to_city(d); return True

def task_active_chest(d):
    if not goto_daily(d): return False
    got=0
    for lab,x in zip((10,40,80,100),CHEST_X):
        before=txt(grab(d)); d.tap(x,595); time.sleep(2.6); after=txt(grab(d))
        for kw in ("确定","领取","关闭"):
            b=[t for t in read_fast(grab(d)) if t.text.strip()==kw]
            if b: d.tap(int(b[0].cx),int(b[0].cy)); time.sleep(2.0); break
        if ("获得" in after) or ("牛肉" in after) or ("勾玉" in after):
            got+=1; log(f"   宝箱{lab} 已领: {after[:36]}")
        else:
            log(f"   宝箱{lab} 无奖励迹象 → 视为已领")
    log(f"   成功 {got} 个"); return got>0

def task_share(d):
    to_city(d); g0=_gold(d)

    if not to_city(d):
        log("   回城失败 → 分享中止"); return False


    b=[]
    for attempt in range(3):
        if attempt:
            if not to_city(d): log("   回城失败 → 分享中止"); return False
        d.tap(110,45); time.sleep(3.0)
        b=[t for t in read_fast(grab(d)) if "分享" in t.text]
        if b: break
        log(f"   第{attempt+1}次未见「分享」→ 判定处于弹窗之下，点关闭 {PROMO_X} 后重开分享")
        d.tap(*PROMO_X); time.sleep(2.2)
    if not b:
        log(f"   个人页无分享（3 轮仍失败）| {txt(grab(d))[:50]}"); close_top(d); return False
    d.tap(int(b[0].cx),int(b[0].cy)); time.sleep(3.0)
    if "发给好友" not in txt(grab(d)): log("   面板无发给好友"); close_top(d); return False
    d.tap(1208,691)
    t0=time.time(); qq=False
    while time.time()-t0<40:
        j=txt(grab(d)).replace(" ","")
        if "选择聊天" in j or "取消" in j: qq=True; break
        time.sleep(2)
    if not qq: log("   QQ 未就绪，返回"); _back_key(d); to_city(d); return False
    cb=[t for t in read_fast(grab(d)) if t.text.strip()=="取消"]
    if cb: d.tap(int(cb[0].cx),int(cb[0].cy))
    else: _back_key(d)
    time.sleep(3.5)
    g1=_gold(d)
    log(f"   分享完成；金币 {g0}→{g1}")
    to_city(d); return True

def task_recruit(d):
    if page_of(d)[0]!="recruit":
        if not enter_via_reward(d,"忍者招募"):
            if task_entry(d,"招募")[0]=="fail":
                log("   无法进入招募页"); return False
    else:
        log("   已在招募页，直接执行")
    used=[]
    for tab in ("高级招募","普通招募"):
        tb=[t for t in read_fast(grab(d)) if tab in t.text]
        if tb: d.tap(int(tb[0].cx),int(tb[0].cy))

        t0=time.time(); fr=None
        while time.time()-t0<8:
            ts=read_fast(grab(d))
            fr=[t for t in ts if "免费" in t.text and "后免费" not in t.text]
            if fr: break
            time.sleep(1.0)
        if not fr:
            j=txt(grab(d))
            cd=re.search(r"(\d+):\d+:\d+后免费|(\d+)后免费", j.replace(" ",""))
            log(f"   {tab}: 无可用免费" + (f"（冷却 {cd.group(0)}）" if cd else ""))
            continue
        g0=_gold(d)
        d.tap(int(fr[0].cx),int(fr[0].cy)); time.sleep(5.5)
        ts=read_fast(grab(d))
        for kw in ("确定","确认","关闭"):
            x=[t for t in ts if t.text.strip()==kw]
            if x: d.tap(int(x[0].cx),int(x[0].cy)); time.sleep(2.6); break
        g1=_gold(d)
        after=txt(grab(d))
        gained="碎片" in after or "忍者" in after
        used.append(tab)
        log(f"   {tab}: 免费已用，出货={'是' if gained else '未见'}；金币 {g0}→{g1}")
    close_top(d); to_city(d)
    if not used: log("   两个页签均无免费（已用或冷却）→ 视为已完成")
    return True

def task_org(d):
    sc=enter_via_reward(d,"组织祈福")
    if sc=="done": log("   面板已完成 → 跳过"); return True
    jj=txt(grab(d))



    for i in range(4):
        if any(k in jj for k in ("祈福","祈褐","祈褔","纳贡","虔诚","今日祈福")):
            break
        log(f"   过渡屏（{jj[:36]}）→ 等 2.5s 再读（第{i+1}/4）")
        time.sleep(2.5)
        jj=txt(grab(d))
    if not any(k in jj for k in ("祈福","祈褐","祈褔","纳贡","虔诚","今日祈福")):
        log(f"   未进入组织页 | {jj[:50]}"); close_top(d); return False
    log("   已进入组织页（按文字认定）")
    done,why=is_done(d,"组织祈福")
    if done: log(f"   {why} → 已祈福过，跳过"); close_top(d); return True
    j0=txt(grab(d)).replace(" ","")
    m0=re.search(r"今日[祈新]福[:：]?(\d+)人", j0); n0=int(m0.group(1)) if m0 else None
    r0=re.search(r"剩余次数[:：]?(\d+)", j0); c0=int(r0.group(1)) if r0 else None
    g0=_gold(d)


    ts_p=read_fast(grab(d))
    b=[t for t in ts_p if t.text.strip()=="超影免费"] or [t for t in ts_p if "楚香祈福" in t.text]
    if not b: log("   未见免费祈福按钮（超影免费 / 楚香祈福）"); close_top(d); return False
    log(f"   点「{b[0].text}」@({int(b[0].cx)},{int(b[0].cy)})")
    d.tap(int(b[0].cx),int(b[0].cy)); time.sleep(3.2)
    for kw in ("确定","确认"):
        x=[t for t in read_fast(grab(d)) if t.text.strip()==kw]
        if x: d.tap(int(x[0].cx),int(x[0].cy)); time.sleep(2.8); break
    j1=txt(grab(d)).replace(" ","")
    m1=re.search(r"今日[祈新]福[:：]?(\d+)人", j1); n1=int(m1.group(1)) if m1 else None
    r1=re.search(r"剩余次数[:：]?(\d+)", j1); c1=int(r1.group(1)) if r1 else None
    g1=_gold(d)
    ok=(n1 is not None and n0 is not None and n1>n0) or (c1 is not None and c0 is not None and c1<c0)
    log(f"   祈福人数 {n0} → {n1}；剩余次数 {c0} → {c1}；金币 {g0} → {g1}")
    if g0 is not None and g1 is not None and g1<g0: log("   ⚠ 金币减少，疑似误点付费档位")
    close_top(d); return ok

def _squad_remain(d):
    m=re.search(r"今日可收益次数[:：]?\s*(\d+)/(\d+)", txt(grab(d)).replace(" ",""))
    return (int(m.group(1)), int(m.group(2))) if m else (None,None)

def _squad_one(d):
    before,_=_squad_remain(d)
    d.tap(1185,581); time.sleep(5)
    j=txt(grab(d))
    if "继续出战" in j:
        b=[t for t in read_fast(grab(d)) if "继续出战" in t.text][0]
        d.tap(int(b.cx),int(b.cy)); log("   拒四倍奖励")
    for i in range(10):
        time.sleep(3); j=txt(grab(d))
        if "自动战斗中" in j: log("   自动战斗已开"); break
        if "资源加载" not in j: d.tap(640,120)
    t0=time.time()
    while time.time()-t0<420:
        p=page_of(d)[0]; j=txt(grab(d))
        if p in ("battle_settle","squad") and time.time()-t0>20: break
        if "今日可收益次数" in j and time.time()-t0>60: break
        time.sleep(3)
    for kw in ("确定","关闭","领取"):
        b=[t for t in read_fast(grab(d)) if t.text.strip()==kw]
        if b: d.tap(int(b[0].cx),int(b[0].cy)); time.sleep(2.4); break
    after,_=_squad_remain(d)
    log(f"   场次结束 次数 {before} → {after}")
    return before, after

def task_squad(d):
    sc=enter_via_reward(d,"小队突袭")
    if sc is not True:
        log("   奖励卡未给入口 → 尝试试炼之地入口")
        st,_=task_entry(d,"小队突袭")
        if st=="fail":
            log("   无可用入口 → 判失败（不再默默算成功）"); return False
    jj=txt(grab(d))
    if not any(k in jj for k in ("小队","突袭","剩余","匹配","创建房间")):
        log(f"   非小队突袭页 | {jj[:50]}"); close_top(d); return False
    ok_any=False
    for i in range(2):
        left,total=_squad_remain(d)
        if left is None:
            log(f"   次数读取失败，只打第{i+1}场")
        elif left<=0:
            log(f"   次数已用尽 ({left}/{total})"); break
        log(f"   第{i+1}场（剩余 {left}/{total}）")
        b,a=_squad_one(d)
        if a is not None and b is not None and a<b: ok_any=True
        if page_of(d)[0]!="squad":
            if not enter_via_reward(d,"小队突袭"): break
    return ok_any

def task_survival(d):
    ok_enter = enter_via_reward(d,"生存挑战")
    jn = txt(grab(d)).replace(" ","")
    if ok_enter is not True and ("扫荡券" in jn or "重置次数" in jn):
        ok_enter = True; log("   按关键词认定为生存挑战页")
    if ok_enter in (False,"done"):
        log("   奖励面板无生存挑战卡，改走试炼之地")
        sc,_=task_entry(d,"试炼之地")
        if sc=="fail": log("   试炼入口也未找到"); return False
        b=[t for t in read_fast(grab(d)) if "生存挑战" in t.text]
        if not b: log("   试炼页无生存挑战"); return False
        d.tap(int(b[0].cx),int(b[0].cy)); time.sleep(3.4)
    if page_of(d)[0]!="survival" and "扫荡券" not in txt(grab(d)): log("   非生存挑战页"); return False

    j=txt(grab(d)).replace(" ","")
    m=re.search(r"(?:重置|重罝|重教)[次坎]数[:：]?\s*(\d+)", j)
    if m is None:
        log(f"   ★读不到「重置次数」→ 中止（不扫荡）| {j[:60]}")
        return False
    log(f"   重置次数读数: {m.group(1)}")
    if int(m.group(1))>=1:

        d.tap(883,697); time.sleep(2.4)
        for kw in ("确定","确认"):
            x=[t for t in read_fast(grab(d)) if t.text.strip()==kw]
            if x: d.tap(int(x[0].cx),int(x[0].cy)); time.sleep(2.6); break
        _m2=re.search(r"(?:重置|重罝|重教)[次坎]数[:：]?\s*(\d+)", txt(grab(d)).replace(" ",""))
        if _m2 and int(_m2.group(1))==0:
            log("   已重置一次（读数归 0，验证通过）")
        else:
            log(f"   ★重置未生效（读数 {_m2.group(1) if _m2 else '未检出'}）→ 中止，不扫荡")
            return False
    else:
        log(f"   重置次数={m.group(1) if m else '?'}，可直接扫荡")
    DIALOG_KW=("确定继续一键扫荡","确定以该名单出战")
    OK_TWO=(522,452); CANCEL_TWO=(757,452); OK_SINGLE=(639,451)

    def _ticket():
        m=re.search(r"扫荡券[:：]?(\d+)", txt(grab(d)).replace(" ",""))
        return int(m.group(1)) if m else None

    def _pick_ok():
        for xy in (None, OK_TWO, OK_SINGLE):
            if xy is None:
                b=[t for t in read_fast(grab(d)) if t.text.strip()=="确定" and t.cy>380]
                if not b: continue
                xy=(int(b[0].cx),int(b[0].cy))
            d.tap(*xy); time.sleep(2.4)
            if not any(k in txt(grab(d)).replace(" ","") for k in DIALOG_KW):
                return True
        return False

    tk0=_ticket()
    for _ in range(8):
        ts=read_fast(grab(d)); jn=" ".join(t.text for t in ts).replace(" ","").replace("\n","")
        if "更换忍者" in jn:
            log("   误入「更换忍者」→ 点右上 X 退出该面板")
            d.tap(838,104); time.sleep(1.8); continue
        if any(k in jn for k in DIALOG_KW):
            if _pick_ok(): log("   弹窗「确定」已点掉"); continue
            log("   ⚠「确定」三处点击后弹窗仍在 → 点取消收场，判失败")
            d.tap(*CANCEL_TWO); time.sleep(2.0); break
        if "准备就绪" in jn: kw="准备就绪"
        elif (("开始扫荡" in jn) or ("超影免费扫荡" in jn) or ("免费扫荡" in jn)) and "停止扫荡" not in jn:

            kw=("超影免费扫荡" if "超影免费扫荡" in jn else ("免费扫荡" if "免费扫荡" in jn else "开始扫荡"))
        else: break
        b=[t for t in ts if t.text.strip()==kw] or [t for t in ts if kw in t.text]
        if not b: break
        d.tap(int(b[0].cx),int(b[0].cy)); time.sleep(2.6)
        try:
            import cv2 as _c
            _c.imwrite(f"data/raw/_live/sweep_{kw}.png", grab(d))
        except Exception: pass
    t0=time.time(); started=False; saw_stop=0; saw_run=False
    while time.time()-t0<150:
        jn=txt(grab(d)).replace(" ","")
        if ("正在扫荡" in jn) or ("扫荡中" in jn):
            saw_run=True; started=True
        if "停止扫荡" in jn:

            saw_stop+=1; time.sleep(5)
            if saw_run or saw_stop>=2: started=True
            continue
        if started: break
        if any(k in jn for k in DIALOG_KW):
            if _pick_ok(): continue
            log("   ⚠ 扫荡确认弹窗仍未消失 → 点取消，判失败")
            d.tap(*CANCEL_TWO); time.sleep(2.0); break
        if time.time()-t0>25: break
        time.sleep(3)
    tk1=_ticket()
    if tk0 is not None and tk1 is not None and tk1<tk0:
        started=True; log(f"   扫荡券 {tk0}→{tk1}，凭证确认已扫荡")
    if not started:
        log(f"   扫荡未启动（未见「正在扫荡」；券 {tk0}→{tk1} 未减；「停止扫荡」出现 {saw_stop} 次）"
            " → 判失败，不谎报成功")
        close_top(d); return False
    log(f"   扫荡结束 (开始=True, {time.time()-t0:.0f}s)")
    close_top(d); return True

def task_secret(d):
    if not enter_via_reward(d,"秘境探险"): return False
    p=page_of(d)[0]; log(f"   落地: {p}")
    if p!="mijing_lobby": log("   未进组队大厅，中止"); return False
    log("   已进组队大厅（不点开始匹配）")
    for _ in range(4):
        if page_of(d)[0]!="mijing_lobby": break
        close_top(d)
    left=page_of(d)[0]!="mijing_lobby"
    log(f"   退出: {'已离开' if left else '仍在组队大厅'}")
    to_city(d); return left


def task_jishi(d):
    try:
        import tools.task_hall as H
        return H.main([]) == 0
    except Exception as e:
        log(f"   集会所异常: {type(e).__name__}: {e}")
        return False

ORDER=[
 ("分享",task_share),("好友体力",task_friend),("完成一关修行之路",task_training),("活动(体力+签到)",task_activity),
 ("精英副本扫荡",task_elite_sweep),("组织祈福",task_org),("金币招财",task_gold),
 ("忍者招募",task_recruit),("小队突袭",task_squad),

 ("丰饶之间",task_plenty),("集会所",task_jishi),("活跃宝箱",task_active_chest),
]
def main():
    ap=argparse.ArgumentParser(); ap.add_argument("--only",default=""); ap.add_argument("--dry",action="store_true")
    a=ap.parse_args(); only=set(x for x in a.only.split(",") if x)
    st=json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}
    d=AdbDevice.from_settings(); _D[0]=d
    log("起点:", scene(read(grab(d)))[0])
    for name,fn in ORDER:
        if only and name not in only: continue
        log(f"[{name}]")
        g0=_gold(d)
        try:
            with Ev(d) as ev:
                ok=fn(d)
            if (not ev.ok) and (not ev.unknown) and "已签到" not in txt(grab(d)) and "领完了" not in txt(grab(d)):
                log("   任务返回值 True 但无凭证 → 记为未执行")
                ok=False
        except Exception as e:
            log(f"   异常 {type(e).__name__}: {e}"); ok=False
        g1=_gold(d)
        if g0 is not None and g1 is not None and g1<g0:
            log(f"   ⚠ 违规：任务 {name} 消耗金币 {g0-g1}（{g0}→{g1}），立即中止并记为失败")
            ok=False; st[name]={"ok":False,"t":time.strftime("%H:%M"),"gold":g0-g1}
            STATE.write_text(json.dumps(st,ensure_ascii=False,indent=2),encoding="utf-8")
            to_city(d); break
        st[name]={"ok":bool(ok),"t":time.strftime("%H:%M")}
        import gc; gc.collect()
        timing_report()
        STATE.write_text(json.dumps(st,ensure_ascii=False,indent=2),encoding="utf-8")
        to_city(d)
    log("汇总:", json.dumps(st,ensure_ascii=False))
if __name__=="__main__": main()
