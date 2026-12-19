"""库存服务：SQLite 读写 + 自动补全保质期信息 + 鲜度评估。

Beta 在 Alpha 的 inventory 表上增量迁移了 5 个字段：
category / storage / stored_on / best_before / shelf_life_days。
所有对外返回的食材都带有鲜度字段，供仪表盘、聊天与菜谱匹配直接使用。
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any

from ..db import get_db
from . import shelf_life


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _coerce_date(value: Any) -> date | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    if not text:
        return None
    try:
        return date.fromisoformat(text[:10])
    except ValueError as exc:
        raise ValueError(f"日期格式应为 YYYY-MM-DD：{value}") from exc


def _row_to_dict(row) -> dict[str, Any]:
    keys = set(row.keys())
    out = {
        "id": row["id"],
        "name": row["name"],
        "quantity": row["quantity"],
        "unit": row["unit"],
        "expiresOn": row["expires_on"],
        "updatedAt": row["updated_at"],
        "category": row["category"] if "category" in keys else None,
        "storage": row["storage"] if "storage" in keys else None,
        "storedOn": row["stored_on"] if "stored_on" in keys else None,
        "bestBefore": row["best_before"] if "best_before" in keys else None,
        "shelfLifeDays": row["shelf_life_days"] if "shelf_life_days" in keys else None,
    }
    return out


def _enrich(item: dict[str, Any], today: date | None = None) -> dict[str, Any]:
    """为一条库存补齐分类/日期信息，再交给鲜度引擎评估。"""
    today_d = _coerce_date(today) or shelf_life.today_local()
    out = dict(item)
    name = str(out.get("name") or "")
    rule = shelf_life.suggest(name)

    if not out.get("category"):
        out["category"] = rule["category"]
    if not out.get("storage"):
        out["storage"] = rule["storage"]

    # 旧数据兜底：用 updated_at 的日期作为入库日期，按知识库估算到期日
    stored = _coerce_date(out.get("storedOn"))
    if stored is None:
        updated = str(out.get("updatedAt") or "")[:10]
        try:
            stored = date.fromisoformat(updated) if updated else today_d
        except ValueError:
            stored = today_d
    out["storedOn"] = stored.isoformat()

    expires = _coerce_date(out.get("expiresOn"))
    shelf_days = out.get("shelfLifeDays")
    if shelf_days is None:
        if expires is not None:
            shelf_days = max(1, (expires - stored).days)
        else:
            shelf_days = rule["days"] if rule["matched"] else 7
    shelf_days = int(shelf_days)
    out["shelfLifeDays"] = shelf_days

    if expires is None:
        expires = stored + timedelta(days=shelf_days)
    out["expiresOn"] = expires.isoformat()

    best = _coerce_date(out.get("bestBefore"))
    if best is None:
        base_best = rule["bestDays"] if rule["matched"] else max(1, int(round(shelf_days * 0.6)))
        best = stored + timedelta(days=max(0, min(base_best, shelf_days)))
    if best > expires:
        best = expires
    out["bestBefore"] = best.isoformat()

    return shelf_life.evaluate(out, today_d)


def list_items(name: str | None = None, today: date | None = None) -> list[dict[str, Any]]:
    """列出库存（已带鲜度字段），按「先到期先排前」排序；数量为 0 的不展示。"""
    sql = "SELECT * FROM inventory"
    params: tuple = ()
    if name:
        sql += " WHERE name LIKE ?"
        params = (f"%{name}%",)
    sql += " ORDER BY name"
    with get_db() as conn:
        rows = conn.execute(sql, params).fetchall()
    items = [_enrich(_row_to_dict(r), today) for r in rows]
    items = [it for it in items if float(it.get("quantity") or 0) > 0]
    items.sort(key=lambda it: (
        1 if it.get("daysLeft") is None else 0,
        it.get("daysLeft") if it.get("daysLeft") is not None else 99999,
        str(it.get("name") or ""),
    ))
    return items


def get_item(name: str, today: date | None = None) -> dict[str, Any] | None:
    with get_db() as conn:
        row = conn.execute("SELECT * FROM inventory WHERE name = ?", (name.strip(),)).fetchone()
    return _enrich(_row_to_dict(row), today) if row else None


def _plan_dates(
    name: str,
    stored: date,
    shelf_days: int | None,
    expires_on: Any = None,
    best_before: Any = None,
) -> tuple[date, date]:
    rule = shelf_life.suggest(name)
    if expires_on not in (None, ""):
        expires = _coerce_date(expires_on)
        assert expires is not None
        if expires < stored:
            raise ValueError("到期日期不能早于入库日期")
        days = (expires - stored).days
    else:
        days = int(shelf_days) if shelf_days not in (None, "") else int(rule["days"])
        if days <= 0:
            raise ValueError("保质期天数必须大于 0")
        expires = stored + timedelta(days=days)

    if best_before not in (None, ""):
        best = _coerce_date(best_before)
        assert best is not None
    else:
        base_best = rule["bestDays"] if rule["matched"] else max(1, int(round(days * 0.6)))
        best = stored + timedelta(days=max(0, min(int(base_best), days)))
    if best > expires:
        best = expires
    if best < stored:
        best = stored
    return expires, best


def add_item(
    name: str,
    quantity: float,
    unit: str = "个",
    *,
    category: str | None = None,
    storage: str | None = None,
    stored_on: Any = None,
    shelf_life_days: int | None = None,
    expires_on: Any = None,
    best_before: Any = None,
    today: date | None = None,
) -> dict[str, Any]:
    """录入食材。同名食材会合并数量，并以本次填写的日期信息为准。"""
    name = str(name or "").strip()
    if not name:
        raise ValueError("食材名称不能为空")
    if name.startswith((" ", "　")):
        name = name.strip()
    try:
        qty = float(quantity)
    except (TypeError, ValueError) as exc:
        raise ValueError("数量必须是数字") from exc
    if qty <= 0:
        raise ValueError("数量必须大于 0")

    today_d = _coerce_date(today) or shelf_life.today_local()
    rule = shelf_life.suggest(name)
    category = (category or "").strip() or rule["category"]
    storage = (storage or "").strip() or rule["storage"]
    stored = _coerce_date(stored_on) or today_d
    expires, best = _plan_dates(name, stored, shelf_life_days, expires_on, best_before)
    days = (expires - stored).days
    unit = (unit or "").strip() or "个"

    with get_db() as conn:
        row = conn.execute("SELECT quantity FROM inventory WHERE name = ?", (name,)).fetchone()
        if row is not None:
            new_qty = float(row["quantity"]) + qty
            conn.execute(
                """
                UPDATE inventory SET quantity = ?, unit = ?, expires_on = ?, category = ?,
                    storage = ?, stored_on = ?, best_before = ?, shelf_life_days = ?, updated_at = ?
                WHERE name = ?
                """,
                (new_qty, unit, expires.isoformat(), category, storage,
                 stored.isoformat(), best.isoformat(), days, _now(), name),
            )
        else:
            conn.execute(
                """
                INSERT INTO inventory(name, quantity, unit, expires_on, updated_at, category,
                                      storage, stored_on, best_before, shelf_life_days)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (name, qty, unit, expires.isoformat(), _now(), category, storage,
                 stored.isoformat(), best.isoformat(), days),
            )
    item = get_item(name)
    assert item is not None
    return item


