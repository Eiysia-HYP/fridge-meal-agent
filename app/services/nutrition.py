"""营养健康师：按《中国居民膳食指南（2022）》一般人群每日推荐量，
对冰箱库存的「膳食结构」做确定性评估并给出可执行的补充建议。

注意：
- 这里评估的是「库存能提供的食材结构」，不是用户的实际摄入量；
- 份量换算为常见家庭估算值，仅用于给出方向性的健康提示，不构成医疗建议。
"""
from __future__ import annotations

from typing import Any, Iterable

from . import shelf_life

# 主要食物类别与每日推荐量（g，一般轻体力活动成年人）
GROUPS: tuple[dict[str, Any], ...] = (
    {
        "key": "veg", "label": "蔬菜", "emoji": "🥬", "min": 300, "max": 500,
        "weight": 25, "category": "蔬菜",
        "examples": "菠菜、油菜、西兰花、番茄等，深色蔬菜最好占一半",
        "guide": "每天 300–500g，深色蔬菜占一半",
    },
    {
        "key": "fruit", "label": "水果", "emoji": "🍎", "min": 200, "max": 350,
        "weight": 15, "category": "水果",
        "examples": "苹果、橙子、香蕉、蓝莓等",
        "guide": "每天 200–350g，果汁不能代替鲜果",
    },
    {
        "key": "grain", "label": "谷薯类", "emoji": "🌾", "min": 200, "max": 400,
        "weight": 15, "category": "谷薯",
        "examples": "大米、燕麦、全麦面包、红薯等，注意粗细搭配",
        "guide": "谷类 200–300g + 薯类 50–100g",
    },
    {
        "key": "protein", "label": "肉禽鱼蛋", "emoji": "🍗", "min": 120, "max": 200,
        "weight": 20, "category": "肉禽鱼蛋",
        "examples": "鸡蛋、鸡胸肉、鱼虾、瘦肉等，优先选择鱼和禽",
        "guide": "每天 120–200g，每周至少 2 次水产品",
    },
    {
        "key": "dairy", "label": "奶类", "emoji": "🥛", "min": 300, "max": 500,
        "weight": 15, "category": "奶类",
        "examples": "牛奶、酸奶、奶酪等",
        "guide": "相当于每天 300–500ml 液态奶",
    },
    {
        "key": "soy", "label": "大豆坚果", "emoji": "🫘", "min": 25, "max": 35,
        "weight": 10, "category": "大豆坚果",
        "examples": "豆腐、豆干、豆浆、坚果等",
        "guide": "大豆 15–25g + 坚果 10g 左右",
    },
)

_GROUP_BY_CATEGORY = {g["category"]: g for g in GROUPS}
_WEIGHT_BY_KEY = {g["key"]: g["weight"] for g in GROUPS}

# 常见食材「每个/每份」的大致克重（估算值）
_PIECE_GRAMS: tuple[tuple[str, float], ...] = (
    ("鹌鹑蛋", 10), ("鸡蛋", 50), ("鸭蛋", 70), ("鹅蛋", 150),
    ("草莓", 15), ("蓝莓", 2), ("葡萄", 8), ("樱桃", 8),
    ("西瓜", 300), ("柚子", 800), ("菠萝", 1000), ("哈密瓜", 1000),
    ("苹果", 200), ("梨", 200), ("橙子", 200), ("橘子", 100), ("柑橘", 120),
    ("香蕉", 120), ("桃子", 150), ("猕猴桃", 80), ("柠檬", 80), ("芒果", 200),
    ("西红柿", 150), ("番茄", 150), ("土豆", 150), ("胡萝卜", 120),
    ("黄瓜", 200), ("茄子", 250), ("青椒", 80), ("彩椒", 150), ("洋葱", 150),
    ("玉米", 200), ("西兰花", 300), ("花菜", 400), ("南瓜", 500),
    ("小葱", 10), ("香葱", 10), ("葱", 30), ("香菜", 15), ("姜", 15),
    ("大蒜", 4), ("小米椒", 2), ("辣椒", 5),
    ("鸡翅", 40), ("鸡腿", 120), ("鸡胸肉", 200), ("虾", 12), ("虾仁", 8),
    ("鲈鱼", 500), ("鱼", 500), ("排骨", 30), ("五花肉", 500), ("牛排", 200),
    ("豆腐", 300), ("面包", 60), ("吐司", 40), ("馒头", 100), ("饺子", 20),
)

