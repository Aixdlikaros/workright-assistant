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

"""历法数据查表（农历 / 节气 / 节日 / 法定节假日）。

数据来自 app/content/data/almanac.json，由 tools/build_almanac.py 离线生成。
运行时**不依赖任何历法库**，也不会联网。

法定节假日是国务院公布的行政安排，不能计算。表里只有
2001-12-29 ~ 2027-10-09 这一段是 official，其余日期 status 为
pending / future，`holiday` 恒为 None——不编造未来放假安排。
"""

from __future__ import annotations

import datetime as dt
import json
from dataclasses import dataclass
from functools import lru_cache

from .content import DATA_DIR

ALMANAC_FILE = DATA_DIR / "almanac.json"

STATUS_OFFICIAL = 1
STATUS_PENDING = 2
STATUS_FUTURE = 3


@dataclass(frozen=True)
class Holiday:
    name: str
    work: bool        # True 表示调休上班
    target: str


@dataclass(frozen=True)
class DayInfo:
    day: dt.date
    lunar: str
    jieqi: str | None
    festival: str | None
    holiday: Holiday | None
    status: int

    @property
    def is_official(self) -> bool:
        """该日期是否有官方节假日数据覆盖。"""
        return self.status == STATUS_OFFICIAL

    @property
    def badge(self) -> str | None:
        """格子右上角角标：休 / 班。只有 official 日期才有。"""
        if not self.is_official or self.holiday is None:
            return None
        return "班" if self.holiday.work else "休"

    @property
    def second_line(self) -> str:
        """格子里第二行文字：节气 > 节日 > 农历日。"""
        return self.jieqi or self.festival or self.lunar


@dataclass(frozen=True)
class AlmanacMeta:
    range_start: dt.date
    range_end: dt.date
    holiday_from: dt.date | None
    holiday_to: dt.date | None
    generated: str
    checked_years: tuple[int, ...]


_cache_data: dict | None = None
_cache_days: dict[str, DayInfo] = {}


def _data() -> dict:
    global _cache_data
    if _cache_data is None:
        try:
            _cache_data = json.loads(ALMANAC_FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            _cache_data = {}
    return _cache_data


def available() -> bool:
    return bool(_data().get("days"))


def meta() -> AlmanacMeta | None:
    data = _data()
    if not data:
        return None
    rng = data.get("range") or ["2000-01-01", "2100-12-31"]
    cov = data.get("holiday_coverage") or [None, None]
    checked = (data.get("checked") or {}).get("years") or []
    return AlmanacMeta(
        range_start=dt.date.fromisoformat(rng[0]),
        range_end=dt.date.fromisoformat(rng[1]),
        holiday_from=dt.date.fromisoformat(cov[0]) if cov[0] else None,
        holiday_to=dt.date.fromisoformat(cov[1]) if cov[1] else None,
        generated=str(data.get("generated") or ""),
        checked_years=tuple(int(y) for y in checked),
    )


@lru_cache(maxsize=4096)
def day_info(day: dt.date) -> DayInfo | None:
    """某天的历法信息；超出数据范围返回 None（界面据此提示，不静默乱算）。"""
    key = day.isoformat()
    cached = _cache_days.get(key)
    if cached is not None:
        return cached
    row = (_data().get("days") or {}).get(key)
    if not row:
        return None
    lunar, jieqi, festival, holiday_raw, status = (list(row) + [None] * 5)[:5]
    holiday = None
    if holiday_raw:
        holiday = Holiday(
            name=str(holiday_raw.get("n") or ""),
            work=bool(holiday_raw.get("w")),
            target=str(holiday_raw.get("t") or ""),
        )
    info = DayInfo(
        day=day,
        lunar=str(lunar or ""),
        jieqi=jieqi or None,
        festival=festival or None,
        holiday=holiday,
        status=int(status or STATUS_PENDING),
    )
    _cache_days[key] = info
    return info


def month_infos(year: int, month: int) -> dict[dt.date, DayInfo]:
    import calendar as _calendar

    result: dict[dt.date, DayInfo] = {}
    days = _calendar.monthrange(year, month)[1]
    for index in range(days):
        day = dt.date(year, month, index + 1)
        info = day_info(day)
        if info is not None:
            result[day] = info
    return result


def coverage_note() -> str:
    """给界面用的数据覆盖说明（没有数据时为空串）。"""
    m = meta()
    if m is None:
        return ""
    if m.holiday_to is None:
        return "历法数据未生成"
    return (f"法定节假日数据截至 {m.holiday_to.year} 年 "
            f"{m.holiday_to.month} 月，其后安排以国务院办公厅公告为准")


def clear_cache() -> None:
    """测试用：清掉已加载的数据。"""
    global _cache_data
    _cache_data = None
    _cache_days.clear()
    day_info.cache_clear()