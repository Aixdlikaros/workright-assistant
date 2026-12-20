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

"""应用入口：创建窗口、导航、页面与全局提示。

窗口是自绘标题栏的无边框窗口，但保留 Windows 基础窗口操作（拖动、双击最大化、
四边缩放、最小化/最大化/还原/关闭）。
"""

from __future__ import annotations

import datetime as dt
import os
import sys
import traceback

from PySide6.QtCore import QSettings, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap, QFont
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .core import db
from .core.constants import APP_NAME, APP_VERSION
from .ui import icons, theme
from .ui.context import AppContext
from .ui.frameless import FramelessWindow
from .ui.pages.calendar_page import CalendarPage
from .ui.pages.evidence_page import EvidencePage
from .ui.pages.issues_page import IssuesPage
from .ui.pages.knowledge_page import KnowledgePage
from .ui.pages.settings_page import SettingsPage
from .ui.tray import TrayController
from .ui.widgets import Toast, divider, label, tool_button

NAV_ITEMS = [
    ("calendar", "calendar", "维权日历", "Ctrl+1"),
    ("issues", "briefcase", "劳动问题", "Ctrl+2"),
    ("evidence", "paperclip", "证据资料", "Ctrl+3"),
    ("knowledge", "book", "维权知识", "Ctrl+4"),
    ("settings", "settings", "设置", "Ctrl+5"),
]


class NavRail(QWidget):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        # QWidget 子类必须显式开启，否则 QSS 里 #NavRail 的背景不会被绘制
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setObjectName("NavRail")
        self.setFixedWidth(188)
        self._collapsed = False
        self.buttons: dict[str, QPushButton] = {}
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 12, 10, 10)
        layout.setSpacing(2)

        header = QWidget()
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(2, 0, 0, 6)
        header_layout.setSpacing(8)
        self._logo = QLabel()
        self._logo.setFixedSize(28, 28)
        self._logo.setAlignment(Qt.AlignCenter)
        header_layout.addWidget(self._logo)
        self._name_box = QVBoxLayout()
        self._name_box.setContentsMargins(0, 0, 0, 0)
        self._name_box.setSpacing(0)
        self._name = label(APP_NAME, "CardTitle")
        self._tagline = label("整理事实 · 保存证据", "Micro")
        self._name_box.addWidget(self._name)
        self._name_box.addWidget(self._tagline)
        header_layout.addLayout(self._name_box, 1)
        layout.addWidget(header)

        self._toggle = tool_button("panel-left-close", "收窄导航栏", size=26, icon_size=14)
        self._toggle.clicked.connect(self.toggle)
        header_layout.addWidget(self._toggle)

        self._section = label("功能", "NavSection")
        layout.addWidget(self._section)

        for key, icon_name, text, shortcut in NAV_ITEMS:
            btn = QPushButton(text)
            btn.setObjectName("NavItem")
            btn.setCheckable(True)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setFixedHeight(34)
            btn.setIcon(icons.icon(icon_name, color=theme.color("text_secondary"), size=16))
            btn.setIconSize(QSize(16, 16))
            btn.setShortcut(shortcut)
            btn.setToolTip(text)
            self._group.addButton(btn)
            self.buttons[key] = btn
            layout.addWidget(btn)

        layout.addStretch(1)
        layout.addWidget(divider())
        self._foot = QWidget()
        foot_layout = QVBoxLayout(self._foot)
        foot_layout.setContentsMargins(8, 8, 8, 0)
        foot_layout.setSpacing(2)
        self._storage = label("本地存储 · 无账号", "Micro")
        self._version = label(f"v{APP_VERSION}", "Micro")
        foot_layout.addWidget(self._storage)
        foot_layout.addWidget(self._version)
        layout.addWidget(self._foot)
        self._refresh_logo()

    def _refresh_logo(self) -> None:
        self._logo.setPixmap(icons.pixmap("shield", "#FFFFFF", 16, 1.0))
        self._logo.setStyleSheet(
            f"background: {theme.color('accent')}; border-radius: 8px;"
        )
        self._name.setStyleSheet(
            f"color: {theme.color('text')}; font-size: {theme.TYPE['body']}px; font-weight: 600;"
        )
        for key, icon_name, _text, _shortcut in NAV_ITEMS:
            btn = self.buttons[key]
            color = theme.color("accent") if btn.isChecked() else theme.color("text_secondary")
            btn.setIcon(icons.icon(icon_name, color=color, size=16))

    def select(self, key: str) -> None:
        if key in self.buttons:
            self.buttons[key].setChecked(True)
        self._refresh_logo()

    def toggle(self) -> None:
        self._collapsed = not self._collapsed
        self.setFixedWidth(58 if self._collapsed else 188)
        self._name.setVisible(not self._collapsed)
        self._tagline.setVisible(not self._collapsed)
        self._section.setVisible(not self._collapsed)
        self._storage.setVisible(not self._collapsed)
        self._version.setVisible(not self._collapsed)
        self._logo.setVisible(not self._collapsed)
        self._toggle.setIcon(
            icons.icon("panel-left-open" if self._collapsed else "panel-left-close",
                       color=theme.color("text_secondary"), size=14)
        )
        self._toggle.setToolTip("展开导航栏" if self._collapsed else "收窄导航栏")
        for key, _icon, text, _shortcut in NAV_ITEMS:
            btn = self.buttons[key]
            btn.setText("" if self._collapsed else text)
            btn.setToolTip(text)
            btn.setFixedHeight(36 if self._collapsed else 34)
            btn.setStyleSheet(
                "text-align: center; padding: 0;" if self._collapsed else ""
            )

    def refresh_theme(self) -> None:
        self._refresh_logo()


