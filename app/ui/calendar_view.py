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

"""中间的维权日历。

月历是一块连续画布，不是一堆悬浮卡片：
* 一周七列等宽，日期格之间用细线分隔，整块区域连成一篇；
* 日期数字、事件标签、今天标记、选中状态全部在一个 paintEvent 里画，
  避免几十个控件互相挤，缩放窗口时也不会错位；
* 同一天的事件按行堆叠，放不下时最后一行显示"+N 项"，不会出现文字重叠。
"""

from __future__ import annotations

import datetime as dt

from PySide6.QtCore import QPoint, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..core import dates as D
from ..core import services
from ..core.constants import (
    KIND_COLORS,
    KIND_LABELS,
    RISK_COLORS,
    STATUS_COLORS,
    STATUS_LABELS,
)
from . import icons, theme
from .widgets import FlowLayout, label, scroll_area, tool_button

CHIP_H = 17
CHIP_GAP = 3
HEADER_H = 26
DAY_NUM_H = 26


def _soft(kind: str) -> str:
    return theme.SEMANTIC.get(f"{kind}_soft", "#F2F3F5")


class MonthCanvas(QWidget):
    day_selected = Signal(object)
    day_activated = Signal(object)
    event_activated = Signal(int)
    month_step = Signal(int)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMinimumSize(520, 380)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self._year = dt.date.today().year
        self._month = dt.date.today().month
        self._rows = 6
        self._matrix: list[list[dt.date]] = self._build_matrix()
        self._selected = dt.date.today()
        self._today = dt.date.today()
        self._events: dict[dt.date, list] = {}
        self._highlight_ids: set[int] = set()
        self._hover_chip: int | None = None
        self._hover_day: dt.date | None = None
        self._chips: list[tuple[QRect, int]] = []
        self._cells: dict[dt.date, QRect] = {}
        self._search = ""

    # ------------------------------------------------------------ 数据
    def _build_matrix(self) -> list[list[dt.date]]:
        import calendar as _calendar

        first_day = dt.date(self._year, self._month, 1)
        offset = (first_day.weekday() + 1) % 7  # 周日在第一列
        days_in_month = _calendar.monthrange(self._year, self._month)[1]
        needed = -(-(offset + days_in_month) // 7)
        # 该月实际需要的行数：5 行能放下，就不必再摆一整行下个月
        self._rows = 5 if needed <= 5 else 6
        start = first_day - dt.timedelta(days=offset)
        return [
            [start + dt.timedelta(days=r * 7 + c) for c in range(7)]
            for r in range(self._rows)
        ]

    def set_month(self, year: int, month: int) -> None:
        self._year, self._month = year, month
        self._matrix = self._build_matrix()
        self.update()

    def set_events(self, events_by_day: dict[dt.date, list]) -> None:
        self._events = events_by_day
        self.update()

    def set_selected(self, day: dt.date) -> None:
        self._selected = day
        self.update()

    def set_today(self, day: dt.date) -> None:
        self._today = day
        self.update()

    def set_highlight(self, ids: set[int]) -> None:
        self._highlight_ids = ids
        self.update()

    def set_search(self, text: str) -> None:
        self._search = (text or "").strip().lower()
        self.update()

    def selected_date(self) -> dt.date:
        return self._selected

    # ------------------------------------------------------------ 布局
    def _geometry(self) -> tuple[float, float, float, float]:
        grid_top = HEADER_H
        cell_w = self.width() / 7.0
        cell_h = (self.height() - grid_top) / max(1, self._rows)
        return 0.0, float(grid_top), cell_w, cell_h

    def _cell_rect(self, day: dt.date) -> QRect:
        if not self._cells:
            self._compute_cells()
        return self._cells.get(day, QRect())

    def _compute_cells(self) -> None:
        x0, y0, cw, ch = self._geometry()
        self._cells = {}
        for row in range(self._rows):
            for col in range(7):
                rect = QRect(int(x0 + col * cw), int(y0 + row * ch), int(cw), int(ch))
                if row == self._rows - 1:
                    rect.setBottom(self.height() - 1)
                if col == 6:
                    rect.setRight(self.width() - 1)
                self._cells[self._matrix[row][col]] = rect

    # ------------------------------------------------------------ 绘制
    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.TextAntialiasing, True)
        self._compute_cells()
        self._chips = []
        width = self.width()
        height = self.height()

        painter.fillRect(self.rect(), QColor(theme.color("surface")))

        # 星期表头
        header_font = theme.app_font(theme.TYPE["small"], 600)
        painter.setFont(header_font)
        for index, name in enumerate(D.WEEKDAY_NAMES):
            col_w = width / 7.0
            color = theme.color("text_tertiary")
            if index in (0, 6):
                color = theme.color("text_secondary")
            painter.setPen(QColor(color))
            painter.drawText(
                QRectF(index * col_w, 0, col_w, HEADER_H),
                Qt.AlignCenter,
                name,
            )
        painter.setPen(QPen(QColor(theme.color("border")), 1))
        painter.drawLine(0, HEADER_H - 1, width, HEADER_H - 1)

        # 日期格
        for row in range(self._rows):
            for col in range(7):
                day = self._matrix[row][col]
                self._paint_cell(painter, day, self._cells[day])

        painter.end()

    def _paint_cell(self, painter: QPainter, day: dt.date, rect: QRect) -> None:
        in_month = day.month == self._month
        is_today = day == self._today
        is_selected = day == self._selected
        is_hover = day == self._hover_day

        # 背景
        if in_month:
            if is_selected:
                painter.fillRect(rect, QColor(theme.color("accent_tint")))
            elif is_hover:
                painter.fillRect(rect, QColor(theme.color("surface_sunken")))
            else:
                painter.fillRect(rect, QColor(theme.color("surface")))
        else:
            painter.fillRect(rect, QColor(theme.color("surface_alt")))

        # 分隔线（连续画布的关键：只有细线，没有卡片边框）
        painter.setPen(QPen(QColor(theme.color("border_soft")), 1))
        painter.drawLine(rect.left(), rect.top(), rect.right(), rect.top())
        painter.drawLine(rect.left(), rect.top(), rect.left(), rect.bottom())

        if is_selected:
            painter.setPen(QPen(QColor(theme.color("accent")), 1.4))
            painter.setBrush(Qt.NoBrush)
            painter.drawRect(rect.adjusted(1, 1, -1, -1))

        # 日期数字
        num_font = theme.app_font(theme.TYPE["body"] + 1, 600 if in_month else 400)
        painter.setFont(num_font)
        cy = rect.top() + 16
        cx = rect.left() + 10
        if is_today:
            diameter = 22
            circle = QRectF(cx - 3, cy - 12, diameter, diameter)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(theme.color("accent")))
            painter.drawEllipse(circle)
            painter.setPen(QColor("#FFFFFF"))
            painter.drawText(
                QRectF(cx + 1, cy - 11, diameter - 6, diameter - 2), Qt.AlignCenter, str(day.day)
            )
        else:
            color = theme.color("text") if in_month else theme.color("text_disabled")
            if is_selected:
                color = theme.color("accent")
            painter.setPen(QColor(color))
            painter.drawText(
                QRectF(cx, cy - 11, 28, 20), Qt.AlignLeft | Qt.AlignVCenter, str(day.day)
            )

        # 事件标签
        events = self._events.get(day, [])
        if not events:
            return
        chip_x = rect.left() + 6
        chip_w = rect.width() - 12
        y = rect.top() + DAY_NUM_H + 4
        available = rect.bottom() - 6 - y
        if chip_w < 40 or available < CHIP_H:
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
            painter.drawText(
                QRect(chip_x + 2, y, chip_w - 4, CHIP_H),
                Qt.AlignLeft | Qt.AlignVCenter,
                f"+{overflow} 项",
            )

    def _paint_chip(self, painter: QPainter, event, rect: QRect, alpha: float) -> None:
        kind = event.kind
        accent = KIND_COLORS.get(kind, theme.color("text_secondary"))
        painter.save()
        painter.setOpacity(alpha)
        path = QPainterPath()
        path.addRoundedRect(QRectF(rect), 3.5, 3.5)
        painter.fillPath(path, QColor(_soft(kind)))

        # 左侧细条：颜色的冗余提示，色盲用户靠文字也能读
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(accent))
        painter.drawRoundedRect(QRectF(rect.left(), rect.top() + 2, 2.5, rect.height() - 4), 1.2, 1.2)

        title = event.title or "未命名事件"
        metrics = QFontMetrics(theme.app_font(theme.TYPE["micro"]))
        text_w = rect.width() - 13
        if event.kind == "deadline":
            prefix = "期限 "
            title = prefix + title
        text = metrics.elidedText(title, Qt.ElideRight, text_w)
        font = theme.app_font(theme.TYPE["micro"], 500)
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
        painter.drawText(
            QRectF(rect.left() + 8, rect.top(), text_w, rect.height()),
            Qt.AlignLeft | Qt.AlignVCenter,
            text,
        )
        self._chips.append((rect, event.id))
        painter.restore()

    # ------------------------------------------------------------ 交互
    def _day_at(self, pos: QPoint) -> dt.date | None:
        for day, rect in self._cells.items():
            if rect.contains(pos):
                return day
        return None

    def _chip_at(self, pos: QPoint) -> int | None:
        for rect, event_id in self._chips:
            if rect.contains(pos):
                return event_id
        return None

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        pos = event.position().toPoint()
        chip = self._chip_at(pos)
        day = self._day_at(pos)
        if chip != self._hover_chip or day != self._hover_day:
            self._hover_chip = chip
            self._hover_day = day
            self.setCursor(Qt.PointingHandCursor if chip is not None else Qt.ArrowCursor)
            self.update()

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover_chip = None
        self._hover_day = None
        self.unsetCursor()
        self.update()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() != Qt.LeftButton:
            return
        pos = event.position().toPoint()
        chip = self._chip_at(pos)
        if chip is not None:
            self.event_activated.emit(chip)
            return
        day = self._day_at(pos)
        if day is not None:
            self._selected = day
            self.day_selected.emit(day)
            self.update()

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802
        if event.button() != Qt.LeftButton:
            return
        pos = event.position().toPoint()
        if self._chip_at(pos) is not None:
            return
        day = self._day_at(pos)
        if day is not None:
            self.day_activated.emit(day)

    def wheelEvent(self, event) -> None:  # noqa: N802
        if event.angleDelta().y() == 0:
            return
        self.month_step.emit(-1 if event.angleDelta().y() > 0 else 1)
        event.accept()

    def keyPressEvent(self, event) -> None:  # noqa: N802
        key = event.key()
        delta = {Qt.Key_Left: -1, Qt.Key_Right: 1, Qt.Key_Up: -7, Qt.Key_Down: 7}.get(key)
        if delta is not None:
            new_day = self._selected + dt.timedelta(days=delta)
            self._selected = new_day
            self.day_selected.emit(new_day)
            if new_day.month != self._month:
                self.month_step.emit(1 if new_day > self._selected else -1)
            self.update()
            return
        if key == Qt.Key_PageUp:
            self.month_step.emit(-1)
            return
        if key == Qt.Key_PageDown:
            self.month_step.emit(1)
            return
        super().keyPressEvent(event)

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(760, 480)


