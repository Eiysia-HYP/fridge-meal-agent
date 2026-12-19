"""本地协同引擎：没有大模型 API Key 也能让冰箱「听得懂、办得成」。

它把常见的自然语言意图路由到确定性的业务函数上：
- 问库存 / 问临期 / 问营养 / 要晚餐计划 / 要购物清单 / 增删食材 / 修改菜单。
这就是 Alpha 阶段「没有 DASHSCOPE_API_KEY 聊天完全不可用」问题的解法。
"""
from __future__ import annotations

import re
from datetime import date
from typing import Any

from . import coordinator, inventory, local_recipes, memory, nutrition, shelf_life

# ---------------------------------------------------------------------------
# 意图识别
# ---------------------------------------------------------------------------
_PLAN_WORDS = (
    "今晚", "吃什么", "吃啥", "推荐", "菜谱", "做饭", "晚餐", "午餐", "早餐",
    "清库存", "菜单", "来一道", "来份", "饿了", "想吃", "安排",
)
_FRESH_WORDS = (
    "过期", "临期", "快坏", "快过期", "还能放", "能放多久", "先吃", "保质期",
    "新鲜", "鲜度", "到期", "坏了", "烂了", "变质", "先消灭", "多久吃完",
)
_HEALTH_WORDS = (
    "健康", "营养", "均衡", "膳食", "减脂", "控糖", "血压", "维生素",
    "蛋白", "卡路里", "热量", "发胖", "膳食纤维",
)
_SHOP_WORDS = ("购物", "买什么", "缺什么", "补买", "采购", "要买", "还需要买", "缺啥")
_INV_WORDS = ("库存", "还有什么", "有什么", "冰箱里", "有哪些", "存货", "都有啥")
_ADD_WORDS = ("添加", "加入", "新增", "录入", "买了", "放入", "存了", "加了", "放进", "收进")
_CONSUME_WORDS = ("吃掉了", "用掉", "消耗", "扔掉", "丢了", "已食用", "吃完了", "用了", "吃掉", "用完")
_HELP_WORDS = ("你好", "您好", "hi", "hello", "帮助", "你能做什么", "你会什么", "怎么用", "使用说明", "在吗", "你是谁", "help")

_MODIFY_RE = re.compile(
    r"(?:把|将|给)?\s*(主食或汤|主菜|配菜|主食|汤)\s*(?:换成|改成|改为|换为|换个|换一道|换一道别的)\s*([\u4e00-\u9fa5A-Za-z]+)"
)


def detect_intent(text: str) -> str:
    t = (text or "").strip().lower()
    if not t:
        return "help"
    if _MODIFY_RE.search(t):
        return "modify"
    if any(w in t for w in _PLAN_WORDS):
        return "plan"
    if any(w in t for w in _FRESH_WORDS):
        return "freshness"
    if any(w in t for w in _HEALTH_WORDS):
        return "health"
    if any(w in t for w in _SHOP_WORDS):
        return "shopping"
    if any(w in t for w in _INV_WORDS):
        return "inventory"
    if any(w in t for w in _ADD_WORDS):
        return "add"
    if any(w in t for w in _CONSUME_WORDS):
        return "consume"
    if any(w in t for w in _HELP_WORDS):
        return "help"
    return "unknown"


