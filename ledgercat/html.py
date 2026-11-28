"""单文件 HTML 报表：不依赖任何外部资源，双击就能看。"""

from __future__ import annotations

import html
from typing import Dict, List, Sequence

from . import db

PALETTE = ["#e8735a", "#f2b45e", "#7fbf7a", "#5aa9e6", "#b48ee0", "#e06a9a", "#6ad0c0", "#c9a227"]

CSS = """
:root { color-scheme: light dark; }
* { box-sizing: border-box; }
body { margin: 0; padding: 40px 20px; font-family: -apple-system, BlinkMacSystemFont, "PingFang SC",
       "Noto Sans CJK SC", "Segoe UI", sans-serif; background: #faf7f2; color: #2a2622; }
.wrap { max-width: 880px; margin: 0 auto; }
h1 { margin: 0 0 4px; font-size: 26px; letter-spacing: 1px; }
.muted { color: #8a8279; font-size: 13px; }
.kpis { display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin: 24px 0 8px; }
.kpi { background: #fff; border: 1px solid #eee5d8; border-radius: 14px; padding: 16px; }
.kpi .label { font-size: 12px; color: #8a8279; }
.kpi .value { font-size: 22px; font-weight: 600; margin-top: 6px; }
.section { background: #fff; border: 1px solid #eee5d8; border-radius: 16px; padding: 20px 22px; margin-top: 18px; }
.section h2 { font-size: 15px; margin: 0 0 14px; letter-spacing: 1px; color: #5b534a; }
.bar-row { display: grid; grid-template-columns: 64px 1fr 90px 52px; gap: 10px; align-items: center;
           font-size: 13px; padding: 5px 0; }
.track { display: block; background: #f1ebe1; border-radius: 8px; height: 12px; overflow: hidden; }
.fill { display: block; height: 100%; border-radius: 8px; }
table { width: 100%; border-collapse: collapse; font-size: 13px; }
th, td { text-align: left; padding: 7px 6px; border-bottom: 1px solid #f2ece2; }
th { color: #8a8279; font-weight: 500; }
td.num { text-align: right; font-variant-numeric: tabular-nums; }
.neg { color: #c04a34; }
.pos { color: #3f8a52; }
footer { text-align: center; color: #a89f94; font-size: 12px; margin-top: 26px; }
"""


def _money(cents: int, signed: bool = False) -> str:
    value = cents / 100.0
    sign = "-" if value < 0 else ("+" if signed and value > 0 else "")
    return "%s¥%s" % (sign, "{:,.2f}".format(abs(value)))


def _bar_chart(rows: Sequence, total: int) -> str:
    if not rows:
        return '<p class="muted">这个月还没有支出记录</p>'
    top = max(int(row["total"] or 0) for row in rows) or 1
    parts: List[str] = []
    for index, row in enumerate(rows):
        value = int(row["total"] or 0)
        width = max(2.0, value / float(top) * 100)
        share = value / float(total) * 100 if total else 0.0
        color = PALETTE[index % len(PALETTE)]
        parts.append(
            '<div class="bar-row"><span>%s</span>'
            '<span class="track"><span class="fill" style="width:%.1f%%;background:%s"></span></span>'
            '<span style="text-align:right">%s</span><span style="text-align:right;color:#8a8279">%.0f%%</span></div>'
            % (html.escape(str(row["category"])), width, color, _money(value), share)
        )
    return "".join(parts)


def _line_chart(rows: Sequence, month: str) -> str:
    if not rows:
        return ""
    import calendar

    year, mon = int(month[:4]), int(month[5:7])
    days = calendar.monthrange(year, mon)[1]
    values: Dict[int, int] = {}
    for row in rows:
        values[int(str(row["day"])[8:10])] = int(row["total"] or 0)
    peak = max(values.values()) if values else 1
    width, height = 820, 160
    points: List[str] = []
    for day in range(1, days + 1):
        x = 10 + (width - 20) * (day - 1) / float(max(days - 1, 1))
        y = height - 20 - (height - 40) * values.get(day, 0) / float(peak or 1)
        points.append("%.1f,%.1f" % (x, y))
    return (
        '<svg viewBox="0 0 %d %d" width="100%%" height="160" role="img">'
        '<polyline fill="none" stroke="#e8735a" stroke-width="2" points="%s"/>'
        '<polyline fill="rgba(232,115,90,0.12)" stroke="none" points="10,%d %s %d,%d"/>'
        "</svg>" % (width, height, " ".join(points), height - 20, " ".join(points), width - 10, height - 20)
    )


