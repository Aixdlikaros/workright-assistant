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

"""无边框主窗口与自定义标题栏。

保留 Windows 的基础窗口操作，不用系统边框也不影响这些行为：
* 标题栏拖动 → 调用系统移动（保留贴边分屏）；
* 双击标题栏 → 最大化 / 还原；
* 四边与四角 → 8 个透明拖拽区调用系统缩放，DPI 缩放时同样有效；
* 最小化 / 最大化 / 还原 / 关闭 四个按钮图标随状态切换。
"""

from __future__ import annotations

from PySide6.QtCore import QEvent, QPoint, QRect, Qt, Signal
from PySide6.QtGui import QColor, QCursor, QMouseEvent, QPainter, QPainterPath
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QSizeGrip,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from . import icons, theme
from .widgets import title_button


class TitleBar(QWidget):
    minimize_requested = Signal()
    maximize_requested = Signal()
    close_requested = Signal()

    def __init__(self, title: str, subtitle: str = "", parent: QWidget | None = None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setObjectName("TitleBar")
        self.setFixedHeight(40)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 0, 0, 0)
        layout.setSpacing(8)

        self._mark = QLabel()
        self._mark.setFixedSize(22, 22)
        self._mark.setPixmap(icons.pixmap("shield", theme.color("accent"), 16, 1.0))
        self._mark.setAlignment(Qt.AlignCenter)
        self._mark.setStyleSheet(
            f"background: {theme.color('accent_tint')}; border-radius: 6px;"
        )
        layout.addWidget(self._mark)

        self._title = QLabel(title)
        self._title.setStyleSheet(
            f"color: {theme.color('text')}; font-size: {theme.TYPE['body']}px; font-weight: 600;"
        )
        layout.addWidget(self._title)

        self._divider = QLabel("|")
        self._divider.setStyleSheet(f"color: {theme.color('border_strong')}; padding: 0 2px;")
        layout.addWidget(self._divider)

        self._context = QLabel(subtitle)
        self._context.setStyleSheet(
            f"color: {theme.color('text_tertiary')}; font-size: {theme.TYPE['small']}px;"
        )
        layout.addWidget(self._context)
        layout.addStretch(1)

        self._status = QLabel("")
        self._status.setStyleSheet(
            f"color: {theme.color('text_tertiary')}; font-size: {theme.TYPE['micro']}px; padding-right: 8px;"
        )
        layout.addWidget(self._status)

        self.btn_min = title_button("minus", "最小化")
        self.btn_max = title_button("square", "最大化")
        self.btn_close = title_button("x", "关闭", close=True)
        layout.addWidget(self.btn_min)
        layout.addWidget(self.btn_max)
        layout.addWidget(self.btn_close)

        self.btn_min.clicked.connect(self.minimize_requested.emit)
        self.btn_max.clicked.connect(self.maximize_requested.emit)
        self.btn_close.clicked.connect(self.close_requested.emit)
        self._maximized = False
        self._drag_offset: QPoint | None = None

    # ------------------------------------------------------------ 外观
    def refresh_theme(self) -> None:
        self._mark.setPixmap(icons.pixmap("shield", theme.color("accent"), 16, 1.0))
        self._mark.setStyleSheet(f"background: {theme.color('accent_tint')}; border-radius: 6px;")
        self._title.setStyleSheet(
            f"color: {theme.color('text')}; font-size: {theme.TYPE['body']}px; font-weight: 600;"
        )
        self._divider.setStyleSheet(f"color: {theme.color('border_strong')}; padding: 0 2px;")
        self._context.setStyleSheet(
            f"color: {theme.color('text_tertiary')}; font-size: {theme.TYPE['small']}px;"
        )
        self._status.setStyleSheet(
            f"color: {theme.color('text_tertiary')}; font-size: {theme.TYPE['micro']}px; padding-right: 8px;"
        )
        self.btn_min.setIcon(icons.icon("minus", color=theme.color("text_secondary"), size=14))
        self.btn_max.setIcon(
            icons.icon("restore" if self._maximized else "square",
                       color=theme.color("text_secondary"), size=14)
        )
        self.btn_close.setIcon(icons.icon("x", color=theme.color("text_secondary"), size=14))

    def set_context(self, text: str) -> None:
        self._context.setText(text)
        self._divider.setVisible(bool(text))

    def set_status(self, text: str) -> None:
        self._status.setText(text)

    def set_maximized(self, maximized: bool) -> None:
        self._maximized = maximized
        self.btn_max.setIcon(
            icons.icon("restore" if maximized else "square",
                       color=theme.color("text_secondary"), size=14)
        )
        self.btn_max.setToolTip("向下还原" if maximized else "最大化")

    # ------------------------------------------------------------ 交互
    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton:
            window = self.window()
            handle = window.windowHandle()
            if handle is not None and hasattr(handle, "startSystemMove"):
                handle.startSystemMove()
                event.accept()
                return
            self._drag_offset = event.globalPosition().toPoint() - window.frameGeometry().topLeft()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self._drag_offset is not None and event.buttons() & Qt.LeftButton:
            self.window().move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        self._drag_offset = None
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton:
            self.maximize_requested.emit()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)