def update_item(
    name: str,
    *,
    quantity: float | None = None,
    unit: str | None = None,
    category: str | None = None,
    storage: str | None = None,
    stored_on: Any = None,
    shelf_life_days: int | None = None,
    expires_on: Any = None,
    today: date | None = None,
) -> dict[str, Any]:
    """编辑一条食材记录；未传入的字段保持原值。"""
    current = get_item(name)
    if current is None:
        raise ValueError(f"库存中没有「{name}」")

    new_qty = float(current["quantity"]) if quantity is None else float(quantity)
    if new_qty < 0:
        raise ValueError("数量不能为负数")
    new_unit = (unit or current["unit"] or "个").strip()
    new_category = (category or current["category"] or "").strip()
    new_storage = (storage or current["storage"] or "").strip()
    old_stored = _coerce_date(current["storedOn"]) or shelf_life.today_local()
    new_stored = _coerce_date(stored_on) or old_stored

    dates_changed = (
        stored_on not in (None, "")
        or shelf_life_days not in (None, "")
        or expires_on not in (None, "")
    )
    if dates_changed:
        if expires_on not in (None, ""):
            expires, best = _plan_dates(name, new_stored, None, expires_on, None)
        elif shelf_life_days not in (None, ""):
            expires, best = _plan_dates(name, new_stored, int(shelf_life_days), None, None)
        else:
            # 只改了入库日期：沿用原保质期长度
            days = int(current.get("shelfLifeDays") or 7)
            expires, best = _plan_dates(name, new_stored, days, None, None)
        days = (expires - new_stored).days
    else:
        expires = _coerce_date(current["expiresOn"]) or new_stored + timedelta(days=7)
        best = _coerce_date(current["bestBefore"]) or expires
        days = int(current.get("shelfLifeDays") or max(1, (expires - new_stored).days))

    with get_db() as conn:
        conn.execute(
            """
            UPDATE inventory SET quantity = ?, unit = ?, category = ?, storage = ?, stored_on = ?,
                expires_on = ?, best_before = ?, shelf_life_days = ?, updated_at = ?
            WHERE name = ?
            """,
            (new_qty, new_unit, new_category, new_storage, new_stored.isoformat(),
             expires.isoformat(), best.isoformat(), days, _now(), name.strip()),
        )
    item = get_item(name)
    assert item is not None
    return item


