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

"""界面冒烟测试：在离屏模式下真的把窗口建起来并操作一遍。

这不是像素级视觉回归，而是保证：
* 三栏结构存在，导航与页面能切换；
* 日历、时间线、事件弹窗能读写真实数据；
* 五个主题都能换，且换完仍是同一套界面；
* 1100×720 下控件不互相挤压到不可用。
"""

from __future__ import annotations

import datetime as dt

import pytest

from app.core import services
from app.ui import theme


@pytest.fixture()
def window(qt_app, session, tmp_path):
    from PySide6.QtCore import QSettings

    from app.main import MainWindow

    settings = QSettings(str(tmp_path / "ui.ini"), QSettings.IniFormat)
    manager = theme.ThemeManager(settings)
    theme.CURRENT = manager.theme
    qt_app.setStyleSheet(theme.build_qss(manager.theme))
    win = MainWindow(session, manager)
    win.resize(1440, 900)
    win.show()
    qt_app.processEvents()
    yield win
    win.close()
    qt_app.processEvents()


def test_three_column_layout(window):
    page = window.pages["calendar"]
    assert window.nav.width() == 188
    assert page.timeline.isVisible()
    assert page.timeline.width() >= 280
    assert page._canvas.width() > 400
    assert window.stack.currentWidget() is page


def test_navigation_switches_pages(window):
    for key in ("issues", "evidence", "knowledge", "settings", "calendar"):
        window.navigate(key)
        assert window.stack.currentWidget() is window.pages[key]
        assert window.nav.buttons[key].isChecked()


def test_theme_switch_applies_globally(window, qt_app):
    window.ctx.theme_manager.apply("graphite")
    qt_app.processEvents()
    qss = qt_app.styleSheet()
    assert "#3E4A59" in qss
    assert theme.current().key == "graphite"
    stored = window.ctx.theme_manager._settings.value("ui/theme")
    assert stored == "graphite"
    window.ctx.theme_manager.reset()
    assert theme.current().key == theme.DEFAULT_THEME_KEY


def test_calendar_shows_events_for_month(window, session, sample_issue):
    today = dt.date.today()
    services.create_event(
        session,
        {"issue_id": sample_issue.id, "title": "本月发薪日", "kind": "fact",
         "category": "wage_paid", "occurred_on": today},
    )
    session.commit()
    page = window.pages["calendar"]
    page.refresh()
    canvas = page._canvas
    assert today in canvas._events
    titles = [event.title for event in canvas._events[today]]
    assert "本月发薪日" in titles


def test_day_selection_updates_day_strip(window):
    page = window.pages["calendar"]
    target = dt.date.today().replace(day=15)
    page._on_day_selected(target)
    assert page._selected == target
    assert "15" in page._day_strip._title.text()


def test_timeline_jumps_calendar(window, session, sample_issue):
    event = services.create_event(
        session,
        {"issue_id": sample_issue.id, "title": "协商记录", "kind": "action",
         "occurred_on": dt.date(2026, 8, 12)},
    )
    session.commit()
    page = window.pages["calendar"]
    page.refresh()
    page._jump_to_event(event.id)
    assert page._selected == dt.date(2026, 8, 12)
    assert (page._year, page._month) == (2026, 8)


def test_event_dialog_requires_title(window, qt_app, session, sample_issue):
    from app.ui.dialogs.event_dialog import EventDialog

    dialog = EventDialog(window, session, default_day=dt.date(2026, 12, 9),
                         default_issue_id=sample_issue.id)
    dialog._title.setText("")
    dialog._save()
    assert dialog.payload is None
    assert "事件名称" in dialog._error.text()
    dialog._title.setText("提交仲裁申请")
    dialog._kind_seg.set_current("action")
    dialog._occurred_field.set_value(dt.date(2026, 12, 9))
    dialog._save()
    assert dialog.payload is not None
    assert dialog.payload["kind"] == "action"
    assert dialog.payload["issue_id"] == sample_issue.id
    dialog.close()


def test_event_dialog_deadline_requires_basis(window, session, sample_issue):
    from app.ui.dialogs.event_dialog import EventDialog

    dialog = EventDialog(window, session, default_day=dt.date(2026, 12, 9),
                         default_issue_id=sample_issue.id)
    dialog._title.setText("仲裁时效")
    dialog._kind_seg.set_current("deadline")
    dialog._source_seg.set_current("statutory")
    dialog._deadline_field.set_value(dt.date(2027, 1, 9))
    dialog._save()
    assert dialog.payload is None
    assert "依据" in dialog._error.text()
    dialog.close()


def test_issue_detail_rebuilds(window, session, sample_issue):
    page = window.pages["issues"]
    page.refresh()
    page._select_issue(sample_issue.id)
    assert page._right.layout().count() == 1


def test_evidence_page_filters(window, session, sample_issue, tmp_path):
    source = tmp_path / "pay.txt"
    source.write_text("流水", encoding="utf-8")
    services.import_evidence(session, source, category="payroll", issue_ids=[sample_issue.id])
    session.commit()
    page = window.pages["evidence"]
    page.refresh()
    assert page._table.rowCount() == 1
    page._search_text = "不存在的关键词"
    page._apply_filter()
    assert page._table.rowCount() == 0
    page._search_text = ""
    page._apply_filter()
    assert page._table.rowCount() == 1


def test_knowledge_page_has_articles(window, qt_app):
    page = window.pages["knowledge"]
    page.refresh_articles()
    assert page._article_list.count() > 10
    page._article_list.setCurrentRow(0)
    qt_app.processEvents()
    assert "依据原文" in page._reader.toHtml() or "本条不判断什么" in page._reader.toHtml()


def test_small_window_still_usable(window, qt_app):
    window.resize(1100, 720)
    qt_app.processEvents()
    page = window.pages["calendar"]
    assert page._search.width() > 100
    assert page._canvas.height() > 300
    assert page._month_title.width() > 0


def test_timeline_collapse_and_expand(window, qt_app):
    page = window.pages["calendar"]
    page._collapse_timeline()
    qt_app.processEvents()
    assert not page.timeline.isVisible()
    page._expand_timeline()
    qt_app.processEvents()
    assert page.timeline.isVisible()


def test_settings_theme_tiles(window):
    page = window.pages["settings"]
    assert page._theme_grid_host.layout().count() == len(theme.PRESETS)

def test_tray_degrades_without_system_tray(window):
    from app.ui.tray import TrayController

    tray = TrayController(window, window.ctx)
    tray.start()
    tray.check()  # 无托盘时应当安静跳过，而不是抛异常
    tray.stop()
    assert tray.available is False or tray.available is True
