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

"""主页月历：QCalendarWidget + 重写 paintCell。

为什么不再自绘整块画布：日期网格、翻页、键盘移动、跨月都是 QCalendarWidget
已有的能力，自己重写一遍只会多出 500 行要维护。这里只接管"格子里画什么"。

三个必须做的调整（缺一个就会退化）：
1. setHorizontalHeaderFormat(NoHorizontalHeader)：原生星期表头恒占视口 1/7，
   在 720p 下会把每格压到 66px，事件条放不下；关掉后自绘 26px 表头。
2. view.setRowHidden(5, needs<=5)：5 行能放下的月份不摆第 6 行，
   和原 MonthCanvas 的行数策略一致。
3. setWeekdayTextFormat：原生周末是红色，与主题冲突。
"""

from __future__ import annotations

import calendar as _calendar
import datetime as dt

from PySide6.QtCore import QDate, QEvent, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QPainter,
    QPainterPath,
    QPen,
    QTextCharFormat,
)
from PySide6.QtWidgets import QCalendarWidget, QSizePolicy, QTableView

from ..core import almanac, dates as D
from ..core.constants import KIND_COLORS
from . import theme

CHIP_H = 17
CHIP_GAP = 3
HEADER_H = 26
DAY_NUM_H = 26


def _soft(kind: str) -> str:
    return theme.SEMANTIC.get(f"{kind}_soft", "#F2F3F5")


