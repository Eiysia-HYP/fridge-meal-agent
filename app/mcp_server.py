"""独立启动的 MCP Server：python -m app.mcp_server

把与聊天 Agent 同一套的库存 / 鲜度 / 菜谱 / 营养 / 计划能力暴露为 MCP 工具。
"""
from fastmcp import FastMCP

from .services import coordinator, inventory, recipes, shelf_life

mcp = FastMCP("fridge-meal-agent")


@mcp.tool()
def get_inventory(name: str | None = None) -> list[dict]:
    """查询冰箱库存（含剩余天数、鲜度状态），name 可选，用于模糊过滤食材名。"""
    return inventory.list_items(name)


@mcp.tool()
def add_inventory(name: str, quantity: float, unit: str = "个") -> dict:
    """增加库存。属于写操作，调用前应先获得用户确认。"""
    return inventory.add_quantity(name, quantity, unit)


@mcp.tool()
def remove_inventory(name: str, quantity: float) -> dict:
    """扣减库存。属于写操作，调用前应先获得用户确认。"""
    return inventory.remove_quantity(name, quantity)


@mcp.tool()
def get_freshness_report() -> dict:
    """鲜度扫描：返回过期/临期食材与今日先吃榜。"""
    return shelf_life.freshness_report(inventory.list_items())


@mcp.tool()
def get_health_advice() -> dict:
    """按《中国居民膳食指南（2022）》评估库存的膳食结构。"""
    return coordinator.health_report(inventory.list_items())


@mcp.tool()
def search_recipes(keyword: str, limit: int = 5) -> dict:
    """调用 TheMealDB 搜索菜谱，失败时自动降级到本地缓存。"""
    return recipes.search_recipes(keyword, limit)


@mcp.tool()
def plan_rescue_dinner(
    people: int = 2,
    avoid: list[str] | None = None,
    preference: str | None = None,
    keywords: list[str] | None = None,
) -> dict:
    """一键清库存晚餐：临期优先，输出主菜/配菜/主食或汤、购物清单与营养点评。"""
    result = coordinator.run_dinner(
        "mcp", people=people, avoid=avoid or [], preference=preference,
        keywords=keywords, persist=False,
    )
    return result["plan"]


if __name__ == "__main__":
    mcp.run(transport="streamable-http", host="127.0.0.1", port=8001)
