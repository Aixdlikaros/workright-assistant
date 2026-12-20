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

"""维权日历页：整个软件的核心工作区。

三栏结构里的中间一栏 + 右侧时间线。中间是连续月历画布，下方是当天安排；
右侧是当前劳动问题的动态时间线，互相联动：

* 点击时间线事件 → 日历跳到那一天并选中；
* 在日历里加/改/删事件 → 时间线与日历同时刷新；
* 切换劳动问题 → 日历过滤与时间线一起换；
* 没有劳动问题时仍然可以记录事件（右侧显示空状态说明如何关联）。
"""

from __future__ import annotations

import datetime as dt
import json

from PySide6.QtCore import QDate, QTimer, Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ...core import dates as D
from ...core import db as db_mod
from ...core import deadline as deadline_engine
from ...core import services
from ...core.constants import KIND_LABELS, KINDS, RISK_COLORS, SOURCE_LABELS
from .. import icons, theme
from ..calendar_view import AgendaView, DayStrip, MonthCanvas
from ..dialogs.deadline_dialog import DeadlineDialog
from ..dialogs.event_dialog import EventDialog
from ..dialogs.issue_dialog import IssueDialog
from ..timeline import TimelinePanel
from ..widgets import SearchBox, Segmented, button, label, scroll_area, tool_button
from ..work_calendar import WorkCalendar


def _make_calendar():
    """特性开关：默认用 QCalendarWidget 版；WORKRIGHTS_LEGACY_CALENDAR=1 回退旧画布。

    保留旧实现一整轮回归期，确认无问题后再删除 MonthCanvas。
    """
    import os

    if os.environ.get("WORKRIGHTS_LEGACY_CALENDAR") == "1":
        return MonthCanvas()
    return WorkCalendar()