_UNIT_GRAMS = {
    "克": 1, "g": 1, "千克": 1000, "kg": 1000, "公斤": 1000, "斤": 500, "两": 50,
    "毫升": 1, "ml": 1, "升": 1000, "l": 1000,
}

_UNIT_DEFAULT = {
    "个": 100, "只": 80, "颗": 80, "粒": 5, "根": 150, "条": 300, "棵": 300,
    "把": 250, "瓣": 5, "片": 10, "块": 150, "盒": 250, "袋": 250, "包": 200,
    "瓶": 500, "罐": 330, "桶": 500, "杯": 150, "碗": 200, "份": 150, "盘": 250,
    "串": 50, "张": 20, "卷": 100,
}

_UNIT_NAMED: tuple[tuple[str, tuple[str, ...], float], ...] = (
    # (单位, 食材关键词, 克重)
    ("盒", ("牛奶", "酸奶", "豆奶", "豆浆"), 250),
    ("盒", ("豆腐",), 300),
    ("盒", ("蓝莓",), 125),
    ("盒", ("草莓",), 250),
    ("瓶", ("牛奶", "酸奶", "豆奶"), 250),
    ("瓶", ("食用油", "橄榄油", "花生油", "菜籽油", "玉米油", "油"), 500),
    ("瓶", ("生抽", "老抽", "酱油", "醋", "料酒"), 500),
    ("袋", ("牛奶", "酸奶"), 250),
    ("袋", ("盐",), 400),
    ("袋", ("糖",), 400),
    ("袋", ("面粉",), 1000),
    ("袋", ("大米", "米"), 5000),
    ("袋", ("挂面", "面条"), 500),
    ("把", ("青菜", "菠菜", "生菜", "油麦菜", "空心菜", "韭菜", "小白菜", "娃娃菜", "菜心", "油菜"), 250),
    ("把", ("小葱", "香葱", "葱"), 50),
    ("把", ("香菜",), 30),
    ("把", ("金针菇",), 100),
    ("棵", ("西兰花", "花菜", "花椰菜"), 350),
    ("棵", ("白菜", "卷心菜", "包菜"), 1000),
    ("棵", ("生菜", "油麦菜", "小白菜"), 300),
    ("杯", ("酸奶",), 100),
    ("杯", ("牛奶",), 250),
    ("杯", ("燕麦", "燕麦片"), 40),
    ("杯", ("大米", "米"), 150),
    ("碗", ("米饭", "大米", "米"), 150),
    ("碗", ("粥", "燕麦"), 250),
    ("盒", ("鸡蛋",), 50),
    ("袋", ("鸡蛋",), 50),
)


def _contains_any(name: str, keywords: Iterable[str]) -> bool:
    return any(k and k in name for k in keywords)


def estimate_grams(name: str, quantity: float, unit: str | None = None) -> float:
    """把「数量 + 单位」估算为克数（常见家庭份量近似）。"""
    name = (name or "").strip()
    unit = (unit or "").strip().lower()

    # 1) 重量 / 体积单位直接换算
    if unit in _UNIT_GRAMS:
        return round(float(quantity) * _UNIT_GRAMS[unit], 1)

    # 2) 特定食材的特定单位
    for u, kws, grams in _UNIT_NAMED:
        if unit == u and _contains_any(name, kws):
            return round(float(quantity) * grams, 1)

    # 3) 计数单位：按食材匹配「每个约多少克」
    for kw, grams in _PIECE_GRAMS:
        if kw in name:
            if unit in ("克", "g"):
                return round(float(quantity), 1)
            return round(float(quantity) * grams, 1)

    # 4) 通用单位默认值
    if unit in _UNIT_DEFAULT:
        return round(float(quantity) * _UNIT_DEFAULT[unit], 1)

    # 5) 未知单位：按「份」估算
    return round(float(quantity) * 100, 1)


