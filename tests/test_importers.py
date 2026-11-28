import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from ledgercat import importers
from ledgercat.db import LedgerError

ALIPAY = """支付宝交易记录明细查询
账号:[test@example.com]
起始日期:[2026-11-01 00:00:00]    终止日期:[2026-11-30 23:59:59]
---------------------------------交易记录明细列表------------------------------------
交易创建时间,交易对方,商品名称,金额（元）,收/支,交易状态
2026-11-01 12:30:00,美团外卖,午餐,32.50,支出,交易成功
2026-11-02 09:10:00,支付宝,余额宝收益,0.21,收入,交易成功
2026-11-03 20:00:00,滴滴出行,快车,25.00,支出,交易关闭
2026-11-04 08:00:00,张三,转账,100.00,不计收支,交易成功
"""

WECHAT = """微信支付账单明细
微信昵称：[月月]
起始时间：[2026-11-01 00:00:00] 终止时间：[2026-11-30 23:59:59]
----------------------微信支付账单明细列表--------------------
交易时间,交易类型,交易对方,商品,收/支,金额(元),支付方式,当前状态,交易单号,商户单号,备注
2026-11-03 18:20:00,商户消费,星巴克,拿铁,支出,¥28.00,零钱,支付成功,123,456,
2026-11-05 10:00:00,转账,李四,红包,收入,¥66.00,零钱,已存入零钱,124,457,
"""

GENERIC = """日期,金额,收/支,对方,摘要
2026-11-06 12:00:00,45.00,支出,食堂,午饭
2026-11-07 15:30:00,199.00,支出,京东,键盘
"""


@pytest.mark.parametrize(
    "text,expected",
    [("¥1,234.56", 123456), ("12.005", 1201), ("-8.5", -850), ("", None), ("-", None), ("abc", None)],
)
def test_parse_amount(text, expected):
    assert importers.parse_amount(text) == expected


@pytest.mark.parametrize(
    "text,expected",
    [("支出", "expense"), ("收入", "income"), ("不计收支", "ignore"), ("转账", "transfer"), ("", "expense")],
)
def test_normalize_direction(text, expected):
    assert importers.normalize_direction(text) == expected


def test_parse_day():
    assert importers.parse_day("2026-11-01 12:30:00") == ("2026-11-01", "12:30:00")
    assert importers.parse_day("2026/11/1") == ("2026-11-01", "")


def test_alipay(tmp_path):
    path = tmp_path / "alipay.csv"
    path.write_bytes(ALIPAY.encode("gb18030"))
    rows = importers.parse_file(str(path))
    assert len(rows) == 2
    assert rows[0]["day"] == "2026-11-01"
    assert rows[0]["amount_cents"] == 3250
    assert rows[0]["direction"] == "expense"
    assert rows[0]["counterparty"] == "美团外卖"
    assert rows[1]["direction"] == "income"


def test_wechat(tmp_path):
    path = tmp_path / "wechat.csv"
    path.write_text(WECHAT, encoding="utf-8-sig")
    rows = importers.parse_file(str(path))
    assert len(rows) == 2
    assert rows[0]["amount_cents"] == 2800
    assert rows[0]["counterparty"] == "星巴克"
    assert rows[1]["direction"] == "income"
    assert rows[1]["amount_cents"] == 6600


def test_generic(tmp_path):
    path = tmp_path / "any.csv"
    path.write_text(GENERIC, encoding="utf-8")
    rows = importers.parse_file(str(path))
    assert len(rows) == 2
    assert rows[1]["description"] == "键盘"
    assert rows[1]["amount_cents"] == 19900


def test_hash_is_stable():
    first = importers.digest("2026-11-01", "12:00:00", 100, "expense", "食堂", "饭", "招行")
    second = importers.digest("2026-11-01", "12:00:00", 100, "expense", "食堂", "饭", "招行")
    assert first == second


def test_unknown_format(tmp_path):
    path = tmp_path / "x.csv"
    path.write_text("hello,world\n1,2\n", encoding="utf-8")
    with pytest.raises(LedgerError):
        importers.parse_file(str(path))
