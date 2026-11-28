import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ledgercat import rules


def test_default_keywords():
    assert rules.classify("美团外卖", "午餐", "expense") == "餐饮"
    assert rules.classify("地铁", "通勤", "expense") == "交通"
    assert rules.classify("公司", "工资", "income") == "工资"
    assert rules.classify("神秘商家", "说不清", "expense") == "其他"
    assert rules.classify("神秘商家", "说不清", "income") == "其他收入"


def test_user_rule_wins():
    user = [{"match": "美团", "category": "娱乐", "priority": 200}]
    assert rules.classify("美团外卖", "午餐", "expense", user) == "娱乐"


def test_learn_match():
    assert rules.learn_match("星巴克", "") == "星巴克"
    assert rules.learn_match("", "某个商户 消费") == "某个商户"
