from __future__ import annotations


INVARIANTS = """
1. 主城布局会变（视角/拖动/活动位），**任何固定坐标都不可信**。
   所有入口必须"先找后点"：OCR 文字锚 → 图标模板匹配 → 实在找不到才滑动搜索。
   禁止把 (x,y) 写死当入口。
2. **只有「冒险 → 精英副本」消耗体力**（每次出战 10 点）。
   丰饶之间、生存挑战、秘境探险、任务集会所、组织祈福、小队突袭、金币招财、
   忍者招募 —— 全都不消耗体力，不得以"体力不足"为由跳过它们。
3. 消耗类任务（金币招财、忍者招募）只允许使用**免费次数**，绝不花金币/点券。
"""

from dataclasses import dataclass

@dataclass
class Ctx:
    active: int = 0
    stamina: int = 0
    boxes_done: bool = False
    task_done: set = None

def decide(page: str, ctx: Ctx) -> tuple[str, str]:
    if page == "stamina_short":
        return "关闭弹窗", "体力不足，不购买（会消耗点券），退出弹窗"
    if page == "sweep_dialog":
        if ctx.stamina < 10:
            return "关闭弹窗", "体力不足 10，放弃本次扫荡"
        return "一键全选后扫荡", "弹层已开：勾全选 → 扫荡 → 若提示满星则继续扫荡"
    if page == "elite_stage_list":

        if ctx.stamina < 10:
            return "返回", "体力不足，仅影响精英扫荡，跳过此项"
        return "便捷扫荡", "体力充足，打开便捷扫荡弹层"
    if page in ("adventure_page", "UNKNOWN"):
        return "返回", "非目标页，退回上一层重新判断"
    if page == "battle_settle":
        return "关闭结算", "结算页，关掉继续下一项"
    if page == "daily_panel":
        if ctx.active >= 100 and not ctx.boxes_done:
            return "领取活跃宝箱", "活跃度≥100，先领四个宝箱"
        if ctx.active < 100:
            return "执行下一个任务", "活跃度未达 100，继续做任务（优先组织祈福→精英扫荡）"
        return "返回", "面板任务已处理完，回主城"
    if page == "org_home":
        return "组织祈福", "在组织页内完成每日祈福（免费）"
    if page == "main_city":
        return "打开奖励", "从主城进入奖励→每日任务"
    return "返回", f"未知页面 {page}，保守退回"

PRIORITY = [

    ("小队突袭", "组队玩法，收益稳定"),
    ("丰饶之间", "经验/声望，剩余次数制"),
    ("组织祈福", "每日免费，无消耗"),
    ("金币招财", "只用免费次数，不花金币"),
    ("忍者招募", "只用免费招募券，不消耗金币"),
    ("生存挑战", "试炼之地二级入口"),
    ("秘境探险", "主城无入口，需冒险页跳转"),
    ("任务集会所", "按 S/稀有/师徒 优先级接取"),
    ("决斗场", "优先级最低：无法击败真人玩家"),
]


FREE_ONLY = {"金币招财", "忍者招募"}







MAX_STAR_PROMPT = "继续扫荡"


def sweep_confirm_button(texts):
    hits = [t for t in texts if MAX_STAR_PROMPT in getattr(t, "text", "")]
    if len(hits) < 2:
        return None
    btn = max(hits, key=lambda t: t.cy)
    return int(btn.cx), int(btn.cy)





ENTRY_PATHS = {
    "小队突袭":   {"from": "main_city", "how": "主城图标（右中部）"},
    "丰饶之间":   {"from": "main_city", "how": "主城图标（中下部）"},
    "组织祈福":   {"from": "org_home",  "how": "主城→组织→祈福"},
    "金币招财":   {"from": "daily_panel", "how": "奖励→每日任务卡片「立刻前往」"},
    "忍者招募":   {"from": "main_city", "how": "主城右侧「招募」"},
    "生存挑战":   {"from": "main_city", "how": "主城→试炼之地→生存挑战（二级）"},
    "秘境探险":   {"from": "main_city", "how": "主城→忍者挑战→页面左侧竖排「秘境探险」",
                   "wait_after_enter": 5.0,
                   "note": "进入忍者挑战后要等 3~5 秒镜头回正才看得到；"
                           "若仍识别不到，让人物向左走一点即可露出入口"},
    "任务集会所": {"from": "main_city", "how": "主城图标（左中部）"},
    "决斗场":     {"from": "main_city", "how": "主城图标（右中部）"},
}


def enter_hint(task: str) -> dict:
    return ENTRY_PATHS.get(task, {"from": "main_city", "how": "未知入口"})







SURVIVAL_RULES = {
    "read": "重置次数",
    "reset_when": 1,
    "sweep_button": "开始扫荡",
    "running_marker": "停止扫荡",
    "currency": "扫荡券",
}
