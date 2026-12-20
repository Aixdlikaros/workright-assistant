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

"""生成 app/content/data/almanac.json（开发期脚本，不进 EXE）。

    python tools/build_almanac.py            # 生成
    python tools/build_almanac.py --verify   # 只校验已生成的文件

依赖 lunar_python（MIT，requirements-dev.txt）。
运行时不依赖它：程序只读这里生成的 JSON。

法定节假日是行政决定，不能推导。lunar_python 内置的表覆盖
2001-12-29 ~ 2027-10-09；此范围之外一律标记为非 official，
绝不编造未来安排。
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "app" / "content" / "data" / "almanac.json"

START = dt.date(2000, 1, 1)
END = dt.date(2100, 12, 31)

# 官方节假日表的真实覆盖区间（由 lunar_python HolidayUtil 数据解码得出）
HOLIDAY_FROM = dt.date(2001, 12, 29)
HOLIDAY_TO = dt.date(2027, 10, 9)

STATUS_OFFICIAL = 1
STATUS_PENDING = 2   # 该时段没有整理数据
STATUS_FUTURE = 3    # 尚未公布

STATUS_LEGEND = {
    "1": "official",
    "2": "pending",
    "3": "future",
}


def _status(day: dt.date) -> int:
    if day < HOLIDAY_FROM:
        return STATUS_PENDING
    if day > HOLIDAY_TO:
        return STATUS_FUTURE
    return STATUS_OFFICIAL


def _lunar_text(lunar) -> str:
    """农历展示文本：'冬月初二' / '闰六月十五'。"""
    month = lunar.getMonthInChinese()
    day = lunar.getDayInChinese()
    return f"{month}月{day}"


def build() -> dict:
    from lunar_python import Solar
    from lunar_python.util import HolidayUtil

    days: dict[str, list] = {}
    day = START
    while day <= END:
        solar = Solar.fromYmd(day.year, day.month, day.day)
        lunar = solar.getLunar()

        jieqi = lunar.getJieQi() or None

        festivals: list[str] = []
        # 只取传统节日与法定节日；getOtherFestivals() 会返回"世界青光眼日"
        # 这类国际日，放进日历纯属噪音，故不采集。
        for source in (solar.getFestivals(), lunar.getFestivals()):
            for item in source:
                if item and item not in festivals:
                    festivals.append(item)
        festival = "/".join(festivals[:2]) if festivals else None

        holiday_obj = HolidayUtil.getHoliday(day.year, day.month, day.day)
        holiday = None
        if holiday_obj is not None:
            holiday = {
                "n": holiday_obj.getName(),
                "w": bool(holiday_obj.isWork()),
                "t": holiday_obj.getTarget(),
            }

        status = _status(day)
        if status != STATUS_OFFICIAL:
            # 没有官方数据的日期，不允许带任何节假日标记
            holiday = None

        days[day.isoformat()] = [
            _lunar_text(lunar),
            jieqi,
            festival,
            holiday,
            status,
        ]
        day += dt.timedelta(days=1)

    # 年度覆盖情况，供界面提示与测试断言
    years: dict[str, dict] = {}
    for year in range(START.year, END.year + 1):
        first = max(dt.date(year, 1, 1), START)
        last = min(dt.date(year, 12, 31), END)
        if last < HOLIDAY_FROM:
            state = "pending"
        elif first > HOLIDAY_TO:
            state = "future"
        elif first >= HOLIDAY_FROM and last <= HOLIDAY_TO:
            state = "official"
        else:
            state = "partial"
        years[str(year)] = {"state": state}

    return {
        "schema": 1,
        "timezone": "Asia/Shanghai",
        "range": [START.isoformat(), END.isoformat()],
        "generated": dt.date.today().isoformat(),
        "generator": "tools/build_almanac.py",
        "status_legend": STATUS_LEGEND,
        "holiday_coverage": [HOLIDAY_FROM.isoformat(), HOLIDAY_TO.isoformat()],
        "sources": {
            "lunar": {"lib": "lunar_python", "version": _lib_version(), "license": "MIT",
                      "kind": "algorithm"},
            "jieqi": {"lib": "lunar_python", "version": _lib_version(), "license": "MIT",
                      "kind": "algorithm"},
            "holiday": {
                "kind": "official",
                "origin": "国务院办公厅节假日安排（经 lunar_python HolidayUtil 整理）",
                "coverage": [HOLIDAY_FROM.isoformat(), HOLIDAY_TO.isoformat()],
            },
        },
        "checked": {
            "years": [],
            "note": "尚未逐条人工比对国务院办公厅公告；比对后把年份填进 years",
        },
        "years": years,
        "days": days,
    }


def _lib_version() -> str:
    try:
        import lunar_python
        return getattr(lunar_python, "__version__", "unknown")
    except Exception:
        return "unknown"


def verify(path: Path = TARGET) -> int:
    """对已生成的文件做结构性校验，返回错误条数。"""
    import calendar as _cal

    data = json.loads(path.read_text(encoding="utf-8"))
    days = data["days"]
    errors: list[str] = []

    expected = (END - START).days + 1
    if len(days) != expected:
        errors.append(f"天数不对：{len(days)} != {expected}")

    # 每年 24 个节气
    per_year: dict[int, int] = {}
    for day_str, row in days.items():
        if row[1]:
            per_year[int(day_str[:4])] = per_year.get(int(day_str[:4]), 0) + 1
    for year in range(START.year, END.year + 1):
        if per_year.get(year, 0) != 24:
            errors.append(f"{year} 年节气数 {per_year.get(year, 0)} != 24")

    # 非 official 的日期不得带节假日
    bad = 0
    for day_str, row in days.items():
        if row[4] != STATUS_OFFICIAL and row[3] is not None:
            bad += 1
    if bad:
        errors.append(f"{bad} 个非 official 日期带了节假日标记")

    # 农历文本不能为空
    empty = sum(1 for row in days.values() if not row[0])
    if empty:
        errors.append(f"{empty} 天没有农历文本")

    print(f"文件：{path}  大小 {path.stat().st_size/1024/1024:.2f} MB")
    print(f"天数：{len(days)}  每年节气：{min(per_year.values())}~{max(per_year.values())}")
    if errors:
        for e in errors[:20]:
            print("  ✗", e)
        return len(errors)
    print("  ✓ 结构校验通过")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--verify", action="store_true", help="只校验已生成文件")
    args = parser.parse_args()

    if args.verify:
        return 1 if verify() else 0

    data = build()
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    TARGET.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")),
                      encoding="utf-8")
    print(f"已生成 {TARGET}  ({TARGET.stat().st_size/1024/1024:.2f} MB)")
    return 1 if verify(TARGET) else 0


if __name__ == "__main__":
    sys.exit(main())