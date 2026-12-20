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

"""历法数据表的结构与语义校验。

覆盖：天数完整、每年 24 节气、农历非空、法定节假日只在 official 区间、
2028 年后不编造节假日、普通周末不出现休/班、已知日期抽查、越界行为。
"""

from __future__ import annotations

import datetime as dt
import json

import pytest

from app.core import almanac
from app.core.almanac import STATUS_FUTURE, STATUS_OFFICIAL, STATUS_PENDING

RAW = json.loads(almanac.ALMANAC_FILE.read_text(encoding="utf-8"))
DAYS = RAW["days"]

JIEQI_NAMES = {
    "立春", "雨水", "惊蛰", "春分", "清明", "谷雨",
    "立夏", "小满", "芒种", "夏至", "小暑", "大暑",
    "立秋", "处暑", "白露", "秋分", "寒露", "霜降",
    "立冬", "小雪", "大雪", "冬至", "小寒", "大寒",
}


def test_covers_full_range_without_gaps():
    start, end = dt.date(2000, 1, 1), dt.date(2100, 12, 31)
    expected = (end - start).days + 1
    assert len(DAYS) == expected == 36890

    # 键必须连续
    day = start
    while day <= end:
        assert day.isoformat() in DAYS, f"缺少 {day}"
        day += dt.timedelta(days=1)


def test_every_year_has_24_solar_terms():
    per_year: dict[int, list[str]] = {}
    for key, row in DAYS.items():
        if row[1]:
            per_year.setdefault(int(key[:4]), []).append(row[1])
    for year in range(2000, 2101):
        names = per_year.get(year, [])
        assert len(names) == 24, f"{year} 年节气数 {len(names)}"
        assert set(names) == JIEQI_NAMES, f"{year} 年节气名称不符：{set(names) ^ JIEQI_NAMES}"


def test_solar_terms_are_14_to_16_days_apart():
    days = sorted(dt.date.fromisoformat(k) for k, v in DAYS.items() if v[1])
    gaps = [(b - a).days for a, b in zip(days, days[1:])]
    assert min(gaps) >= 14 and max(gaps) <= 16, (min(gaps), max(gaps))


def test_every_day_has_lunar_text():
    missing = [k for k, v in DAYS.items() if not v[0]]
    assert not missing, f"{len(missing)} 天没有农历，例如 {missing[:3]}"


def test_lunar_month_and_day_look_sane():
    for key, row in DAYS.items():
        text = row[0]
        assert text.endswith("月") is False
        assert "月" in text, f"{key} 农历格式异常：{text}"
        month_part, day_part = text.split("月", 1)
        assert 1 <= len(month_part) <= 3
        assert day_part, f"{key} 缺日"


def test_holiday_only_inside_official_range():
    """非 official 的日期一律不得带节假日标记（不编造）。"""
    violations = [k for k, v in DAYS.items() if v[4] != STATUS_OFFICIAL and v[3] is not None]
    assert not violations, f"{len(violations)} 天越界带节假日，例如 {violations[:3]}"


def test_no_holiday_data_after_coverage():
    from_to = dt.date(2027, 10, 10)
    later = [k for k in DAYS if k >= from_to.isoformat()]
    assert later, "2027-10-10 之后应当有日期"
    assert all(DAYS[k][3] is None for k in later), "2027-10-10 之后出现了节假日数据"
    assert all(DAYS[k][4] == STATUS_FUTURE for k in later)


def test_no_holiday_data_before_coverage():
    until = dt.date(2001, 12, 28)
    earlier = [k for k in DAYS if k <= until.isoformat()]
    assert earlier
    assert all(DAYS[k][3] is None for k in earlier)
    assert all(DAYS[k][4] == STATUS_PENDING for k in earlier)


def test_known_holidays_are_present():
    """几个确定无疑的日期，锁定数据没有整体错位。"""
    spring = almanac.day_info(dt.date(2024, 2, 10))      # 2024 春节初一
    assert spring is not None
    assert spring.holiday is not None and not spring.holiday.work
    assert "春节" in spring.holiday.name

    national = almanac.day_info(dt.date(2024, 10, 1))     # 国庆
    assert national.holiday is not None
    assert "国庆" in national.holiday.name


def test_ordinary_weekend_has_no_badge():
    """普通周末不能出现「休」。"""
    day = dt.date(2024, 3, 2)          # 周六，非节假日
    info = almanac.day_info(day)
    assert info is not None
    assert info.badge is None, f"{day} 是普通周末却显示角标 {info.badge}"


def test_makeup_workday_has_ban_badge():
    """找到任意一个调休上班日，断言显示「班」。"""
    found = None
    for key, row in DAYS.items():
        if row[3] and row[3]["w"]:
            found = dt.date.fromisoformat(key)
            break
    assert found is not None, "数据里没有任何调休上班日，可疑"
    info = almanac.day_info(found)
    assert info.badge == "班"


def test_out_of_range_returns_none():
    assert almanac.day_info(dt.date(1999, 12, 31)) is None
    assert almanac.day_info(dt.date(2101, 1, 1)) is None


def test_second_line_priority():
    """第二行优先显示节气，其次节日，最后农历日。"""
    for key, row in DAYS.items():
        if row[1]:
            info = almanac.day_info(dt.date.fromisoformat(key))
            assert info.second_line == row[1]
            break

    for key, row in DAYS.items():
        if not row[1] and row[2]:
            info = almanac.day_info(dt.date.fromisoformat(key))
            assert info.second_line == row[2]
            break

    info = almanac.day_info(dt.date(2024, 3, 6))       # 无节气无节日的普通日
    assert info is not None
    assert info.second_line == info.lunar


def test_month_infos_returns_every_day_of_month():
    rows = almanac.month_infos(2026, 2)
    assert len(rows) == 28
    assert all(isinstance(k, dt.date) for k in rows)


def test_meta_reports_real_coverage():
    meta = almanac.meta()
    assert meta is not None
    assert meta.range_start == dt.date(2000, 1, 1)
    assert meta.range_end == dt.date(2100, 12, 31)
    assert meta.holiday_to == dt.date(2027, 10, 9)
    assert "2027" in almanac.coverage_note()


def test_generated_field_is_date_only():
    """生成时间必须是纯日期，不含时刻/时区——避免 CST/UTC 混入。"""
    generated = RAW["generated"]
    assert len(generated) == 10
    dt.date.fromisoformat(generated)


def test_timezone_declared():
    assert RAW["timezone"] == "Asia/Shanghai"