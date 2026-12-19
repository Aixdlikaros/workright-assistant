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

"""右侧时间线：当前劳动问题的事件脉络。

它是一条连续的纵向线，不是一堆互不相干的卡片：
* 左侧一条贯穿的竖线与节点圆点构成"时间轴"；
* 右侧同一行放日期、标题、类型、状态与说明，视觉上连成一段叙述；
* 按月份插入分隔行，长列表也不会失去时间感。
"""

from __future__ import annotations

import datetime as dt

from PySide6.QtCore import QPoint, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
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
    KINDS,
    RISK_COLORS,
    STATUS_COLORS,
    STATUS_LABELS,
)
from . import icons, theme
from .widgets import EmptyState, button, label, scroll_area, tool_button

RAIL_X = 16


class TimelineCanvas(QWidget):
    event_selected = Signal(int)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self._items: list[tuple[str, object]] = []  # ("month", date) | ("event", event)
        self._rows: list[tuple[QRect, object]] = []
        self._hover: int | None = None
        self._focused: int | None = None

    def set_events(self, events: list) -> None:
        items: list[tuple[str, object]] = []
        last_month = None
        for event in events:
            day = services.event_display_date(event)
            if day is None:
                continue
            key = (day.year, day.month)
            if key != last_month:
                items.append(("month", day))
                last_month = key
            items.append(("event", event))
        self._items = items
        self._rows = []
        self.updateGeometry()
        self.update()

    def set_focused(self, event_id: int | None) -> None:
        self._focused = event_id
        self.update()

    def _row_height(self, event) -> int:
        return 74 if (event.description or "").strip() else 62

    def sizeHint(self) -> QSize:  # noqa: N802
        height = 8
        for kind, payload in self._items:
            height += 34 if kind == "month" else self._row_height(payload)
        return QSize(280, max(120, height + 12))

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.TextAntialiasing, True)
        painter.fillRect(self.rect(), QColor(theme.color("surface")))

        x_rail = RAIL_X
        y = 8
        rows: list[tuple[QRect, object]] = []
        # 先算出行位置，再画竖线，保证线穿过所有节点
        positions: list[tuple[str, object, int, int]] = []
        for kind, payload in self._items:
            height = 34 if kind == "month" else self._row_height(payload)
            positions.append((kind, payload, y, height))
            y += height
        total_bottom = y

        # 竖线
        painter.setPen(QPen(QColor(theme.color("border")), 1.4))
        painter.drawLine(x_rail, 18, x_rail, max(20, total_bottom - 16))

        for kind, payload, top, height in positions:
            if kind == "month":
                self._paint_month(painter, payload, top, height)
                continue
            rows.append((QRect(0, top, self.width(), height), payload))
            self._paint_event(painter, payload, top, height)
        self._rows = rows
        painter.end()

    def _paint_month(self, painter: QPainter, day: dt.date, top: int, height: int) -> None:
        font = theme.app_font(theme.TYPE["micro"], 600)
        painter.setFont(font)
        painter.setPen(QColor(theme.color("text_tertiary")))
        text = f"{day.year} 年 {day.month} 月"
        metrics = QFontMetrics(font)
        width = metrics.horizontalAdvance(text) + 8
        painter.fillRect(QRect(0, top, self.width(), height), QColor(theme.color("surface")))
        painter.drawText(QRect(RAIL_X - 4, top + 8, width, 18), Qt.AlignLeft | Qt.AlignVCenter, text)
        pen = QPen(QColor(theme.color("border_soft")), 1)
        painter.setPen(pen)
        painter.drawLine(RAIL_X + width + 6, top + 17, self.width() - 10, top + 17)

    def _paint_event(self, painter: QPainter, event, top: int, height: int) -> None:
        hovered = self._hover == event.id
        focused = self._focused == event.id
        row = QRectF(2, top + 2, self.width() - 8, height - 4)
        if hovered or focused:
            path = QPainterPath()
            path.addRoundedRect(row, 7, 7)
            painter.fillPath(
                path, QColor(theme.color("accent_tint") if focused else theme.color("surface_sunken"))
            )
        color = QColor(KIND_COLORS.get(event.kind, theme.color("text_secondary")))
        cy = top + 18
        # 节点：外圈白底 + 实心点，压在竖线上
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(theme.color("surface")))
        painter.drawEllipse(QRectF(RAIL_X - 5.5, cy - 5.5, 11, 11))
        painter.setBrush(color)
        if event.kind == "deadline":
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(color, 1.8))
            painter.drawEllipse(QRectF(RAIL_X - 4.5, cy - 4.5, 9, 9))
            painter.setPen(Qt.NoPen)
            painter.setBrush(color)
            painter.drawEllipse(QRectF(RAIL_X - 1.6, cy - 1.6, 3.2, 3.2))
        else:
            painter.drawEllipse(QRectF(RAIL_X - 4, cy - 4, 8, 8))

        text_left = RAIL_X + 14
        text_width = self.width() - text_left - 12
        if text_width < 60:
            return

        # 第一行：日期 + 类型
        day = services.event_display_date(event)
        date_text = f"{day.month}月{day.day}日 {D.weekday_name(day)}" if day else "日期未填"
        date_font = theme.app_font(theme.TYPE["micro"], 600)
        painter.setFont(date_font)
        painter.setPen(QColor(theme.color("text_tertiary")))
        painter.drawText(QRect(text_left, top + 8, 104, 16), Qt.AlignLeft | Qt.AlignVCenter, date_text)

        kind_text = KIND_LABELS.get(event.kind, "")
        status_text = STATUS_LABELS.get(event.status, "")
        meta = f"{kind_text} · {status_text}"
        if event.kind == "deadline":
            remaining = (day - dt.date.today()).days if day else None
            if remaining is not None and event.status != "done":
                meta = f"期限 · 剩 {remaining} 天" if remaining >= 0 else f"期限 · 已过 {abs(remaining)} 天"
        meta_font = theme.app_font(theme.TYPE["micro"])
        painter.setFont(meta_font)
        painter.setPen(QColor(theme.color("text_tertiary")))
        metrics = QFontMetrics(meta_font)
        painter.drawText(
            QRect(text_left + 108, top + 8, max(20, text_width - 108), 16),
            Qt.AlignLeft | Qt.AlignVCenter,
            metrics.elidedText(meta, Qt.ElideRight, max(20, text_width - 108)),
        )

        # 第二行：标题
        title_font = theme.app_font(theme.TYPE["body"], 600)
        painter.setFont(title_font)
        painter.setPen(QColor(theme.color("text")))
        title = event.title or "未命名事件"
        if event.kind == "deadline" and event.status != "done":
            title = "⚠ " + title
        painter.drawText(
            QRect(text_left, top + 26, text_width, 18),
            Qt.AlignLeft | Qt.AlignVCenter,
            QFontMetrics(title_font).elidedText(title, Qt.ElideRight, text_width),
        )

        # 第三行：说明或线索
        if height >= 74:
            desc_font = theme.app_font(theme.TYPE["small"])
            painter.setFont(desc_font)
            painter.setPen(QColor(theme.color("text_secondary")))
            text = (event.description or "").replace("\n", " ").strip()
            if not text:
                parts = []
                if event.evidence:
                    parts.append(f"关联证据 {len(event.evidence)} 份")
                if event.issue:
                    parts.append(event.issue.title)
                text = " · ".join(parts)
            painter.drawText(
                QRect(text_left, top + 46, text_width, 17),
                Qt.AlignLeft | Qt.AlignVCenter,
                QFontMetrics(desc_font).elidedText(text, Qt.ElideRight, text_width),
            )

        # 证据角标
        if event.evidence and height < 74:
            badge_font = theme.app_font(theme.TYPE["micro"])
            painter.setFont(badge_font)
            painter.setPen(QColor(theme.color("text_tertiary")))
            painter.drawText(
                QRect(text_left, top + 44, text_width, 14),
                Qt.AlignLeft | Qt.AlignVCenter,
                f"关联证据 {len(event.evidence)} 份",
            )

    # ------------------------------------------------------------ 交互
    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        pos = event.position().toPoint()
        hit = None
        for rect, payload in self._rows:
            if rect.contains(pos):
                hit = payload.id
                break
        if hit != self._hover:
            self._hover = hit
            self.setCursor(Qt.PointingHandCursor if hit else Qt.ArrowCursor)
            self.update()

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = None
        self.unsetCursor()
        self.update()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() != Qt.LeftButton:
            return
        pos = event.position().toPoint()
        for rect, payload in self._rows:
            if rect.contains(pos):
                self.event_selected.emit(payload.id)
                return


