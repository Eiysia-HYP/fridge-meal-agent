"""Function Calling 工具定义与分发（Beta 版）。

在 Alpha 的 7 个工具基础上新增：
- get_freshness_report：鲜度扫描 / 今日先吃榜
- get_health_advice：膳食结构评估
- plan_rescue_dinner：一键清库存晚餐（本地中文菜谱库 + 临期优先）
并把 generate_meal_plan 也切到本地菜谱库，外部 TheMealDB 仅作补充搜索。
"""
from __future__ import annotations

import json
from typing import Any

from .services import coordinator, inventory, local_recipes, memory, recipes, shelf_life

TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "get_inventory",
            "description": "查询冰箱库存。返回食材数量、单位、到期日、剩余天数与鲜度状态。name 可选，用于模糊过滤。",
            "parameters": {
                "type": "object",
                "properties": {"name": {"type": "string", "description": "食材名称，可省略"}},
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_freshness_report",
            "description": "刷新鲜度：返回已过期、今明两天到期、3 天内到期食材，以及按到期先后排序的「今日先吃榜」。",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_health_advice",
            "description": "营养健康师：按《中国居民膳食指南（2022）》评估当前库存的膳食结构，返回均衡分、六类食材的估算量与建议。",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "add_inventory",
            "description": "向库存增加食材。属于写操作，必须先得到用户明确同意。未指定保质期时按本地保鲜知识库自动估算。",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "quantity": {"type": "number"},
                    "unit": {"type": "string"},
                },
                "required": ["name", "quantity"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "remove_inventory",
            "description": "从库存扣减食材（吃掉/用掉）。属于写操作，必须先得到用户明确同意。",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "quantity": {"type": "number"},
                },
                "required": ["name", "quantity"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_recipes",
            "description": "调用 TheMealDB 搜索更多菜谱（英文菜谱库），返回菜名、配料和简要步骤。日常推荐请优先用 plan_rescue_dinner。",
            "parameters": {
                "type": "object",
                "properties": {
                    "keyword": {"type": "string", "description": "菜名或主要食材，如 chicken / egg / tomato"},
                    "limit": {"type": "integer", "default": 5},
                },
                "required": ["keyword"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "plan_rescue_dinner",
            "description": "一键清库存晚餐：综合鲜度、库存、人数、忌口与偏好，用本地中文菜谱库排出主菜/配菜/主食或汤，并生成购物清单与营养点评。",
            "parameters": {
                "type": "object",
                "properties": {
                    "people": {"type": "integer", "default": 2},
                    "avoid": {"type": "array", "items": {"type": "string"}},
                    "preference": {"type": "string"},
                    "keywords": {"type": "array", "items": {"type": "string"}},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "generate_meal_plan",
            "description": "生成一顿饭的计划（与 plan_rescue_dinner 相同的本地菜谱库引擎），并自动生成购物清单。",
            "parameters": {
                "type": "object",
                "properties": {
                    "people": {"type": "integer", "default": 2},
                    "avoid": {"type": "array", "items": {"type": "string"}},
                    "preference": {"type": "string"},
                    "keywords": {"type": "array", "items": {"type": "string"}},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "modify_meal_plan",
            "description": "修改当前会话最近一次计划中的某个时段，保留其他菜品和条件。",
            "parameters": {
                "type": "object",
                "properties": {
                    "slot": {"type": "string", "description": "主菜 / 配菜 / 主食或汤，也可以传菜名"},
                    "keyword": {"type": "string", "description": "新菜搜索关键词，如 鱼 / 豆腐"},
                },
                "required": ["slot", "keyword"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "generate_shopping_list",
            "description": "根据当前会话最近一次计划与库存差额生成购物清单。",
            "parameters": {"type": "object", "properties": {}},
        },
    },
]


def _run_dinner(args: dict[str, Any], session_id: str) -> dict[str, Any]:
    session = memory.get_session(session_id)
    people = args.get("people") or session.get("people") or 2
    avoid = args.get("avoid") if args.get("avoid") is not None else session.get("avoid", [])
    preference = args.get("preference") or session.get("preference")
    keywords = args.get("keywords") or None
    result = coordinator.run_dinner(
        session_id, people=int(people), avoid=list(avoid or []),
        preference=preference, keywords=keywords, persist=True,
    )
    return result["plan"]


def dispatch(name: str, args: dict[str, Any], session_id: str) -> dict[str, Any]:
    args = args or {}
    session = memory.get_session(session_id)

    if name == "get_inventory":
        return {"items": inventory.list_items(args.get("name"))}

    if name == "get_freshness_report":
        items = inventory.list_items()
        report = shelf_life.freshness_report(items)
        return {
            "headline": report["headline"],
            "summary": report["summary"],
            "today": report["today"],
            "counts": report["counts"],
            "alerts": [
                {"name": it["name"], "status": it["status"], "statusLabel": it["statusLabel"],
                 "daysLeft": it["daysLeft"], "advice": it["advice"],
                 "recommendedEatBy": it["recommendedEatBy"], "safeUntil": it["safeUntil"]}
                for it in report["alerts"]
            ],
            "eatFirst": [
                {"name": it["name"], "quantity": it["quantity"], "unit": it["unit"],
                 "statusLabel": it["statusLabel"], "daysLeft": it["daysLeft"],
                 "recommendedEatBy": it["recommendedEatBy"], "safeUntil": it["safeUntil"]}
                for it in report["eatFirst"][:8]
            ],
            "freshScore": report["freshScore"],
        }

    if name == "get_health_advice":
        return coordinator.health_report(inventory.list_items())

    if name == "add_inventory":
        existing = inventory.get_item(str(args["name"]).strip())
        unit = args.get("unit") or (existing or {}).get("unit") or "个"
        item = inventory.add_quantity(args["name"], float(args["quantity"]), unit)
        return {"ok": True, "item": item}

    if name == "remove_inventory":
        item = inventory.remove_quantity(args["name"], float(args["quantity"]))
        return {"ok": True, "item": item}

    if name == "search_recipes":
        return recipes.search_recipes(args["keyword"], int(args.get("limit", 5)))

    if name in ("generate_meal_plan", "plan_rescue_dinner"):
        return _run_dinner(args, session_id)

    if name == "modify_meal_plan":
        last_plan = session.get("lastPlan")
        if not last_plan:
            return {"error": "当前会话还没有计划，请先生成计划再修改。"}
        slot = {"汤": "主食或汤", "主食": "主食或汤"}.get(args.get("slot", ""), args.get("slot", ""))
        keyword = str(args.get("keyword") or "").strip()
        found = local_recipes.search(keyword, limit=24)
        if not found:
            ext = recipes.search_recipes(keyword, limit=5)
            found = ext.get("recipes") or []
        if not found:
            return {"error": f"没有找到关键词「{keyword}」的菜谱，请换一个关键词。"}
        last_error = ""
        for candidate in found:
            try:
                plan = local_recipes.replace_slot(last_plan, slot, candidate, inventory.list_items())
                memory.update_session(
                    session_id, lastPlan=plan, lastShoppingList=plan.get("shoppingList") or []
                )
                return plan
            except ValueError as exc:
                last_error = str(exc)
                continue
        return {"error": last_error or "没有找到符合忌口条件的新菜谱。"}

    if name == "generate_shopping_list":
        last_plan = session.get("lastPlan")
        if not last_plan:
            return {"error": "当前会话还没有计划，请先生成计划。"}
        items = local_recipes.build_shopping_list(last_plan.get("slots", []))
        memory.update_session(session_id, lastShoppingList=items)
        return {"items": items}

    return {"error": f"未知工具：{name}"}


def tool_result_to_text(result: dict[str, Any]) -> str:
    return json.dumps(result, ensure_ascii=False, default=str)
