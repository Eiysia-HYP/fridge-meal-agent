"""本地菜谱库 / 匹配 / 排序 / 清库存晚餐 的单元测试。"""
from datetime import date, timedelta

import pytest

from app.services import local_recipes as lr
from app.services import shelf_life

TODAY = date(2026, 12, 19)


def _inv(name, quantity, unit, days_left, category=None):
    return {
        "name": name, "quantity": quantity, "unit": unit,
        "category": category or shelf_life.suggest(name)["category"],
        "storedOn": (TODAY - timedelta(days=2)).isoformat(),
        "expiresOn": (TODAY + timedelta(days=days_left)).isoformat(),
    }


def _recipe(name):
    return next(r for r in lr.RECIPES if r["name"] == name)


FULL_KITCHEN = [
    _inv("鸡胸肉", 300, "克", 1), _inv("土豆", 4, "个", 5), _inv("胡萝卜", 2, "根", 8),
    _inv("青菜", 1, "把", 1), _inv("香菇", 3, "朵", 3), _inv("西红柿", 3, "个", 2),
    _inv("豆腐", 1, "盒", 1), _inv("鸡蛋", 6, "个", 20), _inv("食用油", 1, "瓶", 100),
    _inv("盐", 1, "袋", 100), _inv("大蒜", 5, "瓣", 20), _inv("大米", 2, "千克", 100),
]


def test_recipe_dataset_is_complete():
    ids = [r["id"] for r in lr.RECIPES]
    assert len(ids) == len(set(ids))
    assert len(ids) >= 24
    for r in lr.RECIPES:
        assert r["role"] in lr.SLOT_NAMES
        assert r["name"] and r["instructions"].strip() and r["time"]
        assert r["ingredients"]
        assert any(i.get("essential", True) for i in r["ingredients"])
    assert {r["role"] for r in lr.RECIPES} == set(lr.SLOT_NAMES)


def test_search_by_name_ingredient_and_alias():
    assert "西红柿炒鸡蛋" in [r["name"] for r in lr.search("西红柿")]
    assert any("豆腐" in r["name"] for r in lr.search("豆腐"))
    assert any(r["name"] == "西红柿炒鸡蛋" for r in lr.search("番茄"))
    assert lr.search("不存在的食物xyz") == []
    assert len(lr.search("", limit=5)) == 5


def test_alias_matching():
    assert lr.ingredient_matches("番茄", "西红柿")
    assert lr.ingredient_matches("马铃薯", "土豆")
    assert lr.ingredient_matches("鸡蛋", "土鸡蛋")
    assert not lr.ingredient_matches("鸡蛋", "牛奶")


def test_match_recipe_full_coverage_and_expiring():
    items = [_inv("西红柿", 2, "个", 2), _inv("鸡蛋", 3, "个", 1), _inv("大蒜", 1, "瓣", 10)]
    m = lr.match_recipe(_recipe("西红柿炒鸡蛋"), items, TODAY)
    assert m["essentialMatched"] == 2
    assert m["essentialTotal"] == 2
    assert m["coverage"] == 100
    assert m["missing"] == []
    assert set(m["usesExpiring"]) == {"西红柿", "鸡蛋"}
    assert len(m["have"]) == 3


def test_expired_inventory_is_never_usable():
    items = [_inv("西红柿", 2, "个", 2), _inv("鸡蛋", 3, "个", -1)]
    m = lr.match_recipe(_recipe("西红柿炒鸡蛋"), items, TODAY)
    assert [x["name"] for x in m["missing"]] == ["鸡蛋"]
    assert m["excludedExpired"] == ["鸡蛋"]
    assert "鸡蛋" not in m["usesExpiring"]
    assert m["coverage"] == 50


def test_optional_seasonings_go_to_optional_missing():
    items = [_inv("西红柿", 2, "个", 2), _inv("鸡蛋", 3, "个", 1)]
    m = lr.match_recipe(_recipe("西红柿炒鸡蛋"), items, TODAY)
    assert m["missing"] == []
    assert {x["name"] for x in m["optionalMissing"]} == {"大蒜", "食用油", "盐"}


def test_avoid_is_hard_constraint_in_ranking():
    items = [
        _inv("土豆", 2, "个", 5), _inv("大蒜", 5, "瓣", 20),
        _inv("醋", 1, "瓶", 100), _inv("食用油", 1, "瓶", 100), _inv("盐", 1, "袋", 100),
    ]
    ranked = lr.rank_recipes(items, TODAY, avoid=["辣"], keywords=["土豆"])
    assert all(x["recipe"]["name"] != "酸辣土豆丝" for x in ranked)
    ranked_free = lr.rank_recipes(items, TODAY, keywords=["土豆"])
    assert any(x["recipe"]["name"] == "酸辣土豆丝" for x in ranked_free)


def test_expiring_ingredient_recipe_ranks_first():
    items = [
        _inv("鸡胸肉", 300, "克", 1), _inv("西兰花", 1, "颗", 10),
        _inv("大蒜", 5, "瓣", 20), _inv("食用油", 1, "瓶", 100), _inv("盐", 1, "袋", 100),
    ]
    ranked = lr.rank_recipes(items, TODAY)
    assert ranked[0]["match"]["usesExpiring"] == ["鸡胸肉"]
    assert "鸡胸肉" in ranked[0]["recipe"]["name"]
    assert ranked[0]["score"] > ranked[-1]["score"]


