import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ledgercat import db, importers


def make_tx(day="2026-11-01", cents=3250, direction="expense", party="美团外卖", desc="午餐"):
    clock = "12:00:00"
    return {
        "day": day,
        "time": clock,
        "amount_cents": cents,
        "direction": direction,
        "counterparty": party,
        "description": desc,
        "category": "餐饮",
        "account": "招行",
        "source": "alipay",
        "hash": importers.digest(day, clock, cents, direction, party, desc, "招行"),
    }


def test_insert_and_dedupe(tmp_path):
    conn = db.connect(str(tmp_path / "l.db"))
    assert db.insert(conn, make_tx())
    assert not db.insert(conn, make_tx())
    assert len(db.rows(conn)) == 1
    conn.close()


def test_summary_and_categories(tmp_path):
    conn = db.connect(str(tmp_path / "l.db"))
    db.insert(conn, make_tx())
    db.insert(conn, make_tx(day="2026-11-02", cents=1000, party="地铁", desc="通勤"))
    db.insert(conn, make_tx(day="2026-11-03", cents=800000, direction="income", party="公司", desc="工资"))
    data = db.summary(conn, "2026-11")
    assert data["expense"] == 4250
    assert data["income"] == 800000
    assert data["count"] == 3
    cats = db.by_category(conn, "2026-11")
    assert cats[0]["category"] == "餐饮"
    assert db.months(conn) == ["2026-11"]
    conn.close()


def test_budgets(tmp_path):
    conn = db.connect(str(tmp_path / "l.db"))
    db.set_budget(conn, "2026-11", "", 200000)
    db.set_budget(conn, "2026-11", "餐饮", 50000)
    rows = db.budgets(conn, "2026-11")
    assert len(rows) == 2
    conn.close()
