"""本地中文菜谱库 + 菜谱匹配/排序/清库存晚餐规划。

Alpha 阶段主要依赖 TheMealDB（英文菜谱、西式食材多、网络不稳定）。
Beta 新增本地中文家常菜谱库：与冰箱里的中文食材名称天然对齐，
再把「鲜度」纳入排序——优先推荐能用掉临期食材的菜。
"""
from __future__ import annotations

import re
from datetime import date
from typing import Any, Iterable

from . import shelf_life

SLOT_NAMES: tuple[str, ...] = ("主菜", "配菜", "主食或汤")


def _ing(name: str, measure: str, essential: bool = True) -> dict[str, Any]:
    return {"name": name, "measure": measure, "essential": essential}


# ---------------------------------------------------------------------------
# 本地中文菜谱库：27 道家常菜，覆盖主菜 / 配菜 / 主食或汤
# ---------------------------------------------------------------------------
RECIPES: tuple[dict[str, Any], ...] = (
    {
        "id": "fanqie-chaodan", "name": "西红柿炒鸡蛋", "role": "主菜",
        "category": "家常菜", "area": "中国", "time": "10 分钟", "difficulty": "简单",
        "tags": ["快手", "下饭", "高蛋白"],
        "ingredients": [
            _ing("西红柿", "2 个"), _ing("鸡蛋", "3 个"), _ing("大蒜", "1 瓣", False),
            _ing("食用油", "15 毫升", False), _ing("盐", "2 克", False),
        ],
        "instructions": "1. 西红柿洗净切块，鸡蛋打散加少许盐。\n2. 热锅倒油，把蛋液炒至凝固后盛出。\n3. 锅中留底油，下蒜末和西红柿翻炒出汁。\n4. 倒回鸡蛋，加盐翻炒均匀即可出锅。",
    },
    {
        "id": "suanrong-qingcai", "name": "蒜蓉炒青菜", "role": "配菜",
        "category": "家常菜", "area": "中国", "time": "8 分钟", "difficulty": "简单",
        "tags": ["快手", "清淡", "低脂"],
        "ingredients": [
            _ing("青菜", "1 把"), _ing("大蒜", "3 瓣"),
            _ing("食用油", "10 毫升", False), _ing("盐", "2 克", False),
        ],
        "instructions": "1. 青菜择洗干净，沥干水分；大蒜切末。\n2. 热锅下油，爆香蒜末。\n3. 大火下青菜快速翻炒至断生。\n4. 加盐调味，翻匀即可出锅。",
    },
    {
        "id": "bocai-danhua-tang", "name": "菠菜蛋花汤", "role": "主食或汤",
        "category": "汤羹", "area": "中国", "time": "10 分钟", "difficulty": "简单",
        "tags": ["清淡", "快手", "暖胃"],
        "ingredients": [
            _ing("菠菜", "1 把"), _ing("鸡蛋", "2 个"),
            _ing("盐", "2 克", False), _ing("香油", "几滴", False),
        ],
        "instructions": "1. 菠菜洗净焯水后切段，鸡蛋打散。\n2. 锅中烧开水，下菠菜煮 1 分钟。\n3. 淋入蛋液，形成蛋花。\n4. 加盐和几滴香油调味即可。",
    },
    {
        "id": "suanla-tudousi", "name": "酸辣土豆丝", "role": "配菜",
        "category": "家常菜", "area": "中国", "time": "15 分钟", "difficulty": "简单",
        "tags": ["家常", "下饭"],
        "ingredients": [
            _ing("土豆", "2 个"), _ing("大蒜", "2 瓣"),
            _ing("干辣椒", "2 个", False), _ing("食用油", "15 毫升", False),
            _ing("盐", "2 克", False), _ing("醋", "1 勺", False),
        ],
        "instructions": "1. 土豆切细丝，用清水冲去多余淀粉。\n2. 热锅下油，爆香蒜末和干辣椒。\n3. 下土豆丝大火快炒，沿锅边淋醋。\n4. 加盐炒匀，土豆丝断生即可。",
    },
    {
        "id": "tudou-ji-xiong-dun", "name": "土豆胡萝卜炖鸡胸肉", "role": "主菜",
        "category": "炖菜", "area": "中国", "time": "35 分钟", "difficulty": "中等",
        "tags": ["炖菜", "高蛋白", "暖胃"],
        "ingredients": [
            _ing("鸡胸肉", "300 克"), _ing("土豆", "2 个"), _ing("胡萝卜", "1 根"),
            _ing("大蒜", "2 瓣"), _ing("食用油", "10 毫升", False), _ing("盐", "3 克", False),
        ],
        "instructions": "1. 鸡胸肉切块，土豆、胡萝卜切滚刀块。\n2. 锅中放油，把鸡胸肉煎至表面微黄。\n3. 加蒜末、土豆、胡萝卜翻炒，倒入没过食材的清水。\n4. 大火烧开转小火炖 20 分钟，加盐收汁即可。",
    },
    {
        "id": "xiangjian-jixiongrou", "name": "香煎鸡胸肉", "role": "主菜",
        "category": "家常菜", "area": "中国", "time": "15 分钟", "difficulty": "简单",
        "tags": ["高蛋白", "低脂", "快手", "减脂"],
        "ingredients": [
            _ing("鸡胸肉", "300 克"), _ing("食用油", "10 毫升", False),
            _ing("盐", "2 克", False), _ing("黑胡椒", "少许", False),
        ],
        "instructions": "1. 鸡胸肉从中间片开，用盐和黑胡椒腌制 10 分钟。\n2. 平底锅刷一层薄油，中火放入鸡胸肉。\n3. 每面煎 3–4 分钟至金黄熟透。\n4. 出锅静置 2 分钟后切片装盘。",
    },
    {
        "id": "huanggua-chaodan", "name": "黄瓜炒鸡蛋", "role": "配菜",
        "category": "家常菜", "area": "中国", "time": "10 分钟", "difficulty": "简单",
        "tags": ["快手", "清淡"],
        "ingredients": [
            _ing("黄瓜", "1 根"), _ing("鸡蛋", "2 个"), _ing("大蒜", "1 瓣", False),
            _ing("食用油", "10 毫升", False), _ing("盐", "2 克", False),
        ],
        "instructions": "1. 黄瓜切片，鸡蛋打散。\n2. 热锅下油，炒散鸡蛋后盛出。\n3. 原锅下蒜末和黄瓜片翻炒 1 分钟。\n4. 倒回鸡蛋，加盐炒匀即可。",
    },
    {
        "id": "jigeng", "name": "鸡蛋羹", "role": "配菜",
        "category": "蒸菜", "area": "中国", "time": "15 分钟", "difficulty": "简单",
        "tags": ["清淡", "高蛋白", "养胃"],
        "ingredients": [
            _ing("鸡蛋", "2 个"), _ing("温水", "1 碗", False),
            _ing("盐", "1 克", False), _ing("香油", "几滴", False),
        ],
        "instructions": "1. 鸡蛋打散，加 1.5 倍温水和少许盐搅匀。\n2. 用筛网过滤蛋液，撇去浮沫。\n3. 上锅蒸 10 分钟，关火焖 2 分钟。\n4. 淋几滴香油即可。",
    },
    {
        "id": "niunai-yanmai-zhou", "name": "牛奶燕麦粥", "role": "主食或汤",
        "category": "早餐", "area": "中国", "time": "10 分钟", "difficulty": "简单",
        "tags": ["早餐", "养胃", "快手"],
        "ingredients": [
            _ing("牛奶", "250 毫升"), _ing("燕麦", "40 克"), _ing("香蕉", "1 根", False),
        ],
        "instructions": "1. 牛奶倒入锅中，小火加热至微沸。\n2. 加入燕麦片，搅拌煮 3–5 分钟至粘稠。\n3. 香蕉切片铺在表面即可。",
    },
    {
        "id": "xiangjiao-niunai-xi", "name": "香蕉牛奶昔", "role": "主食或汤",
        "category": "饮品", "area": "中国", "time": "5 分钟", "difficulty": "简单",
        "tags": ["早餐", "快手", "甜品"],
        "ingredients": [_ing("香蕉", "1 根"), _ing("牛奶", "250 毫升")],
        "instructions": "1. 香蕉去皮切段。\n2. 香蕉和牛奶放入搅拌机。\n3. 搅打顺滑即可享用。",
    },
    {
        "id": "suannai-shuiguo-bei", "name": "酸奶水果杯", "role": "配菜",
        "category": "甜品", "area": "中国", "time": "5 分钟", "difficulty": "简单",
        "tags": ["早餐", "低脂", "快手", "甜品"],
        "ingredients": [
            _ing("酸奶", "1 杯"), _ing("苹果", "1 个"), _ing("香蕉", "1 根", False),
            _ing("燕麦", "20 克", False),
        ],
        "instructions": "1. 苹果洗净切丁，香蕉切片。\n2. 杯底铺一层酸奶，放入水果丁。\n3. 再淋上酸奶，撒燕麦片即可。",
    },
    {
        "id": "liangban-huanggua", "name": "凉拌黄瓜", "role": "配菜",
        "category": "凉菜", "area": "中国", "time": "10 分钟", "difficulty": "简单",
        "tags": ["清爽", "低脂", "快手"],
        "ingredients": [
            _ing("黄瓜", "1 根"), _ing("大蒜", "2 瓣"),
            _ing("生抽", "1 勺", False), _ing("醋", "1 勺", False), _ing("香油", "几滴", False),
        ],
        "instructions": "1. 黄瓜拍碎切段，大蒜切末。\n2. 加入蒜末、生抽、醋和香油。\n3. 拌匀后静置 5 分钟更入味。",
    },
    {
        "id": "huluobo-chaodan", "name": "胡萝卜炒鸡蛋", "role": "配菜",
        "category": "家常菜", "area": "中国", "time": "12 分钟", "difficulty": "简单",
        "tags": ["家常", "高蛋白"],
        "ingredients": [
            _ing("胡萝卜", "1 根"), _ing("鸡蛋", "2 个"),
            _ing("食用油", "10 毫升", False), _ing("盐", "2 克", False),
        ],
        "instructions": "1. 胡萝卜擦丝，鸡蛋打散。\n2. 热锅下油炒散鸡蛋，盛出备用。\n3. 原锅下胡萝卜丝炒软。\n4. 倒回鸡蛋，加盐炒匀即可。",
    },
    {
        "id": "xianggu-chao-qingcai", "name": "香菇炒青菜", "role": "配菜",
        "category": "家常菜", "area": "中国", "time": "12 分钟", "difficulty": "简单",
        "tags": ["家常", "低脂", "清淡"],
        "ingredients": [
            _ing("青菜", "1 把"), _ing("香菇", "3 朵"), _ing("大蒜", "2 瓣"),
            _ing("食用油", "10 毫升", False), _ing("盐", "2 克", False),
        ],
        "instructions": "1. 香菇切片，青菜洗净沥干。\n2. 热锅下油，爆香蒜末，下香菇炒软。\n3. 加入青菜大火翻炒至断生。\n4. 加盐调味即可。",
    },
    {
        "id": "fanqie-doufu-tang", "name": "番茄豆腐汤", "role": "主食或汤",
        "category": "汤羹", "area": "中国", "time": "15 分钟", "difficulty": "简单",
        "tags": ["清淡", "暖胃", "低脂"],
        "ingredients": [
            _ing("西红柿", "1 个"), _ing("豆腐", "1 盒"),
            _ing("食用油", "少许", False), _ing("盐", "2 克", False), _ing("葱花", "少许", False),
        ],
        "instructions": "1. 西红柿切块，豆腐切小块。\n2. 锅中少油，翻炒西红柿至出汁。\n3. 加入清水烧开，下豆腐煮 5 分钟。\n4. 加盐调味，撒葱花出锅。",
    },
    {
        "id": "jiachang-shaodoufu", "name": "家常烧豆腐", "role": "主菜",
        "category": "家常菜", "area": "中国", "time": "20 分钟", "difficulty": "中等",
        "tags": ["家常", "下饭", "高蛋白"],
        "ingredients": [
            _ing("豆腐", "1 盒"), _ing("青椒", "1 个"), _ing("大蒜", "2 瓣"),
            _ing("食用油", "15 毫升", False), _ing("生抽", "1 勺", False),
        ],
        "instructions": "1. 豆腐切块，青椒切丝，大蒜切末。\n2. 平底锅放油，把豆腐煎至两面金黄。\n3. 加入蒜末、青椒丝和生抽。\n4. 加少许清水焖 3 分钟即可。",
    },
    {
        "id": "xilanhua-chao-jixiongrou", "name": "西兰花炒鸡胸肉", "role": "主菜",
        "category": "家常菜", "area": "中国", "time": "20 分钟", "difficulty": "中等",
        "tags": ["高蛋白", "低脂", "减脂"],
        "ingredients": [
            _ing("西兰花", "1 颗"), _ing("鸡胸肉", "200 克"), _ing("大蒜", "2 瓣"),
            _ing("食用油", "10 毫升", False), _ing("盐", "2 克", False),
        ],
        "instructions": "1. 西兰花掰小朵焯水，鸡胸肉切片腌制。\n2. 热锅下油，把鸡胸肉炒至变色。\n3. 加蒜末和西兰花翻炒 2 分钟。\n4. 加盐调味，翻匀出锅。",
    },
    {
        "id": "qingchao-xilanhua", "name": "清炒西兰花", "role": "配菜",
        "category": "家常菜", "area": "中国", "time": "10 分钟", "difficulty": "简单",
        "tags": ["清淡", "低脂", "快手"],
        "ingredients": [
            _ing("西兰花", "1 颗"), _ing("大蒜", "2 瓣"),
            _ing("食用油", "10 毫升", False), _ing("盐", "2 克", False),
        ],
        "instructions": "1. 西兰花掰小朵，用淡盐水浸泡后焯水。\n2. 热锅下油，爆香蒜末。\n3. 下西兰花大火快炒 1 分钟。\n4. 加盐调味即可出锅。",
    },
    {
        "id": "qingzheng-luyu", "name": "清蒸鲈鱼", "role": "主菜",
        "category": "蒸菜", "area": "中国", "time": "25 分钟", "difficulty": "中等",
        "tags": ["高蛋白", "清淡", "宴客"],
        "ingredients": [
            _ing("鲈鱼", "1 条"), _ing("姜", "3 片"), _ing("葱", "1 根"),
            _ing("生抽", "1 勺", False), _ing("食用油", "1 勺", False),
        ],
        "instructions": "1. 鲈鱼处理干净，两面划刀，铺上姜片。\n2. 水开后上锅蒸 8–10 分钟，倒掉盘中汤汁。\n3. 铺上葱丝，淋生抽。\n4. 热油浇在葱丝上激出香味即可。",
    },
    {
        "id": "baizhuo-xia", "name": "白灼虾", "role": "主菜",
        "category": "家常菜", "area": "中国", "time": "12 分钟", "difficulty": "简单",
        "tags": ["高蛋白", "低脂", "快手"],
        "ingredients": [
            _ing("虾", "300 克"), _ing("姜", "2 片"), _ing("葱", "1 根"),
            _ing("生抽", "1 勺", False),
        ],
        "instructions": "1. 虾剪去虾须，挑出虾线，洗净。\n2. 锅中加水、姜片、葱段烧开。\n3. 下虾煮 2–3 分钟至变红卷曲。\n4. 捞出沥干，蘸生抽食用。",
    },
    {
        "id": "suanrong-zheng-qiezi", "name": "蒜蓉蒸茄子", "role": "配菜",
        "category": "蒸菜", "area": "中国", "time": "20 分钟", "difficulty": "简单",
        "tags": ["家常", "下饭"],
        "ingredients": [
            _ing("茄子", "2 根"), _ing("大蒜", "4 瓣"),
            _ing("生抽", "1 勺", False), _ing("食用油", "1 勺", False),
        ],
        "instructions": "1. 茄子洗净切条，上锅蒸 12 分钟。\n2. 大蒜切末，用少许油炒香。\n3. 把蒜蓉铺在茄子上，淋生抽再蒸 2 分钟即可。",
    },
    {
        "id": "fanqie-niunan", "name": "番茄牛腩", "role": "主菜",
        "category": "炖菜", "area": "中国", "time": "70 分钟", "difficulty": "中等",
        "tags": ["炖菜", "暖胃", "高蛋白"],
        "ingredients": [
            _ing("牛腩", "500 克"), _ing("西红柿", "2 个"), _ing("土豆", "1 个"),
            _ing("姜", "3 片"), _ing("食用油", "10 毫升", False), _ing("盐", "3 克", False),
        ],
        "instructions": "1. 牛腩切块冷水下锅焯水，捞出洗净。\n2. 锅中放油，炒香姜片和西红柿至出汁。\n3. 加入牛腩和热水，小火炖 50 分钟。\n4. 加入土豆块再炖 15 分钟，加盐调味即可。",
    },
    {
        "id": "jiucai-chaodan", "name": "韭菜炒鸡蛋", "role": "配菜",
        "category": "家常菜", "area": "中国", "time": "10 分钟", "difficulty": "简单",
        "tags": ["快手", "家常"],
        "ingredients": [
            _ing("韭菜", "1 把"), _ing("鸡蛋", "2 个"),
            _ing("食用油", "10 毫升", False), _ing("盐", "2 克", False),
        ],
        "instructions": "1. 韭菜洗净切段，鸡蛋打散。\n2. 热锅下油，炒散鸡蛋后盛出。\n3. 原锅下韭菜大火快炒 30 秒。\n4. 倒回鸡蛋，加盐炒匀即可。",
    },
    {
        "id": "baizhou", "name": "白粥", "role": "主食或汤",
        "category": "主食", "area": "中国", "time": "30 分钟", "difficulty": "简单",
        "tags": ["养胃", "清淡", "主食"],
        "ingredients": [_ing("大米", "100 克"), _ing("清水", "800 毫升", False)],
        "instructions": "1. 大米淘洗干净，加清水浸泡 10 分钟。\n2. 大火烧开后转小火慢熬 25 分钟。\n3. 期间搅动几次防粘底，煮至米粒开花即可。",
    },
    {
        "id": "congyou-banmian", "name": "葱油拌面", "role": "主食或汤",
        "category": "主食", "area": "中国", "time": "10 分钟", "difficulty": "简单",
        "tags": ["快手", "主食", "下饭"],
        "ingredients": [
            _ing("面条", "1 把"), _ing("小葱", "2 根"),
            _ing("生抽", "1 勺", False), _ing("食用油", "1 勺", False),
        ],
        "instructions": "1. 小葱切段，用小火慢慢炸至焦黄，制成葱油。\n2. 面条煮熟后捞出沥干。\n3. 加葱油、生抽拌匀，撒上葱段即可。",
    },
    {
        "id": "pingguo-yanmai-zhou", "name": "苹果燕麦粥", "role": "主食或汤",
        "category": "早餐", "area": "中国", "time": "15 分钟", "difficulty": "简单",
        "tags": ["早餐", "养胃"],
        "ingredients": [_ing("苹果", "1 个"), _ing("燕麦", "40 克"), _ing("牛奶", "200 毫升")],
        "instructions": "1. 苹果洗净切丁。\n2. 牛奶入锅小火加热，加入燕麦煮 3 分钟。\n3. 加入苹果丁再煮 2 分钟即可。",
    },
    {
        "id": "donggua-paigu-tang", "name": "冬瓜排骨汤", "role": "主食或汤",
        "category": "汤羹", "area": "中国", "time": "50 分钟", "difficulty": "中等",
        "tags": ["炖菜", "暖胃", "清淡"],
        "ingredients": [
            _ing("冬瓜", "300 克"), _ing("排骨", "300 克"), _ing("姜", "2 片"),
            _ing("盐", "3 克", False),
        ],
        "instructions": "1. 排骨冷水下锅焯水后洗净。\n2. 砂锅加清水、排骨和姜片，大火烧开转小火炖 35 分钟。\n3. 加入冬瓜块再煮 10 分钟。\n4. 加盐调味即可。",
    },
)

