"""鲜度引擎单元测试：知识库匹配、状态边界、排序与汇总。"""
from datetime import date, timedelta

import pytest

from app.services import shelf_life

TODAY = date(2026, 12, 19)


def _item(days_left, **kw):
    expires = (TODAY + timedelta(days=days_left)).isoformat()
    stored = (TODAY - timedelta(days=10)).isoformat()
    base = {
        "name": "测试蔬菜", "quantity": 2, "unit": "个", "category": "蔬菜",
        "storage": "冷藏", "storedOn": stored, "expiresOn": expires,
        "bestBefore": expires, "shelfLifeDays": 10,
    }
    base.update(kw)
    return base


def test_find_rule_prefers_longest_keyword():
    assert shelf_life.find_rule("鸡胸肉").key == "chicken_breast"
    assert shelf_life.find_rule("牛奶").key == "milk"
    assert shelf_life.find_rule("酸奶").key == "yogurt"
    assert shelf_life.find_rule("米醋").key == "vinegar"
    assert shelf_life.find_rule("玉米").key == "corn"


def test_suggest_known_food():
    s = shelf_life.suggest("菠菜")
    assert s["matched"] is True
    assert s["category"] == "蔬菜"
    assert s["storage"] == "冷藏"
    assert s["days"] == 3
    assert s["bestDays"] == 2
    assert s["tip"]


def test_suggest_unknown_food_defaults():
    s = shelf_life.suggest("火星果")
    assert s["matched"] is False
    assert s["days"] == 7
    assert s["category"] == "其他"


def test_emoji_for_known_and_unknown():
    assert shelf_life.emoji_for("西红柿") == "🍅"
    assert shelf_life.emoji_for("火星果") == "🥫"


@pytest.mark.parametrize(
    "days_left,status",
    [(-1, "expired"), (0, "urgent"), (1, "urgent"), (2, "soon"), (3, "soon"), (4, "fresh"), (30, "fresh")],
)
def test_evaluate_status_boundaries(days_left, status):
    assert shelf_life.evaluate(_item(days_left), TODAY)["status"] == status


def test_expired_label_and_advice():
    out = shelf_life.evaluate(_item(-3), TODAY)
    assert out["status"] == "expired"
    assert out["statusLabel"] == "已过期 3 天"
    assert "请勿食用" in out["advice"]
    assert out["freshnessPercent"] == 0


def test_urgent_today_label():
    out = shelf_life.evaluate(_item(0), TODAY)
    assert out["status"] == "urgent"
    assert out["statusLabel"] == "今天到期"
    assert out["daysLeft"] == 0


def test_unknown_when_no_expiry():
    item = {"name": "神秘罐头", "quantity": 1, "unit": "罐"}
    out = shelf_life.evaluate(item, TODAY)
    assert out["status"] == "unknown"
    assert out["statusLabel"] == "待补充"
    assert out["freshnessPercent"] is None


def test_evaluate_does_not_mutate_input():
    item = _item(2)
    original = dict(item)
    shelf_life.evaluate(item, TODAY)
    assert item == original


def test_evaluate_accepts_snake_case_fields():
    item = {
        "name": "牛奶", "quantity": 1, "unit": "盒",
        "stored_on": (TODAY - timedelta(days=7)).isoformat(),
        "expires_on": TODAY.isoformat(),
    }
    out = shelf_life.evaluate(item, TODAY)
    assert out["status"] == "urgent"
    assert out["statusLabel"] == "今天到期"
    assert out["totalDays"] == 7


def test_best_before_passed_flag():
    out = shelf_life.evaluate(
        _item(2, bestBefore=(TODAY - timedelta(days=1)).isoformat()), TODAY
    )
    assert out["bestBeforePassed"] is True
    assert "最佳赏味期" in out["advice"]


def test_freshness_report_counts_and_order():
    items = [
        _item(5, name="新鲜A", quantity=1),
        _item(-1, name="过期B", quantity=1),
        _item(2, name="临期C", quantity=1),
        _item(0, name="今天D", quantity=1),
        _item(1, name="明天E", quantity=1),
    ]
    report = shelf_life.freshness_report(items, TODAY)
    assert report["counts"]["total"] == 5
    assert report["counts"]["expired"] == 1
    assert report["counts"]["urgent"] == 2
    assert report["counts"]["soon"] == 1
    assert report["counts"]["fresh"] == 1
    assert report["counts"]["expiring"] == 3
    # 今日先吃榜不含过期食材，且按到期先后排序
    names = [it["name"] for it in report["eatFirst"]]
    assert "过期B" not in names
    assert names[:3] == ["今天D", "明天E", "临期C"]
    assert report["discard"][0]["name"] == "过期B"


def test_eat_first_tie_break_prefers_larger_quantity():
    items = [_item(1, name="小份", quantity=1), _item(1, name="大份", quantity=5)]
    report = shelf_life.freshness_report(items, TODAY)
    assert report["eatFirst"][0]["name"] == "大份"


def test_fresh_score_weights():
    items = [_item(10), _item(-1)]
    report = shelf_life.freshness_report(items, TODAY)
    assert report["freshScore"] == 50


def test_empty_fridge_report():
    report = shelf_life.freshness_report([], TODAY)
    assert report["freshScore"] == 100
    assert report["counts"]["total"] == 0
    assert "空" in report["headline"]


def test_safe_eat_order_never_contains_expired():
    items = [_item(-2, name="坏掉的"), _item(3, name="还可以的")]
    order = shelf_life.safe_eat_order(items, TODAY)
    assert [it["name"] for it in order] == ["还可以的"]