class CalendarPage(QWidget):
    def __init__(self, context, parent: QWidget | None = None):
        super().__init__(parent)
        self.ctx = context
        self._year = dt.date.today().year
        self._month = dt.date.today().month
        self._selected = dt.date.today()
        self._search_text = ""
        self._view = "month"
        self._last_timeline_kinds = set(KINDS)

        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # ------------------------------------------------ 中间：日历
        center = QWidget()
        center.setObjectName("CalendarPane")
        self._center_layout = QVBoxLayout(center)
        self._center_layout.setContentsMargins(0, 0, 0, 0)
        self._center_layout.setSpacing(0)

        toolbar = QWidget()
        toolbar.setObjectName("ToolbarBand")
        toolbar_layout = QVBoxLayout(toolbar)
        toolbar_layout.setContentsMargins(16, 6, 14, 6)
        toolbar_layout.setSpacing(4)

        # 第一行：月份与切换；第二行：视图、搜索。窄窗口（1100）也不会挤在一起。
        bar = QHBoxLayout()
        bar.setSpacing(6)
        self._month_title = label("", "MonthTitle")
        self._month_title.setMinimumWidth(132)
        bar.addWidget(self._month_title)

        self._prev = tool_button("chevron-left", "上个月", size=30)
        self._next = tool_button("chevron-right", "下个月", size=30)
        self._prev.clicked.connect(lambda: self._step_month(-1))
        self._next.clicked.connect(lambda: self._step_month(1))
        bar.addWidget(self._prev)
        bar.addWidget(self._next)
        bar.addSpacing(4)

        today_btn = button("今天", "ghost")
        today_btn.clicked.connect(self._go_today)
        bar.addWidget(today_btn)
        bar.addStretch(1)

        self._deadline_btn = tool_button("clock", "期限计算器", size=30)
        self._deadline_btn.clicked.connect(self._open_deadline_calculator)
        bar.addWidget(self._deadline_btn)

        self._add_btn = button("新建事件", "primary", icon_name="plus")
        self._add_btn.clicked.connect(lambda: self.add_event())
        bar.addWidget(self._add_btn)
        toolbar_layout.addLayout(bar)

        bar2 = QHBoxLayout()
        bar2.setSpacing(8)
        self._view_seg = Segmented([("month", "月历"), ("agenda", "时间线")], current="month")
        self._view_seg.setFixedHeight(30)
        self._view_seg.changed.connect(self._switch_view)
        bar2.addWidget(self._view_seg)
        bar2.addStretch(1)
        self._search = SearchBox("搜索事件标题、说明、单位")
        self._search.setMinimumWidth(150)
        self._search.setMaximumWidth(300)
        self._search.setFixedHeight(30)
        self._search.textChanged.connect(self._on_search_text)
        bar2.addWidget(self._search, 1)
        toolbar_layout.addLayout(bar2)

        self._center_layout.addWidget(toolbar)

        self._deadline_band = QFrame()
        self._deadline_band.setObjectName("SubtleBand")
        self._deadline_band.setFixedHeight(40)
        band_layout = QHBoxLayout(self._deadline_band)
        band_layout.setContentsMargins(16, 0, 12, 0)
        band_layout.setSpacing(8)
        self._band_icon = QLabel()
        self._band_icon.setFixedSize(14, 14)
        band_layout.addWidget(self._band_icon)
        self._band_text = label("", "Faint")
        self._band_text.setWordWrap(False)
        band_layout.addWidget(self._band_text)
        self._band_chips = QHBoxLayout()
        self._band_chips.setSpacing(6)
        band_layout.addLayout(self._band_chips)
        band_layout.addStretch(1)
        self._center_layout.addWidget(self._deadline_band)

        self._stack = QStackedWidget()
        self._canvas_holder = QWidget()
        holder_layout = QVBoxLayout(self._canvas_holder)
        holder_layout.setContentsMargins(0, 0, 0, 0)
        holder_layout.setSpacing(0)
        self._canvas = _make_calendar()
        self._canvas.day_selected.connect(self._on_day_selected)
        self._canvas.day_activated.connect(self._on_day_activated)
        self._canvas.event_activated.connect(self._open_event_by_id)
        self._canvas.month_step.connect(self._step_month)
        holder_layout.addWidget(self._canvas, 1)
        self._stack.addWidget(self._canvas_holder)

        self._agenda = AgendaView()
        self._agenda.event_activated.connect(self._open_event_by_id)
        self._agenda.add_requested.connect(self.add_event)
        self._stack.addWidget(self._agenda)
        self._center_layout.addWidget(self._stack, 1)

        self._day_strip = DayStrip()
        self._day_strip.event_activated.connect(self._open_event_by_id)
        self._day_strip.add_requested.connect(self.add_event)
        self._center_layout.addWidget(self._day_strip)

        outer.addWidget(center, 1)
        self._outer = outer

        # ------------------------------------------------ 右侧：时间线
        self.timeline = TimelinePanel()
        self.timeline.event_selected.connect(self._jump_to_event)
        self.timeline.issue_changed.connect(self._on_timeline_issue)
        self.timeline.add_requested.connect(self._new_issue)
        self.timeline.collapse_requested.connect(self._collapse_timeline)
        self.timeline.filter_changed.connect(self.refresh)
        outer.addWidget(self.timeline)

        self._reopen = None
        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(220)
        self._debounce.timeout.connect(self.refresh)

        self.ctx.data_changed.connect(self.refresh)
        self.ctx.issue_changed.connect(lambda _id: self.refresh())
        self.ctx.theme_manager.changed.connect(lambda _t: self._refresh_theme_icons())

        self.refresh()

    # ------------------------------------------------------------ 数据刷新
    def refresh(self) -> None:
        session = self.ctx.session
        issues = services.list_issues(session)
        valid_ids = {issue.id for issue in issues}
        if self.ctx.current_issue_id not in valid_ids:
            preferred = None
            stored = None
            try:
                stored = db_mod.get_setting(session, "last_issue_id", "")
            except Exception:
                stored = ""
            if stored and stored.isdigit() and int(stored) in valid_ids:
                preferred = int(stored)
            elif issues:
                preferred = issues[0].id
            self.ctx.current_issue_id = preferred

        self.timeline.set_issues(issues, self.ctx.current_issue_id)
        issue_id = self.ctx.current_issue_id

        if self._last_timeline_kinds != self.timeline.kinds:
            self._last_timeline_kinds = set(self.timeline.kinds)
        kinds = [k for k in KINDS if k in self.timeline.kinds]

        # 日历：当前月份的整块矩阵
        matrix = D.month_matrix(self._year, self._month)
        start, end = matrix[0][0], matrix[-1][-1]
        month_events = services.list_events(
            session, issue_id=issue_id, kinds=kinds, text=self._search_text, start=start, end=end
        )
        by_day = services.events_by_day(month_events)
        self._canvas.set_month(self._year, self._month)
        self._canvas.set_events(by_day)
        self._canvas.set_selected(self._selected)
        self._canvas.set_today(dt.date.today())
        self._canvas.set_highlight(self._search_ids(month_events))

        # 当天安排（选中日可能在本月之外）
        day_events = services.list_events(
            session, issue_id=issue_id, kinds=kinds, text=self._search_text,
            start=self._selected, end=self._selected,
        )
        self._day_strip.set_day(self._selected, day_events)

        # 时间线：只显示当前劳动问题（没有选中问题时为空状态）
        if issue_id is not None:
            timeline_events = services.list_events(
                session, issue_id=issue_id, kinds=kinds, text=self._search_text
            )
            if self.timeline.order_desc:
                timeline_events = list(reversed(timeline_events))
            issue = services.get_issue(session, issue_id)
            self.timeline.set_events(timeline_events, issue.title if issue else "")
        else:
            self.timeline.set_events([], "")

        # 日程视图
        if self._view == "agenda":
            self._agenda.set_events(self._year, self._month, month_events)

        self._update_month_title()
        self._update_deadline_band(issue_id)
        self._update_search_highlight()

    def _search_ids(self, events: list) -> set[int]:
        if not self._search_text:
            return set()
        needle = self._search_text.lower()
        return {e.id for e in events if needle in (e.title or "").lower()}

    def _update_month_title(self) -> None:
        self._month_title.setText(f"{self._year} 年 {self._month} 月")
        today = dt.date.today()
        on_today = (today.year, today.month) == (self._year, self._month)
        self._prev.setToolTip("上个月")
        self._next.setToolTip("下个月")

    def _update_deadline_band(self, issue_id: int | None) -> None:
        session = self.ctx.session
        upcoming = services.upcoming_deadlines(session, days=30, issue_id=None)
        overdue = [e for e in upcoming if e.deadline_on and e.deadline_on < dt.date.today()]
        while self._band_chips.count():
            item = self._band_chips.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()
        reminders_on = True
        try:
            reminders_on = db_mod.get_setting(session, "reminders_enabled", "1") == "1"
        except Exception:
            reminders_on = True
        if not upcoming or not reminders_on:
            self._deadline_band.hide()
            return
        self._deadline_band.show()
        self._band_icon.setPixmap(
            icons.pixmap("alert-triangle", theme.color("danger") if overdue else theme.color("warn"), 14, 1.0)
        )
        self._band_text.setText(
            f"临近期限 {len(upcoming)} 项" + (f" · {len(overdue)} 项已到期" if overdue else "")
        )
        for event in upcoming[:4]:
            remaining = (event.deadline_on - dt.date.today()).days
            text = f"{event.title} · " + ("已过 %d 天" % abs(remaining) if remaining < 0 else "剩 %d 天" % remaining)
            chip = button(text, "ghost")
            chip.setFixedHeight(26)
            chip.setMaximumWidth(300)
            color = theme.color("danger") if remaining < 0 else (
                theme.color("warn") if remaining <= 7 else theme.color("text_secondary")
            )
            chip.setStyleSheet(
                f"QPushButton {{ color: {color}; font-size: {theme.TYPE['small']}px; min-height: 24px; "
                f"padding: 0 9px; border: 1px solid {theme.color('border')}; border-radius: 5px; "
                f"background: {theme.color('surface')}; }}"
                f"QPushButton:hover {{ border-color: {color}; background: {theme.color('surface')}; }}"
            )
            chip.clicked.connect(lambda _=False, eid=event.id: self._jump_to_deadline(eid))
            self._band_chips.addWidget(chip)

    def _jump_to_deadline(self, event_id: int) -> None:
        event = services.get_event(self.ctx.session, event_id)
        if event is not None and event.issue_id and event.issue_id != self.ctx.current_issue_id:
            self.ctx.set_current_issue(event.issue_id, broadcast=False)
            self.timeline.set_issues(services.list_issues(self.ctx.session), event.issue_id)
        self._jump_to_event(event_id)

    # ------------------------------------------------------------ 交互
    def _step_month(self, delta: int) -> None:
        month = self._month + delta
        year = self._year + (month - 1) // 12
        month = (month - 1) % 12 + 1
        self._year, self._month = year, month
        # 保持"日"尽量不变
        day = min(self._selected.day, 28)
        self._selected = dt.date(year, month, day)
        self.refresh()

    def _go_today(self) -> None:
        today = dt.date.today()
        self._year, self._month = today.year, today.month
        self._selected = today
        self.refresh()

    def _on_day_selected(self, day: dt.date) -> None:
        if (day.year, day.month) != (self._year, self._month):
            self._year, self._month = day.year, day.month
        self._selected = day
        self.refresh()

    def _on_day_activated(self, day: dt.date) -> None:
        self._selected = day
        self.add_event(day)

    def _on_search_text(self, text: str) -> None:
        self._search_text = text.strip()
        self._debounce.start()

    def _update_search_highlight(self) -> None:
        self._canvas.set_search(self._search_text)

    def _switch_view(self, key: str) -> None:
        self._view = key
        if key == "month":
            self._stack.setCurrentIndex(0)
            self._day_strip.show()
            self.refresh()
        else:
            self._stack.setCurrentIndex(1)
            self._day_strip.hide()
            self.refresh()

    def _on_timeline_issue(self, issue_id) -> None:
        self.ctx.set_current_issue(issue_id, broadcast=False)
        self.refresh()

    def _jump_to_event(self, event_id: int) -> None:
        event = services.get_event(self.ctx.session, event_id)
        if event is None:
            self.ctx.toast("这个事件已经被删除了。", "warn")
            self.refresh()
            return
        day = services.event_display_date(event)
        if day is None:
            self.ctx.toast("该事件还没有可用于日历的日期。", "warn")
            return
        self._year, self._month = day.year, day.month
        self._selected = day
        if self._view != "month":
            self._view_seg.set_current("month")
            self._switch_view("month")
        self.refresh()
        self._canvas.set_highlight({event_id})
        self.timeline.set_focused(event_id)

    # ------------------------------------------------------------ 事件增删改
    def add_event(self, day: dt.date | None = None) -> None:
        if not isinstance(day, dt.date):
            day = self._selected
        dialog = EventDialog(
            self.ctx.window or self,
            self.ctx.session,
            default_day=day,
            default_issue_id=self.ctx.current_issue_id,
        )
        if dialog.exec() and dialog.payload:
            data = dialog.payload
            if data.get("__delete__"):
                return
            if data.get("title"):
                services.create_event(self.ctx.session, data)
                self.ctx.commit(f"已添加：{data['title']}")
                day = data.get("occurred_on") or data.get("planned_on") or data.get("deadline_on")
                if day:
                    self._selected = day
                    self._year, self._month = day.year, day.month
                self.refresh()

    def _open_event_by_id(self, event_id: int) -> None:
        event = services.get_event(self.ctx.session, event_id)
        if event is None:
            self.refresh()
            return
        dialog = EventDialog(self.ctx.window or self, self.ctx.session, event=event)
        if not dialog.exec() or not dialog.payload:
            return
        payload = dialog.payload
        if payload.get("__delete__"):
            services.delete_event(self.ctx.session, event)
            self.ctx.commit("事件已删除，证据材料仍然保留。")
        else:
            services.update_event(self.ctx.session, event, payload)
            self.ctx.commit("事件已更新。")
        self.refresh()

    def _new_issue(self) -> None:
        dialog = IssueDialog(self.ctx.window or self, self.ctx.session)
        if dialog.exec() and dialog.payload and not dialog.payload.get("__delete__"):
            issue = services.create_issue(self.ctx.session, dialog.payload)
            self.ctx.commit(f"已创建劳动问题：{issue.title}")
            self.ctx.set_current_issue(issue.id)
            self.refresh()

    def _open_deadline_calculator(self) -> None:
        dialog = DeadlineDialog(self.ctx.window or self, self.ctx.session,
                                issue_id=self.ctx.current_issue_id, default_day=self._selected)
        if not dialog.exec() or dialog.result_value is None:
            return
        result = dialog.result_value
        title = f"{result.title}"
        data = {
            "title": title,
            "kind": "deadline",
            "category": "arbitration_limitation" if result.rule == "arbitration_limitation" else "other_deadline",
            "status": "planned",
            "issue_id": self.ctx.current_issue_id,
            "deadline_on": result.expiry,
            "planned_on": None,
            "occurred_on": None,
            "remind_enabled": True,
            "remind_on": D.add_days(result.expiry, -7) if result.expiry else None,
            "description": result.conclusion,
            "deadline_meta": json.dumps(result.to_meta(), ensure_ascii=False),
            "deadline_source": "statutory",
            "evidence_ids": [],
        }
        services.create_event(self.ctx.session, data)
        self.ctx.commit("期限已记录到日历，并在到期前提醒。")
        if result.expiry:
            self._year, self._month = result.expiry.year, result.expiry.month
            self._selected = result.expiry
        self.refresh()

    def _collapse_timeline(self) -> None:
        collapsed = self.timeline.isVisible()
        self.timeline.setVisible(not collapsed)
        self._show_expand_handle(collapsed)

    def _show_expand_handle(self, needed: bool) -> None:
        if not hasattr(self, "_expand_btn"):
            self._expand_btn = tool_button("panel-right-open", "展开时间线", size=30)
            self._expand_btn.clicked.connect(self._expand_timeline)
            self._outer.addWidget(self._expand_btn)
        self._expand_btn.setVisible(needed)

    def _expand_timeline(self) -> None:
        self.timeline.setVisible(True)
        self._expand_btn.setVisible(False)

    # ------------------------------------------------------------ 主题
    def _refresh_theme_icons(self) -> None:
        self._prev.setIcon(icons.icon("chevron-left", color=theme.color("text_secondary"), size=16))
        self._next.setIcon(icons.icon("chevron-right", color=theme.color("text_secondary"), size=16))
        self._deadline_btn.setIcon(icons.icon("clock", color=theme.color("text_secondary"), size=16))
        self.refresh()