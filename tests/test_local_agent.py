"""本地协同引擎单元测试：意图识别、参数解析、自然语言增删与多轮记忆。"""
from datetime import date, timedelta

import pytest

from app.services import inventory, local_agent, memory, shelf_life

TODAY = date(2026, 12, 19)


def _seed_basic():
    inventory.add_item("牛奶", 1, "盒", stored_on=date(2026, 12, 12), today=TODAY)   # 今天到期
    inventory.add_item("酸奶", 2, "杯", stored_on=date(2026, 12, 3), today=TODAY)    # 已过期 2 天
    inventory.add_item("鸡蛋", 6, "个", stored_on=date(2026, 12, 11), today=TODAY)   # 新鲜
    inventory.add_item("西红柿", 3, "个", stored_on=date(2026, 12, 14), today=TODAY) # 还剩 2 天
    inventory.add_item("鸡胸肉", 300, "克", stored_on=date(2026, 12, 18), today=TODAY) # 明天到期


@pytest.mark.parametrize(
    "text,expected",
    [
        ("冰箱里还有什么？", "inventory"),
        ("什么快过期了？", "freshness"),
        ("我今天的营养均衡吗？", "health"),
        ("今晚两个人吃什么？忌辣", "plan"),
        ("推荐一些健康菜谱", "plan"),
        ("生成购物清单", "shopping"),
        ("加入 2 盒 牛奶", "add"),
        ("用掉 2 个 鸡蛋", "consume"),
        ("把主菜换成鱼", "modify"),
        ("你好", "help"),
        ("随便聊聊", "unknown"),
        ("", "help"),
    ],
)
def test_detect_intent(text, expected):
    assert local_agent.detect_intent(text) == expected


@pytest.mark.parametrize(
    "text,expected",
    [("今晚两个人吃", 2), ("3人份", 3), ("四个人一起吃", 4), ("没有说人数", None)],
)
def test_parse_people(text, expected):
    assert local_agent.parse_people(text) == expected


def test_parse_avoid_patterns():
    assert local_agent.parse_avoid("忌辣") == ["辣"]
    assert set(local_agent.parse_avoid("不吃花生，不要香菜")) == {"花生", "香菜"}
    assert set(local_agent.parse_avoid("忌口：花生、香菜")) == {"花生", "香菜"}
    assert "虾" in local_agent.parse_avoid("我对虾过敏")
    assert local_agent.parse_avoid("今晚吃什么") == []


def test_parse_preference():
    pref = local_agent.parse_preference("想吃得清淡一点，要高蛋白")
    assert "清淡" in pref and "高蛋白" in pref
    assert local_agent.parse_preference("今晚吃什么") is None


def test_parse_food_quantity():
    parsed = local_agent.parse_food_quantity("加入 2 盒 牛奶 保质期 7 天")
    assert parsed == {"name": "牛奶", "quantity": 2.0, "unit": "盒", "shelf_life_days": 7}
    parsed = local_agent.parse_food_quantity("买了3个西红柿")
    assert parsed["name"] == "西红柿" and parsed["quantity"] == 3.0 and parsed["unit"] == "个"
    parsed = local_agent.parse_food_quantity("用掉了2个鸡蛋")
    assert parsed["name"] == "鸡蛋" and parsed["quantity"] == 2.0
    parsed = local_agent.parse_food_quantity("买了半斤牛肉")
    assert parsed["quantity"] == 0.5 and parsed["unit"] == "斤" and parsed["name"] == "牛肉"
    assert local_agent.parse_food_quantity("加入牛奶") is None


def test_parse_number():
    assert local_agent.parse_number("两") == 2
    assert local_agent.parse_number("十二") == 12
    assert local_agent.parse_number("二十") == 20
    assert local_agent.parse_number("半") == 0.5
    assert local_agent.parse_number("2.5") == 2.5
    assert local_agent.parse_number("abc") is None


def test_answer_freshness():
    _seed_basic()
    result = local_agent.answer("s-fresh", "什么快过期了？", today=TODAY)
    assert result["intent"] == "freshness"
    assert result["mode"] == "local"
    assert result["agentTrace"][0]["name"] == "鲜度卫士"
    assert "鲜度扫描" in result["reply"]
    assert "酸奶" in result["reply"] and "已过期" in result["reply"]
    assert "牛奶" in result["reply"] and "今天到期" in result["reply"]
    assert "今日先吃榜" in result["reply"]
    messages = memory.load_messages("s-fresh")
    assert messages[-1]["role"] == "assistant" and messages[-1]["content"] == result["reply"]


