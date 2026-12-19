"""聊天入口：大模型 Function Calling（可选） + 本地协同引擎兜底。

- 配置了 DASHSCOPE_API_KEY / LLM_API_KEY：走 OpenAI 兼容的 Function Calling，
  模型可以调用库存、鲜度、菜谱、营养、购物等工具；
- 没有 Key 或模型调用失败：自动切换到 local_agent.answer()，所有核心功能照常可用。
"""
from __future__ import annotations

import json
from datetime import date
from typing import Any

from .config import settings
from .services import inventory, local_agent, memory, shelf_life
from .tools import TOOLS, dispatch

SYSTEM_PROMPT = """你是「鲜知 · 冰箱食材管家」智能体，帮助用户管理冰箱食材、判断鲜度、推荐菜谱、生成晚餐计划和购物清单，并给出膳食建议。

你可以与四个专家角色协作：
- 鲜度卫士：get_freshness_report（保质期扫描、今日先吃榜、过期提醒）
- 菜谱规划师：plan_rescue_dinner（清库存晚餐，优先用掉临期食材）、search_recipes、generate_meal_plan、modify_meal_plan
- 营养健康师：get_health_advice（按中国居民膳食指南评估库存结构）
- 购物助手：generate_shopping_list

必须遵守的规则：
1. 任何关于库存数量、食材有无、临期或过期的问题，必须先调用工具，不得凭记忆或猜测回答。
2. 用户想要「今晚吃什么 / 清库存 / 推荐菜谱」时，优先调用 plan_rescue_dinner；它使用本地中文菜谱库并按临期优先排序。用户想看更多菜谱时才用 search_recipes 查询 TheMealDB。
3. 推荐菜谱或生成计划必须以工具真实返回为准，不得编造菜谱、配料或库存。
4. 修改计划使用 modify_meal_plan，只改用户指定的时段，保留其他菜品和条件；不要推荐含忌口食材的菜。
5. add_inventory 和 remove_inventory 属于写操作，必须先用自然语言向用户确认，得到明确同意后才能调用。
6. 工具返回 warning、error 或字段缺失时，如实告知用户，不得编造数据。
7. 用户没有说明人数时，优先使用会话记忆里的人数；仍然没有就按 2 人处理并说明。
8. 已过期的食材不能出现在菜单里；要明确提醒用户不要食用。
9. 回复使用简洁中文，适当使用列表和 emoji；不要输出工具调用的原始 JSON。"""

_client = None


def get_client():
    global _client
    if _client is None:
        from openai import OpenAI

        _client = OpenAI(
            api_key=settings.dashscope_api_key, base_url=settings.dashscope_base_url
        )
    return _client


def reset_client() -> None:
    """测试或切换配置后重置缓存的客户端。"""
    global _client
    _client = None


def _context_text(session: dict[str, Any]) -> str:
    parts = []
    if session.get("people"):
        parts.append(f"当前会话人数：{session['people']}")
    if session.get("avoid"):
        parts.append("忌口：" + "、".join(session["avoid"]))
    if session.get("preference"):
        parts.append(f"偏好：{session['preference']}")
    plan = session.get("lastPlan")
    if plan and plan.get("slots"):
        dishes = "、".join(
            f"{s['slot']}={s['recipe']['name']}" for s in plan["slots"]
        )
        parts.append(f"最近一次计划：{dishes}")
    try:
        report = shelf_life.freshness_report(inventory.list_items())
        if report["counts"]["alerts"]:
            parts.append("当前鲜度警报：" + report["headline"])
    except Exception:
        pass
    return "会话记忆：" + "；".join(parts) if parts else ""


