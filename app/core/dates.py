# -*- coding: utf-8 -*-
# workright-assistant - labor rights assistant for ordinary workers
# Copyright (C) 2026 Aixdlikaros
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

"""日期工具。所有期限计算都走这里，避免时区与夏令时把一天算丢。

与原产品一致的两条口径：
1. 只有年月的输入（如 2026-08）按"次月首日"解释：工资所属月 2026-08 意味着
   这笔钱应在 8 月之后的某个发薪日支付，按 8 月 1 日起算会把期限算早一个月。
2. 按年计算期间时开始当日不计入，届满日为起算日加一年；闰日落回当月最后一天。
"""

from __future__ import annotations

import calendar
import datetime as dt
import re


def parse_date(raw) -> dt.date | None:
    if raw is None or raw == "":
        return None
    if isinstance(raw, dt.datetime):
        return raw.date()
    if isinstance(raw, dt.date):
        return raw
    text = str(raw).strip()
    if not text:
        return None
    m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", text)
    if m:
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if 1 <= mo <= 12 and 1 <= d <= 31:
            try:
                return dt.date(y, mo, d)
            except ValueError:
                return None
        return None
    m = re.fullmatch(r"(\d{4})-(\d{1,2})", text)
    if m:
        y, mo = int(m.group(1)), int(m.group(2)) + 1
        if mo > 12:
            y, mo = y + 1, mo - 12
        return dt.date(y, mo, 1)
    return None


def iso(value: dt.date | None) -> str:
    return value.isoformat() if value else ""


def cn_date(value: dt.date | None) -> str:
    if not value:
        return "—"
    return f"{value.year}年{value.month}月{value.day}日"


def cn_date_short(value: dt.date | None) -> str:
    if not value:
        return "—"
    return f"{value.month}月{value.day}日"


def add_days(value: dt.date, days: int) -> dt.date:
    return value + dt.timedelta(days=days)


def add_months(value: dt.date, months: int) -> dt.date:
    total = (value.month - 1) + months
    year = value.year + total // 12
    month = total % 12 + 1
    day = min(value.day, calendar.monthrange(year, month)[1])
    return dt.date(year, month, day)


def add_years(value: dt.date, years: int) -> dt.date:
    year = value.year + years
    day = min(value.day, calendar.monthrange(year, value.month)[1])
    return dt.date(year, value.month, day)


def diff_days(start: dt.date, end: dt.date) -> int:
    return (end - start).days


def month_matrix(year: int, month: int, *, start_sunday: bool = True) -> list[list[dt.date]]:
    """返回刚好覆盖整月的 6×7 日期矩阵，周日为首列。"""
    first = dt.date(year, month, 1)
    weekday = (first.weekday() + 1) % 7  # 周一=0 → 周日=0
    if start_sunday:
        offset = weekday
    else:
        offset = first.weekday()
    start = first - dt.timedelta(days=offset)
    return [[start + dt.timedelta(days=r * 7 + c) for c in range(7)] for r in range(6)]


WEEKDAY_NAMES = ["周日", "周一", "周二", "周三", "周四", "周五", "周六"]


def weekday_name(value: dt.date) -> str:
    return WEEKDAY_NAMES[(value.weekday() + 1) % 7]


def friendly_day(value: dt.date, today: dt.date | None = None) -> str:
    today = today or dt.date.today()
    delta = (value - today).days
    if delta == 0:
        return "今天"
    if delta == 1:
        return "明天"
    if delta == 2:
        return "后天"
    if delta == -1:
        return "昨天"
    return weekday_name(value)