_ALIAS_MAP = {
    "番茄": "西红柿",
    "马铃薯": "土豆",
    "花菜": "西兰花",
    "菜花": "西兰花",
    "鸡胸": "鸡胸肉",
    "土豆丝": "土豆",
}


def _canon(text: str) -> str:
    s = (text or "").strip().lower().replace(" ", "")
    for alias, canon in _ALIAS_MAP.items():
        if alias in s and canon not in s:
            s = s.replace(alias, canon)
    return s


def recipe_text(recipe: dict[str, Any]) -> str:
    parts = [recipe.get("name") or "", recipe.get("category") or "", recipe.get("area") or ""]
    parts += recipe.get("tags") or []
    parts += [str(i.get("name") or "") for i in recipe.get("ingredients", [])]
    parts += [str(recipe.get("instructions") or "")]
    return _canon(" ".join(parts))


def ingredient_matches(ingredient_name: str, inventory_name: str) -> bool:
    """食材名匹配：支持包含关系与常见别名（番茄=西红柿、马铃薯=土豆等）。"""
    a = _canon(ingredient_name)
    b = _canon(inventory_name)
    if not a or not b:
        return False
    return a == b or a in b or b in a


def _ensure_status(item: dict[str, Any], today: date | None) -> dict[str, Any]:
    if "status" in item and "daysLeft" in item:
        return item
    return shelf_life.evaluate(item, today)