class DayStrip(QFrame):
    """日历下方的"当天安排"：选中某天时，把这一天的事一件件列出来。"""

    event_activated = Signal(int)
    add_requested = Signal(object)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("SubtleBand")
        self.setFixedHeight(92)
        self._day = dt.date.today()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(14, 8, 14, 8)
        outer.setSpacing(6)

        head = QHBoxLayout()
        head.setSpacing(8)
        self._title = label("", "CardTitle")
        self._meta = label("", "Faint")
        self._add = tool_button("plus", "在这一天添加事件", size=24, icon_size=14)
        self._add.clicked.connect(lambda: self.add_requested.emit(self._day))
        head.addWidget(self._title)
        head.addWidget(self._meta)
        head.addStretch(1)
        head.addWidget(self._add)
        outer.addLayout(head)

        self._flow_host = QWidget()
        self._flow = FlowLayout(self._flow_host, margin=0, spacing=6)
        self._flow_host.setMinimumHeight(36)
        self._flow_host.setMaximumHeight(44)
        outer.addWidget(self._flow_host)
        self._empty = label("这一天还没有记录。双击日历格子也可以直接添加。", "Faint")
        outer.addWidget(self._empty)

    def set_day(self, day: dt.date, events: list) -> None:
        self._day = day
        self._title.setText(f"{day.month} 月 {day.day} 日")
        self._meta.setText(f"{D.weekday_name(day)} · {len(events)} 项记录" if events else D.weekday_name(day))
        while self._flow.count():
            item = self._flow.takeAt(0)
            widget = item.widget() if item else None
            if widget is not None:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()
        self._empty.setVisible(not events)
        self._flow_host.setVisible(bool(events))
        for event in events[:12]:
            chip = self._event_chip(event)
            self._flow.addWidget(chip)
        if len(events) > 12:
            more = label(f"+{len(events) - 12} 项", "Faint")
            self._flow.addWidget(more)

    def _event_chip(self, event) -> QWidget:
        btn = QPushButton()
        btn.setCursor(Qt.PointingHandCursor)
        btn.setFixedHeight(26)
        btn.setProperty("variant", "ghost")
        title = event.title
        kind = event.kind
        color = KIND_COLORS.get(kind, theme.color("text_secondary"))
        btn.setText(f"  {title}")
        btn.setIcon(icons.icon("dot", color=color, size=8))
        btn.setStyleSheet(
            f"QPushButton {{ background: {_soft(kind)}; border: 1px solid transparent; "
            f"border-radius: 5px; color: {color}; padding: 0 8px; font-size: {theme.TYPE['small']}px; }}"
            f"QPushButton:hover {{ border-color: {color}; }}"
        )
        btn.setToolTip(
            f"{KIND_LABELS.get(kind, '')} · {STATUS_LABELS.get(event.status, '')}\n{event.title}"
        )
        btn.clicked.connect(lambda _=False, eid=event.id: self.event_activated.emit(eid))
        return btn


