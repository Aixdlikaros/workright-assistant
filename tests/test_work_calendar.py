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

"""主页月历（WorkCalendar）的渲染与交互测试。"""

from __future__ import annotations

import datetime as dt
import types

import pytest

from app.ui import theme
from app.ui.work_calendar import WorkCalendar, rows_needed


def make_events(year: int, month: int, plan: dict[int, int]) -> dict[dt.date, list]:
    kinds = ["fact", "action", "deadline", "notice", "todo"]
    data: dict[dt.date, list] = {}
    eid = 1
    for day_of_month, count in plan.items():
        day = dt.date(year, month, min(day_of_month, 28))
        items = []
        for index in range(count):
            items.append(types.SimpleNamespace(
                id=eid, kind=kinds[index % len(kinds)],
                title=f"事件 {eid}", status="open",
            ))
            eid += 1
        data[day] = items
    return data


@pytest.fixture()
def calendar(qt_app):
    # 只给控件本身设样式：全局 setStyleSheet 会连带重新 polish 其它测试
    # 残留的整棵窗口树，单次就要 6~12 秒。
    widget = WorkCalendar()
    widget.setStyleSheet(theme.build_qss(theme.PRESETS[0]))
    widget.resize(760, 480)
    widget.show()
    qt_app.processEvents()
    yield widget
    widget.close()
    widget.deleteLater()
    qt_app.processEvents()


def settle(widget, rounds: int = 5):
    from PySide6.QtWidgets import QApplication

    for _ in range(rounds):
        QApplication.processEvents()
    widget.repaint()
    for _ in range(rounds):
        QApplication.processEvents()


# ---------------------------------------------------------------- 基础
def test_rows_needed_matches_calendar_math():
    # 2026-12-01 是周二，31 天 → 需要 5 行
    assert rows_needed(2026, 12) == 5
    # 2026-08-01 是周六，31 天 → 需要 6 行
    assert rows_needed(2026, 8) == 6


def test_five_row_month_only_draws_five_rows(calendar):
    calendar.set_month(2026, 12)
    settle(calendar)
    assert len(calendar._cell_rects) == 5 * 7, len(calendar._cell_rects)


def test_six_row_month_draws_six_rows(calendar):
    calendar.set_month(2026, 8)
    settle(calendar)
    assert len(calendar._cell_rects) == 6 * 7, len(calendar._cell_rects)


def test_sunday_is_first_column(calendar):
    from PySide6.QtCore import Qt

    assert calendar.firstDayOfWeek() == Qt.Sunday
    calendar.set_month(2026, 12)
    settle(calendar)
    # 2026-12-01 周二：第一格应是 11-29（周日）
    first_cell = min(calendar._cell_rects.items(), key=lambda kv: (kv[1].top(), kv[1].left()))
    assert first_cell[0] == dt.date(2026, 11, 29), first_cell[0]


def test_weekend_header_is_not_red(calendar):
    from PySide6.QtCore import Qt

    expected = theme.color("text_secondary").upper()
    for day in (Qt.Saturday, Qt.Sunday):
        color = calendar.weekdayTextFormat(day).foreground().color().name().upper()
        assert color == expected, f"{day} 表头颜色 {color}"


def test_custom_header_replaces_native_one(calendar):
    from PySide6.QtWidgets import QCalendarWidget

    assert calendar.horizontalHeaderFormat() == QCalendarWidget.NoHorizontalHeader
    assert calendar.isNavigationBarVisible() is False


# ---------------------------------------------------------------- 状态
def test_today_and_selected_are_tracked(calendar):
    calendar.set_month(2026, 12)
    calendar.set_today(dt.date(2026, 12, 20))
    calendar.set_selected(dt.date(2026, 12, 11))
    settle(calendar)

    assert calendar._today == dt.date(2026, 12, 20)
    assert calendar.selected_date() == dt.date(2026, 12, 11)
    # 非本月日期也在绘制范围内
    assert dt.date(2026, 11, 29) in calendar._cell_rects
    assert dt.date(2027, 1, 2) in calendar._cell_rects


def test_almanac_second_line_is_available(calendar):
    from app.core import almanac

    info = almanac.day_info(dt.date(2026, 12, 21))
    assert info is not None
    assert info.second_line


