"""聊天入口与 Function Calling 工具分发测试（大模型不可用时的降级链路）。"""
from app import agent, tools
from app.config import settings
from app.services import inventory


def test_chat_without_key_uses_local_engine():
    inventory.add_item("牛奶", 1, "盒")
    result = agent.chat("agent-1", "冰箱里还有什么？")
    assert result["mode"] == "local"
    assert result["intent"] == "inventory"
    assert "牛奶" in result["reply"]
    assert "toolTrace" in result


def test_chat_llm_failure_falls_back_to_local(monkeypatch):
    monkeypatch.setattr(settings, "dashscope_api_key", "fake-key")

    def boom(session_id):
        raise RuntimeError("network down")

    monkeypatch.setattr(agent, "_chat_llm", boom)
    result = agent.chat("agent-2", "冰箱里还有什么？")
    assert result["mode"] == "local-fallback"
    assert result["reply"].startswith("（大模型服务暂时不可用，已由本地协同引擎接管）")
    assert "冰箱还是空的" in result["reply"]
    assert result["fallbackReason"] == "network down"


def test_agent_trace_from_tools():
    trace = [
        {"name": "get_inventory", "result": {"items": [{}, {}]}},
        {"name": "plan_rescue_dinner", "result": {"slots": [{"recipe": {"name": "西红柿炒鸡蛋"}}]}},
        {"name": "get_freshness_report", "result": {"headline": "2 项临期"}},
        {"name": "get_health_advice", "result": {"summary": "膳食均衡分 98 分"}},
        {"name": "search_recipes", "result": {"recipes": [{}]}},
        {"name": "unknown_tool", "result": {}},
    ]
    out = agent._agent_trace_from_tools(trace)
    assert [x["name"] for x in out] == ["库存管家", "菜谱规划师", "鲜度卫士", "营养健康师", "菜谱规划师", "总协调官"]
    assert out[0]["summary"] == "查询到 2 种食材"
    assert "西红柿炒鸡蛋" in out[1]["summary"]
    assert out[2]["summary"] == "2 项临期"


def test_tool_definitions_include_new_agents():
    names = {t["function"]["name"] for t in tools.TOOLS}
    assert {"get_inventory", "get_freshness_report", "get_health_advice",
            "plan_rescue_dinner", "modify_meal_plan", "generate_shopping_list"} <= names


def test_dispatch_freshness_and_health_tools():
    inventory.seed_demo_data()
    fresh = tools.dispatch("get_freshness_report", {}, "tools-1")
    assert fresh["counts"]["total"] == 21
    assert fresh["counts"]["expired"] == 1
    assert len(fresh["eatFirst"]) <= 8
    assert fresh["alerts"]
    health = tools.dispatch("get_health_advice", {}, "tools-1")
    assert {"score", "level", "groups", "tips"} <= set(health)


def test_dispatch_plan_modify_and_shopping():
    inventory.seed_demo_data()
    plan = tools.dispatch("plan_rescue_dinner", {"people": 2, "avoid": ["辣"]}, "tools-2")
    assert len(plan["slots"]) == 3
    assert plan["avoid"] == ["辣"]
    assert plan["recipeSource"] == "鲜知本地菜谱库"

    modified = tools.dispatch("modify_meal_plan", {"slot": "主菜", "keyword": "鱼"}, "tools-2")
    assert "鱼" in modified["slots"][0]["recipe"]["name"]
    assert len(modified["slots"]) == 3

    shopping = tools.dispatch("generate_shopping_list", {}, "tools-2")
    assert isinstance(shopping["items"], list)
    assert len(shopping["items"]) == len(modified["shoppingList"])


def test_dispatch_inventory_write_tools():
    added = tools.dispatch("add_inventory", {"name": "牛奶", "quantity": 2, "unit": "盒"}, "tools-3")
    assert added["ok"] is True and added["item"]["quantity"] == 2
    listed = tools.dispatch("get_inventory", {"name": "牛奶"}, "tools-3")
    assert len(listed["items"]) == 1
    removed = tools.dispatch("remove_inventory", {"name": "牛奶", "quantity": 1}, "tools-3")
    assert removed["item"]["quantity"] == 1
    assert tools.dispatch("no_such_tool", {}, "tools-3")["error"].startswith("未知工具")


def test_dispatch_modify_without_plan_returns_error():
    result = tools.dispatch("modify_meal_plan", {"slot": "主菜", "keyword": "鱼"}, "tools-4")
    assert "error" in result
    result = tools.dispatch("generate_shopping_list", {}, "tools-4")
    assert "error" in result
