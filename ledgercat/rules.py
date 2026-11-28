"""分类规则：内置关键词词典 + 用户规则 + 从手动分类里学。"""

from __future__ import annotations

import re
from typing import Dict, List, Sequence, Tuple

CATEGORIES = [
    "餐饮",
    "交通",
    "购物",
    "居住",
    "娱乐",
    "医疗",
    "教育",
    "旅行",
    "数码",
    "订阅",
    "人情",
    "工资",
    "理财",
    "其他收入",
    "其他",
]

DEFAULT_RULES: Sequence[Tuple[str, str]] = (
    ("美团", "餐饮"),
    ("饿了么", "餐饮"),
    ("外卖", "餐饮"),
    ("餐厅", "餐饮"),
    ("火锅", "餐饮"),
    ("咖啡", "餐饮"),
    ("星巴克", "餐饮"),
    ("瑞幸", "餐饮"),
    ("奶茶", "餐饮"),
    ("食堂", "餐饮"),
    ("便利店", "餐饮"),
    ("地铁", "交通"),
    ("公交", "交通"),
    ("滴滴", "交通"),
    ("打车", "交通"),
    ("高铁", "交通"),
    ("12306", "交通"),
    ("加油", "交通"),
    ("停车", "交通"),
    ("共享单车", "交通"),
    ("淘宝", "购物"),
    ("天猫", "购物"),
    ("京东", "购物"),
    ("拼多多", "购物"),
    ("超市", "购物"),
    ("盒马", "购物"),
    ("山姆", "购物"),
    ("房租", "居住"),
    ("物业", "居住"),
    ("水电", "居住"),
    ("燃气", "居住"),
    ("宽带", "居住"),
    ("电影", "娱乐"),
    ("游戏", "娱乐"),
    ("演出", "娱乐"),
    ("健身", "娱乐"),
    ("KTV", "娱乐"),
    ("医院", "医疗"),
    ("药房", "医疗"),
    ("药店", "医疗"),
    ("挂号", "医疗"),
    ("体检", "医疗"),
    ("学费", "教育"),
    ("书店", "教育"),
    ("课程", "教育"),
    ("网课", "教育"),
    ("机票", "旅行"),
    ("酒店", "旅行"),
    ("民宿", "旅行"),
    ("携程", "旅行"),
    ("Apple", "数码"),
    ("数码", "数码"),
    ("电脑", "数码"),
    ("耳机", "数码"),
    ("会员", "订阅"),
    ("订阅", "订阅"),
    ("Netflix", "订阅"),
    ("Spotify", "订阅"),
    ("iCloud", "订阅"),
    ("工资", "工资"),
    ("薪资", "工资"),
    ("奖金", "工资"),
    ("报销", "其他收入"),
    ("退款", "其他收入"),
    ("红包", "人情"),
    ("礼物", "人情"),
    ("基金", "理财"),
    ("股票", "理财"),
    ("利息", "理财"),
    ("理财", "理财"),
)

INCOME_DEFAULT = "其他收入"
EXPENSE_DEFAULT = "其他"


def haystack(counterparty: str, description: str) -> str:
    return ("%s %s" % (counterparty, description)).strip().lower()


def classify(counterparty: str, description: str, direction: str, user_rules: Sequence[Dict[str, object]] = ()) -> str:
    text = haystack(counterparty, description)
    ordered = sorted(user_rules, key=lambda r: -int(r.get("priority", 100)))
    for rule in ordered:
        pattern = str(rule.get("match") or "").strip()
        if pattern and pattern.lower() in text:
            return str(rule.get("category") or EXPENSE_DEFAULT)
    for pattern, category in DEFAULT_RULES:
        if pattern.lower() in text:
            return category
    return INCOME_DEFAULT if direction == "income" else EXPENSE_DEFAULT


def learn_match(counterparty: str, description: str) -> str:
    name = (counterparty or "").strip()
    if len(name) >= 2:
        return name
    chunks = re.findall(r"[\u4e00-\u9fffA-Za-z0-9]{2,}", description or "")
    return chunks[0] if chunks else ""