class MainWindow(FramelessWindow):
    def __init__(self, session, theme_manager: "theme.ThemeManager"):
        super().__init__(APP_NAME, "")
        self.setMinimumSize(1080, 700)
        self._settings = theme.ui_settings()
        self.title_bar.set_status("")

        self.ctx = AppContext(session, theme_manager, window=self)

        body = QWidget()
        body_layout = QHBoxLayout(body)
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.setSpacing(0)

        self.nav = NavRail()
        body_layout.addWidget(self.nav)

        self.stack = QStackedWidget()
        self.stack.setObjectName("Workspace")
        self.pages = {
            "calendar": CalendarPage(self.ctx),
            "issues": IssuesPage(self.ctx),
            "evidence": EvidencePage(self.ctx),
            "knowledge": KnowledgePage(self.ctx),
            "settings": SettingsPage(self.ctx),
        }
        for key in ("calendar", "issues", "evidence", "knowledge", "settings"):
            self.stack.addWidget(self.pages[key])
        body_layout.addWidget(self.stack, 1)
        self.add_body(body)

        self._order = ["calendar", "issues", "evidence", "knowledge", "settings"]
        for key, _icon, _text, _shortcut in NAV_ITEMS:
            self.nav.buttons[key].clicked.connect(lambda _=False, k=key: self.navigate(k))
        self.pages["issues"].navigate_requested.connect(self.navigate)
        self.pages["settings"].navigate_requested.connect(self.navigate)
        self.pages["settings"].session_replaced.connect(self._on_session_replaced)

        self.toast = Toast(self.centralWidget())
        self.ctx.toast_requested.connect(self._show_toast)
        self.ctx.title_changed.connect(self.title_bar.set_context)
        self.ctx.data_changed.connect(self._update_status)
        self.ctx.issue_changed.connect(lambda _id: self._update_status())
        theme_manager.changed.connect(self._apply_theme)
        self.ctx.theme_manager.changed.connect(lambda _t: self.nav.refresh_theme())

        self.setWindowIcon(icons.app_icon())
        self.tray = TrayController(self, self.ctx)
        self.tray.start()

        self.navigate("calendar")
        self._restore_geometry()
        self._update_status()

    # ------------------------------------------------------------ 导航
    def navigate(self, key: str) -> None:
        if key not in self.pages:
            return
        self.stack.setCurrentWidget(self.pages[key])
        self.nav.select(key)
        titles = {
            "calendar": "维权日历",
            "issues": "劳动问题",
            "evidence": "证据资料",
            "knowledge": "维权知识",
            "settings": "设置",
        }
        self.title_bar.set_context(titles.get(key, ""))
        page = self.pages[key]
        if hasattr(page, "refresh") and key != "calendar":
            try:
                page.refresh()
            except Exception:
                pass
        self._update_status()

    # ------------------------------------------------------------ 主题
    def _apply_theme(self, _theme=None) -> None:
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(theme.build_qss(theme.current()))
        self.title_bar.refresh_theme()
        self.nav.refresh_theme()
        for page in self.pages.values():
            handler = getattr(page, "_refresh_theme_icons", None)
            if callable(handler):
                handler()
            else:
                page.update()
        self.update()

    # ------------------------------------------------------------ 状态
    def _update_status(self) -> None:
        from .core import services

        try:
            session = self.ctx.session
            overview = services.overview(session)
        except Exception:
            return
        parts = []
        if overview["reminders"]:
            parts.append(f"今天有 {overview['reminders']} 条提醒")
        if overview["deadlines"]:
            parts.append(f"30 天内 {overview['deadlines']} 项期限")
        if not parts:
            parts.append("数据已保存在本机")
        self.title_bar.set_status("　·　".join(parts))

    def _show_toast(self, text: str, kind: str) -> None:
        self.toast.show_message(text, kind)
        self._update_status()

    def _on_session_replaced(self) -> None:
        self.pages["calendar"].refresh()
        for key in ("issues", "evidence", "knowledge", "settings"):
            page = self.pages[key]
            if hasattr(page, "refresh"):
                page.refresh()
        self._update_status()

    # ------------------------------------------------------------ 窗口
    def _restore_geometry(self) -> None:
        screen = QApplication.primaryScreen()
        available = screen.availableGeometry() if screen is not None else None
        restored = False
        geometry = self._settings.value("window/geometry")
        if geometry is not None:
            try:
                restored = bool(self.restoreGeometry(geometry))
            except Exception:
                restored = False
        if available is not None:
            # 换了显示器 / DPI 之后，旧几何可能比当前屏幕还大：
            # 不夹紧会把窗口挤到最小尺寸以下，布局被裁切。
            max_w = max(self.minimumWidth(), available.width() - 40)
            max_h = max(self.minimumHeight(), available.height() - 40)
            if self.width() > max_w or self.height() > max_h:
                self.resize(min(self.width(), max_w), min(self.height(), max_h))
                restored = False
            if self.width() < self.minimumWidth() or self.height() < self.minimumHeight():
                self.resize(max(self.minimumWidth(), self.width()),
                            max(self.minimumHeight(), self.height()))
            frame = self.frameGeometry()
            if not available.contains(frame):
                x = available.x() + max(0, (available.width() - self.width()) // 2)
                y = available.y() + max(0, (available.height() - self.height()) // 2)
                self.move(x, y)
        if restored:
            return
        if available is not None and not self.isMaximized():
            width = min(1440, available.width() - 60, max(self.minimumWidth(), self.width()))
            height = min(900, available.height() - 60, max(self.minimumHeight(), self.height()))
            self.resize(width, height)
            self.move(
                available.x() + max(0, (available.width() - width) // 2),
                available.y() + max(0, (available.height() - height) // 2),
            )

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if hasattr(self, "toast") and self.toast.isVisible():
            self.toast._reposition()

    def closeEvent(self, event) -> None:  # noqa: N802
        try:
            self.ctx.session.commit()
        except Exception:
            pass
        try:
            self.tray.stop()
            if self.tray._tray is not None:
                self.tray._tray.hide()
        except Exception:
            pass
        self._settings.setValue("window/geometry", self.saveGeometry())
        self._settings.sync()
        super().closeEvent(event)
        # 显式结束进程：即使还有别的顶层窗口残留，点 X 也必须真的退出。
        app = QApplication.instance()
        if app is not None:
            app.quit()


def _install_excepthook(app: QApplication) -> None:
    def hook(exc_type, exc_value, exc_tb):
        text = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
        try:
            box = QMessageBox()
            box.setWindowTitle("出现了未处理的错误")
            box.setText("软件遇到了一个问题，数据不会因此丢失。可以把下面这段信息提供给维护者。")
            box.setDetailedText(text)
            box.exec()
        except Exception:
            print(text, file=sys.stderr)

    sys.excepthook = hook


def create_app(argv: list[str] | None = None) -> tuple[QApplication, MainWindow]:
    argv = argv if argv is not None else sys.argv
    app = QApplication.instance() or QApplication(argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName("WorkRights")
    app.setApplicationDisplayName(APP_NAME)
    app.setStyle("Fusion")
    app.setFont(theme.app_font(theme.TYPE["body"]))
    # 点 X 就该退出。不要依赖"最后一个窗口关闭"这种隐式判断：
    # 只要有别的顶层窗口（提示条、残留弹窗）还visible，进程就会一直留着。
    app.setQuitOnLastWindowClosed(True)

    db.init_engine()
    db.ensure_schema()
    session = db.open_session()

    theme_manager = theme.ThemeManager()
    theme.CURRENT = theme_manager.theme
    app.setStyleSheet(theme.build_qss(theme_manager.theme))

    window = MainWindow(session, theme_manager)
    _install_excepthook(app)
    return app, window


def _write_diagnostics(window: MainWindow) -> None:
    """排查 DPI / 布局问题时使用：WORKRIGHTS_DIAG=<文件路径> 启动一次即可。"""
    import json
    import os

    target = os.environ.get("WORKRIGHTS_DIAG")
    if not target:
        return
    screen = QApplication.primaryScreen()
    page = window.pages["calendar"]
    data = {
        "device_pixel_ratio": window.devicePixelRatioF(),
        "screen_logical": [screen.geometry().width(), screen.geometry().height()] if screen else None,
        "screen_available": [screen.availableGeometry().width(), screen.availableGeometry().height()] if screen else None,
        "window_logical": [window.width(), window.height()],
        "window_physical": [int(window.width() * window.devicePixelRatioF()),
                            int(window.height() * window.devicePixelRatioF())],
        "nav_width": window.nav.width(),
        "stack_width": window.stack.width(),
        "page_min_hint": [page.minimumSizeHint().width(), page.minimumSizeHint().height()],
        "timeline": [page.timeline.x(), page.timeline.width()],
        "canvas": [page._canvas.width(), page._canvas.height()],
        "font_family": QApplication.font().family(),
    }
    with open(target, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)


def main() -> int:
    app, window = create_app()
    window.show()
    if os.environ.get("WORKRIGHTS_DIAG"):
        QTimer.singleShot(250, lambda: (_write_diagnostics(window), app.quit()))
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())