# ---------------------------------------------------------------------------
# 参数解析
# ---------------------------------------------------------------------------
_CN_DIGITS = {"零": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
_PEOPLE_RE = re.compile(r"([0-9一二两三四五六七八九十]+)\s*(?:个)?\s*(?:人|口|位)")
_AVOID_CANDIDATES = (
    "辣椒", "海鲜", "乳制品", "花生", "香菜", "牛奶", "鸡蛋", "牛肉", "猪肉", "芒果",
    "香菇", "麸质", "面筋", "酱油", "辣", "葱", "姜", "蒜", "虾", "蟹", "鱼", "蛋", "奶",
)
_PREFERENCE_WORDS = (
    "清淡", "少油", "少盐", "低脂", "减脂", "高蛋白", "快手", "下饭",
    "暖胃", "养胃", "家常", "素食", "甜品", "早餐",
)
_QTY_UNIT_RE = re.compile(
    r"(\d+(?:\.\d+)?|[一二两三四五六七八九十半]+)\s*(个|颗|只|盒|袋|瓶|把|根|棵|克|千克|公斤|斤|两|毫升|升|杯|碗|瓣|条|片|块|份)"
)
_SHELF_DAYS_RE = re.compile(r"(?:保质期|可放|能放|存放)\s*(\d+)\s*天")


def parse_number(token: str) -> float | None:
    token = (token or "").strip()
    if not token:
        return None
    if token == "半":
        return 0.5
    try:
        return float(token)
    except ValueError:
        pass
    if "点" in token:
        left, _, right = token.partition("点")
        whole = parse_number(left) if left else 0
        if whole is None:
            return None
        digits = "".join(str(_CN_DIGITS.get(ch, ch)) for ch in right)
        try:
            return float(f"{int(whole)}.{digits}")
        except ValueError:
            return None
    if token == "十":
        return 10
    if "十" in token:
        left, _, right = token.partition("十")
        tens = _CN_DIGITS.get(left, 1) if left else 1
        ones = _CN_DIGITS.get(right, 0) if right else 0
        return float(tens * 10 + ones)
    if len(token) == 1 and token in _CN_DIGITS:
        return float(_CN_DIGITS[token])
    return None


def parse_people(text: str) -> int | None:
    m = _PEOPLE_RE.search(text or "")
    if not m:
        return None
    n = parse_number(m.group(1))
    if n is None:
        return None
    return max(1, min(12, int(n)))


def parse_avoid(text: str) -> list[str]:
    t = (text or "").strip()
    if not t:
        return []
    found: list[tuple[int, str]] = []

    # 「忌口：花生、香菜」这类列表写法
    idx = t.find("忌口")
    if idx >= 0:
        tail = t[idx + 2:]
        tail = re.sub(r"^[\s:：]+", "", tail)
        segment = re.split(r"[，,。；;\n]", tail)[0]
        for cand in _AVOID_CANDIDATES:
            pos = segment.find(cand)
            if pos >= 0 and all(c != cand for _, c in found):
                found.append((idx + 2 + pos, cand))

    for cand in _AVOID_CANDIDATES:
        patterns = (
            r"(?:不吃|不要|不能吃|忌口?|别放|不放|戒|不喝|不碰)\s*[:：]?\s*" + re.escape(cand),
            re.escape(cand) + r"\s*过敏",
        )
        for pat in patterns:
            m = re.search(pat, t)
            if m and all(c != cand for _, c in found):
                found.append((m.start(), cand))
                break

    found.sort(key=lambda x: x[0])
    return [c for _, c in found]


def parse_preference(text: str) -> str | None:
    t = text or ""
    found = [w for w in _PREFERENCE_WORDS if w in t]
    return "、".join(found) if found else None


_KNOWN_FOODS: tuple[str, ...] = tuple(sorted(
    {kw for rule in shelf_life.RULES for kw in rule.keywords},
    key=len, reverse=True,
))


def _find_food(text: str) -> str | None:
    best: str | None = None
    best_len = 0
    best_pos = len(text) + 1
    for kw in _KNOWN_FOODS:
        pos = text.find(kw)
        if pos < 0:
            continue
        if len(kw) > best_len or (len(kw) == best_len and pos < best_pos):
            best, best_len, best_pos = kw, len(kw), pos
    return best


def parse_food_quantity(text: str) -> dict[str, Any] | None:
    """从「买了 2 个鸡蛋」之类的句子里解析出 食材/数量/单位/可选保质期。"""
    m = _QTY_UNIT_RE.search(text or "")
    if not m:
        return None
    qty = parse_number(m.group(1))
    if qty is None or qty <= 0:
        return None
    name = _find_food(text or "")
    if not name:
        return None
    days_match = _SHELF_DAYS_RE.search(text or "")
    return {
        "name": name,
        "quantity": qty,
        "unit": m.group(2),
        "shelf_life_days": int(days_match.group(1)) if days_match else None,
    }


# ---------------------------------------------------------------------------
# 回复文本格式化
# ---------------------------------------------------------------------------
def _qty(v: Any) -> str:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return str(v)
    if abs(f - round(f)) < 1e-9:
        return str(int(round(f)))
    return f"{f:g}"


def _trace(key: str, name: str, icon: str, role: str, summary: str, detail: str = "") -> dict[str, str]:
    return {"key": key, "name": name, "icon": icon, "role": role, "summary": summary, "detail": detail}


def _help_reply() -> str:
    return (
        "我是「鲜知」冰箱食材管家，和 4 个小智能体一起工作：\n"
        "⏰ 鲜度卫士：盯紧保质期，排出「今日先吃榜」\n"
        "👩‍🍳 菜谱规划师：优先用掉临期食材，避开你的忌口\n"
        "💚 营养健康师：按《中国居民膳食指南》看库存结构\n"
        "🛒 购物助手：把还缺的主料列成清单\n\n"
        "你可以直接说：\n"
        "• 冰箱里还有什么？\n"
        "• 什么快过期了？\n"
        "• 今晚两个人吃什么？忌辣\n"
        "• 我今天的营养均衡吗？\n"
        "• 生成购物清单"
    )


def _inventory_reply(items: list[dict[str, Any]]) -> str:
    if not items:
        return "冰箱还是空的～去「食材」页面录入第一份食材，或者对我说「加入 2 盒 牛奶 保质期 7 天」。"
    lines = [f"冰箱里现在有 {len(items)} 种食材："]
    for it in items:
        lines.append(
            f"{it.get('emoji', '🥫')} {it['name']} {_qty(it['quantity'])}{it['unit']} · "
            f"{it.get('statusLabel') or ''}（{it.get('statusName') or ''}）"
        )
    lines.append("")
    lines.append("想看先吃谁，可以问我「什么快过期了？」")
    return "\n".join(lines)


def _freshness_reply(report: dict[str, Any]) -> str:
    counts = report["counts"]
    lines = [f"⏰ 鲜度扫描 · {report['today']}", report["headline"]]
    if report["discard"]:
        lines.append("🔴 已过期（请勿食用，尽快清理）：" + "、".join(
            f"{it['name']}（{it['statusLabel']}）" for it in report["discard"]
        ))
    urgent = report["byStatus"]["urgent"]
    if urgent:
        lines.append("🟠 今明两天到期：" + "、".join(
            f"{it['name']}（{it['statusLabel']}）" for it in urgent
        ))
    soon = report["byStatus"]["soon"]
    if soon:
        lines.append("🟡 3 天内到期：" + "、".join(
            f"{it['name']}（{it['statusLabel']}）" for it in soon
        ))
    if report["eatFirst"]:
        lines.append("")
        lines.append("今日先吃榜：")
        for idx, it in enumerate(report["eatFirst"][:5], start=1):
            if it.get("bestBeforePassed"):
                timing = f"已过最佳赏味期（建议日 {it['recommendedEatBy']}），最晚 {it['safeUntil']} 前吃完"
            else:
                timing = f"建议 {it['recommendedEatBy']} 前吃完（最晚 {it['safeUntil']}）"
            lines.append(
                f"{idx}. {it['emoji']} {it['name']} {_qty(it['quantity'])}{it['unit']} — {it['statusLabel']}，"
                f"{timing}"
            )
    else:
        lines.append("")
        lines.append("目前没有需要优先处理的临期食材。")
    return "\n".join(lines)


def _health_reply(health: dict[str, Any]) -> str:
    lines = [
        "💚 营养健康师 · 库存膳食结构评估",
        f"膳食均衡分：{health['score']} / 100 · {health['level']}",
        "",
    ]
    for g in health["groups"]:
        lines.append(
            f"{g['emoji']} {g['label']}：约 {_qty(g['grams'])}g（推荐 {g['recommendedMin']}–{g['recommendedMax']}g）— {g['status']}"
        )
    lines.append("")
    lines.append("建议：")
    for tip in health["tips"][:4]:
        lines.append("• " + tip)
    lines.append("")
    lines.append("（" + health["disclaimer"] + "）")
    return "\n".join(lines)


def _plan_reply(result: dict[str, Any]) -> str:
    plan = result["plan"]
    slots = plan.get("slots") or []
    lines = [f"🍽️ 今晚的清库存菜单 · {result['people']} 人份 · {result['todayLabel']}"]
    if plan.get("avoid"):
        lines.append("已避开忌口：" + "、".join(plan["avoid"]))
    if not slots:
        lines.append("")
        lines.append(plan["notes"][0] if plan.get("notes") else "暂时没有合适的菜谱，请换个条件再试试。")
        return "\n".join(lines)

    icon = {"主菜": "🍳", "配菜": "🥬", "主食或汤": "🍲"}
    for slot in slots:
        lines.append("")
        lines.append(f"{icon.get(slot['slot'], '🍽️')} {slot['slot']}｜{slot['recipe']['name']}（{slot['recipe'].get('time', '')}）")
        lines.append(f"   {slot['reason']}")
        have_names = "、".join(h["name"] for h in slot["have"]) or "无"
        lines.append(f"   已有：{have_names}")
        if slot["missing"]:
            miss = "、".join(m["name"] + (f" {m['measure']}" if m.get("measure") else "") for m in slot["missing"])
            lines.append(f"   还缺：{miss}")
        if slot["usesExpiring"]:
            lines.append("   🔥 用掉临期：" + "、".join(slot["usesExpiring"]))
    lines.append("")
    if plan["shoppingList"]:
        lines.append("🛒 需要补买：" + "、".join(i["name"] for i in plan["shoppingList"]))
    else:
        lines.append("🛒 需要补买：无，现有库存可以覆盖。")
    lines.append("💚 营养师：" + plan["health"]["summary"])
    lines.append("📖 详细做法与协同过程见「清库存晚餐」页面。")
    return "\n".join(lines)


def _shopping_reply(plan: dict[str, Any] | None) -> str:
    if not plan:
        return "还没有晚餐计划。先对我说「今晚两个人吃什么？」，我让菜谱规划师排好菜单，再让购物助手列缺口。"
    shopping = plan.get("shoppingList") or []
    if not shopping:
        return "🛒 购物助手：现有库存可以覆盖当前计划所需的主料，不需要额外补买。"
    lines = [f"🛒 购物清单 · 来自「{plan.get('title', '最近一次晚餐计划')}」", ""]
    for i, item in enumerate(shopping, start=1):
        sources = "、".join(item.get("sources") or [])
        measure = f" {item['measure']}" if item.get("measure") else ""
        lines.append(f"{i}. {item['name']}{measure}" + (f"（用于：{sources}）" if sources else ""))
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 主入口
# ---------------------------------------------------------------------------
def answer(session_id: str, message: str, today: date | str | None = None) -> dict[str, Any]:
    """处理一句话并写入会话记忆；返回 reply / mode / intent / agentTrace。"""
    text = (message or "").strip()
    intent = detect_intent(text)
    trace: list[dict[str, str]] = []
    extra: dict[str, Any] = {}
    reply = ""

    if intent == "help":
        reply = _help_reply()
        trace = [_trace("concierge", "总协调官", "🧭", "意图分派", "识别为使用帮助", "本地协同引擎处理，无需大模型 API Key")]

    elif intent == "inventory":
        items = inventory.list_items(today=today)
        reply = _inventory_reply(items)
        trace = [_trace("stock", "库存管家", "🧊", "库存查询", f"读取库存 {len(items)} 种食材", "数据来自 SQLite 实时库存")]

    elif intent == "freshness":
        items = inventory.list_items(today=today)
        report = shelf_life.freshness_report(items, today)
        reply = _freshness_reply(report)
        counts = report["counts"]
        trace = [_trace(
            "freshness", "鲜度卫士", "⏰", "保质期扫描",
            f"扫描 {counts['total']} 种食材：{counts['expiring']} 项临期、{counts['expired']} 项过期",
            report["headline"],
        )]
        extra["freshness"] = report

    elif intent == "health":
        items = inventory.list_items(today=today)
        health = coordinator.health_report(items, today)
        reply = _health_reply(health)
        trace = [_trace("nutrition", "营养健康师", "💚", "膳食结构评估", f"膳食均衡分 {health['score']} 分 · {health['level']}", health["summary"])]
        extra["health"] = health

    elif intent == "plan":
        session = memory.get_session(session_id)
        people = parse_people(text)
        new_avoid = parse_avoid(text)
        pref = parse_preference(text)
        merged_avoid = list(dict.fromkeys([*(session.get("avoid") or []), *new_avoid]))
        people_val = people or session.get("people") or 2
        pref_val = pref or session.get("preference")
        result = coordinator.run_dinner(
            session_id, people=people_val, avoid=merged_avoid,
            preference=pref_val, today=today, persist=True,
        )
        reply = _plan_reply(result)
        trace = result["agentTrace"]
        extra["plan"] = result["plan"]

    elif intent == "shopping":
        session = memory.get_session(session_id)
        plan = session.get("lastPlan")
        reply = _shopping_reply(plan)
        count = len((plan or {}).get("shoppingList") or [])
        trace = [_trace("shopping", "购物助手", "🛒", "主料缺口清单", f"根据最近一次计划生成 {count} 项待购清单" if plan else "还没有可用的晚餐计划", "购物量 = 计划所需主料 − 现有可用库存")]

    elif intent == "add":
        parsed = parse_food_quantity(text)
        if not parsed:
            reply = ("我在句子里没找到「数量 + 单位 + 食材」，可以这样说：\n"
                     "「加入 2 盒 牛奶 保质期 7 天」或「买了 3 个 西红柿」。\n"
                     "也可以去「食材」页面用表单录入。")
            trace = [_trace("stock", "库存管家", "🧊", "语音/文字录入", "未解析出完整食材信息", "请补充数量、单位与食材名")]
        else:
            item = inventory.add_item(
                parsed["name"], parsed["quantity"], parsed["unit"],
                shelf_life_days=parsed.get("shelf_life_days"), today=today,
            )
            reply = (
                f"✅ 已把 {_qty(parsed['quantity'])}{parsed['unit']}「{parsed['name']}」放进冰箱。\n"
                f"现在共有 {_qty(item['quantity'])}{item['unit']}；按本地保鲜知识库估算：{item['category']} · {item['storage']}保存，"
                f"最佳食用至 {item['bestBefore']}，最晚 {item['safeUntil']}（{item['statusLabel']}）。\n"
                f"小贴士：{item.get('tip', '')}"
            )
            trace = [_trace("freshness", "鲜度卫士", "⏰", "入库保鲜", f"已为「{item['name']}」估算保质期至 {item['expiresOn']}", item.get("tip", ""))]

    elif intent == "consume":
        parsed = parse_food_quantity(text)
        if not parsed:
            reply = "想记下吃掉了什么，可以这样说：「用掉 2 个 鸡蛋」或「吃掉 1 盒 牛奶」。"
            trace = [_trace("stock", "库存管家", "🧊", "出库记录", "未解析出完整食材信息", "")]
        else:
            try:
                item = inventory.consume(parsed["name"], parsed["quantity"])
                if item.get("status") == "finished":
                    reply = f"✅ 已记下：用掉 {_qty(parsed['quantity'])}{parsed['unit']}「{parsed['name']}」，这一项已经吃完啦。"
                else:
                    reply = f"✅ 已记下：用掉 {_qty(parsed['quantity'])}{parsed['unit']}「{parsed['name']}」，还剩 {_qty(item['quantity'])}{item['unit']}（{item['statusLabel']}）。"
                trace = [_trace("stock", "库存管家", "🧊", "库存扣减", f"已扣减 {parsed['name']} {_qty(parsed['quantity'])}{parsed['unit']}", "库存已实时更新")]
            except ValueError as exc:
                reply = f"没能扣减：{exc}"
                trace = [_trace("stock", "库存管家", "🧊", "库存扣减", "操作未完成", str(exc))]

    elif intent == "modify":
        m = _MODIFY_RE.search(text)
        if not m:
            reply = "想换菜可以这样说：「把主菜换成鱼」或「把汤改成番茄豆腐汤」。"
        else:
            slot_raw, keyword = m.group(1), m.group(2)
            slot = {"汤": "主食或汤", "主食": "主食或汤"}.get(slot_raw, slot_raw)
            keyword = re.sub(r"(吧|可以吗|好吗|试试|一下|怎么样|行吗)$", "", keyword).strip()
            session = memory.get_session(session_id)
            plan = session.get("lastPlan")
            if not plan or not plan.get("slots"):
                reply = "你还没有晚餐计划，先问我「今晚两个人吃什么？」，我生成后再帮你换菜。"
            else:
                items = inventory.list_items(today=today)
                avoid = plan.get("avoid") or []
                candidates = [
                    r for r in local_recipes.search(keyword, limit=24)
                    if not local_recipes._contains_avoid(r, avoid)
                ]
                if not candidates:
                    reply = f"本地菜谱库里没有找到符合忌口的「{keyword}」菜谱，可以换个说法，比如「把主菜换成鱼」。"
                    trace = [_trace("recipe", "菜谱规划师", "👩‍🍳", "菜单修改", f"没有找到符合忌口的「{keyword}」", "")]
                else:
                    picked = candidates[0]
                    try:
                        plan = local_recipes.replace_slot(plan, slot, picked, items, today)
                        memory.update_session(
                            session_id, lastPlan=plan, lastShoppingList=plan.get("shoppingList") or [],
                        )
                        target = next(s for s in plan["slots"] if s["slot"] == slot or s["recipe"]["name"] == slot_raw)
                        reply = (
                            f"✅ 已把「{target['slot']}」换成「{picked['name']}」（{picked.get('time', '')}）。\n"
                            f"推荐理由：{target['reason']}\n"
                            f"还缺：{('、'.join(x['name'] for x in target['missing']) or '无')}\n"
                            f"🛒 更新后的购物清单：{('、'.join(i['name'] for i in plan['shoppingList']) or '无需补买')}"
                        )
                        trace = [_trace("recipe", "菜谱规划师", "👩‍🍳", "菜单修改", f"已把「{target['slot']}」换成「{picked['name']}」", "仅替换指定时段，其余菜品与忌口条件保留")]
                    except ValueError as exc:
                        reply = f"换菜失败：{exc}"
            if not trace:
                trace = [_trace("recipe", "菜谱规划师", "👩‍🍳", "菜单修改", "未完成换菜", "")]

    else:  # unknown
        reply = ("这句话我还没完全听懂。可以试试：\n"
                 "• 冰箱里还有什么？\n• 什么快过期了？\n• 今晚两个人吃什么？忌辣\n"
                 "• 我今天的营养均衡吗？\n• 把主菜换成鱼")
        trace = [_trace("concierge", "总协调官", "🧭", "意图分派", "未匹配到明确意图，已返回使用示例", "")]

    memory.append_message(session_id, "assistant", reply)
    return {
        "reply": reply,
        "mode": "local",
        "intent": intent,
        "agentTrace": trace,
        "toolTrace": [],
        **extra,
    }