class TimelinePanel(QWidget):
    """右侧面板：问题切换 + 排序 + 类型筛选 + 连续时间线。"""

    event_selected = Signal(int)
    issue_changed = Signal(object)
    add_requested = Signal()
    collapse_requested = Signal()
    filter_changed = Signal()

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setObjectName("TimelinePane")
        self.setMinimumWidth(286)
        self.setMaximumWidth(420)
        self._issues: list = []
        self._events: list = []
        self._order_desc = False
        self._kinds: set[str] = set(KINDS)
        self._focused: int | None = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        header = QWidget()
        header.setObjectName("ToolbarBand")
        head_layout = QVBoxLayout(header)
        head_layout.setContentsMargins(14, 10, 10, 8)
        head_layout.setSpacing(6)

        top_row = QHBoxLayout()
        top_row.setSpacing(6)
        caption = label("当前劳动问题", "Micro")
        top_row.addWidget(caption)
        top_row.addStretch(1)
        self._order_btn = tool_button("sort-desc", "切换正序 / 倒序", size=24, icon_size=14)
        self._order_btn.clicked.connect(self._toggle_order)
        self._filter_btn = tool_button("filter", "按事件类型筛选", size=24, icon_size=14)
        self._filter_btn.clicked.connect(self._show_filter_menu)
        self._collapse_btn = tool_button("panel-right-close", "收起时间线，给日历更多空间", size=24, icon_size=14)
        self._collapse_btn.clicked.connect(self.collapse_requested.emit)
        top_row.addWidget(self._order_btn)
        top_row.addWidget(self._filter_btn)
        top_row.addWidget(self._collapse_btn)
        head_layout.addLayout(top_row)

        self._issue_combo = QComboBox()
        self._issue_combo.setFixedHeight(30)
        self._issue_combo.currentIndexChanged.connect(self._on_issue_index)
        head_layout.addWidget(self._issue_combo)

        self._summary = label("", "Faint")
        self._summary.setWordWrap(False)
        head_layout.addWidget(self._summary)
        outer.addWidget(header)

        line = QFrame()
        line.setObjectName("Divider")
        line.setFixedHeight(1)
        outer.addWidget(line)

        self._canvas = TimelineCanvas()
        self._canvas.event_selected.connect(self.event_selected.emit)
        self._scroll = scroll_area(self._canvas)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        outer.addWidget(self._scroll, 1)

        self._empty_host = QWidget()
        empty_layout = QVBoxLayout(self._empty_host)
        empty_layout.setContentsMargins(12, 12, 12, 12)
        self._empty = EmptyState(
            "还没有选中的劳动问题",
            "右侧只显示当前劳动问题的事件。先在「劳动问题」里新建一个，或在上面的下拉框中选择。",
            "briefcase",
        )
        create = button("新建劳动问题", "primary")
        create.clicked.connect(self.add_requested.emit)
        self._empty.add_action(create)
        empty_layout.addWidget(self._empty)
        outer.addWidget(self._empty_host, 1)
        self._empty_host.hide()

    # ------------------------------------------------------------ 数据
    def set_issues(self, issues: list, current_id: int | None) -> None:
        self._issues = issues
        self._issue_combo.blockSignals(True)
        self._issue_combo.clear()
        if not issues:
            self._issue_combo.addItem("尚未创建劳动问题", None)
        else:
            for issue in issues:
                self._issue_combo.addItem(issue.title, issue.id)
            if current_id is not None:
                index = self._issue_combo.findData(current_id)
                if index >= 0:
                    self._issue_combo.setCurrentIndex(index)
        self._issue_combo.blockSignals(False)
        self._update_empty_state()

    def current_issue_id(self) -> int | None:
        return self._issue_combo.currentData()

    def set_events(self, events: list, issue_title: str = "") -> None:
        self._events = events
        self._canvas.set_events(events)
        self._canvas.setMinimumHeight(self._canvas.sizeHint().height())
        self._canvas.setMaximumHeight(self._canvas.sizeHint().height())
        done = sum(1 for e in events if e.status == "done")
        if events:
            self._summary.setText(f"共 {len(events)} 条记录 · 已完成 {done} 条")
            self._summary.setToolTip(f"{issue_title}：共 {len(events)} 条，已完成 {done} 条")
        else:
            self._summary.setText("还没有记录" if issue_title else "")
            self._summary.setToolTip(issue_title)
        self._update_empty_state()

    def set_focused(self, event_id: int | None) -> None:
        self._focused = event_id
        self._canvas.set_focused(event_id)

    def focus_event(self, event_id: int) -> None:
        self._canvas.set_focused(event_id)
        for index, (_kind, payload) in enumerate(self._canvas._items):
            if getattr(payload, "id", None) == event_id:
                # 滚动到可视区域
                top = 8 + sum(
                    34 if k == "month" else self._canvas._row_height(p)
                    for k, p in self._canvas._items[:index]
                )
                self._scroll.verticalScrollBar().setValue(max(0, top - 60))
                break

    def _update_empty_state(self) -> None:
        no_issue = not self._issues
        has_issue = self.current_issue_id() is not None
        show_empty = no_issue or not has_issue
        self._scroll.setVisible(not show_empty)
        self._empty_host.setVisible(show_empty)
        if show_empty:
            if no_issue:
                self._empty.set_text(
                    "还没有劳动问题",
                    "可以先只用日历记录事件；要在这里看到某个问题的完整脉络时，再新建劳动问题并把事件关联过去。",
                    "briefcase",
                )
            else:
                self._empty.set_text(
                    "请选择一个劳动问题",
                    "时间线只显示当前选中问题的记录，避免不同问题混在一起。",
                    "briefcase",
                )

    # ------------------------------------------------------------ 交互
    def _on_issue_index(self, index: int) -> None:
        self._update_empty_state()
        self.issue_changed.emit(self.current_issue_id())

    def _toggle_order(self) -> None:
        self._order_desc = not self._order_desc
        self._order_btn.setIcon(
            icons.icon(
                "sort-asc" if self._order_desc else "sort-desc",
                color=theme.color("text_secondary"),
                size=14,
            )
        )
        self.filter_changed.emit()

    def _show_filter_menu(self) -> None:
        menu = QMenu(self)
        for kind in KINDS:
            action = menu.addAction(KIND_LABELS.get(kind, kind))
            action.setCheckable(True)
            action.setChecked(kind in self._kinds)
            action.triggered.connect(lambda checked, k=kind: self._toggle_kind(k, checked))
        menu.addSeparator()
        menu.addAction("全选").triggered.connect(self._select_all_kinds)
        menu.exec(self._filter_btn.mapToGlobal(QPoint(0, self._filter_btn.height() + 2)))

    def _toggle_kind(self, kind: str, checked: bool) -> None:
        if checked:
            self._kinds.add(kind)
        else:
            self._kinds.discard(kind)
            if not self._kinds:
                self._kinds = set(KINDS)
        self._filter_btn.setToolTip(
            "按事件类型筛选（当前：" + "、".join(KIND_LABELS[k] for k in KINDS if k in self._kinds) + "）"
        )
        self.filter_changed.emit()

    def _select_all_kinds(self) -> None:
        self._kinds = set(KINDS)
        self.filter_changed.emit()

    @property
    def order_desc(self) -> bool:
        return self._order_desc

    @property
    def kinds(self) -> set[str]:
        return self._kinds