def test_preference_bonus():
    assert lr.preference_bonus(_recipe("蒜蓉炒青菜"), "清淡") >= 6
    assert lr.preference_bonus(_recipe("酸辣土豆丝"), "清淡") == 0
    assert lr.preference_bonus(_recipe("香煎鸡胸肉"), "高蛋白") >= 6
    assert lr.preference_bonus(_recipe("香煎鸡胸肉"), "") == 0


def test_rescue_plan_structure_and_priorities():
    plan = lr.rescue_plan(FULL_KITCHEN, TODAY, people=2)
    assert len(plan["slots"]) == 3
    assert [s["slot"] for s in plan["slots"]] == ["主菜", "配菜", "主食或汤"]
    assert len({s["recipe"]["id"] for s in plan["slots"]}) == 3
    assert all(s["steps"] for s in plan["slots"])
    assert any(s["usesExpiring"] for s in plan["slots"])
    assert any("临期" in n for n in plan["notes"])
    assert len(plan["slots"][0]["steps"]) >= 2
    # 购物清单按食材去重
    names = [i["name"] for i in plan["shoppingList"]]
    assert len(names) == len(set(names))


def test_rescue_plan_respects_avoid_and_excludes_expired():
    plan = lr.rescue_plan(FULL_KITCHEN, TODAY, avoid=["豆腐"])
    for slot in plan["slots"]:
        used = {h["name"] for h in slot["have"]}
        missing = {m["name"] for m in slot["missing"]}
        assert "豆腐" not in used and "豆腐" not in missing
    assert any("已按忌口过滤" in n for n in plan["notes"])

    items = [_inv("牛奶", 1, "盒", -2), _inv("燕麦", 1, "袋", 50)]
    plan = lr.rescue_plan(items, TODAY, keywords=["牛奶燕麦粥"])
    slot = plan["slots"][0]
    assert "牛奶" in {m["name"] for m in slot["missing"]}
    assert "牛奶" in slot["excludedExpired"]
    assert any("已排除过期食材" in n for n in plan["notes"])


def test_rescue_plan_empty_when_no_keyword_matches():
    plan = lr.rescue_plan(FULL_KITCHEN, TODAY, keywords=["不存在的关键词xyz"])
    assert plan["slots"] == []
    assert "没有找到" in plan["notes"][0]
    assert plan["shoppingList"] == []


def test_build_shopping_list_dedupes_and_keeps_sources():
    slots = [
        {"recipe": {"name": "A"}, "missing": [{"name": "鲈鱼", "measure": "1 条"}]},
        {"recipe": {"name": "B"}, "missing": [{"name": "鲈鱼", "measure": "1 条"}, {"name": "姜", "measure": "2 片"}]},
    ]
    items = lr.build_shopping_list(slots)
    assert len(items) == 2
    fish = next(i for i in items if i["name"] == "鲈鱼")
    assert fish["sources"] == ["A", "B"]
    assert fish["measure"] == "1 条"


def test_replace_slot_only_changes_target():
    plan = lr.rescue_plan(FULL_KITCHEN, TODAY)
    old_names = [s["recipe"]["name"] for s in plan["slots"]]
    new_recipe = _recipe("蒜蓉炒青菜")
    assert new_recipe["name"] != old_names[1]
    updated = lr.replace_slot(plan, "配菜", new_recipe, FULL_KITCHEN, TODAY)
    names = [s["recipe"]["name"] for s in updated["slots"]]
    assert names[1] == "蒜蓉炒青菜"
    assert names[0] == old_names[0]
    assert names[2] == old_names[2]
    assert updated["slots"][1]["slot"] == "配菜"


def test_replace_slot_refreshes_notes_and_shopping_list():
    plan = lr.rescue_plan(FULL_KITCHEN, TODAY)
    assert any("购物清单为空" in n for n in plan["notes"])
    updated = lr.replace_slot(plan, "主菜", _recipe("清蒸鲈鱼"), FULL_KITCHEN, TODAY)
    assert "鲈鱼" in {i["name"] for i in updated["shoppingList"]}
    assert any("种主料需要补买" in n for n in updated["notes"])
    assert not any("购物清单为空" in n for n in updated["notes"])
    expiring_note = next(n for n in updated["notes"] if "临期食材" in n)
    assert "鸡胸肉" not in expiring_note


def test_replace_slot_rejects_avoid_and_unknown_slot():
    plan = lr.rescue_plan(FULL_KITCHEN, TODAY, avoid=["鸡蛋"])
    egg_recipe = _recipe("西红柿炒鸡蛋")
    with pytest.raises(ValueError):
        lr.replace_slot(plan, "主菜", egg_recipe, FULL_KITCHEN, TODAY)
    with pytest.raises(ValueError):
        lr.replace_slot(plan, "不存在的时段", _recipe("蒜蓉炒青菜"), FULL_KITCHEN, TODAY)