def _status_rank(item: dict[str, Any]) -> int:
    return {"expired": 0, "urgent": 1, "soon": 2, "fresh": 3, "unknown": 4}.get(
        item.get("status") or "unknown", 4
    )


def find_inventory_match(
    ingredient_name: str,
    inventory: list[dict[str, Any]],
    today: date | None = None,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """为菜谱食材在库存里找可用食材。

    返回 (可用食材, 仅匹配到但已过期的食材)。过期食材绝不进入可用列表。
    """
    candidates = []
    for raw in inventory:
        if float(raw.get("quantity") or 0) <= 0:
            continue
        if ingredient_matches(ingredient_name, raw.get("name") or ""):
            candidates.append(_ensure_status(raw, today))
    if not candidates:
        return None, None
    candidates.sort(key=lambda it: (_status_rank(it), 0 if _canon(it.get("name", "")) == _canon(ingredient_name) else 1))
    for item in candidates:
        if item.get("status") != "expired":
            return item, None
    return None, candidates[0]


def match_recipe(
    recipe: dict[str, Any],
    inventory: list[dict[str, Any]],
    today: date | None = None,
) -> dict[str, Any]:
    """计算一道菜与当前库存的匹配情况。"""
    have: list[dict[str, Any]] = []
    missing: list[dict[str, Any]] = []
    optional_missing: list[dict[str, Any]] = []
    uses_expiring: list[str] = []
    excluded_expired: list[str] = []

    essential_total = 0
    essential_matched = 0
    for ing in recipe.get("ingredients", []):
        essential = bool(ing.get("essential", True))
        if essential:
            essential_total += 1
        hit, expired_hit = find_inventory_match(ing.get("name") or "", inventory, today)
        if hit is not None:
            if essential:
                essential_matched += 1
            have.append({
                "name": hit.get("name"),
                "quantity": hit.get("quantity"),
                "unit": hit.get("unit"),
                "daysLeft": hit.get("daysLeft"),
                "status": hit.get("status"),
                "statusLabel": hit.get("statusLabel"),
                "emoji": hit.get("emoji"),
            })
            if hit.get("status") in ("urgent", "soon") and hit["name"] not in uses_expiring:
                uses_expiring.append(hit["name"])
        else:
            entry = {"name": ing.get("name"), "measure": ing.get("measure") or ""}
            if essential:
                missing.append(entry)
            else:
                optional_missing.append(entry)
            if expired_hit is not None and expired_hit.get("name") not in excluded_expired:
                excluded_expired.append(expired_hit.get("name"))

    coverage = round(essential_matched / essential_total * 100) if essential_total else 100
    return {
        "have": have,
        "missing": missing,
        "optionalMissing": optional_missing,
        "usesExpiring": uses_expiring,
        "excludedExpired": excluded_expired,
        "essentialTotal": essential_total,
        "essentialMatched": essential_matched,
        "coverage": coverage,
    }


_PREFERENCE_SYNONYMS = {
    "清淡": ["清淡", "低脂", "少油", "汤", "蒸"],
    "少油": ["低脂", "少油", "清淡", "蒸", "汤"],
    "少盐": ["清淡", "少盐", "低脂"],
    "减脂": ["低脂", "减脂", "高蛋白", "清淡"],
    "低脂": ["低脂", "减脂", "清淡", "高蛋白"],
    "高蛋白": ["高蛋白", "鸡胸肉", "鱼", "虾", "蛋", "豆腐"],
    "快手": ["快手", "10 分钟", "8 分钟", "12 分钟"],
    "下饭": ["下饭"],
    "暖胃": ["暖胃", "炖菜", "汤", "粥", "羹", "蒸"],
    "养胃": ["养胃", "粥", "羹", "清淡"],
    "早餐": ["早餐"],
    "家常": ["家常"],
    "素食": ["素", "青菜", "西兰花", "土豆", "茄子", "豆腐"],
    "甜品": ["甜品", "酸奶", "香蕉"],
}


def preference_bonus(recipe: dict[str, Any], preference: str | None) -> int:
    if not preference:
        return 0
    text = recipe_text(recipe)
    bonus = 0
    terms = [t for t in re.split(r"[\s,，、/]+", preference) if t]
    for term in terms:
        syns = _PREFERENCE_SYNONYMS.get(term, [term])
        if any(s.lower() in text or s in recipe_text(recipe) for s in syns):
            bonus += 6
    return min(bonus, 12)


def _contains_avoid(recipe: dict[str, Any], avoid: list[str]) -> bool:
    text = recipe_text(recipe)
    for term in avoid:
        t = _canon(term)
        if t and t in text:
            return True
    return False


def _matches_keywords(recipe: dict[str, Any], keywords: list[str] | None) -> bool:
    if not keywords:
        return True
    text = recipe_text(recipe)
    return any(_canon(k) in text for k in keywords if str(k).strip())


def rank_recipes(
    inventory: list[dict[str, Any]],
    today: date | None = None,
    avoid: list[str] | None = None,
    preference: str | None = None,
    keywords: list[str] | None = None,
) -> list[dict[str, Any]]:
    """按「临期优先 + 库存覆盖 + 偏好」给菜谱打分并排序。"""
    avoid = [a.strip() for a in (avoid or []) if a and a.strip()]
    ranked: list[dict[str, Any]] = []
    for recipe in RECIPES:
        if _contains_avoid(recipe, avoid):
            continue
        if not _matches_keywords(recipe, keywords):
            continue
        match = match_recipe(recipe, inventory, today)
        score = match["coverage"] * 0.4
        for name in match["usesExpiring"]:
            # 找到对应食材的天数，用于区分 urgent / soon 的权重
            days = next((h.get("daysLeft") for h in match["have"] if h["name"] == name), None)
            if days is not None and days <= 1:
                score += 12
            else:
                score += 8
        pref = preference_bonus(recipe, preference)
        score += pref
        ranked.append({
            "recipe": recipe,
            "match": match,
            "score": round(score, 1),
            "preferenceBonus": pref,
        })

    ranked.sort(key=lambda x: (-x["score"], -x["match"]["coverage"], x["recipe"]["name"]))
    for entry in ranked:
        entry["reason"] = _build_reason(entry, preference)
    return ranked


def _build_reason(entry: dict[str, Any], preference: str | None) -> str:
    recipe = entry["recipe"]
    match = entry["match"]
    parts: list[str] = []
    if match["usesExpiring"]:
        labels = []
        for h in match["have"]:
            if h["name"] in match["usesExpiring"]:
                labels.append(f"{h['name']}（{h.get('statusLabel') or '临期'}）")
        parts.append("优先用掉临期食材：" + "、".join(labels))
    if match["coverage"] >= 100:
        parts.append("现有食材即可覆盖全部主料，不用额外采购")
    elif match["missing"]:
        names = "、".join(m["name"] for m in match["missing"][:3])
        parts.append(f"现有食材覆盖 {match['coverage']}% 主料，还缺 {names}")
    if entry.get("preferenceBonus"):
        parts.append(f"符合「{preference}」偏好")
    if not parts:
        parts.append("家常好做，所需食材容易准备")
    return "；".join(parts) + "。"


def search(keyword: str, limit: int = 24) -> list[dict[str, Any]]:
    """在本地菜谱库中按菜名/食材/标签搜索。"""
    q = _canon(keyword or "")
    if not q:
        return list(RECIPES[:limit])
    hits = []
    for recipe in RECIPES:
        name = _canon(recipe["name"])
        text = recipe_text(recipe)
        if q in name:
            hits.append((0, recipe))
        elif q in text:
            hits.append((1, recipe))
    hits.sort(key=lambda x: (x[0], x[1]["name"]))
    return [r for _, r in hits[:limit]]


_STEP_PREFIX = re.compile(r"^\s*\d+\s*[.、．]\s*")


def _steps_text(recipe: dict[str, Any], limit: int = 6) -> list[str]:
    raw = [s.strip() for s in str(recipe.get("instructions") or "").split("\n") if s.strip()]
    cleaned = [_STEP_PREFIX.sub("", s).strip() or s for s in raw]
    return cleaned[:limit]


# 供模板直接使用的干净步骤（去掉手工编号，由 <ol> 统一编号）
for _recipe in RECIPES:
    _recipe["steps"] = _steps_text(_recipe)


def _slot_payload(slot_name: str, recipe: dict[str, Any], match: dict[str, Any], reason: str) -> dict[str, Any]:
    return {
        "slot": slot_name,
        "recipe": {
            "id": recipe.get("id"),
            "name": recipe.get("name"),
            "category": recipe.get("category"),
            "area": recipe.get("area"),
            "time": recipe.get("time"),
            "difficulty": recipe.get("difficulty"),
            "tags": recipe.get("tags") or [],
            "role": recipe.get("role"),
        },
        "have": match["have"],
        "missing": match["missing"],
        "optionalMissing": match["optionalMissing"],
        "usesExpiring": match["usesExpiring"],
        "excludedExpired": match["excludedExpired"],
        "coverage": match["coverage"],
        "reason": reason,
        "steps": _steps_text(recipe),
    }


def build_shopping_list(slots: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """把各道菜缺少的主料合并为购物清单（按食材去重并记录来源菜名）。"""
    agg: dict[str, dict[str, Any]] = {}
    for slot in slots:
        recipe_name = slot.get("recipe", {}).get("name", "")
        for miss in slot.get("missing", []):
            key = _canon(miss.get("name") or "")
            if not key:
                continue
            if key in agg:
                if recipe_name and recipe_name not in agg[key]["sources"]:
                    agg[key]["sources"].append(recipe_name)
                if not agg[key].get("measure") and miss.get("measure"):
                    agg[key]["measure"] = miss["measure"]
            else:
                agg[key] = {
                    "name": miss.get("name"),
                    "measure": miss.get("measure") or "",
                    "sources": [recipe_name] if recipe_name else [],
                }
    return list(agg.values())


def _build_notes(plan: dict[str, Any], people: int, avoid: list[str]) -> list[str]:
    notes = [f"按 {people} 人份安排，食材用量为家常参考，可按食量调整。"]
    expiring_used: list[str] = []
    excluded: list[str] = []
    for slot in plan.get("slots", []):
        for name in slot.get("usesExpiring", []):
            if name not in expiring_used:
                expiring_used.append(name)
        for name in slot.get("excludedExpired", []):
            if name not in excluded:
                excluded.append(name)
    if expiring_used:
        notes.append("本餐优先用掉临期食材：" + "、".join(expiring_used) + "。")
    if avoid:
        notes.append("已按忌口过滤：" + "、".join(avoid) + "。")
    if excluded:
        notes.append("已排除过期食材：" + "、".join(excluded) + "，它们没有被计入本餐。")
    if not plan.get("shoppingList"):
        notes.append("现有库存可以覆盖本餐主料，购物清单为空。")
    else:
        notes.append(f"还有 {len(plan['shoppingList'])} 种主料需要补买，已交给购物助手。")
    return notes


def rescue_plan(
    inventory: list[dict[str, Any]],
    today: date | None = None,
    people: int = 2,
    avoid: list[str] | None = None,
    preference: str | None = None,
    keywords: list[str] | None = None,
) -> dict[str, Any]:
    """一键清库存晚餐：把鲜度、库存匹配、忌口、偏好组合成三道菜。"""
    avoid = [a.strip() for a in (avoid or []) if a and a.strip()]
    plan: dict[str, Any] = {
        "title": "今晚的清库存菜单",
        "people": people,
        "avoid": avoid,
        "preference": preference,
        "keywords": keywords or [],
        "slots": [],
        "shoppingList": [],
        "notes": [],
        "recipeSource": "鲜知本地菜谱库",
    }

    ranked = rank_recipes(inventory, today, avoid, preference, keywords)
    if not ranked:
        plan["notes"] = ["没有找到符合条件的菜谱，请减少忌口或换一个关键词再试。"]
        return plan

    picked: set[str] = set()
    for slot_name in SLOT_NAMES:
        candidates = [
            x for x in ranked
            if x["recipe"].get("role") == slot_name and x["recipe"]["id"] not in picked
        ]
        if not candidates:
            candidates = [x for x in ranked if x["recipe"]["id"] not in picked]
        if not candidates:
            break
        chosen = candidates[0]
        recipe = chosen["recipe"]
        picked.add(recipe["id"])
        plan["slots"].append(_slot_payload(slot_name, recipe, chosen["match"], chosen["reason"]))

    plan["shoppingList"] = build_shopping_list(plan["slots"])
    plan["notes"] = _build_notes(plan, people, avoid)
    return plan


def replace_slot(
    plan: dict[str, Any],
    slot: str,
    recipe: dict[str, Any],
    inventory: list[dict[str, Any]],
    today: date | None = None,
) -> dict[str, Any]:
    """把计划中的某个时段替换为一道新菜（保证忌口与购物清单同步更新）。"""
    target_index = None
    for idx, item in enumerate(plan.get("slots", [])):
        if item.get("slot") == slot or item.get("recipe", {}).get("name") == slot:
            target_index = idx
            break
    if target_index is None:
        raise ValueError(f"计划中没有找到「{slot}」时段")
    avoid = plan.get("avoid") or []
    if _contains_avoid(recipe, avoid):
        raise ValueError("新菜谱含有忌口食材，已拒绝替换。")
    match = match_recipe(recipe, inventory, today)
    entry = {"recipe": recipe, "match": match, "preferenceBonus": 0, "score": 0}
    reason = _build_reason(entry, plan.get("preference"))
    plan["slots"][target_index] = _slot_payload(plan["slots"][target_index]["slot"], recipe, match, reason)
    plan["shoppingList"] = build_shopping_list(plan["slots"])
    plan["notes"] = _build_notes(plan, int(plan.get("people") or 2), list(plan.get("avoid") or []))
    return plan
