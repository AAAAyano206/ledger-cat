import csv
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ledgercat.cli import main

SAMPLE = """支付宝交易记录明细查询
账号:[test@example.com]
起始日期:[2026-11-01 00:00:00]    终止日期:[2026-11-30 23:59:59]
---------------------------------交易记录明细列表------------------------------------
交易创建时间,交易对方,商品名称,金额（元）,收/支,交易状态
2026-11-01 12:30:00,美团外卖,午餐,32.50,支出,交易成功
2026-11-02 09:10:00,支付宝,余额宝收益,0.21,收入,交易成功
2026-11-03 19:00:00,星巴克,拿铁,28.00,支出,交易成功
"""


def make_db(tmp_path):
    path = tmp_path / "bill.csv"
    path.write_bytes(SAMPLE.encode("gb18030"))
    db = tmp_path / "ledger.db"
    assert main(["import", str(path), "--db", str(db)]) == 0
    return db


def test_import_is_idempotent(tmp_path, capsys):
    db = make_db(tmp_path)
    capsys.readouterr()
    path = tmp_path / "bill.csv"
    assert main(["import", str(path), "--db", str(db)]) == 0
    out = capsys.readouterr().out
    assert "跳过重复 3 条" in out


def test_report_and_list(tmp_path, capsys):
    db = make_db(tmp_path)
    capsys.readouterr()
    assert main(["report", "--db", str(db), "--no-color"]) == 0
    out = capsys.readouterr().out
    assert "账单月报" in out
    assert "餐饮" in out
    assert main(["list", "--db", str(db), "--no-color", "-n", "5"]) == 0
    out = capsys.readouterr().out
    assert "星巴克" in out


def test_html_output(tmp_path, capsys):
    db = make_db(tmp_path)
    capsys.readouterr()
    out = tmp_path / "report.html"
    assert main(["html", "--db", str(db), "-o", str(out), "--title", "月月"]) == 0
    text = out.read_text(encoding="utf-8")
    assert "<!doctype html>" in text
    assert "月月" in text
    assert "餐饮" in text


def test_categorize_learns(tmp_path, capsys):
    db = make_db(tmp_path)
    capsys.readouterr()
    assert main(["categorize", "1", "娱乐", "--db", str(db)]) == 0
    out = capsys.readouterr().out
    assert "娱乐" in out
    assert main(["rules", "ls", "--db", str(db), "--no-color"]) == 0
    assert "美团外卖" in capsys.readouterr().out


def test_bad_month(tmp_path, capsys):
    db = make_db(tmp_path)
    assert main(["report", "--db", str(db), "-m", "2026-13"]) == 2
    assert "月份" in capsys.readouterr().err


def test_export(tmp_path, capsys):
    db = make_db(tmp_path)
    capsys.readouterr()
    out = tmp_path / "out.csv"
    assert main(["export", "--db", str(db), "-o", str(out)]) == 0
    rows = list(csv.reader(out.read_text(encoding="utf-8-sig").splitlines()))
    assert rows[0][0] == "日期"
    assert len(rows) == 4


def test_budget_set_and_show(tmp_path, capsys):
    db = make_db(tmp_path)
    capsys.readouterr()
    assert main(["budget", "set", "300", "--db", str(db), "-m", "2026-11"]) == 0
    capsys.readouterr()
    assert main(["budget", "show", "--db", str(db), "-m", "2026-11", "--no-color"]) == 0
    assert "总预算" in capsys.readouterr().out


def test_version(capsys):
    try:
        main(["--version"])
    except SystemExit:
        pass
