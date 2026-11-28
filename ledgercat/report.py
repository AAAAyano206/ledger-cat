"""终端报表：月报、明细、规则、预算。"""

from __future__ import annotations

import os
import sys
from typing import List, Optional, Sequence

from . import db

RESET = "\033[0m"
DIM = "\033[2m"
BOLD = "\033[1m"
RED = "\033[31m"
GREEN = "\033[32m"
YELLOW = "\033[33m"
CYAN = "\033[36m"


def supports_color(stream=None) -> bool:
    if os.environ.get("NO_COLOR"):
        return False
    if os.environ.get("FORCE_COLOR"):
        return True
    stream = stream or sys.stdout
    return bool(getattr(stream, "isatty", lambda: False)())


def paint(text: str, code: str, enabled: bool = True) -> str:
    if not enabled:
        return text
    return "%s%s%s" % (code, text, RESET)


def money(cents: int, signed: bool = False) -> str:
    value = cents / 100.0
    body = "{:,.2f}".format(abs(value))
    sign = "-" if value < 0 else ("+" if signed and value > 0 else "")
    return "%s¥%s" % (sign, body)


def bar(value: int, top: int, width: int = 18) -> str:
    if top <= 0:
        return "░" * width
    filled = int(round(width * value / float(top)))
    filled = max(0, min(width, filled))
    return "█" * filled + "░" * (width - filled)


def format_budget(conn, month: str, color: bool = True) -> List[str]:
    rows = db.budgets(conn, month)
    if not rows:
        return [paint("还没有设置预算：ledger budget set 3000", DIM, color)]
    spent = {row["category"]: 0 for row in rows}
    for row in db.by_category(conn, month, "expense"):
        spent[row["category"]] = int(row["total"] or 0)
    total_spent = sum(spent.values())
    out = [paint("预算", BOLD, color)]
    for row in rows:
        category = row["category"] or "总预算"
        limit = int(row["amount_cents"])
        used = total_spent if not row["category"] else spent.get(row["category"], 0)
        ratio = used / float(limit) if limit else 0.0
        line = "  %-6s %s %5.1f%%  已用 %s / %s" % (
            category,
            bar(min(used, limit), limit, 12),
            ratio * 100,
            money(used),
            money(limit),
        )
        code = RED if ratio >= 1 else (YELLOW if ratio >= 0.8 else GREEN)
        if ratio > 1:
            line += "  超支 %s" % money(used - limit)
        out.append(line if not color else line.replace(category, paint(category, code, color), 1))
    return out


def format_report(conn, month: str, color: bool = True) -> List[str]:
    data = db.summary(conn, month)
    expense = data["expense"]
    income = data["income"]
    count = data["count"]
    out: List[str] = []
    out.append(paint("🐾 %s · 账单月报" % month, BOLD, color))
    out.append(
        "  支出 %s   收入 %s   结余 %s"
        % (
            paint(money(expense), RED, color),
            paint(money(income), GREEN, color),
            paint(money(income - expense, signed=True), GREEN if income >= expense else RED, color),
        )
    )
    out.append("  %d 笔 · 日均支出 %s" % (count, money(int(expense / 30.0)) if expense else money(0)))
    out.append("")

    categories = db.by_category(conn, month, "expense")
    if categories:
        out.append(paint("支出分类", BOLD, color))
        top = int(categories[0]["total"] or 0)
        for row in categories:
            total = int(row["total"] or 0)
            share = total / float(expense) * 100 if expense else 0.0
            out.append(
                "  %-5s %s %6.1f%%  %9s  %d 笔"
                % (row["category"], bar(total, top), share, money(total), int(row["n"]))
            )
    else:
        out.append(paint("这个月还没有支出记录", DIM, color))

    people = db.top_counterparties(conn, month)
    if people:
        out.append("")
        out.append(paint("商家 Top 5", BOLD, color))
        for row in people:
            out.append(
                "  %-14s %9s  ×%d" % (row["counterparty"][:14], money(int(row["total"])), int(row["n"]))
            )

    out.append("")
    out.extend(format_budget(conn, month, color))
    return out


def format_list(rows: Sequence, color: bool = True) -> List[str]:
    if not rows:
        return [paint("没有符合条件的记录", DIM, color)]
    out = [
        paint("%-5s %-10s %-5s %10s  %-12s %s" % ("ID", "日期", "分类", "金额", "对方", "说明"), BOLD, color)
    ]
    for row in rows:
        amount = -int(row["amount_cents"]) if row["direction"] == "expense" else int(row["amount_cents"])
        code = RED if row["direction"] == "expense" else GREEN
        line = "%5d %-10s %-5s %10s  %-12s %s" % (
            int(row["id"]),
            str(row["day"])[5:],
            row["category"],
            money(amount),
            (row["counterparty"] or "")[:12],
            (row["description"] or "")[:28],
        )
        out.append(line if not color else line.replace(money(amount), paint(money(amount), code, color), 1))
    return out


def format_rules(rules: Sequence, color: bool = True) -> List[str]:
    if not rules:
        return [paint("还没有自定义规则", DIM, color)]
    out = [paint("%-4s %-5s %-6s %s" % ("ID", "优先级", "来源", "命中关键词 → 分类"), BOLD, color)]
    for rule in rules:
        origin = "学习" if int(rule["learned"]) else "手写"
        out.append(
            "%-4d %-6d %-6s %s → %s"
            % (int(rule["id"]), int(rule["priority"]), origin, rule["match"], rule["category"])
        )
    return out
