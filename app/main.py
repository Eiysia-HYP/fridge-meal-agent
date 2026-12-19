from __future__ import annotations

import re
from contextlib import asynccontextmanager
from urllib.parse import urlencode

from fastapi import FastAPI, Form, Request
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field

from . import agent
from .config import BASE_DIR, settings
from .db import init_db
from .services import coordinator, inventory, local_recipes, memory, recipes, shelf_life


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    if settings.seed_demo:
        inventory.seed_demo_data()
    yield


app = FastAPI(
    title="鲜知 · 冰箱食材管家",
    description="会算鲜度的冰箱多智能体：保质期提醒、清库存菜谱、膳食健康建议。",
    lifespan=lifespan,
)
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

CATEGORIES = ["蔬菜", "水果", "谷薯", "肉禽鱼蛋", "奶类", "大豆坚果", "调味品", "其他"]
STORAGES = ["冷藏", "冷冻", "常温"]


def _qty(value) -> str:
    """模板里把 300.0 显示成 300，把 1.5 显示成 1.5。"""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    if abs(number - round(number)) < 1e-9:
        return str(int(round(number)))
    return f"{number:g}"


templates.env.filters["qty"] = _qty


class ChatRequest(BaseModel):
    sessionId: str | None = None
    message: str = Field(..., min_length=1, max_length=2000)


def _redirect(path: str, **params) -> RedirectResponse:
    clean = {k: v for k, v in params.items() if v not in (None, "")}
    if clean:
        path = path + "?" + urlencode(clean)
    return RedirectResponse(path, status_code=303)


def _safe_next(value: str | None) -> str:
    value = (value or "").strip()
    if value.startswith("/") and not value.startswith("//"):
        return value
    return "/inventory"


def _split_avoid(text: str) -> list[str]:
    return [a.strip() for a in re.split(r"[、,，/;；\s]+", text or "") if a.strip()]


# ---------------------------------------------------------------------------
# 页面
# ---------------------------------------------------------------------------
@app.get("/")
def dashboard(request: Request, msg: str = "", error: str = ""):
    overview = coordinator.kitchen_overview()
    return templates.TemplateResponse(
        request, "dashboard.html",
        {"active": "home", "overview": overview, "msg": msg, "error": error},
    )


@app.get("/inventory")
def inventory_page(
    request: Request, added: str = "", updated: str = "", deleted: str = "",
    msg: str = "", error: str = "",
):
    today = shelf_life.today_local()
    items = inventory.list_items(today=today)
    hints = shelf_life.all_suggestions()
    fresh = shelf_life.freshness_report(items, today)
    return templates.TemplateResponse(
        request, "inventory.html",
        {
            "active": "inventory", "items": items, "today": today.isoformat(),
            "hints": hints, "counts": fresh["counts"], "added": added,
            "updated": updated, "deleted": deleted, "msg": msg, "error": error,
            "categories": CATEGORIES, "storages": STORAGES,
        },
    )


@app.post("/inventory/add")
def inventory_add(
    name: str = Form(...), quantity: str = Form(...), unit: str = Form("个"),
    category: str = Form(""), storage: str = Form(""), stored_on: str = Form(""),
    shelf_life_days: str = Form(""),
):
    try:
        days = int(float(shelf_life_days)) if shelf_life_days.strip() else None
        item = inventory.add_item(
            name, float(quantity), unit.strip() or "个",
            category=category.strip() or None, storage=storage.strip() or None,
            stored_on=stored_on.strip() or None, shelf_life_days=days,
        )
        return _redirect("/inventory", added=item["name"])
    except (ValueError, TypeError) as exc:
        return _redirect("/inventory", error=str(exc))


@app.post("/inventory/update")
def inventory_update(
    name: str = Form(...), quantity: str = Form(""), unit: str = Form(""),
    category: str = Form(""), storage: str = Form(""), stored_on: str = Form(""),
    shelf_life_days: str = Form(""), next: str = Form("/inventory"),
):
    try:
        days = int(float(shelf_life_days)) if shelf_life_days.strip() else None
        inventory.update_item(
            name,
            quantity=float(quantity) if quantity.strip() else None,
            unit=unit.strip() or None,
            category=category.strip() or None,
            storage=storage.strip() or None,
            stored_on=stored_on.strip() or None,
            shelf_life_days=days,
        )
        return _redirect(_safe_next(next), updated=name)
    except (ValueError, TypeError) as exc:
        return _redirect(_safe_next(next), error=str(exc))


