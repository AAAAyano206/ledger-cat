"""账单导入：支付宝 / 微信 / 通用 CSV，自动嗅探格式。"""

from __future__ import annotations

import csv
import hashlib
import io
import os
import re
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Dict, List, Optional, Sequence, Tuple

from .db import LedgerError

SOURCE_ALIPAY = "alipay"
SOURCE_WECHAT = "wechat"
SOURCE_GENERIC = "generic"

ALIPAY_KEYS = ("交易创建时间", "交易对方", "收/支")
WECHAT_KEYS = ("交易时间", "交易类型", "交易对方", "收/支")
GENERIC_DATE_KEYS = ("日期", "交易时间", "交易日期", "date", "Date")
GENERIC_AMOUNT_KEYS = ("金额", "交易金额", "amount", "Amount")

_DATE_RE = re.compile(r"(\d{4})[-/年.](\d{1,2})[-/月.](\d{1,2})")
_TIME_RE = re.compile(r"(\d{1,2}):(\d{2})(?::(\d{2}))?")


def read_text(path: str) -> str:
    if not os.path.exists(path):
        raise LedgerError("找不到账单文件：%s" % path)
    with open(path, "rb") as handle:
        raw = handle.read()
    for encoding in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace")


def _split(line: str) -> List[str]:
    return [cell.strip().strip("`").strip() for cell in next(csv.reader([line]))]


def _header_at(lines: Sequence[str], keys: Sequence[str]) -> Optional[Tuple[int, List[str]]]:
    for index, line in enumerate(lines):
        if all(key in line for key in keys):
            return index, _split(line)
    return None


def sniff(text: str, name: str = "") -> str:
    lowered = (name + "\n" + text).lower()
    if "交易创建时间" in text or "支付宝" in text:
        return SOURCE_ALIPAY
    if "微信支付" in text or "微信昵称" in text or "交易单号" in text:
        return SOURCE_WECHAT
    if any(key in text for key in GENERIC_DATE_KEYS) and any(key in text for key in GENERIC_AMOUNT_KEYS):
        return SOURCE_GENERIC
    raise LedgerError("认不出这份账单的格式：%s（可用 --format 指定 alipay / wechat / generic）" % (name or "输入"))


def parse_amount(text: object) -> Optional[int]:
    if text is None:
        return None
    value = str(text).strip().replace(",", "").replace("，", "")
    value = value.replace("¥", "").replace("￥", "").replace("$", "").replace("元", "").strip()
    if not value or value in ("-", "/", "--"):
        return None
    negative = value.startswith("-")
    value = value.lstrip("+-")
    try:
        amount = Decimal(value)
    except InvalidOperation:
        return None
    cents = int((amount * 100).to_integral_value(rounding=ROUND_HALF_UP))
    return -cents if negative else cents


def parse_day(text: str) -> Tuple[str, str]:
    """返回 (YYYY-MM-DD, HH:MM:SS)。"""
    match = _DATE_RE.search(text or "")
    if not match:
        raise LedgerError("看不懂的时间：%s" % text)
    year, month, day = match.groups()
    time_match = _TIME_RE.search(text)
    if time_match:
        hour, minute, second = time_match.groups()
        clock = "%02d:%s:%s" % (int(hour), minute, second or "00")
    else:
        clock = ""
    return "%s-%02d-%02d" % (year, int(month), int(day)), clock


def normalize_direction(text: str) -> str:
    value = (text or "").strip()
    if not value:
        return "expense"
    if "不计" in value or value in ("不计收支",):
        return "ignore"
    if "收入" in value or "入账" in value:
        return "income"
    if "转账" in value:
        return "transfer"
    return "expense"


def digest(day: str, time: str, amount_cents: int, direction: str, counterparty: str, description: str, account: str) -> str:
    payload = "|".join([day, time, str(amount_cents), direction, counterparty.strip(), description.strip(), account.strip()])
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _column(header: Sequence[str], *names: str) -> int:
    normalized = [cell.strip() for cell in header]
    for name in names:
        for index, cell in enumerate(normalized):
            if cell == name:
                return index
    for name in names:
        for index, cell in enumerate(normalized):
            if name in cell:
                return index
    return -1


def _cell(row: Sequence[str], index: int) -> str:
    if index < 0 or index >= len(row):
        return ""
    return row[index].strip()


