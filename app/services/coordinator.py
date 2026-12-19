"""总协调官：把「鲜度卫士 → 菜谱规划师 → 营养健康师 → 购物助手」
四个角色串成一条可复算的协同链路。

Beta 的「杀手级功能」——一键清库存晚餐，就是这里的 run_dinner()。
它不依赖大模型：本地规则引擎给出确定性结果；配置了 API Key 时，
聊天入口会由大模型通过 Function Calling 调用同一套工具。
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Any

from . import inventory, local_recipes, memory, nutrition, shelf_life


def _today(today: date | str | None = None) -> date:
    if isinstance(today, str):
        return date.fromisoformat(today[:10])
    if isinstance(today, date):
        return today
    return shelf_life.today_local()


def _today_label(today: date) -> str:
    weekdays = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
    return f"{today.month}月{today.day}日 · {weekdays[today.weekday()]}"


def greeting(now: datetime | None = None) -> str:
    hour = (now or datetime.now()).hour
    if hour < 6:
        return "夜深了"
    if hour < 11:
        return "早上好"
    if hour < 13:
        return "中午好"
    if hour < 18:
        return "下午好"
    return "晚上好"


def health_report(items: list[dict[str, Any]], today: date | None = None) -> dict[str, Any]:
    """营养师评估前先剔除已过期食材（过期的不能算作可食用库存）。"""
    usable = []
    for item in items:
        evaluated = item if "status" in item else shelf_life.evaluate(item, today)
        if evaluated.get("status") != "expired" and float(evaluated.get("quantity") or 0) > 0:
            usable.append(evaluated)
    return nutrition.analyze_inventory(usable)


def _shopping_summary(last_plan: dict[str, Any] | None) -> tuple[str, str]:
    if not last_plan:
        return "还没有待补清单", "生成「清库存晚餐」后，会自动汇总主料缺口"
    shopping = last_plan.get("shoppingList") or []
    if shopping:
        names = "、".join(i.get("name", "") for i in shopping[:4])
        more = "…" if len(shopping) > 4 else ""
        return f"最近一次计划还需补买 {len(shopping)} 种主料", names + more
    return "最近一次计划库存可覆盖，无需补买", "购物助手已核对：没有需要补买的主料"


def kitchen_overview(today: date | str | None = None) -> dict[str, Any]:
    """首页仪表盘所需的全部数据（一次鲜度扫描 + 营养评估 + 菜谱匹配）。"""
    today_d = _today(today)
    items = inventory.list_items(today=today_d)
    fresh = shelf_life.freshness_report(items, today_d)
    health = health_report(items, today_d)

    usable = [it for it in items if it.get("status") != "expired"]
    ranked = local_recipes.rank_recipes(usable, today_d)
    expiring_recipes = [r for r in ranked if r["match"]["usesExpiring"]]
    top_recipes = (expiring_recipes or ranked)[:3]

    try:
        last_plan = memory.get_session("kitchen-web").get("lastPlan")
    except Exception:  # 仪表盘不能因为会话表的问题而不可用
        last_plan = None
    shopping_title, shopping_detail = _shopping_summary(last_plan)

    counts = fresh["counts"]
    top_names = "、".join(it["name"] for it in fresh["alerts"][:3]) if fresh["alerts"] else "暂无"
    agent_cards = [
        {
            "key": "freshness", "name": "鲜度卫士", "role": "保质期扫描", "icon": "⏰",
            "summary": f"{counts['expiring']} 项临期 · {counts['expired']} 项过期",
            "detail": f"扫描 {counts['total']} 种食材；最紧急：{top_names}",
            "tone": "amber" if counts["alerts"] else "green",
        },
        {
            "key": "recipe", "name": "菜谱规划师", "role": "临期食材匹配", "icon": "👩‍🍳",
            "summary": f"{len(expiring_recipes)} 道菜可优先用掉临期食材",
            "detail": f"从 {len(local_recipes.RECIPES)} 道本地家常菜谱中实时匹配，忌口是硬约束",
            "tone": "green",
        },
        {
            "key": "nutrition", "name": "营养健康师", "role": "膳食结构评估", "icon": "💚",
            "summary": f"膳食均衡分 {health['score']} 分 · {health['level']}",
            "detail": health["tips"][0],
            "tone": "green",
        },
        {
            "key": "shopping", "name": "购物助手", "role": "主料缺口清单", "icon": "🛒",
            "summary": shopping_title, "detail": shopping_detail, "tone": "blue",
        },
    ]

    top_cards = []
    for entry in top_recipes:
        recipe = entry["recipe"]
        top_cards.append({
            "id": recipe["id"],
            "name": recipe["name"],
            "time": recipe.get("time", ""),
            "tags": recipe.get("tags", [])[:2],
            "coverage": entry["match"]["coverage"],
            "usesExpiring": entry["match"]["usesExpiring"],
            "reason": entry["reason"],
        })

    return {
        "today": today_d.isoformat(),
        "todayLabel": _today_label(today_d),
        "greeting": greeting(),
        "items": items,
        "freshness": fresh,
        "health": health,
        "agents": agent_cards,
        "topRecipes": top_cards,
        "lastPlan": last_plan,
        "usableCount": len(usable),
    }


def _dinner_trace(
    plan: dict[str, Any], fresh: dict[str, Any], health: dict[str, Any],
    people: int, avoid: list[str], preference: str | None,
) -> list[dict[str, str]]:
    """根据一份计划与当前鲜度/营养状态，生成四个智能体的协同记录。"""
    counts = fresh["counts"]
    slots = plan.get("slots") or []
    uses: list[str] = []
    for slot in slots:
        for name in slot.get("usesExpiring", []):
            if name not in uses:
                uses.append(name)

    avoid_text = "、".join(avoid) if avoid else "无"
    pref_text = f"，偏好「{preference}」" if preference else ""
    recipes_picked = "、".join(s["recipe"]["name"] for s in slots) if slots else "暂无"
    shopping_names = "、".join(i.get("name", "") for i in plan.get("shoppingList", []))

    return [
        {
            "key": "freshness", "name": "鲜度卫士", "icon": "⏰", "role": "保质期扫描",
            "summary": f"扫描 {counts['total']} 种食材，发现 {counts['expiring']} 项临期、{counts['expired']} 项过期",
            "detail": (
                "已过期食材不进入菜单：" + "、".join(it["name"] for it in fresh["discard"])
                if fresh["discard"] else "没有过期食材"
            ),
        },
        {
            "key": "recipe", "name": "菜谱规划师", "icon": "👩‍🍳", "role": "临期优先配菜",
            "summary": f"为 {people} 人选出 {len(slots)} 道菜：{recipes_picked}",
            "detail": (
                f"优先用掉 {len(uses)} 种临期食材（{'、'.join(uses) if uses else '无'}）；"
                f"忌口：{avoid_text}{pref_text}"
            ),
        },
        {
            "key": "nutrition", "name": "营养健康师", "icon": "💚", "role": "膳食结构评估",
            "summary": f"膳食均衡分 {health['score']} 分 · {health['level']}",
            "detail": health["tips"][0],
        },
        {
            "key": "shopping", "name": "购物助手", "icon": "🛒", "role": "主料缺口清单",
            "summary": (
                f"本餐还需补买 {len(plan.get('shoppingList', []))} 种主料" if plan.get("shoppingList")
                else "现有库存可覆盖主料，无需补买"
            ),
            "detail": shopping_names if shopping_names else "购物清单为空",
        },
    ]


def run_dinner(
    session_id: str = "kitchen-web",
    people: int | None = None,
    avoid: list[str] | None = None,
    preference: str | None = None,
    keywords: list[str] | None = None,
    today: date | str | None = None,
    persist: bool = True,
) -> dict[str, Any]:
    """一键清库存晚餐：鲜度 → 菜谱 → 营养 → 购物 的完整协同。"""
    today_d = _today(today)
    session = memory.get_session(session_id)

    if people is None:
        people = session.get("people") or 2
    try:
        people = max(1, min(12, int(people)))
    except (TypeError, ValueError):
        people = 2

    if avoid is None:
        avoid = list(session.get("avoid") or [])
    else:
        avoid = [str(a).strip() for a in avoid if str(a).strip()]
    if preference is None:
        preference = session.get("preference")
    preference = (preference or "").strip() or None
    keywords = [str(k).strip() for k in (keywords or []) if str(k).strip()] or None

    items = inventory.list_items(today=today_d)
    fresh = shelf_life.freshness_report(items, today_d)
    usable = [it for it in items if it.get("status") != "expired"]
    health = nutrition.analyze_inventory(usable)
    plan = local_recipes.rescue_plan(
        items, today_d, people=people, avoid=avoid, preference=preference, keywords=keywords
    )
    plan["health"] = {
        "score": health["score"],
        "level": health["level"],
        "levelEmoji": health["levelEmoji"],
        "summary": health["summary"],
        "topTips": health["tips"][:2],
    }

    trace = _dinner_trace(plan, fresh, health, people, avoid, preference)

    result = {
        "plan": plan,
        "freshness": fresh,
        "health": health,
        "agentTrace": trace,
        "people": people,
        "avoid": avoid,
        "preference": preference,
        "today": today_d.isoformat(),
        "todayLabel": _today_label(today_d),
    }

    if persist:
        memory.update_session(
            session_id,
            people=people,
            avoid=avoid,
            preference=preference,
            lastPlan=plan,
            lastShoppingList=plan["shoppingList"],
        )
    return result


def resume_dinner(session_id: str = "kitchen-web", today: date | str | None = None) -> dict[str, Any]:
    """打开「清库存晚餐」页时：优先展示会话里最近一次确认过的计划。

    没有历史计划时退化为 run_dinner() 生成默认菜单。
    这样用户在对话里换过菜之后，打开页面看到的仍是同一份菜单。
    """
    today_d = _today(today)
    session = memory.get_session(session_id)
    plan = session.get("lastPlan")
    if not plan or not plan.get("slots"):
        return run_dinner(session_id, today=today_d, persist=True)

    items = inventory.list_items(today=today_d)
    fresh = shelf_life.freshness_report(items, today_d)
    usable = [it for it in items if it.get("status") != "expired"]
    health = nutrition.analyze_inventory(usable)
    people = session.get("people") or plan.get("people") or 2
    avoid = list(session.get("avoid") or plan.get("avoid") or [])
    preference = session.get("preference") or plan.get("preference")
    plan["health"] = {
        "score": health["score"], "level": health["level"],
        "levelEmoji": health["levelEmoji"], "summary": health["summary"],
        "topTips": health["tips"][:2],
    }
    trace = _dinner_trace(plan, fresh, health, people, avoid, preference)
    return {
        "plan": plan, "freshness": fresh, "health": health, "agentTrace": trace,
        "people": people, "avoid": avoid, "preference": preference,
        "today": today_d.isoformat(), "todayLabel": _today_label(today_d),
    }