def _budget_chart(conn, month: str, expense: int) -> str:
    rows = db.budgets(conn, month)
    if not rows:
        return ""
    spent = {row["category"]: int(row["total"] or 0) for row in db.by_category(conn, month, "expense")}
    parts: List[str] = []
    for row in rows:
        category = row["category"] or "总预算"
        limit = int(row["amount_cents"])
        used = expense if not row["category"] else spent.get(row["category"], 0)
        ratio = used / float(limit) * 100 if limit else 0.0
        color = "#c04a34" if ratio >= 100 else ("#d99a3c" if ratio >= 80 else "#4f9a63")
        parts.append(
            '<div class="bar-row"><span>%s</span>'
            '<span class="track"><span class="fill" style="width:%.1f%%;background:%s"></span></span>'
            '<span style="text-align:right">%s / %s</span><span style="text-align:right;color:%s">%.0f%%</span></div>'
            % (html.escape(category), min(ratio, 100.0), color, _money(used), _money(limit), color, ratio)
        )
    return '<div class="section"><h2>预算</h2>%s</div>' % "".join(parts)


def render(conn, month: str, repo_name: str = "") -> str:
    data = db.summary(conn, month)
    categories = db.by_category(conn, month, "expense")
    people = db.top_counterparties(conn, month, 5)
    recent = db.rows(conn, month=month, limit=300)
    expense, income = data["expense"], data["income"]

    kpis = [
        ("支出", _money(expense)),
        ("收入", _money(income)),
        ("结余", _money(income - expense, signed=True)),
        ("笔数", "%d 笔" % data["count"]),
    ]
    kpi_html = "".join(
        '<div class="kpi"><div class="label">%s</div><div class="value">%s</div></div>' % (label, value)
        for label, value in kpis
    )

    rows_html = "".join(
        '<tr><td>%s</td><td>%s</td><td>%s</td><td class="num %s">%s</td><td>%s</td><td>%s</td></tr>'
        % (
            str(row["day"]),
            html.escape(str(row["category"])),
            html.escape(str(row["counterparty"] or "")),
            "neg" if row["direction"] == "expense" else "pos",
            _money(-int(row["amount_cents"]) if row["direction"] == "expense" else int(row["amount_cents"])),
            html.escape(str(row["description"] or ""))[:40],
            str(row["id"]),
        )
        for row in recent
    )

    people_html = "".join(
        '<div class="bar-row"><span>%s</span><span></span><span style="text-align:right">%s</span>'
        '<span style="text-align:right;color:#8a8279">×%d</span></div>'
        % (html.escape(str(row["counterparty"])[:24]), _money(int(row["total"])), int(row["n"]))
        for row in people
    )

    return """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>%(month)s · 账本猫月报</title><style>%(css)s</style></head>
<body><div class="wrap">
<h1>🐾 %(month)s 账本月报</h1>
<div class="muted">%(repo)s%(count)d 笔记录 · 日均支出 %(avg)s</div>
<div class="kpis">%(kpis)s</div>
<div class="section"><h2>支出分类</h2>%(cats)s</div>
<div class="section"><h2>每日支出</h2>%(line)s</div>
<div class="section"><h2>商家 Top 5</h2>%(people)s</div>
%(budget)s
<div class="section"><h2>明细（最近 300 笔）</h2>
<table><thead><tr><th>日期</th><th>分类</th><th>对方</th><th style="text-align:right">金额</th><th>说明</th><th>ID</th></tr></thead>
<tbody>%(rows)s</tbody></table></div>
<footer>由 ledger-cat 生成 · 数据只在本机</footer>
</div></body></html>
""" % {
        "month": month,
        "css": CSS,
        "repo": (html.escape(repo_name) + " · ") if repo_name else "",
        "count": data["count"],
        "avg": _money(int(expense / 30.0)) if expense else _money(0),
        "kpis": kpi_html,
        "cats": _bar_chart(categories, expense),
        "line": _line_chart(db.daily_expense(conn, month), month),
        "people": people_html or '<p class="muted">这个月没有商家记录</p>',
        "budget": _budget_chart(conn, month, expense),
        "rows": rows_html or '<tr><td colspan="6" class="muted">没有记录</td></tr>',
    }
