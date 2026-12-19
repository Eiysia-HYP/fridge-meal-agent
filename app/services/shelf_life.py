"""鲜度引擎：本地保鲜知识库 + 保质期评估 + 今日先吃榜。

Beta 冲刺的核心模块。全部为纯函数，不依赖数据库、网络或大模型，
因此可以被单元测试稳定地验证，也可以在无 API Key 时独立兜底。

说明：
- 所有日期都按自然日（本地日期）计算，不涉及时区换算；
- 保质期是「常见家庭储存条件下的估算值」，仅作提醒，不替代对食材
  实际状态的判断（闻、看、摸）。
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any, Iterable


@dataclass(frozen=True)
class ShelfLifeRule:
    key: str
    label: str
    keywords: tuple[str, ...]
    days: int
    best_days: int
    category: str
    storage: str
    tip: str
    emoji: str


# ---------------------------------------------------------------------------
# 本地保鲜知识库（数据来源：常见家庭冷藏/常温储存经验 + 食品安全常识）
# days = 最后安全食用期限；best_days = 最佳赏味期。均为入库当天起算的自然日。
# ---------------------------------------------------------------------------
RULES: tuple[ShelfLifeRule, ...] = (
    # 蔬菜
    ShelfLifeRule("leafy", "叶菜类", ("青菜", "菠菜", "生菜", "油麦菜", "空心菜", "韭菜", "小白菜", "娃娃菜", "菜心", "油菜", "香菜"), 3, 2, "蔬菜", "冷藏", "用厨房纸吸干表面水分后装袋冷藏，避免挤压和积水。", "🥬"),
    ShelfLifeRule("tomato", "西红柿", ("西红柿", "番茄"), 7, 4, "蔬菜", "冷藏", "常温催熟后可冷藏；切开后请当天吃完。", "🍅"),
    ShelfLifeRule("cucumber", "黄瓜", ("黄瓜",), 5, 3, "蔬菜", "冷藏", "擦干表面水分装袋冷藏，避免与西红柿、苹果同袋。", "🥒"),
    ShelfLifeRule("potato", "土豆", ("土豆", "马铃薯"), 14, 10, "蔬菜", "常温", "避光通风保存；发芽或变绿后不要食用。", "🥔"),
    ShelfLifeRule("carrot", "胡萝卜", ("胡萝卜",), 14, 10, "蔬菜", "冷藏", "擦干水分装袋冷藏，可存放约两周。", "🥕"),
    ShelfLifeRule("broccoli", "西兰花", ("西兰花", "菜花", "花椰菜"), 5, 3, "蔬菜", "冷藏", "装袋冷藏，3 天内口感最佳。", "🥦"),
    ShelfLifeRule("mushroom", "菌菇", ("香菇", "蘑菇", "金针菇", "口蘑", "平菇", "杏鲍菇"), 5, 3, "蔬菜", "冷藏", "纸袋冷藏，避免袋内积水发黏。", "🍄"),
    ShelfLifeRule("eggplant", "茄子", ("茄子",), 5, 3, "蔬菜", "冷藏", "保鲜膜包好冷藏，避免受冻。", "🍆"),
    ShelfLifeRule("pepper", "青椒", ("青椒", "彩椒", "柿子椒", "辣椒", "尖椒"), 7, 4, "蔬菜", "冷藏", "擦干装袋冷藏。", "🫑"),
    ShelfLifeRule("cabbage", "白菜", ("白菜", "卷心菜", "包菜"), 14, 7, "蔬菜", "冷藏", "整颗可存放较久；切开后尽快食用。", "🥬"),
    ShelfLifeRule("pumpkin", "南瓜", ("南瓜",), 14, 7, "蔬菜", "常温", "切开后去籽包好冷藏，2 天内吃完。", "🎃"),
    ShelfLifeRule("corn", "玉米", ("玉米",), 3, 2, "蔬菜", "冷藏", "带皮冷藏，尽快食用。", "🌽"),
    ShelfLifeRule("ginger", "姜", ("生姜", "姜",), 21, 14, "蔬菜", "常温", "通风干燥处保存。", "🫚"),
    ShelfLifeRule("scallion", "葱", ("小葱", "香葱", "葱",), 7, 4, "蔬菜", "冷藏", "沥干后装袋冷藏。", "🌿"),
    ShelfLifeRule("garlic", "大蒜", ("大蒜", "蒜",), 30, 25, "蔬菜", "常温", "通风避光保存。", "🧄"),
    ShelfLifeRule("onion", "洋葱", ("洋葱",), 30, 20, "蔬菜", "常温", "网袋悬挂于通风阴凉处。", "🧅"),
    ShelfLifeRule("wintermelon", "冬瓜", ("冬瓜",), 14, 7, "蔬菜", "常温", "切开后包好冷藏，尽快食用。", "🥒"),
    # 水果
    ShelfLifeRule("apple", "苹果", ("苹果",), 30, 14, "水果", "冷藏", "单独装袋冷藏，避免催熟其他水果。", "🍎"),
    ShelfLifeRule("banana", "香蕉", ("香蕉",), 5, 2, "水果", "常温", "常温阴凉处存放，不宜冷藏；表皮变黑不等于坏。", "🍌"),
    ShelfLifeRule("strawberry", "草莓", ("草莓",), 2, 1, "水果", "冷藏", "不要提前清洗，垫纸冷藏，尽快食用。", "🍓"),
    ShelfLifeRule("orange", "柑橘类", ("橙子", "橘子", "柑橘", "柚子", "脐橙"), 14, 7, "水果", "冷藏", "常温可放数日，冷藏更久。", "🍊"),
    ShelfLifeRule("grape", "葡萄", ("葡萄", "提子"), 5, 3, "水果", "冷藏", "不洗直接冷藏，食用前再洗。", "🍇"),
    ShelfLifeRule("blueberry", "蓝莓", ("蓝莓",), 5, 3, "水果", "冷藏", "冷藏保存，表面白霜是天然果粉。", "🫐"),
    ShelfLifeRule("pear", "梨", ("梨",), 14, 7, "水果", "冷藏", "装袋冷藏。", "🍐"),
    ShelfLifeRule("watermelon", "西瓜", ("西瓜",), 2, 1, "水果", "冷藏", "切开后保鲜膜冷藏，24 小时内吃完。", "🍉"),
    # 肉禽鱼蛋
    ShelfLifeRule("egg", "蛋类", ("鸡蛋", "鸭蛋", "鹅蛋", "鹌鹑蛋"), 30, 21, "肉禽鱼蛋", "冷藏", "大头朝上放冷藏室，不要提前清洗。", "🥚"),
    ShelfLifeRule("chicken_breast", "鸡胸肉", ("鸡胸肉", "鸡柳"), 2, 1, "肉禽鱼蛋", "冷藏", "冷藏 1–2 天内吃完，或分装冷冻延长保存。", "🍗"),
    ShelfLifeRule("chicken", "鸡肉", ("鸡肉", "鸡腿", "鸡翅", "整鸡"), 3, 2, "肉禽鱼蛋", "冷藏", "生熟分开；1–2 天内不吃可冷冻。", "🍗"),
    ShelfLifeRule("pork", "猪肉", ("猪肉", "里脊", "五花肉", "排骨", "肉末", "肉馅"), 3, 1, "肉禽鱼蛋", "冷藏", "分装冷藏，生熟分开；可冷冻保存更久。", "🥩"),
    ShelfLifeRule("beef", "牛肉", ("牛肉", "牛腩", "牛排"), 3, 1, "肉禽鱼蛋", "冷藏", "冷藏 1–3 天内吃完；可冷冻。", "🥩"),
    ShelfLifeRule("fish", "鱼类", ("鲈鱼", "三文鱼", "带鱼", "鲫鱼", "草鱼", "鱼"), 2, 1, "肉禽鱼蛋", "冷藏", "去内脏后冷藏 1–2 天，或分装冷冻。", "🐟"),
    ShelfLifeRule("shrimp", "虾类", ("虾仁", "基围虾", "大虾", "虾"), 2, 1, "肉禽鱼蛋", "冷藏", "冷藏 1–2 天，尽快食用。", "🦐"),
    # 奶类
    ShelfLifeRule("yogurt", "酸奶", ("酸奶",), 14, 10, "奶类", "冷藏", "开封后尽快喝完，以包装上的日期为准。", "🍶"),
    ShelfLifeRule("milk", "牛奶", ("牛奶", "鲜奶", "纯奶", "奶酪", "芝士", "奶"), 7, 4, "奶类", "冷藏", "开封后尽快喝完；以包装上的日期为准。", "🥛"),
    # 大豆坚果
    ShelfLifeRule("tofu", "豆腐", ("豆腐", "豆干", "豆皮", "腐竹"), 2, 1, "大豆坚果", "冷藏", "冷藏 1–2 天内吃完；发酸发黏不可食用。", "🧊"),
    ShelfLifeRule("soy", "豆制品", ("豆浆", "黄豆", "黑豆", "毛豆"), 2, 1, "大豆坚果", "冷藏", "冷藏保存，尽快食用。", "🫘"),
    ShelfLifeRule("nuts", "坚果", ("核桃", "杏仁", "腰果", "花生", "坚果"), 90, 60, "大豆坚果", "常温", "密封防潮，避免受潮哈喇。", "🥜"),
    # 谷薯
    ShelfLifeRule("rice", "大米", ("大米", "米饭", "糙米", "小米"), 180, 120, "谷薯", "常温", "密封防潮避光保存。", "🍚"),
    ShelfLifeRule("flour", "面粉", ("面粉", "挂面", "面条"), 180, 120, "谷薯", "常温", "密封防潮，避免生虫。", "🌾"),
    ShelfLifeRule("oats", "燕麦", ("燕麦片", "燕麦"), 180, 120, "谷薯", "常温", "密封防潮保存。", "🌾"),
    ShelfLifeRule("bread", "面包", ("面包", "吐司"), 5, 3, "谷薯", "常温", "密封常温保存，长霉请勿食用。", "🍞"),
    ShelfLifeRule("sweet_potato", "红薯", ("红薯", "地瓜", "紫薯"), 14, 10, "谷薯", "常温", "通风阴凉处保存，避免受潮发霉。", "🍠"),
    # 调味品
    ShelfLifeRule("oil", "食用油", ("食用油", "橄榄油", "花生油", "菜籽油", "玉米油", "油"), 180, 90, "调味品", "常温", "避光阴凉处保存，开封后 3 个月内用完为佳。", "🫒"),
    ShelfLifeRule("salt", "盐", ("盐",), 720, 600, "调味品", "常温", "密封防潮保存。", "🧂"),
    ShelfLifeRule("soy_sauce", "酱油", ("生抽", "老抽", "酱油"), 180, 90, "调味品", "常温", "开封后盖紧，阴凉处存放。", "🧴"),
    ShelfLifeRule("vinegar", "醋", ("陈醋", "香醋", "米醋", "醋"), 365, 300, "调味品", "常温", "密封避光保存。", "🧴"),
    ShelfLifeRule("sugar", "糖", ("白糖", "红糖", "冰糖", "糖"), 365, 300, "调味品", "常温", "密封防潮保存。", "🍬"),
)

DEFAULT_RULE = ShelfLifeRule(
    "other", "其他食材", (), 7, 4, "其他", "冷藏",
    "暂无该食材的保鲜数据，按默认 7 天估算，请以实际状态为准。", "🥫",
)

CATEGORY_EMOJI = {
    "蔬菜": "🥬", "水果": "🍎", "谷薯": "🌾", "肉禽鱼蛋": "🍗",
    "奶类": "🥛", "大豆坚果": "🫘", "调味品": "🧂", "其他": "🥫",
}

STATUS_NAMES = {
    "expired": "已过期",
    "urgent": "尽快吃",
    "soon": "临期",
    "fresh": "新鲜",
    "unknown": "待补充",
}

# 每个状态在「冰箱新鲜度」里的权重
FRESH_WEIGHTS = {"fresh": 100, "soon": 80, "urgent": 55, "expired": 0, "unknown": 65}


def today_local() -> date:
    """返回本地自然日（拆成独立函数方便测试替换）。"""
    return datetime.now().date()


def _as_date(value: Any) -> date | None:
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
    except ValueError:
        try:
            return datetime.fromisoformat(text.replace("Z", "+00:00")).date()
        except ValueError:
            return None


def find_rule(name: str | None) -> ShelfLifeRule:
    """按最长关键词优先，在本地保鲜知识库中查找规则。"""
    text = (name or "").strip().lower()
    best: ShelfLifeRule | None = None
    best_len = 0
    if text:
        for rule in RULES:
            for kw in rule.keywords:
                k = kw.lower()
                if k and k in text and len(k) > best_len:
                    best, best_len = rule, len(k)
    return best or DEFAULT_RULE


def suggest(name: str) -> dict[str, Any]:
    """根据食材名给出默认分类、储存方式与保质期建议。"""
    rule = find_rule(name)
    return {
        "matched": rule.key != "other",
        "ruleKey": rule.key,
        "label": rule.label,
        "name": rule.keywords[0] if rule.keywords else (name or ""),
        "days": rule.days,
        "bestDays": rule.best_days,
        "category": rule.category,
        "storage": rule.storage,
        "tip": rule.tip,
        "emoji": rule.emoji if rule.key != "other" else CATEGORY_EMOJI.get("其他", "🥫"),
    }


def emoji_for(name: str | None) -> str:
    rule = find_rule(name)
    if rule.key == "other":
        return "🥫"
    return rule.emoji


def all_suggestions() -> list[dict[str, Any]]:
    """供前端自动填充使用的知识库摘要。"""
    out: list[dict[str, Any]] = []
    for rule in RULES:
        out.append({
            "name": rule.keywords[0],
            "keywords": list(rule.keywords),
            "days": rule.days,
            "bestDays": rule.best_days,
            "category": rule.category,
            "storage": rule.storage,
            "tip": rule.tip,
        })
    return out


def food_emoji(name: str | None, category: str | None = None) -> str:
    rule = find_rule(name)
    if rule.key != "other":
        return rule.emoji
    return CATEGORY_EMOJI.get(category or "其他", "🥫")


def _fmt_cn_date(d: date) -> str:
    return f"{d.month}月{d.day}日"


# ---------------------------------------------------------------------------
# 鲜度评估
# ---------------------------------------------------------------------------
def evaluate(item: dict[str, Any], today: date | None = None) -> dict[str, Any]:
    """评估单条食材的鲜度。

    入参兼容 camelCase（API / 模板）与 snake_case（数据库行）。
    输出在原 dict 的副本上补充：
      status / statusName / statusLabel / daysLeft / totalDays / freshnessPercent /
      recommendedEatBy / safeUntil / advice / isExpiringSoon / emoji
    """
    today = _as_date(today) or today_local()
    out = dict(item)
    name = str(item.get("name") or "")
    rule = find_rule(name)

    category = item.get("category") or rule.category
    storage = item.get("storage") or rule.storage
    stored_on = _as_date(item.get("storedOn") or item.get("stored_on"))
    expires_on = _as_date(item.get("expiresOn") or item.get("expires_on"))
    best_before = _as_date(item.get("bestBefore") or item.get("best_before"))
    shelf_days = item.get("shelfLifeDays") or item.get("shelf_life_days")

    out["category"] = category
    out["storage"] = storage
    out["storedOn"] = stored_on.isoformat() if stored_on else None
    out["expiresOn"] = expires_on.isoformat() if expires_on else None
    out["bestBefore"] = (best_before or expires_on).isoformat() if (best_before or expires_on) else None
    out["shelfLifeDays"] = int(shelf_days) if shelf_days else None
    out["emoji"] = item.get("emoji") or food_emoji(name, category)
    out["tip"] = rule.tip if rule.key != "other" else item.get("tip") or rule.tip

    if expires_on is None:
        out.update({
            "daysLeft": None,
            "totalDays": None,
            "freshnessPercent": None,
            "status": "unknown",
            "statusName": STATUS_NAMES["unknown"],
            "statusLabel": "待补充",
            "isExpiringSoon": False,
            "advice": "尚未设置保质期，建议补充入库日期和保质期后查看鲜度。",
            "recommendedEatBy": None,
            "safeUntil": None,
            "urgency": 0,
        })
        return out

    days_left = (expires_on - today).days
    if days_left < 0:
        status = "expired"
        status_label = f"已过期 {abs(days_left)} 天"
        advice = "已超过安全食用期限，请勿食用，尽快清理并检查同区域食材。"
    elif days_left <= 1:
        status = "urgent"
        status_label = "今天到期" if days_left == 0 else "明天到期"
        advice = "今天到期，建议今天吃掉并彻底加热。" if days_left == 0 else "明天到期，请优先安排到今天的菜单。"
    elif days_left <= 3:
        status = "soon"
        status_label = f"还剩 {days_left} 天"
        advice = f"还剩 {days_left} 天，建议 {_fmt_cn_date(best_before or expires_on)} 前吃完。"
    else:
        status = "fresh"
        status_label = f"还剩 {days_left} 天"
        advice = f"状态新鲜，约 {days_left} 天后到期；继续按「{storage}」要求保存。"

    total_days = None
    progress = None
    if stored_on is not None:
        total_days = max(1, (expires_on - stored_on).days)
        progress = round(max(0.0, min(100.0, days_left / total_days * 100)), 1)
    elif shelf_days:
        total_days = int(shelf_days)
        progress = round(max(0.0, min(100.0, days_left / total_days * 100)), 1)

    best_passed = bool(best_before and today > best_before and days_left >= 0)
    if best_passed and status in ("fresh", "soon"):
        advice = (
            f"已过最佳赏味期（{_fmt_cn_date(best_before)}），但仍在安全期限内，"
            f"最晚 {_fmt_cn_date(expires_on)} 前可食，建议尽快吃掉。"
        )

    urgency = {"expired": 0, "urgent": 1, "soon": 2, "fresh": 3, "unknown": 4}[status]

    out.update({
        "daysLeft": days_left,
        "totalDays": total_days,
        "freshnessPercent": progress,
        "status": status,
        "statusName": STATUS_NAMES[status],
        "statusLabel": status_label,
        "isExpiringSoon": status in ("urgent", "soon"),
        "advice": advice,
        "recommendedEatBy": (best_before or expires_on).isoformat(),
        "safeUntil": expires_on.isoformat(),
        "bestBeforePassed": best_passed,
        "urgency": urgency,
    })
    return out


def eat_priority_key(item: dict[str, Any]) -> tuple:
    """今日先吃榜的排序键：越快到期的越靠前；同一天到期则数量多的优先。"""
    days_left = item.get("daysLeft")
    return (
        1 if days_left is None else 0,
        days_left if days_left is not None else 99999,
        -(float(item.get("quantity") or 0)),
        str(item.get("name") or ""),
    )


def freshness_report(items: Iterable[dict[str, Any]], today: date | None = None) -> dict[str, Any]:
    """对整个冰箱做一次鲜度扫描，生成统计、清理警报与今日先吃榜。"""
    today = _as_date(today) or today_local()
    enriched = [evaluate(it, today) for it in items]
    enriched = [it for it in enriched if float(it.get("quantity") or 0) > 0]

    by_status: dict[str, list[dict[str, Any]]] = {
        "expired": [], "urgent": [], "soon": [], "fresh": [], "unknown": [],
    }
    for it in enriched:
        by_status[it["status"]].append(it)

    for group in by_status.values():
        group.sort(key=eat_priority_key)

    counts = {k: len(v) for k, v in by_status.items()}
    counts["total"] = len(enriched)
    counts["expiring"] = counts["urgent"] + counts["soon"]
    counts["alerts"] = counts["expired"] + counts["expiring"]

    eat_first = sorted(
        by_status["urgent"] + by_status["soon"] + by_status["fresh"] + by_status["unknown"],
        key=eat_priority_key,
    )
    discard = sorted(by_status["expired"], key=lambda it: (it.get("daysLeft") or 0))
    alerts = sorted(
        by_status["expired"] + by_status["urgent"] + by_status["soon"],
        key=eat_priority_key,
    )

    if enriched:
        fresh_score = round(
            sum(FRESH_WEIGHTS[it["status"]] for it in enriched) / len(enriched)
        )
    else:
        fresh_score = 100

    if not enriched:
        headline = "冰箱还是空的，先录入第一份食材吧。"
        summary = headline
    else:
        parts = [f"共 {counts['total']} 种食材"]
        if counts["expired"]:
            parts.append(f"{counts['expired']} 种已过期")
        if counts["expiring"]:
            parts.append(f"{counts['expiring']} 种请优先吃")
        if not counts["expired"] and not counts["expiring"]:
            parts.append("全部状态良好")
        if counts["unknown"]:
            parts.append(f"{counts['unknown']} 种待补充保质期")
        headline = "，".join(parts) + "。"
        if counts["expired"]:
            summary = headline + " 先清理过期食材，再按「今日先吃榜」安排菜单。"
        elif counts["expiring"]:
            summary = headline + " 跟着今日先吃榜，把临期食材变成今晚的一桌好菜。"
        else:
            summary = headline + " 冰箱状态很好，可以放心安排新菜谱。"

    return {
        "today": today.isoformat(),
        "items": enriched,
        "byStatus": by_status,
        "counts": counts,
        "eatFirst": eat_first,
        "discard": discard,
        "alerts": alerts,
        "freshScore": fresh_score,
        "headline": headline,
        "summary": summary,
    }


def safe_eat_order(items: Iterable[dict[str, Any]], today: date | None = None) -> list[dict[str, Any]]:
    """返回可食用食材的建议食用顺序（已过期食材不会出现在列表中）。"""
    report = freshness_report(items, today)
    return report["eatFirst"]