class AgendaView(QWidget):
    """时间线视图：把当月事件按日期纵向排开，适合快速通读。"""

    event_activated = Signal(int)
    add_requested = Signal(object)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(0)
        self._scroll = scroll_area(self._build_container())
        self._layout.addWidget(self._scroll)
        self._body = self._scroll.widget().layout()

    def _build_container(self) -> QWidget:
        host = QWidget()
        host.setObjectName("PageBody")
        layout = QVBoxLayout(host)
        layout.setContentsMargins(16, 12, 16, 24)
        layout.setSpacing(0)
        layout.addStretch(1)
        self._host = host
        self._body = layout
        return host

    def set_events(self, year: int, month: int, events: list, issue_title: str = "") -> None:
        while self._body.count():
            item = self._body.takeAt(0)
            if item.widget():
                item.widget().hide()
                item.widget().setParent(None)
                item.widget().deleteLater()
            elif item.layout():
                self._clear_layout(item.layout())
        if not events:
            from .widgets import EmptyState

            empty = EmptyState(
                "这个月还没有记录",
                "添加事件后，这里会按日期顺序列出。也可以切回月历，点某一天再添加。",
                "calendar",
            )
            more = QPushButton("添加事件")
            more.setProperty("variant", "primary")
            more.setFixedHeight(30)
            more.clicked.connect(lambda: self.add_requested.emit(dt.date(year, month, 1)))
            empty.add_action(more)
            self._body.addWidget(empty)
            self._body.addStretch(1)
            return

        current_day = None
        for event in events:
            day = services.event_display_date(event)
            if day and day != current_day:
                current_day = day
                self._body.addWidget(self._day_header(day))
            self._body.addWidget(self._event_row(event))
        self._body.addStretch(1)

    def _clear_layout(self, layout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

    def _day_header(self, day: dt.date) -> QWidget:
        host = QWidget()
        host.setFixedHeight(34)
        layout = QHBoxLayout(host)
        layout.setContentsMargins(4, 10, 4, 0)
        layout.setSpacing(8)
        title = label(f"{day.month} 月 {day.day} 日", "CardTitle")
        meta = label(D.weekday_name(day), "Faint")
        layout.addWidget(title)
        layout.addWidget(meta)
        layout.addStretch(1)
        return host

    def _event_row(self, event) -> QWidget:
        host = QFrame()
        host.setObjectName("CardFlat")
        host.setCursor(Qt.PointingHandCursor)
        host.setFixedHeight(58)
        host.mousePressEvent = lambda _e, eid=event.id: self.event_activated.emit(eid)  # type: ignore[attr-defined]
        layout = QHBoxLayout(host)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(10)

        stripe = QFrame()
        stripe.setFixedWidth(3)
        stripe.setStyleSheet(
            f"background: {KIND_COLORS.get(event.kind, theme.color('text_secondary'))}; border-radius: 2px;"
        )
        layout.addWidget(stripe)

        text_box = QVBoxLayout()
        text_box.setSpacing(2)
        title = label(event.title, "Body")
        title.setStyleSheet("font-weight: 600;")
        meta = label(
            f"{KIND_LABELS.get(event.kind, '')} · {STATUS_LABELS.get(event.status, '')}"
            + (f" · {event.issue.title}" if event.issue else " · 未关联劳动问题"),
            "Faint",
        )
        text_box.addWidget(title)
        text_box.addWidget(meta)
        layout.addLayout(text_box, 1)

        if event.evidence:
            layout.addWidget(label(f"证据 {len(event.evidence)}", "Faint"))
        if event.kind in ("todo", "deadline") and event.status != "done":
            color = KIND_COLORS.get(event.kind)
            host.setStyleSheet(f"QFrame#CardFlat {{ border-left: 0; }}")
            host.setToolTip(f"{KIND_LABELS.get(event.kind)}：{event.title}")
        return host