def rows_needed(year: int, month: int) -> int:
    """该月按周日开头需要几行（5 或 6）。"""
    first = dt.date(year, month, 1)
    offset = (first.weekday() + 1) % 7          # 周日 = 0
    days = _calendar.monthrange(year, month)[1]
    return -(-(offset + days) // 7)


class WorkCalendar(QCalendarWidget):
    """与 MonthCanvas 接口一致，可直接替换。"""

    day_selected = Signal(object)
    day_activated = Signal(object)
    event_activated = Signal(int)
    month_step = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setGridVisible(False)
        self.setVerticalHeaderFormat(QCalendarWidget.NoVerticalHeader)
        self.setHorizontalHeaderFormat(QCalendarWidget.NoHorizontalHeader)
        self.setFirstDayOfWeek(Qt.Sunday)
        self.setNavigationBarVisible(False)
        self.setDateRange(QDate(2000, 1, 1), QDate(2100, 12, 31))
        self.setMinimumSize(520, 380)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMouseTracking(True)

        fmt = QTextCharFormat()
        fmt.setForeground(QColor(theme.color("text_secondary")))
        self.setWeekdayTextFormat(Qt.Saturday, fmt)
        self.setWeekdayTextFormat(Qt.Sunday, fmt)

        self._today = dt.date.today()
        self._selected = self._today
        self._events: dict[dt.date, list] = {}
        self._highlight_ids: set[int] = set()
        self._search = ""

        self._chip_rects: list[tuple[QRect, int]] = []
        self._cell_rects: dict[dt.date, QRect] = {}
        self._hover_day: dt.date | None = None
        self._hover_chip: int | None = None
        self._programmatic = False
        self._syncing = False
        self._row5_hidden: bool | None = None

        self._view: QTableView | None = self.findChild(QTableView)
        if self._view is not None:
            self._view.setMouseTracking(True)
            self._view.viewport().setMouseTracking(True)
            self._view.viewport().installEventFilter(self)

        # 给自绘表头让出空间：改内部布局的上边距，而不是 setGeometry。
        # 手动 setGeometry 会和 QCalendarWidget 的内部布局互相覆盖，
        # 形成 resize → setGeometry → 重排 → resize 的死循环。
        inner = self.layout()
        if inner is not None:
            inner.setContentsMargins(0, HEADER_H, 0, 0)

        self.selectionChanged.connect(self._on_selection_changed)
        self.activated.connect(self._on_activated)
        self.currentPageChanged.connect(self._on_page_changed)

    # ------------------------------------------------------------ 接口
    def set_month(self, year: int, month: int) -> None:
        self.setCurrentPage(year, month)

    def set_events(self, events_by_day: dict[dt.date, list]) -> None:
        self._events = events_by_day or {}
        self.updateCells()

    def set_selected(self, day: dt.date) -> None:
        self._programmatic = True
        try:
            self.setSelectedDate(QDate(day.year, day.month, day.day))
            self._selected = day
        finally:
            self._programmatic = False

    def set_today(self, day: dt.date) -> None:
        """QCalendarWidget 的"今天"取系统日期，不能改；这里维护影子日期。"""
        self._today = day
        self.updateCells()

    def set_highlight(self, ids: set[int]) -> None:
        self._highlight_ids = set(ids or ())
        self.updateCells()

    def set_search(self, text: str) -> None:
        self._search = (text or "").strip().lower()
        self.updateCells()

    def selected_date(self) -> dt.date:
        return self.selectedDate().toPython()

    # ------------------------------------------------------------ 事件
    def _date_at(self, pos) -> dt.date | None:
        for day, rect in self._cell_rects.items():
            if rect.contains(pos):
                return day
        return None

    def _chip_at(self, pos) -> int | None:
        for rect, event_id in self._chip_rects:
            if rect.contains(pos):
                return event_id
        return None

    def _on_selection_changed(self) -> None:
        if self._programmatic:
            return
        day = self.selectedDate().toPython()
        self._selected = day
        self.day_selected.emit(day)

    def _on_activated(self, qdate: QDate) -> None:
        self.day_activated.emit(qdate.toPython())

    def _on_page_changed(self, year: int, month: int) -> None:
        self._sync_rows()
        self.update()

    def eventFilter(self, obj, event):  # noqa: N802
        if self._view is None or obj is not self._view.viewport():
            return super().eventFilter(obj, event)

        kind = event.type()
        if kind == QEvent.MouseMove:
            pos = event.position().toPoint()
            chip = self._chip_at(pos)
            day = self._date_at(pos)
            if chip != self._hover_chip or day != self._hover_day:
                self._hover_chip = chip
                self._hover_day = day
                self._view.viewport().setCursor(
                    Qt.PointingHandCursor if chip is not None else Qt.ArrowCursor)
                self.updateCells()
        elif kind == QEvent.Leave:
            self._hover_chip = None
            self._hover_day = None
            self._view.viewport().unsetCursor()
            self.updateCells()
        elif kind == QEvent.MouseButtonRelease:
            pos = event.position().toPoint()
            chip = self._chip_at(pos)
            if chip is not None:
                self.event_activated.emit(chip)
                return True
        elif kind == QEvent.Wheel:
            delta = event.angleDelta().y()
            if delta:
                self.month_step.emit(-1 if delta > 0 else 1)
                return True
        return super().eventFilter(obj, event)

    def keyPressEvent(self, event) -> None:  # noqa: N802
        # 翻月统一走 month_step，让页面继续持有"当前月份"这个状态
        if event.key() == Qt.Key_PageUp:
            self.month_step.emit(-1)
            return
        if event.key() == Qt.Key_PageDown:
            self.month_step.emit(1)
            return
        super().keyPressEvent(event)

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(760, 480)

    # ------------------------------------------------------------ 布局
    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._sync_rows()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        QTimer.singleShot(0, self._sync_rows)

    def _sync_rows(self) -> None:
        if self._view is None or self._syncing:
            return
        needed = rows_needed(self.yearShown(), self.monthShown())
        hide = needed <= 5
        if self._row5_hidden == hide:
            return
        self._syncing = True
        try:
            self._view.setRowHidden(5, hide)
            self._row5_hidden = hide
        finally:
            self._syncing = False

    # ------------------------------------------------------------ 绘制
    def paintEvent(self, event) -> None:  # noqa: N802
        self._chip_rects = []
        self._cell_rects = {}
        super().paintEvent(event)

        painter = QPainter(self)
        painter.setRenderHint(QPainter.TextAntialiasing, True)
        painter.fillRect(QRect(0, 0, self.width(), HEADER_H),
                         QColor(theme.color("surface")))
        painter.setFont(theme.app_font(theme.TYPE["small"], 600))
        col_w = self.width() / 7.0
        for index, name in enumerate(D.WEEKDAY_NAMES):
            color = theme.color("text_secondary") if index in (0, 6) else theme.color("text_tertiary")
            painter.setPen(QColor(color))
            painter.drawText(QRectF(index * col_w, 0, col_w, HEADER_H),
                             Qt.AlignCenter, name)
        painter.setPen(QPen(QColor(theme.color("border")), 1))
        painter.drawLine(0, HEADER_H - 1, self.width(), HEADER_H - 1)
        painter.end()

    def paintCell(self, painter: QPainter, rect: QRect, date: QDate) -> None:  # noqa: N802
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.TextAntialiasing, True)

        day = date.toPython()
        in_month = (day.year == self.yearShown() and day.month == self.monthShown())
        is_selected = day == self._selected
        is_today = day == self._today
        is_hover = day == self._hover_day

        if is_selected:
            background = theme.color("accent_tint")
        elif is_hover and in_month:
            background = theme.color("surface_sunken")
        elif in_month:
            background = theme.color("surface")
        else:
            background = theme.color("surface_alt")
        painter.fillRect(rect, QColor(background))

        painter.setPen(QPen(QColor(theme.color("border_soft")), 1))
        painter.drawLine(rect.left(), rect.top(), rect.right(), rect.top())
        painter.drawLine(rect.left(), rect.top(), rect.left(), rect.bottom())

        if is_selected:
            painter.setPen(QPen(QColor(theme.color("accent")), 1.4))
            painter.setBrush(Qt.NoBrush)
            painter.drawRect(rect.adjusted(1, 1, -1, -1))

        # 日号
        painter.setFont(theme.app_font(theme.TYPE["body"] + 1, 600 if in_month else 400))
        cy = rect.top() + 16
        cx = rect.left() + 12
        if is_today:
            diameter = 22
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(theme.color("accent")))
            painter.drawEllipse(QRectF(cx - 3, cy - 12, diameter, diameter))
            painter.setPen(QColor("#FFFFFF"))
            painter.drawText(QRectF(cx + 1, cy - 11, diameter - 6, diameter - 2),
                             Qt.AlignCenter, str(day.day))
        else:
            color = theme.color("text") if in_month else theme.color("text_disabled")
            if is_selected:
                color = theme.color("accent")
            painter.setPen(QColor(color))
            painter.drawText(QRectF(cx, cy - 11, 28, 20),
                             Qt.AlignLeft | Qt.AlignVCenter, str(day.day))

        # 第二行：节气 / 节日 / 农历
        info = almanac.day_info(day)
        text_y = rect.top() + DAY_NUM_H - 6
        if info is not None and info.second_line:
            painter.setFont(theme.app_font(theme.TYPE["micro"], 500))
            emphasis = bool(info.jieqi or info.festival)
            painter.setPen(QColor(theme.color("accent") if emphasis
                                  else theme.color("text_secondary")))
            painter.drawText(QRectF(rect.left() + 11, text_y, rect.width() - 30, 14),
                             Qt.AlignLeft | Qt.AlignVCenter, info.second_line)

        # 右下角休/班角标
        if info is not None and info.badge:
            badge = info.badge
            painter.setFont(theme.app_font(theme.TYPE["micro"], 700))
            tone = (theme.color("danger") if badge == "休"
                    else theme.color("text_secondary"))
            painter.setPen(QColor(tone))
            painter.drawText(QRectF(rect.right() - 16, rect.top() + 4, 12, 12),
                             Qt.AlignRight | Qt.AlignTop, badge)

        self._cell_rects[day] = rect

        events = self._events.get(day, [])
        if not events:
            painter.restore()
            return

        chip_x = rect.left() + 6
        chip_w = rect.width() - 12
        y = rect.top() + DAY_NUM_H + 6
        available = rect.bottom() - 6 - y
        if chip_w < 40 or available < CHIP_H:
            painter.restore()
            return

        max_rows = max(1, int((available + CHIP_GAP) // (CHIP_H + CHIP_GAP)))
        visible = events
        overflow = 0
        if len(events) > max_rows:
            visible = events[: max_rows - 1] if max_rows > 1 else []
            overflow = len(events) - len(visible)

        alpha = 1.0 if in_month else 0.5
        for event in visible:
            self._paint_chip(painter, event, QRect(chip_x, y, chip_w, CHIP_H), alpha)
            y += CHIP_H + CHIP_GAP

        if overflow:
            painter.setFont(theme.app_font(theme.TYPE["micro"], 600))
            painter.setPen(QColor(theme.color("text_tertiary")))
            painter.drawText(QRectF(chip_x + 2, y, chip_w - 4, CHIP_H),
                             Qt.AlignLeft | Qt.AlignVCenter, f"+{overflow} 项")
        painter.restore()

    def _paint_chip(self, painter: QPainter, event, rect: QRect, alpha: float) -> None:
        kind = event.kind
        accent = KIND_COLORS.get(kind, theme.color("text_secondary"))
        painter.save()

        dimmed = bool(self._search) and self._search not in (event.title or "").lower()
        painter.setOpacity(alpha * (0.35 if dimmed else 1.0))

        path = QPainterPath()
        path.addRoundedRect(QRectF(rect), 3.5, 3.5)
        painter.fillPath(path, QColor(_soft(kind)))

        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(accent))
        painter.drawRoundedRect(
            QRectF(rect.left(), rect.top() + 2, 2.5, rect.height() - 4), 1.2, 1.2)

        title = event.title or "未命名事件"
        if kind == "deadline":
            title = "期限 " + title
        metrics = QFontMetrics(theme.app_font(theme.TYPE["micro"]))
        text = metrics.elidedText(title, Qt.ElideRight, rect.width() - 13)

        font: QFont = theme.app_font(theme.TYPE["micro"], 500)
        font.setItalic(event.status == "canceled")
        painter.setFont(font)

        color = QColor(accent)
        if event.status == "done":
            color = QColor(theme.color("text_tertiary"))
        if self._highlight_ids and event.id in self._highlight_ids:
            painter.setPen(QPen(QColor(theme.color("accent")), 1))
            painter.setBrush(Qt.NoBrush)
            painter.drawRoundedRect(QRectF(rect).adjusted(0.5, 0.5, -0.5, -0.5), 3.5, 3.5)
        painter.setPen(color)
        painter.drawText(QRectF(rect.left() + 8, rect.top(), rect.width() - 13, rect.height()),
                         Qt.AlignLeft | Qt.AlignVCenter, text)
        self._chip_rects.append((rect, event.id))
        painter.restore()