def group_for(item: dict[str, Any]) -> dict[str, Any] | None:
    """返回食材所属的膳食宝塔分组（没有归入六类的返回 None）。"""
    category = item.get("category") or shelf_life.find_rule(item.get("name")).category
    return _GROUP_BY_CATEGORY.get(category)


def _group_status(grams: float, minimum: float) -> str:
    if grams <= 0:
        return "未录入"
    if grams >= minimum:
        return "充足"
    if grams >= minimum * 0.5:
        return "略少"
    return "不足"


def analyze_inventory(items: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """对库存做一次膳食结构评估，返回 0–100 的均衡分与可执行建议。"""
    buckets: dict[str, list[dict[str, Any]]] = {g["key"]: [] for g in GROUPS}
    others: list[str] = []

    for item in items:
        name = str(item.get("name") or "").strip()
        if not name or float(item.get("quantity") or 0) <= 0:
            continue
        group = group_for(item)
        if group is None:
            if name not in others:
                others.append(name)
            continue
        grams = estimate_grams(name, float(item.get("quantity") or 0), item.get("unit"))
        buckets[group["key"]].append({"name": name, "grams": grams})

    groups_out: list[dict[str, Any]] = []
    contribution = 0.0

    for group in GROUPS:
        entries = buckets[group["key"]]
        grams = round(sum(e["grams"] for e in entries), 1)
        status = _group_status(grams, group["min"])
        percent = int(min(100, round(grams / group["min"] * 100))) if grams > 0 else 0
        points = round(min(grams / group["min"], 1.0) * group["weight"], 1)
        contribution += points

        if status == "未录入":
            advice = f"还没有{group['label']}，建议补一点：{group['examples']}。"
        elif status == "充足":
            advice = f"{group['label']}存量约 {grams:.0f}g，已达到每日推荐量（{group['min']}–{group['max']}g）。"
        else:
            gap = max(0.0, group["min"] - grams)
            advice = (
                f"{group['label']}存量约 {grams:.0f}g，距每日推荐下限还差约 {gap:.0f}g，"
                f"可以补充：{group['examples']}。"
            )

        groups_out.append({
            "key": group["key"],
            "label": group["label"],
            "emoji": group["emoji"],
            "grams": grams,
            "recommendedMin": group["min"],
            "recommendedMax": group["max"],
            "weight": group["weight"],
            "percent": percent,
            "score": points,
            "status": status,
            "advice": advice,
            "guide": group["guide"],
            "items": [e["name"] for e in entries],
        })

    score = int(round(min(100.0, contribution)))
    if score >= 85:
        level = "非常均衡"
        level_emoji = "💚"
    elif score >= 70:
        level = "比较均衡"
        level_emoji = "🌿"
    elif score >= 50:
        level = "还有提升空间"
        level_emoji = "🌱"
    else:
        level = "需要补充"
        level_emoji = "🧺"

    # 先给出分差最大的短板建议，再给出通用提醒
    tips: list[str] = []
    deficits = [g for g in groups_out if g["grams"] < g["recommendedMin"]]
    deficits.sort(key=lambda g: g["weight"] - g["score"], reverse=True)
    for g in deficits[:4]:
        tips.append(g["advice"])
    if not deficits:
        tips.append("六大类食材都有不错的存量，继续保持多样化搭配。")
    tips.append("烹调提醒：每天食盐不超过 5g，烹调油 25–30g，多用蒸、煮、凉拌，少油炸。")
    tips.append("食不过量、吃动平衡：每天饮水 1500–1700ml，每周至少 5 天中等强度运动。")

    if score >= 85:
        summary = f"膳食均衡分 {score} 分（{level}），冰箱里的食物结构很棒。"
    elif score >= 50:
        summary = f"膳食均衡分 {score} 分（{level}），补齐下面几类会更均衡。"
    else:
        summary = f"膳食均衡分 {score} 分（{level}），冰箱里的食物结构还比较单一。"

    return {
        "score": score,
        "level": level,
        "levelEmoji": level_emoji,
        "groups": groups_out,
        "tips": tips,
        "summary": summary,
        "disclaimer": (
            "按当前库存估算，不代表实际摄入量；份量换算为常见家庭估算值。"
            "参考《中国居民膳食指南（2022）》一般人群建议，特殊人群请遵医嘱。"
        ),
        "otherItems": others,
    }