def set_quantity(
    name: str, quantity: float, unit: str = "个", expires_on: str | None = None
) -> dict[str, Any]:
    """兼容 Alpha 的接口：直接设置数量；新食材自动补全保质期。"""
    name = (name or "").strip()
    if not name:
        raise ValueError("食材名称不能为空")
    if float(quantity) < 0:
        raise ValueError("数量不能为负数")
    current = get_item(name)
    if current is None:
        if float(quantity) <= 0:
            raise ValueError("数量必须大于 0")
        return add_item(name, quantity, unit or "个", expires_on=expires_on)
    return update_item(name, quantity=quantity, unit=unit or current["unit"])


def add_quantity(name: str, quantity: float, unit: str = "个") -> dict[str, Any]:
    if float(quantity) <= 0:
        raise ValueError("增加数量必须大于 0")
    name = (name or "").strip()
    current = get_item(name)
    if current is None:
        return add_item(name, quantity, unit or "个")
    return update_item(name, quantity=float(current["quantity"]) + float(quantity), unit=unit or current["unit"])


def remove_quantity(name: str, quantity: float) -> dict[str, Any]:
    name = (name or "").strip()
    if float(quantity) <= 0:
        raise ValueError("扣减数量必须大于 0")
    current = get_item(name)
    if current is None:
        raise ValueError(f"库存中没有「{name}」")
    if float(current["quantity"]) + 1e-9 < float(quantity):
        raise ValueError(f"「{name}」库存不足，当前 {current['quantity']}{current['unit']}")
    remaining = round(float(current["quantity"]) - float(quantity), 4)
    if remaining <= 0:
        with get_db() as conn:
            conn.execute("DELETE FROM inventory WHERE name = ?", (name,))
        current = dict(current)
        current["quantity"] = 0
        current["status"] = "finished"
        current["statusLabel"] = "已吃完"
        return current
    return update_item(name, quantity=remaining)


def consume(name: str, quantity: float = 1) -> dict[str, Any]:
    """吃掉/用掉食材（仪表盘与聊天共用）。"""
    return remove_quantity(name, quantity)


def delete_item(name: str) -> bool:
    with get_db() as conn:
        cur = conn.execute("DELETE FROM inventory WHERE name = ?", ((name or "").strip(),))
        return cur.rowcount > 0


def seed_demo_data() -> None:
    """首次启动时写入一组「有故事」的演示数据（日期相对今天生成）。"""
    if list_items():
        return
    today = shelf_life.today_local()
    # (名称, 数量, 单位, 入库距今天数)
    samples = [
        ("牛奶", 1, "盒", 7),
        ("鸡胸肉", 300, "克", 1),
        ("青菜", 1, "把", 2),
        ("菠菜", 1, "把", 2),
        ("豆腐", 1, "盒", 1),
        ("西红柿", 3, "个", 5),
        ("草莓", 1, "盒", 0),
        ("香菇", 3, "朵", 2),
        ("鸡蛋", 6, "个", 8),
        ("土豆", 4, "个", 5),
        ("胡萝卜", 2, "根", 4),
        ("苹果", 2, "个", 3),
        ("香蕉", 3, "根", 1),
        ("西兰花", 1, "颗", 1),
        ("大米", 2, "千克", 30),
        ("面条", 1, "把", 10),
        ("燕麦", 1, "袋", 15),
        ("食用油", 1, "瓶", 20),
        ("盐", 1, "袋", 20),
        ("大蒜", 5, "瓣", 10),
        ("酸奶", 2, "杯", 16),
    ]
    for name, qty, unit, days_ago in samples:
        add_item(name, qty, unit, stored_on=today - timedelta(days=days_ago), today=today)