class _ResizeHandle(QWidget):
    """贴在窗口边缘的透明拖拽条，只负责把鼠标事件交给系统缩放。"""

    def __init__(self, window: QMainWindow, edges: Qt.Edges, cursor: Qt.CursorShape):
        super().__init__(window)
        self._window = window
        self._edges = edges
        self.setCursor(cursor)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, False)
        self.setStyleSheet("background: transparent;")

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() != Qt.LeftButton:
            return
        handle = self._window.windowHandle()
        if handle is not None and hasattr(handle, "startSystemResize"):
            if handle.startSystemResize(self._edges):
                event.accept()
                return
        event.ignore()


class FramelessWindow(QMainWindow):
    """带自绘标题栏的主窗口。子类只需要往 self.body_layout 里放内容。"""

    def __init__(self, title: str, subtitle: str = ""):
        super().__init__()
        self.setWindowTitle(title)
        self.setWindowFlags(Qt.Window | Qt.FramelessWindowHint)
        self.setMinimumSize(1080, 700)
        self.resize(1440, 900)

        root = QWidget()
        root.setObjectName("ShellRoot")
        self.body_layout = QVBoxLayout(root)
        self.body_layout.setContentsMargins(0, 0, 0, 0)
        self.body_layout.setSpacing(0)
        self.setCentralWidget(root)

        self.title_bar = TitleBar(title, subtitle)
        self.title_bar.minimize_requested.connect(self.showMinimized)
        self.title_bar.maximize_requested.connect(self.toggle_maximized)
        self.title_bar.close_requested.connect(self.close)
        self.body_layout.addWidget(self.title_bar)

        self._handles: list[_ResizeHandle] = []
        for edges, cursor in (
            (Qt.LeftEdge, Qt.SizeHorCursor),
            (Qt.RightEdge, Qt.SizeHorCursor),
            (Qt.TopEdge, Qt.SizeVerCursor),
            (Qt.BottomEdge, Qt.SizeVerCursor),
            (Qt.LeftEdge | Qt.TopEdge, Qt.SizeFDiagCursor),
            (Qt.RightEdge | Qt.BottomEdge, Qt.SizeFDiagCursor),
            (Qt.RightEdge | Qt.TopEdge, Qt.SizeBDiagCursor),
            (Qt.LeftEdge | Qt.BottomEdge, Qt.SizeBDiagCursor),
        ):
            self._handles.append(_ResizeHandle(self, edges, cursor))
        self._grip = QSizeGrip(self)
        self._grip.setVisible(False)

    def add_body(self, widget: QWidget) -> None:
        self.body_layout.addWidget(widget, 1)

    def toggle_maximized(self) -> None:
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()
        self.title_bar.set_maximized(self.isMaximized())

    def changeEvent(self, event: QEvent) -> None:  # noqa: N802
        super().changeEvent(event)
        if event.type() == QEvent.WindowStateChange:
            self.title_bar.set_maximized(self.isMaximized())
            self._layout_handles()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._layout_handles()
        self.title_bar.refresh_theme()

    def _layout_handles(self) -> None:
        if not self._handles or self.isMaximized():
            for handle in self._handles:
                handle.hide()
            return
        band = 5
        width, height = self.width(), self.height()
        geometry = {
            Qt.LeftEdge: QRect(0, band, band, height - 2 * band),
            Qt.RightEdge: QRect(width - band, band, band, height - 2 * band),
            Qt.TopEdge: QRect(band, 0, width - 2 * band, band),
            Qt.BottomEdge: QRect(band, height - band, width - 2 * band, band),
            Qt.LeftEdge | Qt.TopEdge: QRect(0, 0, band + 4, band + 4),
            Qt.RightEdge | Qt.BottomEdge: QRect(width - band - 4, height - band - 4, band + 4, band + 4),
            Qt.RightEdge | Qt.TopEdge: QRect(width - band - 4, 0, band + 4, band + 4),
            Qt.LeftEdge | Qt.BottomEdge: QRect(0, height - band - 4, band + 4, band + 4),
        }
        for handle in self._handles:
            rect = geometry.get(handle._edges)
            if rect is not None:
                handle.setGeometry(rect)
                handle.show()
                handle.raise_()