def test_answer_inventory_empty_and_filled():
    empty = local_agent.answer("s-inv", "冰箱里还有什么？", today=TODAY)
    assert empty["intent"] == "inventory"
    assert "冰箱还是空的" in empty["reply"]

    _seed_basic()
    filled = local_agent.answer("s-inv", "冰箱里还有什么？", today=TODAY)
    assert "鸡蛋" in filled["reply"] and "6个" in filled["reply"]
    assert filled["agentTrace"][0]["name"] == "库存管家"


def test_answer_add_and_consume():
    added = local_agent.answer("s-add", "加入 2 盒 牛奶", today=TODAY)
    assert added["intent"] == "add"
    assert "已把 2盒「牛奶」放进冰箱" in added["reply"]
    item = inventory.get_item("牛奶", today=TODAY)
    assert item["quantity"] == 2
    assert item["unit"] == "盒"
    assert item["category"] == "奶类"
    assert item["expiresOn"] == (TODAY + timedelta(days=7)).isoformat()

    used = local_agent.answer("s-add", "用掉 1 盒 牛奶", today=TODAY)
    assert used["intent"] == "consume"
    assert "还剩 1盒" in used["reply"]
    assert inventory.get_item("牛奶", today=TODAY)["quantity"] == 1

    finished = local_agent.answer("s-add", "用掉 1 盒 牛奶", today=TODAY)
    assert "已经吃完" in finished["reply"]
    assert inventory.get_item("牛奶", today=TODAY) is None


def test_answer_add_missing_quantity_guides_user():
    result = local_agent.answer("s-add2", "加入牛奶", today=TODAY)
    assert result["intent"] == "add"
    assert "没找到「数量 + 单位 + 食材」" in result["reply"]
    assert inventory.list_items(today=TODAY) == []


def test_answer_consume_insufficient_stock():
    local_agent.answer("s-add3", "加入 1 个 鸡蛋", today=TODAY)
    result = local_agent.answer("s-add3", "用掉 2 个 鸡蛋", today=TODAY)
    assert "库存不足" in result["reply"]
    assert inventory.get_item("鸡蛋", today=TODAY)["quantity"] == 1


def test_answer_health():
    inventory.seed_demo_data()
    now = shelf_life.today_local()
    result = local_agent.answer("s-health", "我今天的营养均衡吗？", today=now)
    assert result["intent"] == "health"
    assert result["agentTrace"][0]["name"] == "营养健康师"
    assert "膳食均衡分" in result["reply"]
    assert "奶类" in result["reply"]
    assert "略少" in result["reply"]


def test_answer_help_and_unknown():
    help_result = local_agent.answer("s-help", "你好", today=TODAY)
    assert help_result["intent"] == "help"
    assert "鲜知" in help_result["reply"] and "今晚两个人吃什么？忌辣" in help_result["reply"]

    unknown = local_agent.answer("s-unknown", "随便聊聊", today=TODAY)
    assert unknown["intent"] == "unknown"
    assert "这句话我还没完全听懂" in unknown["reply"]


def test_answer_plan_multi_turn_memory_and_modify():
    inventory.seed_demo_data()
    now = shelf_life.today_local()
    sid = "s-plan"

    planned = local_agent.answer(sid, "今晚两个人吃什么？忌辣", today=now)
    assert planned["intent"] == "plan"
    assert planned["plan"]["people"] == 2
    assert planned["plan"]["avoid"] == ["辣"]
    assert "已避开忌口：辣" in planned["reply"]
    assert [t["name"] for t in planned["agentTrace"]] == ["鲜度卫士", "菜谱规划师", "营养健康师", "购物助手"]
    assert len(planned["plan"]["slots"]) == 3
    for slot in planned["plan"]["slots"]:
        assert "辣" not in slot["recipe"]["name"]

    session = memory.get_session(sid)
    assert session["people"] == 2
    assert "辣" in session["avoid"]
    assert session["lastPlan"]["slots"]

    # 后续问题继承人数与忌口
    again = local_agent.answer(sid, "今晚吃什么", today=now)
    assert again["plan"]["people"] == 2
    assert again["plan"]["avoid"] == ["辣"]

    shopping = local_agent.answer(sid, "生成购物清单", today=now)
    assert shopping["intent"] == "shopping"
    assert shopping["agentTrace"][0]["name"] == "购物助手"
    assert ("购物清单" in shopping["reply"]) or ("不需要额外补买" in shopping["reply"])

    modified = local_agent.answer(sid, "把主菜换成鱼", today=now)
    assert modified["intent"] == "modify"
    assert "已把「主菜」换成" in modified["reply"]
    new_plan = memory.get_session(sid)["lastPlan"]
    assert "鱼" in new_plan["slots"][0]["recipe"]["name"]
    assert len(new_plan["slots"]) == 3