def _agent_trace_from_tools(trace: list[dict[str, Any]]) -> list[dict[str, str]]:
    mapping = {
        "get_inventory": ("库存管家", "🧊", "库存查询"),
        "add_inventory": ("库存管家", "🧊", "库存写入"),
        "remove_inventory": ("库存管家", "🧊", "库存扣减"),
        "get_freshness_report": ("鲜度卫士", "⏰", "保质期扫描"),
        "get_health_advice": ("营养健康师", "💚", "膳食结构评估"),
        "search_recipes": ("菜谱规划师", "👩‍🍳", "菜谱搜索"),
        "generate_meal_plan": ("菜谱规划师", "👩‍🍳", "晚餐计划"),
        "plan_rescue_dinner": ("菜谱规划师", "👩‍🍳", "清库存晚餐"),
        "modify_meal_plan": ("菜谱规划师", "👩‍🍳", "菜单修改"),
        "generate_shopping_list": ("购物助手", "🛒", "主料缺口清单"),
    }
    out: list[dict[str, str]] = []
    for step in trace:
        name = step.get("name", "")
        agent_name, icon, role = mapping.get(name, ("总协调官", "🧭", "工具调用"))
        result = step.get("result") or {}
        if isinstance(result, dict) and result.get("error"):
            summary = f"调用 {name} 失败：{result['error']}"
        elif name == "get_inventory":
            summary = f"查询到 {len(result.get('items', []))} 种食材"
        elif name == "get_freshness_report":
            summary = result.get("headline") or result.get("summary") or "完成鲜度扫描"
        elif name == "get_health_advice":
            summary = result.get("summary") or "完成膳食结构评估"
        elif name in ("generate_meal_plan", "plan_rescue_dinner", "modify_meal_plan"):
            slots = result.get("slots") or []
            dishes = "、".join(s.get("recipe", {}).get("name", "") for s in slots)
            summary = "菜单：" + (dishes or "暂无")
        elif name == "generate_shopping_list":
            summary = f"还需补买 {len(result.get('items', []))} 种主料"
        elif name == "search_recipes":
            summary = f"找到 {len(result.get('recipes', []))} 道菜谱"
        else:
            summary = f"调用了 {name}"
        out.append({
            "key": "llm-" + name, "name": agent_name, "icon": icon, "role": role,
            "summary": summary, "detail": "大模型 Function Calling → 后端工具执行",
        })
    return out


def _chat_llm(session_id: str) -> dict[str, Any]:
    session = memory.get_session(session_id)
    messages: list[dict[str, Any]] = [{"role": "system", "content": SYSTEM_PROMPT}]
    ctx = _context_text(session)
    if ctx:
        messages.append({"role": "system", "content": ctx})
    messages.extend(memory.load_messages(session_id, limit=20))

    trace: list[dict[str, Any]] = []

    for _ in range(settings.max_tool_rounds):
        completion = get_client().chat.completions.create(
            model=settings.model,
            messages=messages,
            tools=TOOLS,
            tool_choice="auto",
            temperature=0.3,
        )
        msg = completion.choices[0].message

        if not msg.tool_calls:
            reply = (msg.content or "").strip() or "（模型没有返回文字内容，请再问一次。）"
            memory.append_message(session_id, "assistant", reply)
            return {
                "reply": reply, "mode": "llm", "intent": "llm",
                "toolTrace": trace, "agentTrace": _agent_trace_from_tools(trace),
            }

        messages.append({
            "role": "assistant",
            "content": msg.content or "",
            "tool_calls": [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {
                        "name": tc.function.name,
                        "arguments": tc.function.arguments or "{}",
                    },
                }
                for tc in msg.tool_calls
            ],
        })

        for tc in msg.tool_calls:
            try:
                args = json.loads(tc.function.arguments or "{}")
            except json.JSONDecodeError:
                args = {}
            try:
                result = dispatch(tc.function.name, args, session_id)
            except Exception as exc:  # 工具异常交还给模型，由模型向用户解释
                result = {"error": str(exc)}
            trace.append({"name": tc.function.name, "arguments": args, "result": result})
            messages.append({
                "role": "tool",
                "tool_call_id": tc.id,
                "content": json.dumps(result, ensure_ascii=False, default=str),
            })

    fallback = "工具调用次数超过上限，请把问题拆小一点，或先告诉我人数和忌口。"
    memory.append_message(session_id, "assistant", fallback)
    return {
        "reply": fallback, "mode": "llm", "intent": "llm",
        "toolTrace": trace, "agentTrace": _agent_trace_from_tools(trace),
    }


def chat(session_id: str, message: str) -> dict[str, Any]:
    memory.ensure_session(session_id)
    memory.append_message(session_id, "user", message)

    if not settings.dashscope_api_key:
        result = local_agent.answer(session_id, message)
        result["mode"] = "local"
        return result

    try:
        return _chat_llm(session_id)
    except Exception as exc:
        result = local_agent.answer(session_id, message)
        result["reply"] = "（大模型服务暂时不可用，已由本地协同引擎接管）\n" + result["reply"]
        result["mode"] = "local-fallback"
        result["fallbackReason"] = str(exc)[:200]
        return result
