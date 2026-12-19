"""库存服务单元测试：日期自动补全、合并、扣减、迁移与演示数据。"""
import sqlite3
from datetime import date, timedelta

import pytest

from app.config import settings
from app.db import init_db
from app.services import inventory, shelf_life

TODAY = date(2026, 12, 19)


def test_add_item_autofills_shelf_life():
    item = inventory.add_item("牛奶", 1, "盒", stored_on=TODAY, today=TODAY)
    assert item["category"] == "奶类"
    assert item["storage"] == "冷藏"
    assert item["shelfLifeDays"] == 7
    assert item["expiresOn"] == (TODAY + timedelta(days=7)).isoformat()
    assert item["bestBefore"] == (TODAY + timedelta(days=4)).isoformat()
    assert item["status"] == "fresh"
    assert item["daysLeft"] == 7
    assert item["emoji"] == "🥛"


def test_add_item_custom_shelf_life():
    item = inventory.add_item("自制果酱", 2, "瓶", stored_on=TODAY, shelf_life_days=5, today=TODAY)
    assert item["shelfLifeDays"] == 5
    assert item["expiresOn"] == (TODAY + timedelta(days=5)).isoformat()
    assert item["bestBefore"] <= item["expiresOn"]


def test_add_item_with_explicit_expiry():
    expires = (TODAY + timedelta(days=3)).isoformat()
    item = inventory.add_item("手工饼干", 1, "盒", stored_on=TODAY, expires_on=expires, today=TODAY)
    assert item["expiresOn"] == expires
    assert item["shelfLifeDays"] == 3


def test_add_same_name_merges_quantity_and_refreshes_dates():
    inventory.add_item("牛奶", 1, "盒", stored_on=TODAY - timedelta(days=3), today=TODAY)
    item = inventory.add_item("牛奶", 2, "盒", stored_on=TODAY, today=TODAY)
    assert item["quantity"] == 3
    assert item["expiresOn"] == (TODAY + timedelta(days=7)).isoformat()
    assert item["status"] == "fresh"


def test_add_item_rejects_invalid_input():
    with pytest.raises(ValueError):
        inventory.add_item("", 1)
    with pytest.raises(ValueError):
        inventory.add_item("鸡蛋", 0)
    with pytest.raises(ValueError):
        inventory.add_item("鸡蛋", -2)
    with pytest.raises(ValueError):
        inventory.add_item("鸡蛋", 2, stored_on=TODAY, expires_on=TODAY - timedelta(days=1))


def test_list_items_enriches_and_sorts_by_expiry():
    inventory.add_item("酸奶", 2, "杯", stored_on=TODAY - timedelta(days=16), today=TODAY)
    inventory.add_item("苹果", 2, "个", stored_on=TODAY, today=TODAY)
    inventory.add_item("牛奶", 1, "盒", stored_on=TODAY - timedelta(days=7), today=TODAY)
    items = inventory.list_items(today=TODAY)
    assert [it["name"] for it in items] == ["酸奶", "牛奶", "苹果"]
    assert [it["status"] for it in items] == ["expired", "urgent", "fresh"]
    assert items[1]["statusLabel"] == "今天到期"
    assert items[0]["daysLeft"] == -2


def test_list_items_fuzzy_filter():
    inventory.add_item("鸡蛋", 6, "个", stored_on=TODAY, today=TODAY)
    inventory.add_item("牛奶", 1, "盒", stored_on=TODAY, today=TODAY)
    assert [it["name"] for it in inventory.list_items("蛋", today=TODAY)] == ["鸡蛋"]


def test_remove_quantity_and_delete_at_zero():
    inventory.add_item("鸡蛋", 3, "个", stored_on=TODAY, today=TODAY)
    item = inventory.remove_quantity("鸡蛋", 2)
    assert item["quantity"] == 1
    result = inventory.remove_quantity("鸡蛋", 1)
    assert result["status"] == "finished"
    assert inventory.get_item("鸡蛋") is None


def test_remove_insufficient_raises():
    inventory.add_item("鸡蛋", 2, "个", stored_on=TODAY, today=TODAY)
    with pytest.raises(ValueError):
        inventory.remove_quantity("鸡蛋", 5)
    with pytest.raises(ValueError):
        inventory.remove_quantity("不存在的食材", 1)
    with pytest.raises(ValueError):
        inventory.remove_quantity("鸡蛋", 0)


def test_add_quantity_merges_existing_and_creates_new():
    first = inventory.add_quantity("鸡蛋", 2)
    assert first["quantity"] == 2
    expires = first["expiresOn"]
    second = inventory.add_quantity("鸡蛋", 3)
    assert second["quantity"] == 5
    assert second["expiresOn"] == expires


def test_update_item_recomputes_dates():
    inventory.add_item("鸡蛋", 3, "个", stored_on=TODAY, shelf_life_days=5, today=TODAY)
    item = inventory.update_item("鸡蛋", shelf_life_days=10, stored_on=TODAY)
    assert item["shelfLifeDays"] == 10
    assert item["expiresOn"] == (TODAY + timedelta(days=10)).isoformat()
    assert item["bestBefore"] <= item["expiresOn"]


def test_update_item_rejects_unknown():
    with pytest.raises(ValueError):
        inventory.update_item("不存在的食材", quantity=1)


def test_delete_item():
    inventory.add_item("鸡蛋", 3, "个", stored_on=TODAY, today=TODAY)
    assert inventory.delete_item("鸡蛋") is True
    assert inventory.delete_item("鸡蛋") is False


def test_seed_demo_data_is_idempotent():
    inventory.seed_demo_data()
    today = shelf_life.today_local()
    items = inventory.list_items(today=today)
    assert len(items) == 21
    statuses = {it["status"] for it in items}
    assert {"expired", "urgent", "soon", "fresh"} <= statuses
    assert any(it["name"] == "牛奶" for it in items)
    inventory.seed_demo_data()
    assert len(inventory.list_items(today=today)) == 21


def test_legacy_database_is_migrated_and_backfilled(tmp_path, monkeypatch):
    legacy_path = tmp_path / "legacy.db"
    conn = sqlite3.connect(legacy_path)
    conn.executescript(
        """
        CREATE TABLE inventory (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            quantity REAL NOT NULL DEFAULT 0,
            unit TEXT NOT NULL DEFAULT '个',
            expires_on TEXT,
            updated_at TEXT NOT NULL
        );
        INSERT INTO inventory(name, quantity, unit, expires_on, updated_at)
        VALUES ('牛奶', 1, '盒', NULL, '2026-12-10T08:00:00+00:00');
        """
    )
    conn.commit()
    conn.close()

    monkeypatch.setattr(settings, "db_path", str(legacy_path))
    init_db()
    conn = sqlite3.connect(legacy_path)
    cols = {row[1] for row in conn.execute("PRAGMA table_info(inventory)").fetchall()}
    conn.close()
    assert {"category", "storage", "stored_on", "best_before", "shelf_life_days"} <= cols

    items = inventory.list_items(today=date(2026, 12, 19))
    assert len(items) == 1
    milk = items[0]
    assert milk["category"] == "奶类"
    assert milk["storage"] == "冷藏"
    assert milk["storedOn"] == "2026-12-10"
    assert milk["expiresOn"] == "2026-12-17"
    assert milk["status"] == "expired"