@app.post("/inventory/consume")
def inventory_consume(
    name: str = Form(...), quantity: str = Form("1"), next: str = Form("/inventory"),
):
    target = _safe_next(next)
    try:
        qty = float(quantity)
        item = inventory.remove_quantity(name, qty)
        qty_text = str(int(qty)) if qty == int(qty) else f"{qty:g}"
        if item.get("status") == "finished":
            message = f"已记下：吃掉 {qty_text}{item['unit']}「{name}」，这一项已经吃完啦。"
        else:
            message = f"已记下：吃掉 {qty_text}{item['unit']}「{name}」，还剩 {item['quantity']}{item['unit']}。"
        return _redirect(target, msg=message)
    except (ValueError, TypeError) as exc:
        return _redirect(target, error=str(exc))


@app.post("/inventory/delete")
def inventory_delete(name: str = Form(...), next: str = Form("/inventory")):
    target = _safe_next(next)
    try:
        inventory.delete_item(name)
        return _redirect(target, deleted=name)
    except (ValueError, TypeError) as exc:
        return _redirect(target, error=str(exc))


@app.get("/dinner")
def dinner_page(
    request: Request, people: int | None = None, avoid: str | None = None,
    preference: str | None = None,
):
    has_query = people is not None or avoid is not None or preference is not None
    if not has_query:
        # 直接点导航进入：优先展示对话里最近一次的计划（包括换过的菜）
        run = coordinator.resume_dinner("kitchen-web")
    else:
        avoid_list = _split_avoid(avoid or "")
        run = coordinator.run_dinner(
            "kitchen-web", people=people if people is not None else 2,
            avoid=avoid_list, preference=(preference or "").strip() or None, persist=True,
        )
    return templates.TemplateResponse(
        request, "dinner.html",
        {"active": "dinner", "run": run, "plan": run["plan"], "today": run["today"]},
    )


@app.get("/health")
def health_page(request: Request):
    today = shelf_life.today_local()
    items = inventory.list_items(today=today)
    fresh = shelf_life.freshness_report(items, today)
    health = coordinator.health_report(items, today)
    return templates.TemplateResponse(
        request, "health.html",
        {"active": "health", "health": health, "counts": fresh["counts"],
         "today": today.isoformat()},
    )


@app.get("/recipes")
def recipes_page(request: Request, q: str = ""):
    today = shelf_life.today_local()
    items = inventory.list_items(today=today)
    usable = [it for it in items if it.get("status") != "expired"]
    q = q.strip()
    ranked = local_recipes.rank_recipes(usable, today, keywords=[q] if q else None)
    cards = ranked[: (24 if q else 12)]
    return templates.TemplateResponse(
        request, "recipes.html",
        {"active": "recipes", "q": q, "cards": cards, "total": len(local_recipes.RECIPES),
         "usableCount": len(usable), "today": today.isoformat()},
    )


@app.get("/chat")
def chat_page(request: Request):
    return templates.TemplateResponse(request, "chat.html", {"active": "chat"})


# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------
@app.post("/api/chat")
def chat_endpoint(payload: ChatRequest) -> dict:
    session_id = payload.sessionId or memory.new_session_id()
    try:
        result = agent.chat(session_id, payload.message.strip())
    except Exception as exc:  # 最后一道兜底：任何情况下都给用户一个可读回复
        result = {
            "reply": f"服务暂时开小差了：{exc}。请稍后再试，或先去「食材」页面操作。",
            "mode": "error", "intent": "error", "agentTrace": [], "toolTrace": [],
        }
    return {"sessionId": session_id, **result}


@app.get("/api/freshness")
def api_freshness() -> dict:
    return shelf_life.freshness_report(inventory.list_items())


@app.get("/api/healthz")
def api_healthz() -> dict:
    return {"ok": True, "app": "鲜知 · 冰箱食材管家"}


@app.get("/api/recipes/external")
def api_external_recipes(q: str = "", limit: int = 6) -> dict:
    keyword = (q or "").strip()
    if not keyword:
        return {"source": "none", "recipes": [], "warning": ""}
    return recipes.search_recipes(keyword, limit=max(1, min(int(limit), 10)))
