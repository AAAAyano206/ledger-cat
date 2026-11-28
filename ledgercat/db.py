"""SQLite 存储：交易、分类规则、预算。"""

from __future__ import annotations

import datetime as dt
import os
import sqlite3
from typing import Dict, List, Optional


class LedgerError(RuntimeError):
    """账本相关的错误（数据库、账单格式、参数）。"""


SCHEMA = """
CREATE TABLE IF NOT EXISTS transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    hash TEXT NOT NULL UNIQUE,
    day TEXT NOT NULL,
    time TEXT,
    amount_cents INTEGER NOT NULL,
    direction TEXT NOT NULL,
    counterparty TEXT NOT NULL DEFAULT '',
    description TEXT NOT NULL DEFAULT '',
    category TEXT NOT NULL,
    account TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL DEFAULT '',
    imported_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_tx_day ON transactions(day);
CREATE INDEX IF NOT EXISTS idx_tx_category ON transactions(category);

CREATE TABLE IF NOT EXISTS rules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    match TEXT NOT NULL,
    category TEXT NOT NULL,
    priority INTEGER NOT NULL DEFAULT 100,
    learned INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    UNIQUE(match, category)
);

CREATE TABLE IF NOT EXISTS budgets (
    month TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT '',
    amount_cents INTEGER NOT NULL,
    PRIMARY KEY (month, category)
);
"""


def default_db() -> str:
    return os.path.join(os.path.expanduser("~"), ".ledger-cat", "ledger.db")


def connect(path: Optional[str] = None) -> sqlite3.Connection:
    target = path or default_db()
    parent = os.path.dirname(os.path.abspath(target))
    if parent:
        os.makedirs(parent, exist_ok=True)
    conn = sqlite3.connect(target)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    conn.commit()
    return conn


def now_iso() -> str:
    return dt.datetime.now().replace(microsecond=0).isoformat()


def insert(conn: sqlite3.Connection, tx: Dict[str, object]) -> bool:
    cur = conn.execute(
        "INSERT OR IGNORE INTO transactions "
        "(hash, day, time, amount_cents, direction, counterparty, description, category, account, source, imported_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            tx["hash"],
            tx["day"],
            tx.get("time") or "",
            int(tx["amount_cents"]),
            tx["direction"],
            tx.get("counterparty") or "",
            tx.get("description") or "",
            tx["category"],
            tx.get("account") or "",
            tx.get("source") or "",
            now_iso(),
        ),
    )
    conn.commit()
    return cur.rowcount > 0


def rows(conn: sqlite3.Connection, **filters: object) -> List[sqlite3.Row]:
    sql = "SELECT * FROM transactions WHERE 1 = 1"
    args: List[object] = []
    month = filters.get("month")
    if month:
        sql += " AND substr(day, 1, 7) = ?"
        args.append(str(month))
    for key in ("category", "direction"):
        value = filters.get(key)
        if value:
            sql += " AND %s = ?" % key
            args.append(str(value))
    search = filters.get("search")
    if search:
        like = "%%%s%%" % search
        sql += " AND (description LIKE ? OR counterparty LIKE ?)"
        args.extend([like, like])
    sql += " ORDER BY day DESC, time DESC, id DESC"
    limit = filters.get("limit")
    if limit:
        sql += " LIMIT ?"
        args.append(int(limit))
    return list(conn.execute(sql, args))


def get_tx(conn: sqlite3.Connection, tx_id: int) -> Optional[sqlite3.Row]:
    row = conn.execute("SELECT * FROM transactions WHERE id = ?", (int(tx_id),)).fetchone()
    return row


def update_category(conn: sqlite3.Connection, tx_id: int, category: str) -> bool:
    cur = conn.execute("UPDATE transactions SET category = ? WHERE id = ?", (category, int(tx_id)))
    conn.commit()
    return cur.rowcount > 0


def months(conn: sqlite3.Connection) -> List[str]:
    cur = conn.execute("SELECT DISTINCT substr(day, 1, 7) AS m FROM transactions ORDER BY m DESC")
    return [row["m"] for row in cur]


def summary(conn: sqlite3.Connection, month: str) -> Dict[str, int]:
    cur = conn.execute(
        "SELECT direction, SUM(amount_cents) AS total, COUNT(*) AS n "
        "FROM transactions WHERE substr(day, 1, 7) = ? GROUP BY direction",
        (month,),
    )
    out = {"expense": 0, "income": 0, "transfer": 0, "count": 0}
    for row in cur:
        direction = row["direction"]
        if direction in out:
            out[direction] = int(row["total"] or 0)
        out["count"] += int(row["n"])
    return out


def by_category(conn: sqlite3.Connection, month: str, direction: str = "expense") -> List[sqlite3.Row]:
    cur = conn.execute(
        "SELECT category, SUM(amount_cents) AS total, COUNT(*) AS n FROM transactions "
        "WHERE substr(day, 1, 7) = ? AND direction = ? "
        "GROUP BY category ORDER BY total DESC",
        (month, direction),
    )
    return list(cur)


def top_counterparties(conn: sqlite3.Connection, month: str, limit: int = 5) -> List[sqlite3.Row]:
    cur = conn.execute(
        "SELECT counterparty, SUM(amount_cents) AS total, COUNT(*) AS n FROM transactions "
        "WHERE substr(day, 1, 7) = ? AND direction = 'expense' AND counterparty != '' "
        "GROUP BY counterparty ORDER BY total DESC LIMIT ?",
        (month, int(limit)),
    )
    return list(cur)


def daily_expense(conn: sqlite3.Connection, month: str) -> List[sqlite3.Row]:
    cur = conn.execute(
        "SELECT day, SUM(amount_cents) AS total FROM transactions "
        "WHERE substr(day, 1, 7) = ? AND direction = 'expense' GROUP BY day ORDER BY day",
        (month,),
    )
    return list(cur)


def list_rules(conn: sqlite3.Connection) -> List[sqlite3.Row]:
    return list(conn.execute("SELECT * FROM rules ORDER BY priority DESC, id ASC"))


def add_rule(conn: sqlite3.Connection, match: str, category: str, priority: int = 100, learned: bool = False) -> int:
    cur = conn.execute(
        "INSERT OR REPLACE INTO rules (match, category, priority, learned, created_at) VALUES (?, ?, ?, ?, ?)",
        (match.strip(), category, int(priority), 1 if learned else 0, now_iso()),
    )
    conn.commit()
    return int(cur.lastrowid or 0)


def remove_rule(conn: sqlite3.Connection, rule_id: int) -> bool:
    cur = conn.execute("DELETE FROM rules WHERE id = ?", (int(rule_id),))
    conn.commit()
    return cur.rowcount > 0


def set_budget(conn: sqlite3.Connection, month: str, category: str, amount_cents: int) -> None:
    conn.execute(
        "INSERT OR REPLACE INTO budgets (month, category, amount_cents) VALUES (?, ?, ?)",
        (month, category, int(amount_cents)),
    )
    conn.commit()


def budgets(conn: sqlite3.Connection, month: str) -> List[sqlite3.Row]:
    return list(conn.execute("SELECT * FROM budgets WHERE month = ? ORDER BY category", (month,)))
