"""命令行入口：ledger import / list / report / html / budget / rules / categorize / export。"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import os
import re
import sys
from typing import List, Optional

from . import __version__, db, html as html_report, importers, report, rules

MONTH_RE = re.compile(r"^\d{4}-\d{2}$")


def current_month() -> str:
    return dt.date.today().strftime("%Y-%m")


def check_month(value: str) -> str:
    if not MONTH_RE.match(value or ""):
        raise db.LedgerError("月份格式要写成 YYYY-MM，比如 2026-11")
    try:
        dt.date(int(value[:4]), int(value[5:7]), 1)
    except ValueError:
        raise db.LedgerError("这个月份不存在：%s" % value)
    return value


def load_rules(conn) -> List[dict]:
    return [dict(row) for row in db.list_rules(conn)]


def cmd_init(args) -> int:
    conn = db.connect(args.db)
    path = args.db or db.default_db()
    print("账本准备好了：%s" % os.path.abspath(path))
    print("接下来：ledger import ~/Downloads/alipay.csv")
    conn.close()
    return 0


def cmd_import(args) -> int:
    conn = db.connect(args.db)
    user_rules = load_rules(conn)
    total_read = total_new = 0
    preview: List[dict] = []
    for path in args.files:
        parsed = importers.parse_file(path, args.format, args.account or "")
        total_read += len(parsed)
        for tx in parsed:
            tx["category"] = rules.classify(
                str(tx["counterparty"]), str(tx["description"]), str(tx["direction"]), user_rules
            )
        if args.dry_run:
            preview.extend(parsed[:5])
            continue
        for tx in parsed:
            if db.insert(conn, tx):
                total_new += 1
        print("%s：读到 %d 条" % (os.path.basename(path), len(parsed)))
    if args.dry_run:
        print("dry-run：读到 %d 条，没有写入。" % total_read)
        for tx in preview:
            print(
                "  %s %-5s %9s  %-14s %s"
                % (tx["day"], tx["category"], report.money(int(tx["amount_cents"])), tx["counterparty"][:14], tx["description"][:24])
            )
    else:
        print("导入完成：新增 %d 条，跳过重复 %d 条。" % (total_new, total_read - total_new))
        months = db.months(conn)
        if months:
            print("试试：ledger report -m %s" % months[0])
    conn.close()
    return 0


def cmd_list(args) -> int:
    conn = db.connect(args.db)
    rows = db.rows(
        conn,
        month=args.month,
        category=args.category,
        search=args.search,
        limit=args.limit or 40,
    )
    color = not args.no_color
    for line in report.format_list(rows, color):
        print(line)
    conn.close()
    return 0


def cmd_report(args) -> int:
    conn = db.connect(args.db)
    months = db.months(conn)
    if not months:
        raise db.LedgerError("账本还是空的，先 ledger import 一份账单吧")
    month = check_month(args.month) if args.month else months[0]
    for line in report.format_report(conn, month, not args.no_color):
        print(line)
    conn.close()
    return 0


def cmd_html(args) -> int:
    conn = db.connect(args.db)
    months = db.months(conn)
    if not months:
        raise db.LedgerError("账本还是空的，先 ledger import 一份账单吧")
    month = check_month(args.month) if args.month else months[0]
    out = args.output or "ledger-%s.html" % month
    text = html_report.render(conn, month, args.title or "")
    with open(out, "w", encoding="utf-8") as handle:
        handle.write(text)
    print("报表写好了：%s" % os.path.abspath(out))
    conn.close()
    return 0


def cmd_budget(args) -> int:
    conn = db.connect(args.db)
    month = check_month(args.month) if args.month else current_month()
    if args.action == "set":
        if not args.amount:
            raise db.LedgerError("要设置多少？比如 ledger budget set 3000")
        amount = importers.parse_amount(args.amount)
        if amount is None or amount <= 0:
            raise db.LedgerError("预算金额看不懂：%s" % args.amount)
        db.set_budget(conn, month, args.category or "", amount)
        print("%s 的%s预算：%s" % (month, (args.category or "总"), report.money(amount)))
    else:
        for line in report.format_budget(conn, month, not args.no_color):
            print(line)
    conn.close()
    return 0


def cmd_rules(args) -> int:
    conn = db.connect(args.db)
    if args.action == "add":
        if not args.match or not args.category:
            raise db.LedgerError("用法：ledger rules add 关键词 分类")
        db.add_rule(conn, args.match, args.category, priority=150)
        print("记住了：%s → %s" % (args.match, args.category))
    elif args.action == "rm":
        if not args.rule_id:
            raise db.LedgerError("用法：ledger rules rm <id>")
        print("删掉了" if db.remove_rule(conn, args.rule_id) else "没有这条规则")
    else:
        for line in report.format_rules(db.list_rules(conn), not args.no_color):
            print(line)
    conn.close()
    return 0


def cmd_categorize(args) -> int:
    conn = db.connect(args.db)
    row = db.get_tx(conn, args.tx_id)
    if not row:
        raise db.LedgerError("没有 ID 为 %d 的记录" % args.tx_id)
    if not db.update_category(conn, args.tx_id, args.category):
        raise db.LedgerError("没能改掉这条记录")
    match = rules.learn_match(str(row["counterparty"]), str(row["description"]))
    if match:
        db.add_rule(conn, match, args.category, priority=200, learned=True)
        print("%d → %s，并记住「%s」以后都归到 %s" % (args.tx_id, args.category, match, args.category))
    else:
        print("%d → %s" % (args.tx_id, args.category))
    conn.close()
    return 0


def cmd_export(args) -> int:
    conn = db.connect(args.db)
    rows = db.rows(conn, month=args.month)
    out = args.output or "ledger-%s.csv" % (args.month or current_month())
    with open(out, "w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["日期", "时间", "金额", "收/支", "分类", "对方", "说明", "账户", "来源"])
        for row in rows:
            writer.writerow(
                [
                    row["day"],
                    row["time"],
                    "%.2f" % (int(row["amount_cents"]) / 100.0),
                    {"expense": "支出", "income": "收入", "transfer": "转账"}.get(row["direction"], row["direction"]),
                    row["category"],
                    row["counterparty"],
                    row["description"],
                    row["account"],
                    row["source"],
                ]
            )
    print("导出完成：%s（%d 条）" % (os.path.abspath(out), len(rows)))
    conn.close()
    return 0


def cmd_months(args) -> int:
    conn = db.connect(args.db)
    months = db.months(conn)
    if not months:
        print("账本还是空的")
    for month in months:
        data = db.summary(conn, month)
        print("%s  支出 %s  收入 %s  %d 笔" % (month, report.money(data["expense"]), report.money(data["income"]), data["count"]))
    conn.close()
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ledger",
        description="账本猫：把支付宝 / 微信 / 通用账单喂进来，自动分类、出月报。",
    )
    parser.add_argument("--db", default=None, help="账本数据库路径（默认 ~/.ledger-cat/ledger.db）")
    parser.add_argument("--no-color", action="store_true", help="关掉颜色")
    parser.add_argument("--version", action="version", version="ledger-cat %s" % __version__)

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--db", default=argparse.SUPPRESS, help="账本数据库路径")
    common.add_argument("--no-color", action="store_true", default=argparse.SUPPRESS, help="关掉颜色")

    subs = parser.add_subparsers(dest="command")

    p = subs.add_parser("init", parents=[common], help="初始化账本")
    p.set_defaults(func=cmd_init)

    p = subs.add_parser("import", parents=[common], help="导入账单 CSV")
    p.add_argument("files", nargs="+", help="账单文件（支付宝 / 微信 / 通用 CSV）")
    p.add_argument("--format", choices=["auto", "alipay", "wechat", "generic"], default="auto")
    p.add_argument("--account", default="", help="给这批账单起个名字，比如「招行」")
    p.add_argument("--dry-run", action="store_true", help="只看不写")
    p.set_defaults(func=cmd_import)

    p = subs.add_parser("list", parents=[common], help="列出交易")
    p.add_argument("-m", "--month", default=None, help="只看某个月：YYYY-MM")
    p.add_argument("-c", "--category", default=None)
    p.add_argument("-s", "--search", default=None, help="搜对方或说明")
    p.add_argument("-n", "--limit", type=int, default=40)
    p.set_defaults(func=cmd_list)

    p = subs.add_parser("report", parents=[common], help="月度报表")
    p.add_argument("-m", "--month", default=None)
    p.set_defaults(func=cmd_report)

    p = subs.add_parser("html", parents=[common], help="导出单文件 HTML 报表")
    p.add_argument("-m", "--month", default=None)
    p.add_argument("-o", "--output", default=None)
    p.add_argument("--title", default="", help="标题里显示的名字，比如「月月」")
    p.set_defaults(func=cmd_html)

    p = subs.add_parser("budget", parents=[common], help="设置 / 查看预算")
    p.add_argument("action", choices=["set", "show"], nargs="?", default="show")
    p.add_argument("amount", nargs="?", default=None, help="预算金额，比如 3000")
    p.add_argument("-c", "--category", default=None)
    p.add_argument("-m", "--month", default=None)
    p.set_defaults(func=cmd_budget)

    p = subs.add_parser("rules", parents=[common], help="查看 / 增删分类规则")
    p.add_argument("action", choices=["ls", "add", "rm"], nargs="?", default="ls")
    p.add_argument("match", nargs="?", default=None)
    p.add_argument("category", nargs="?", default=None)
    p.add_argument("--id", dest="rule_id", type=int, default=None)
    p.set_defaults(func=cmd_rules)

    p = subs.add_parser("categorize", parents=[common], help="手动改分类，并记住这个商家")
    p.add_argument("tx_id", type=int)
    p.add_argument("category")
    p.set_defaults(func=cmd_categorize)

    p = subs.add_parser("export", parents=[common], help="导出 CSV")
    p.add_argument("-m", "--month", default=None)
    p.add_argument("-o", "--output", default=None)
    p.set_defaults(func=cmd_export)

    p = subs.add_parser("months", parents=[common], help="列出有记录的月份")
    p.set_defaults(func=cmd_months)

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        parser.print_help()
        return 0
    try:
        return int(args.func(args))
    except db.LedgerError as exc:
        print("ledger-cat: %s" % exc, file=sys.stderr)
        return 2
    except BrokenPipeError:
        return 0
    except OSError as exc:
        print("ledger-cat: %s" % exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
