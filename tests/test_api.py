"""HTTP 接口与页面渲染测试（FastAPI TestClient）。"""
from datetime import timedelta
from urllib.parse import unquote_plus

from app.services import inventory, shelf_life


def _today():
    return shelf_life.today_local()


def test_pages_render_with_demo_data(client):
    inventory.seed_demo_data()
    pages = [
        ("/", "今日先吃榜"),
        ("/inventory", "我的冰箱"),
        ("/dinner", "今晚的清库存菜单"),
        ("/health", "营养健康师"),
        ("/recipes", "今天能做什么"),
        ("/chat", "和冰箱聊聊"),
    ]
    for path, marker in pages:
        resp = client.get(path)
        assert resp.status_code == 200, path
        assert marker in resp.text, path


def test_empty_dashboard_is_safe(client):
    resp = client.get("/")
    assert resp.status_code == 200
    assert "冰箱还是空的" in resp.text
    assert "0 项" in resp.text or "0</div>" in resp.text


def test_add_item_form_persists_and_redirects(client):
    today = _today()
    resp = client.post(
        "/inventory/add",
        data={
            "name": "牛奶", "quantity": "1", "unit": "盒", "category": "奶类",
            "storage": "冷藏", "stored_on": today.isoformat(), "shelf_life_days": "",
        },
        follow_redirects=False,
    )
    assert resp.status_code == 303
    location = unquote_plus(resp.headers["location"])
    assert "/inventory" in location and "added=牛奶" in location

    item = inventory.get_item("牛奶")
    assert item is not None
    assert item["category"] == "奶类"
    assert item["storage"] == "冷藏"
    assert item["expiresOn"] == (today + timedelta(days=7)).isoformat()

    page = client.get(location)
    assert page.status_code == 200
    assert "牛奶" in page.text
    assert "放进冰箱" in page.text


def test_add_invalid_quantity_returns_friendly_error(client):
    resp = client.post(
        "/inventory/add",
        data={"name": "牛奶", "quantity": "0", "unit": "盒", "stored_on": _today().isoformat()},
        follow_redirects=False,
    )
    assert resp.status_code == 303
    location = unquote_plus(resp.headers["location"])
    assert "error=数量必须大于 0" in location
    assert inventory.list_items() == []
    page = client.get(resp.headers["location"])
    assert "数量必须大于 0" in page.text


def test_consume_update_delete_flow(client):
    today = _today()
    inventory.add_item("鸡蛋", 3, "个", stored_on=today, today=today)

    resp = client.post(
        "/inventory/consume",
        data={"name": "鸡蛋", "quantity": "1", "next": "/"},
        follow_redirects=False,
    )
    assert resp.status_code == 303
    assert resp.headers["location"].startswith("/?msg=")
    assert inventory.get_item("鸡蛋", today=today)["quantity"] == 2

    resp = client.post(
        "/inventory/update",
        data={
            "name": "鸡蛋", "quantity": "5", "unit": "个", "category": "肉禽鱼蛋",
            "storage": "冷藏", "stored_on": today.isoformat(), "shelf_life_days": "10",
            "next": "/inventory",
        },
        follow_redirects=False,
    )
    assert resp.status_code == 303
    item = inventory.get_item("鸡蛋", today=today)
    assert item["quantity"] == 5
    assert item["shelfLifeDays"] == 10
    assert item["expiresOn"] == (today + timedelta(days=10)).isoformat()

    resp = client.post("/inventory/delete", data={"name": "鸡蛋"}, follow_redirects=False)
    assert resp.status_code == 303
    assert inventory.get_item("鸡蛋") is None


def test_api_chat_local_flow(client):
    inventory.seed_demo_data()

    resp = client.post("/api/chat", json={"message": "什么快过期了？"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["sessionId"]
    assert data["mode"] == "local"
    assert data["intent"] == "freshness"
    assert "鲜度扫描" in data["reply"]
    assert len(data["agentTrace"]) == 1
    session_id = data["sessionId"]

    resp = client.post("/api/chat", json={"sessionId": session_id, "message": "今晚两个人吃什么？忌辣"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["sessionId"] == session_id
    assert data["mode"] == "local"
    assert data["intent"] == "plan"
    assert "已避开忌口：辣" in data["reply"]
    assert [t["name"] for t in data["agentTrace"]] == ["鲜度卫士", "菜谱规划师", "营养健康师", "购物助手"]
    assert len(data["plan"]["slots"]) == 3

    resp = client.post("/api/chat", json={"sessionId": session_id, "message": "生成购物清单"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["intent"] == "shopping"
    assert data["agentTrace"][0]["name"] == "购物助手"


def test_api_chat_validation(client):
    assert client.post("/api/chat", json={}).status_code == 422
    assert client.post("/api/chat", json={"message": ""}).status_code == 422


def test_dinner_page_respects_query_params(client):
    inventory.seed_demo_data()
    resp = client.get("/dinner", params={"people": 3, "avoid": "辣", "preference": "清淡"})
    assert resp.status_code == 200
    assert "3 人份" in resp.text
    assert "忌口：辣" in resp.text
    assert "偏好：清淡" in resp.text
    assert "酸辣土豆丝" not in resp.text
    assert "鲜度卫士" in resp.text and "购物助手" in resp.text


def test_health_page_excludes_expired_and_mentions_guideline(client):
    today = _today()
    inventory.add_item("苹果", 2, "个", stored_on=today - timedelta(days=40), today=today)
    inventory.add_item("西兰花", 1, "颗", stored_on=today, today=today)
    resp = client.get("/health")
    assert resp.status_code == 200
    assert "已排除过期食材" in resp.text
    assert "中国居民膳食指南（2022）" in resp.text
    assert "未录入" in resp.text


def test_api_freshness_and_healthz(client):
    today = _today()
    inventory.add_item("牛奶", 1, "盒", stored_on=today - timedelta(days=7), today=today)
    data = client.get("/api/freshness").json()
    assert data["counts"]["total"] == 1
    assert data["counts"]["urgent"] == 1
    assert data["freshScore"] == 55
    assert client.get("/api/healthz").json()["ok"] is True


def test_recipe_search_page_and_external_endpoint(client, monkeypatch):
    today = _today()
    inventory.add_item("鸡蛋", 3, "个", stored_on=today, today=today)
    inventory.add_item("西红柿", 2, "个", stored_on=today, today=today)
    resp = client.get("/recipes", params={"q": "鸡蛋"})
    assert resp.status_code == 200
    assert "西红柿炒鸡蛋" in resp.text
    assert "100% 食材匹配" in resp.text

    from app.services import recipes as recipe_service

    monkeypatch.setattr(
        recipe_service, "search_recipes",
        lambda keyword, limit=6: {"source": "TheMealDB", "warning": "",
                                  "recipes": [{"name": "Test Meal", "category": "Test",
                                               "area": "Nowhere", "ingredients": [{"name": "Egg"}]}]},
    )
    data = client.get("/api/recipes/external", params={"q": "egg"}).json()
    assert data["recipes"][0]["name"] == "Test Meal"
    assert client.get("/api/recipes/external").json()["recipes"] == []
