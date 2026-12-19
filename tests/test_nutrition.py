"""营养健康师单元测试：份量换算、分类、得分与建议。"""
from app.services import nutrition


def _balanced_items():
    return [
        {"name": "西兰花", "quantity": 1, "unit": "颗", "category": "蔬菜"},
        {"name": "苹果", "quantity": 2, "unit": "个", "category": "水果"},
        {"name": "大米", "quantity": 2, "unit": "千克", "category": "谷薯"},
        {"name": "鸡蛋", "quantity": 6, "unit": "个", "category": "肉禽鱼蛋"},
        {"name": "牛奶", "quantity": 2, "unit": "盒", "category": "奶类"},
        {"name": "豆腐", "quantity": 1, "unit": "盒", "category": "大豆坚果"},
    ]


def test_estimate_grams_weight_units():
    assert nutrition.estimate_grams("鸡胸肉", 300, "克") == 300
    assert nutrition.estimate_grams("大米", 2, "千克") == 2000
    assert nutrition.estimate_grams("牛奶", 250, "毫升") == 250


def test_estimate_grams_piece_and_named_units():
    assert nutrition.estimate_grams("鸡蛋", 2, "个") == 100
    assert nutrition.estimate_grams("牛奶", 1, "盒") == 250
    assert nutrition.estimate_grams("酸奶", 1, "杯") == 100
    assert nutrition.estimate_grams("青菜", 1, "把") == 250
    assert nutrition.estimate_grams("食用油", 1, "瓶") == 500


def test_estimate_grams_unknown_unit_defaults():
    assert nutrition.estimate_grams("神秘食材", 2, "份") == 300
    assert nutrition.estimate_grams("神秘食材", 1, "不存在的单位") == 100


def test_group_for_uses_category_or_rule():
    assert nutrition.group_for({"name": "随便什么", "category": "水果"})["key"] == "fruit"
    assert nutrition.group_for({"name": "牛奶"})["key"] == "dairy"
    assert nutrition.group_for({"name": "盐", "category": "调味品"}) is None


def test_empty_inventory_scores_zero_and_tips():
    report = nutrition.analyze_inventory([])
    assert report["score"] == 0
    assert report["level"] == "需要补充"
    assert all(g["status"] == "未录入" for g in report["groups"])
    assert any("还没有蔬菜" in t for t in report["tips"])
    assert report["disclaimer"]


def test_balanced_inventory_scores_high():
    report = nutrition.analyze_inventory(_balanced_items())
    assert report["score"] >= 85
    assert report["level"] == "非常均衡"
    by_key = {g["key"]: g for g in report["groups"]}
    assert all(g["status"] == "充足" for g in by_key.values())
    assert by_key["dairy"]["grams"] == 500
    assert "西兰花" in by_key["veg"]["items"]


def test_dairy_slightly_low_is_flagged():
    items = _balanced_items()
    items[4]["quantity"] = 1  # 牛奶 1 盒 = 250g，略低于 300g 下限
    report = nutrition.analyze_inventory(items)
    dairy = next(g for g in report["groups"] if g["key"] == "dairy")
    assert dairy["grams"] == 250
    assert dairy["status"] == "略少"
    assert dairy["percent"] == 83
    assert any("奶类" in t for t in report["tips"])
    assert report["score"] < 100


def test_partial_vegetables_score_between_zero_and_weight():
    items = [{"name": "青菜", "quantity": 1, "unit": "把", "category": "蔬菜"}]
    report = nutrition.analyze_inventory(items)
    veg = next(g for g in report["groups"] if g["key"] == "veg")
    assert veg["grams"] == 250
    assert veg["status"] == "略少"
    assert 0 < report["score"] < 25


def test_always_includes_cooking_reminder_and_disclaimer():
    report = nutrition.analyze_inventory(_balanced_items())
    joined = " ".join(report["tips"])
    assert "食盐不超过 5g" in joined
    assert "参考《中国居民膳食指南（2022）》" in report["disclaimer"]


def test_zero_quantity_items_are_ignored():
    items = _balanced_items() + [{"name": "香蕉", "quantity": 0, "unit": "根"}]
    report = nutrition.analyze_inventory(items)
    fruit = next(g for g in report["groups"] if g["key"] == "fruit")
    assert "香蕉" not in fruit["items"]
