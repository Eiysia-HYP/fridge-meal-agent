"""总协调官测试：四个智能体的协同顺序、状态持久化与过期食材排除。"""
from datetime import timedelta

from app.services import coordinator, inventory, memory, shelf_life


def test_overview_with_demo_data():
    inventory.seed_demo_data()
    now = shelf_life.today_local()
    ov = coordinator.kitchen_overview(today=now)
    assert ov["freshness"]["counts"]["total"] == 21
    assert ov["freshness"]["counts"]["expired"] == 1
    assert ov["freshness"]["counts"]["expiring"] == 8
    assert [a["name"] for a in ov["agents"]] == ["鲜度卫士", "菜谱规划师", "营养健康师", "购物助手"]
    assert len(ov["topRecipes"]) == 3
    assert all(r["usesExpiring"] for r in ov["topRecipes"])
    assert ov["health"]["score"] >= 85
    assert ov["usableCount"] == 20
    assert "月" in ov["todayLabel"] and "周" in ov["todayLabel"]


def test_run_dinner_pipeline_and_memory():
    inventory.seed_demo_data()
    now = shelf_life.today_local()
    result = coordinator.run_dinner("coord-1", people=2, avoid=[], today=now)

    assert [a["name"] for a in result["agentTrace"]] == ["鲜度卫士", "菜谱规划师", "营养健康师", "购物助手"]
    assert len(result["plan"]["slots"]) == 3
    assert result["freshness"]["counts"]["expired"] == 1
    assert result["plan"]["health"]["score"] == result["health"]["score"]
    assert any("临期" in n for n in result["plan"]["notes"])
    used = {name for slot in result["plan"]["slots"] for name in slot["usesExpiring"]}
    assert used, "清库存晚餐必须优先用掉至少一种临期食材"

    session = memory.get_session("coord-1")
    assert session["people"] == 2
    assert session["lastPlan"]["slots"] == result["plan"]["slots"]
    assert session["lastShoppingList"] == result["plan"]["shoppingList"]


def test_run_dinner_avoid_override_is_hard_constraint():
    inventory.seed_demo_data()
    now = shelf_life.today_local()
    result = coordinator.run_dinner("coord-2", avoid=["鸡蛋", "豆腐"], today=now)
    assert result["plan"]["avoid"] == ["鸡蛋", "豆腐"]
    for slot in result["plan"]["slots"]:
        names = {h["name"] for h in slot["have"]} | {m["name"] for m in slot["missing"]}
        assert "鸡蛋" not in names and "豆腐" not in names
        assert "鸡蛋" not in slot["recipe"]["name"] and "豆腐" not in slot["recipe"]["name"]


def test_run_dinner_clamps_people_and_saves_preference():
    inventory.seed_demo_data()
    now = shelf_life.today_local()
    result = coordinator.run_dinner("coord-3", people=99, avoid=["辣"], preference="清淡", today=now)
    assert result["people"] == 12
    session = memory.get_session("coord-3")
    assert session["people"] == 12
    assert session["preference"] == "清淡"
    assert "辣" in session["avoid"]
    assert "已按忌口过滤" in " ".join(result["plan"]["notes"])


def test_health_report_excludes_expired_items():
    items = [
        {"name": "苹果", "quantity": 2, "unit": "个", "category": "水果", "status": "expired", "quantity": 2},
        {"name": "西兰花", "quantity": 1, "unit": "颗", "category": "蔬菜", "status": "fresh"},
    ]
    report = coordinator.health_report(items)
    fruit = next(g for g in report["groups"] if g["key"] == "fruit")
    veg = next(g for g in report["groups"] if g["key"] == "veg")
    assert fruit["grams"] == 0 and fruit["status"] == "未录入"
    assert veg["grams"] == 300 and veg["status"] == "充足"


def test_run_dinner_never_uses_expired_ingredient():
    now = shelf_life.today_local()
    inventory.add_item("牛奶", 1, "盒", stored_on=now - timedelta(days=10), today=now)
    inventory.add_item("燕麦", 1, "袋", stored_on=now, today=now)
    result = coordinator.run_dinner("coord-4", keywords=["牛奶燕麦粥"], today=now)
    assert result["plan"]["slots"]
    slot = result["plan"]["slots"][0]
    assert "牛奶" in slot["excludedExpired"]
    assert "牛奶" in {m["name"] for m in slot["missing"]}
    assert "牛奶" not in slot["usesExpiring"]
    assert any("已排除过期食材" in n for n in result["plan"]["notes"])


def test_overview_empty_fridge_is_safe():
    ov = coordinator.kitchen_overview()
    assert ov["freshness"]["counts"]["total"] == 0
    assert ov["freshness"]["freshScore"] == 100
    assert ov["health"]["score"] == 0
    assert len(ov["agents"]) == 4
    assert len(ov["items"]) == 0
    assert len(ov["topRecipes"]) == 3


def test_resume_dinner_uses_saved_plan_and_generates_when_absent():
    inventory.seed_demo_data()
    now = shelf_life.today_local()
    original = coordinator.run_dinner("resume-1", people=2, avoid=["辣"], today=now)
    resumed = coordinator.resume_dinner("resume-1", today=now)
    assert resumed["plan"]["slots"] == original["plan"]["slots"]
    assert [a["name"] for a in resumed["agentTrace"]] == ["鲜度卫士", "菜谱规划师", "营养健康师", "购物助手"]
    assert resumed["avoid"] == ["辣"]
    assert resumed["people"] == 2

    fresh_session = coordinator.resume_dinner("resume-none", today=now)
    assert len(fresh_session["plan"]["slots"]) == 3
    assert memory.get_session("resume-none")["lastPlan"]["slots"]