def _parse_rows(header: List[str], rows: List[List[str]], mapping: Dict[str, int], source: str, account: str) -> List[Dict[str, object]]:
    out: List[Dict[str, object]] = []
    for row in rows:
        if not row or not "".join(row).strip():
            continue
        first = (row[0] or "").strip()
        if first.startswith("--") or first.startswith("共") or first.startswith("总计"):
            continue
        time_text = _cell(row, mapping.get("time", -1))
        day_text = _cell(row, mapping.get("day", -1)) or time_text
        if not day_text:
            continue
        try:
            day, clock = parse_day(day_text)
        except LedgerError:
            continue
        amount = parse_amount(_cell(row, mapping.get("amount", -1)))
        if amount is None:
            continue
        direction = normalize_direction(_cell(row, mapping.get("direction", -1)))
        if direction == "ignore":
            continue
        status = _cell(row, mapping.get("status", -1))
        if status and ("关闭" in status or "已撤销" in status or "失败" in status):
            continue
        counterparty = _cell(row, mapping.get("counterparty", -1))
        description = _cell(row, mapping.get("description", -1))
        if amount < 0:
            amount = -amount
            if direction == "expense":
                direction = "income"
        out.append(
            {
                "day": day,
                "time": clock,
                "amount_cents": amount,
                "direction": direction,
                "counterparty": counterparty,
                "description": description,
                "account": account,
                "source": source,
                "hash": digest(day, clock, amount, direction, counterparty, description, account),
            }
        )
    return out


def parse_alipay(lines: List[str], account: str = "") -> List[Dict[str, object]]:
    found = _header_at(lines, ALIPAY_KEYS)
    if not found:
        raise LedgerError("支付宝账单里没找到表头（交易创建时间 / 交易对方 / 收/支）")
    index, header = found
    mapping = {
        "time": _column(header, "付款时间", "交易创建时间"),
        "day": _column(header, "交易创建时间", "付款时间"),
        "amount": _column(header, "金额（元）", "金额(元)", "金额"),
        "direction": _column(header, "收/支"),
        "counterparty": _column(header, "交易对方"),
        "description": _column(header, "商品名称", "商品说明"),
        "status": _column(header, "交易状态"),
    }
    rows = [row for row in csv.reader(io.StringIO("\n".join(lines[index + 1 :])))]
    return _parse_rows(header, rows, mapping, SOURCE_ALIPAY, account)


def parse_wechat(lines: List[str], account: str = "") -> List[Dict[str, object]]:
    found = _header_at(lines, WECHAT_KEYS)
    if not found:
        raise LedgerError("微信账单里没找到表头（交易时间 / 交易类型 / 交易对方 / 收/支）")
    index, header = found
    mapping = {
        "time": _column(header, "交易时间"),
        "amount": _column(header, "金额(元)", "金额（元）", "金额"),
        "direction": _column(header, "收/支"),
        "counterparty": _column(header, "交易对方"),
        "description": _column(header, "商品", "商品说明"),
        "status": _column(header, "当前状态", "交易状态"),
    }
    rows = [row for row in csv.reader(io.StringIO("\n".join(lines[index + 1 :])))]
    return _parse_rows(header, rows, mapping, SOURCE_WECHAT, account)


def parse_generic(lines: List[str], account: str = "") -> List[Dict[str, object]]:
    found = None
    for key in GENERIC_DATE_KEYS:
        found = _header_at(lines, (key,))
        if found:
            break
    if not found:
        raise LedgerError("通用 CSV 里没找到日期列（日期 / 交易时间 / date）")
    index, header = found
    amount_col = -1
    for key in GENERIC_AMOUNT_KEYS:
        amount_col = _column(header, key)
        if amount_col >= 0:
            break
    if amount_col < 0:
        raise LedgerError("通用 CSV 里没找到金额列（金额 / amount）")
    mapping = {
        "time": _column(header, "日期", "交易时间", "交易日期", "date", "Date"),
        "amount": amount_col,
        "direction": _column(header, "收/支", "收支", "类型", "方向"),
        "counterparty": _column(header, "对方", "商户", "交易对方", "对方名称"),
        "description": _column(header, "摘要", "备注", "说明", "商品", "描述", "description"),
        "status": _column(header, "状态", "交易状态"),
    }
    rows = [row for row in csv.reader(io.StringIO("\n".join(lines[index + 1 :])))]
    return _parse_rows(header, rows, mapping, SOURCE_GENERIC, account)


def detect_format(text: str, name: str = "") -> str:
    if "交易创建时间" in text:
        return SOURCE_ALIPAY
    if "微信昵称" in text or "微信支付" in text:
        return SOURCE_WECHAT
    return sniff(text, name)


def parse_file(path: str, fmt: str = "auto", account: str = "") -> List[Dict[str, object]]:
    text = read_text(path)
    kind = detect_format(text, os.path.basename(path)) if fmt == "auto" else fmt
    lines = text.splitlines()
    parsers = {"alipay": parse_alipay, "wechat": parse_wechat, "generic": parse_generic}
    if kind not in parsers:
        raise LedgerError("不支持的格式：%s（可选 alipay / wechat / generic）" % fmt)
    return parsers[kind](lines, account)