# ---------------------------------------------------------------- 交互
def test_day_click_emits_selected_date(calendar):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    calendar.set_month(2026, 12)
    calendar.set_events({})
    settle(calendar)

    target = dt.date(2026, 12, 9)
    rect = calendar._cell_rects[target]
    got: list[dt.date] = []
    calendar.day_selected.connect(got.append)

    viewport = calendar._view.viewport()
    QTest.mouseClick(viewport, Qt.LeftButton, Qt.NoModifier, rect.center())
    settle(calendar)

    assert got and got[-1] == target, got


def test_event_click_emits_event_id(calendar):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    calendar.set_month(2026, 12)
    calendar.set_events(make_events(2026, 12, {11: 1}))
    settle(calendar)

    assert calendar._chip_rects, "没有绘制出事件条"
    rect, event_id = calendar._chip_rects[0]
    got: list[int] = []
    calendar.event_activated.connect(got.append)

    QTest.mouseClick(calendar._view.viewport(), Qt.LeftButton, Qt.NoModifier, rect.center())
    settle(calendar)
    assert got == [event_id], got


def test_wheel_emits_month_step(calendar):
    from PySide6.QtCore import QPoint, QPointF, Qt
    from PySide6.QtGui import QWheelEvent
    from PySide6.QtWidgets import QApplication

    calendar.set_month(2026, 12)
    settle(calendar)

    steps: list[int] = []
    calendar.month_step.connect(steps.append)

    viewport = calendar._view.viewport()
    event = QWheelEvent(QPointF(viewport.rect().center()),
                        QPointF(viewport.mapToGlobal(viewport.rect().center())),
                        QPoint(0, 0), QPoint(0, 120),
                        Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False)
    QApplication.sendEvent(viewport, event)
    settle(calendar)
    assert steps == [-1], steps


def test_keyboard_moves_selection_by_one_day(calendar):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    calendar.set_month(2026, 12)
    calendar.set_selected(dt.date(2026, 12, 11))
    settle(calendar)

    QTest.keyClick(calendar._view.viewport(), Qt.Key_Right)
    settle(calendar)
    assert calendar.selected_date() == dt.date(2026, 12, 12)


def test_overflow_hint_when_too_many_events(calendar):
    calendar.resize(520, 400)
    calendar.set_month(2026, 12)
    calendar.set_events(make_events(2026, 12, {15: 9}))
    settle(calendar)
    # 9 条事件不可能全部画出，画出来的必须少于 9
    assert len(calendar._chip_rects) < 9


# ---------------------------------------------------------------- 主题
@pytest.mark.parametrize("preset", [p.key for p in theme.PRESETS])
def test_all_five_presets_render(qt_app, preset):
    from PySide6.QtWidgets import QApplication

    original_theme = theme.current()
    try:
        target = next(p for p in theme.PRESETS if p.key == preset)
        theme.CURRENT = target

        widget = WorkCalendar()
        widget.setStyleSheet(theme.build_qss(target))
        widget.resize(760, 480)
        widget.show()
        widget.set_month(2026, 12)
        widget.set_today(dt.date(2026, 12, 20))
        widget.set_selected(dt.date(2026, 12, 11))
        widget.set_events(make_events(2026, 12, {11: 2, 15: 4}))
        settle(widget)

        image = widget.grab().toImage()
        assert image.width() > 300 and image.height() > 300
        # 不允许整块是默认灰/黑：取格子区域左上角像素，应接近主题 surface
        pixel = image.pixelColor(40, 120).name().upper()
        surface = theme.color("surface").upper()
        assert pixel == surface or pixel == theme.color("accent_tint").upper(), \
            f"{preset} 格子背景异常：{pixel}"

        widget.close()
        widget.deleteLater()
        QApplication.processEvents()
    finally:
        theme.CURRENT = original_theme


# ---------------------------------------------------------------- 特性开关
def test_feature_switch_defaults_to_new_widget(monkeypatch):
    from app.ui.calendar_view import MonthCanvas
    from app.ui.pages.calendar_page import _make_calendar

    monkeypatch.delenv("WORKRIGHTS_LEGACY_CALENDAR", raising=False)
    assert isinstance(_make_calendar(), WorkCalendar)

    monkeypatch.setenv("WORKRIGHTS_LEGACY_CALENDAR", "1")
    assert isinstance(_make_calendar(), MonthCanvas)