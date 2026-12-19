import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def _as_bool(value: str | None, default: bool = True) -> bool:
    if value is None:
        return default
    return value.strip().lower() not in ("0", "false", "no", "off", "")


class Settings:
    # 任意 OpenAI 兼容的 Chat Completions 服务都可以接入：
    # 阿里云百炼 DashScope（默认）、DeepSeek、Kimi(Moonshot) 等。
    dashscope_api_key: str = os.getenv("DASHSCOPE_API_KEY") or os.getenv("LLM_API_KEY", "")
    dashscope_base_url: str = (
        os.getenv("DASHSCOPE_BASE_URL")
        or os.getenv("LLM_BASE_URL")
        or "https://dashscope.aliyuncs.com/compatible-mode/v1"
    )
    model: str = os.getenv("DASHSCOPE_MODEL") or os.getenv("LLM_MODEL") or "qwen-plus"

    db_path: str = os.getenv("DB_PATH", str(BASE_DIR / "data" / "fridge.db"))
    session_ttl_minutes: int = int(os.getenv("SESSION_TTL_MINUTES", "30"))
    max_tool_rounds: int = int(os.getenv("MAX_TOOL_ROUNDS", "6"))

    mealdb_base_url: str = os.getenv(
        "MEALDB_BASE_URL", "https://www.themealdb.com/api/json/v1/1"
    )
    http_timeout: float = float(os.getenv("HTTP_TIMEOUT", "8"))

    mcp_endpoint: str = os.getenv("MCP_ENDPOINT", "")

    # 是否在空库时写入演示数据（测试中设为 0 可以拿一个干净冰箱）
    seed_demo: bool = _as_bool(os.getenv("SEED_DEMO", "1"), True)


settings = Settings()
