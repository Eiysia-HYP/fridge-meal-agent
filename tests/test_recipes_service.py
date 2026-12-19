"""外部菜谱服务测试：标准化、缓存命中与离线降级。"""
from app.services import recipes


def test_normalize_meal_extracts_ingredients():
    meal = {
        "idMeal": "1", "strMeal": "Test Meal", "strCategory": "Cat", "strArea": "Area",
        "strInstructions": "Do it", "strIngredient1": "Egg", "strMeasure1": "2",
        "strIngredient2": "", "strMeasure2": "",
    }
    out = recipes._normalize_meal(meal)
    assert out["id"] == "1"
    assert out["name"] == "Test Meal"
    assert out["ingredients"] == [{"name": "Egg", "measure": "2"}]


def test_search_recipes_blank_keyword():
    result = recipes.search_recipes("   ")
    assert result["source"] == "none"
    assert result["recipes"] == []
    assert result["warning"]


def test_search_recipes_success_caches_result(monkeypatch):
    fake = [{"id": "1", "name": "Test", "ingredients": []}]
    monkeypatch.setattr(recipes, "_fetch", lambda client, keyword, limit: fake)
    result = recipes.search_recipes("egg", 5)
    assert result["source"] == "TheMealDB"
    assert result["recipes"] == fake
    assert recipes._cache_get("search:egg:5") is not None


def test_search_recipes_uses_cache_when_fetch_fails(monkeypatch):
    payload = {"source": "TheMealDB", "recipes": [{"id": "1", "name": "Test", "ingredients": []}]}
    recipes._cache_set("search:egg:5", payload)

    def offline(*args, **kwargs):
        raise RuntimeError("offline")

    monkeypatch.setattr(recipes, "_fetch", offline)
    result = recipes.search_recipes("egg", 5)
    assert result["source"] == "cache"
    assert result["recipes"][0]["name"] == "Test"
    assert "已使用缓存" in result["warning"]


def test_search_recipes_without_cache_reports_warning(monkeypatch):
    def offline(*args, **kwargs):
        raise RuntimeError("offline")

    monkeypatch.setattr(recipes, "_fetch", offline)
    result = recipes.search_recipes("no-cache-keyword", 5)
    assert result["source"] == "none"
    assert result["recipes"] == []
    assert "外部菜谱接口不可用且无缓存" in result["warning"]
