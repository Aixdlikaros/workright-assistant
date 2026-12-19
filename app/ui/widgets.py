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

"""通用控件。页面只组合这些控件，不自己写样式，保证全软件一致。"""

from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QPoint, QPropertyAnimation, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QLayout,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
    QWidgetItem,
)

from ..core.constants import KIND_COLORS, KIND_LABELS, STATUS_COLORS, STATUS_LABELS
from . import icons, theme


# ------------------------------------------------------------------ 基础容器
class Card(QFrame):
    def __init__(self, parent: QWidget | None = None, *, flat: bool = False, padding: int = 14):
        super().__init__(parent)
        self.setObjectName("CardFlat" if flat else "Card")
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(padding, padding, padding, padding)
        self._layout.setSpacing(8)

    def body(self) -> QVBoxLayout:
        return self._layout

    def add(self, widget: QWidget, stretch: int = 0) -> QWidget:
        self._layout.addWidget(widget, stretch)
        return widget


def divider() -> QFrame:
    line = QFrame()
    line.setObjectName("Divider")
    line.setFixedHeight(1)
    return line


def vdivider() -> QFrame:
    line = QFrame()
    line.setObjectName("VDivider")
    line.setFixedWidth(1)
    return line


def label(text: str, role: str = "Body", parent: QWidget | None = None) -> QLabel:
    widget = QLabel(text, parent)
    widget.setObjectName(role)
    widget.setTextInteractionFlags(Qt.TextSelectableByMouse if role in ("Body", "BodySecondary") else Qt.NoTextInteraction)
    if role in ("Body", "BodySecondary", "Subtle", "Faint"):
        widget.setWordWrap(True)
    return widget


def elided(text: str, width: int, font: QFont | None = None) -> str:
    metrics = QFontMetrics(font or theme.app_font())
    return metrics.elidedText(text, Qt.ElideRight, max(20, width))


# ------------------------------------------------------------------ 标签
class Chip(QLabel):
    """事件类型标签：颜色 + 文字，颜色只作辅助，任何位置都带文字。"""

    def __init__(self, kind: str, text: str | None = None, parent: QWidget | None = None):
        super().__init__(text or KIND_LABELS.get(kind, kind), parent)
        self.kind = kind
        self.setProperty("chip", kind)
        self.setAlignment(Qt.AlignCenter)
        self.setFixedHeight(18)
        self.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)


class Badge(QLabel):
    def __init__(self, text: str, tone: str = "muted", parent: QWidget | None = None):
        super().__init__(text, parent)
        self.setProperty("badge", tone)
        self.setAlignment(Qt.AlignCenter)
        self.setFixedHeight(18)
        self.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)

    def set_tone(self, tone: str) -> None:
        self.setProperty("badge", tone)
        self.style().unpolish(self)
        self.style().polish(self)


class StatusBadge(Badge):
    def __init__(self, status: str, parent: QWidget | None = None):
        tone = {
            "done": "ok",
            "in_progress": "warn",
            "planned": "muted",
            "canceled": "muted",
        }.get(status, "muted")
        super().__init__(STATUS_LABELS.get(status, status), tone)
        self.status = status


class Dot(QWidget):
    def __init__(self, color: str, diameter: int = 7, parent: QWidget | None = None):
        super().__init__(parent)
        self._color = QColor(color)
        self._d = diameter
        self.setFixedSize(diameter, diameter)

    def set_color(self, color: str) -> None:
        self._color = QColor(color)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        painter.setBrush(self._color)
        painter.drawEllipse(0, 0, self._d, self._d)


class KindDot(Chip):
    pass


# ------------------------------------------------------------------ 按钮
def button(text: str, variant: str = "default", *, icon_name: str | None = None,
           height: int = 30, parent: QWidget | None = None) -> QPushButton:
    btn = QPushButton(text, parent)
    btn.setProperty("variant", variant)
    btn.setCursor(Qt.PointingHandCursor)
    btn.setFixedHeight(height)
    if icon_name:
        color = "#FFFFFF" if variant == "primary" else theme.color("text_secondary")
        btn.setIcon(icons.icon(icon_name, color=color, size=15))
        btn.setIconSize(QSize(15, 15))
    return btn


def primary_button(text: str, icon_name: str | None = None, parent: QWidget | None = None) -> QPushButton:
    btn = button(text, "primary", icon_name=icon_name, parent=parent)
    btn.setMinimumWidth(84)
    return btn


def ghost_button(text: str, icon_name: str | None = None, parent: QWidget | None = None) -> QPushButton:
    return button(text, "ghost", icon_name=icon_name, parent=parent)


def tool_button(icon_name: str, tooltip: str = "", *, size: int = 28, icon_size: int = 16,
                parent: QWidget | None = None, color_key: str = "text_secondary") -> QToolButton:
    btn = QToolButton(parent)
    btn.setIcon(icons.icon_colored(icon_name, color_key, size=icon_size))
    btn.setIconSize(QSize(icon_size, icon_size))
    btn.setFixedSize(size, size)
    btn.setToolTip(tooltip)
    btn.setCursor(Qt.PointingHandCursor)
    btn.setAutoRaise(True)
    return btn


def title_button(icon_name: str, tooltip: str, *, close: bool = False) -> QToolButton:
    btn = QToolButton()
    btn.setObjectName("CloseButton" if close else "TitleBarButton")
    btn.setIcon(icons.icon(icon_name, color=theme.color("text_secondary"), size=14))
    btn.setIconSize(QSize(14, 14))
    btn.setFixedSize(46, 32)
    btn.setToolTip(tooltip)
    btn.setCursor(Qt.ArrowCursor)
    return btn


# ------------------------------------------------------------------ 分段控件
class Segmented(QWidget):
    changed = Signal(str)

    def __init__(self, items: list[tuple[str, str]], current: str = "", parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("Segment")
        self._buttons: dict[str, QPushButton] = {}
        layout = QHBoxLayout(self)
        layout.setContentsMargins(3, 3, 3, 3)
        layout.setSpacing(2)
        self.setFixedHeight(32)
        for key, text in items:
            btn = QPushButton(text)
            btn.setObjectName("SegmentButton")
            btn.setCheckable(True)
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda _=False, k=key: self._on_click(k))
            layout.addWidget(btn)
            self._buttons[key] = btn
        self._current = current or (items[0][0] if items else "")
        self.set_current(self._current, emit=False)

    def _on_click(self, key: str) -> None:
        if key == self._current:
            self.set_current(key)
            return
        self.set_current(key)

    def set_current(self, key: str, *, emit: bool = True) -> None:
        self._current = key
        for k, btn in self._buttons.items():
            btn.setChecked(k == key)
        if emit:
            self.changed.emit(key)

    def current(self) -> str:
        return self._current


# ------------------------------------------------------------------ 搜索框
class SearchBox(QLineEdit):
    def __init__(self, placeholder: str = "搜索", parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("SearchBox")
        self.setPlaceholderText(placeholder)
        self.setClearButtonEnabled(True)
        self.setFixedHeight(30)
        self._action = self.addAction(
            icons.icon("search", color=theme.color("text_tertiary"), size=14), QLineEdit.LeadingPosition
        )
        self.setMinimumWidth(150)


# ------------------------------------------------------------------ 空状态
class EmptyState(QWidget):
    def __init__(self, title: str, body: str = "", icon_name: str = "info",
                 parent: QWidget | None = None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(6)
        layout.setAlignment(Qt.AlignCenter)
        self._icon = QLabel()
        self._icon.setPixmap(icons.empty_pixmap(icon_name, color=theme.color("text_disabled"), size=42))
        self._icon.setAlignment(Qt.AlignCenter)
        self._title = label(title, "EmptyTitle")
        self._title.setAlignment(Qt.AlignCenter)
        self._body = label(body, "EmptyBody")
        self._body.setAlignment(Qt.AlignCenter)
        self._body.setMaximumWidth(320)
        layout.addWidget(self._icon, 0, Qt.AlignHCenter)
        layout.addWidget(self._title)
        layout.addWidget(self._body)
        self._actions = QHBoxLayout()
        self._actions.setAlignment(Qt.AlignCenter)
        self._actions.setSpacing(8)
        layout.addSpacing(4)
        layout.addLayout(self._actions)

    def add_action(self, btn: QPushButton) -> None:
        self._actions.addWidget(btn)

    def set_text(self, title: str, body: str, icon_name: str = "info") -> None:
        self._title.setText(title)
        self._body.setText(body)
        self._icon.setPixmap(icons.empty_pixmap(icon_name, color=theme.color("text_disabled"), size=42))


# ------------------------------------------------------------------ 页面标题
class PageHeader(QWidget):
    def __init__(self, title: str, subtitle: str = "", parent: QWidget | None = None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(3)
        self.title = label(title, "PageTitle")
        self.subtitle = label(subtitle, "Faint")
        layout.addWidget(self.title)
        layout.addWidget(self.subtitle)

    def set_subtitle(self, text: str) -> None:
        self.subtitle.setText(text)


class SectionHeader(QWidget):
    def __init__(self, title: str, subtitle: str = "", parent: QWidget | None = None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        self._title = label(title, "SectionTitle")
        layout.addWidget(self._title)
        if subtitle:
            layout.addWidget(label(subtitle, "Faint"))
        layout.addStretch(1)
        self._right = QHBoxLayout()
        self._right.setSpacing(6)
        layout.addLayout(self._right)

    def add_action(self, widget: QWidget) -> None:
        self._right.addWidget(widget)


# ------------------------------------------------------------------ 信息行
class DetailRow(QWidget):
    """详情页里的"标签 + 值"行。值为空时显示占位，不留空白。"""

    def __init__(self, name: str, value: str = "", *, placeholder: str = "未填写",
                 parent: QWidget | None = None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 2, 0, 2)
        layout.setSpacing(10)
        self._name = label(name, "Faint")
        self._name.setFixedWidth(96)
        self._name.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        self._value = label(value or placeholder, "Body")
        if not value:
            self._value.setObjectName("Faint")
        layout.addWidget(self._name)
        layout.addWidget(self._value, 1)

    def set_value(self, value: str, placeholder: str = "未填写") -> None:
        self._value.setText(value or placeholder)
        self._value.setObjectName("Body" if value else "Faint")
        self._value.style().unpolish(self._value)
        self._value.style().polish(self._value)


class FieldLabel(QLabel):
    def __init__(self, text: str, hint: str = "", required: bool = False, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("Faint")
        self.setText(f"{text} *" if required else text)
        self.setToolTip(hint)


# ------------------------------------------------------------------ 浮层提示
class Toast(QLabel):
    """页面内轻提示，不打断操作。用于保存成功、校验失败等。"""

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setObjectName("Toast")
        self.setAlignment(Qt.AlignCenter)
        self.setWordWrap(True)
        self.hide()
        self._effect = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self._effect)
        self._anim = QPropertyAnimation(self._effect, b"opacity", self)
        self._anim.setDuration(180)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._fade_out)

    def show_message(self, text: str, kind: str = "info", msec: int = 2200) -> None:
        tone = {
            "info": (theme.color("text"), "#FFFFFF"),
            "ok": (theme.color("surface"), theme.color("ok")),
            "warn": (theme.color("surface"), theme.color("warn")),
            "error": (theme.color("surface"), theme.color("danger")),
        }.get(kind, (theme.color("text"), "#FFFFFF"))
        self.setStyleSheet(
            f"QLabel#Toast {{ background: {tone[0]}; color: {tone[1]}; border-radius: 7px; "
            f"padding: 8px 14px; font-size: {theme.TYPE['small']}px; }}"
        )
        self.setText(text)
        self.adjustSize()
        self.setFixedWidth(min(520, max(180, self.width() + 24)))
        self.adjustSize()
        self._reposition()
        self.show()
        self.raise_()
        self._effect.setOpacity(0.0)
        self._anim.stop()
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self._anim.start()
        self._timer.start(msec)

    def _reposition(self) -> None:
        parent = self.parentWidget()
        if not parent:
            return
        x = (parent.width() - self.width()) // 2
        y = parent.height() - self.height() - 24
        self.move(max(12, x), max(12, y))

    def _fade_out(self) -> None:
        self._anim.stop()
        self._anim.setStartValue(1.0)
        self._anim.setEndValue(0.0)
        self._anim.finished.connect(self._hide_once)
        self._anim.start()

    def _hide_once(self) -> None:
        try:
            self._anim.finished.disconnect(self._hide_once)
        except Exception:
            pass
        self.hide()


# ------------------------------------------------------------------ 流式布局
class FlowLayout(QLayout):
    """自动换行的横向布局，用于标签与当日事件条。"""

    def __init__(self, parent: QWidget | None = None, margin: int = 0, spacing: int = 6):
        super().__init__(parent)
        self._items: list[QWidgetItem] = []
        self._spacing = spacing
        self.setContentsMargins(margin, margin, margin, margin)

    def addItem(self, item) -> None:  # noqa: N802
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int):  # noqa: N802
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index: int):  # noqa: N802
        return self._items.pop(index) if 0 <= index < len(self._items) else None

    def expandingDirections(self):  # noqa: N802
        return Qt.Orientations(0)

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        return self._do_layout(QRect(0, 0, width, 0), dry_run=True)

    def setGeometry(self, rect: QRect) -> None:  # noqa: N802
        super().setGeometry(rect)
        self._do_layout(rect, dry_run=False)

    def sizeHint(self) -> QSize:  # noqa: N802
        return self.minimumSize()

    def minimumSize(self) -> QSize:  # noqa: N802
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        margins = self.contentsMargins()
        return size + QSize(margins.left() + margins.right(), margins.top() + margins.bottom())

    def _do_layout(self, rect: QRect, *, dry_run: bool) -> int:
        margins = self.contentsMargins()
        area = rect.adjusted(margins.left(), margins.top(), -margins.right(), -margins.bottom())
        x, y, line_height = area.x(), area.y(), 0
        for item in self._items:
            hint = item.sizeHint()
            next_x = x + hint.width() + self._spacing
            if next_x - self._spacing > area.right() and line_height > 0:
                x = area.x()
                y = y + line_height + self._spacing
                next_x = x + hint.width() + self._spacing
                line_height = 0
            if not dry_run:
                item.setGeometry(QRect(QPoint(x, y), hint))
            x = next_x
            line_height = max(line_height, hint.height())
        return y + line_height - rect.y() + margins.bottom()


def scroll_area(widget: QWidget, *, horizontal: bool = False) -> QScrollArea:
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.NoFrame)
    area.setWidget(widget)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff if not horizontal else Qt.ScrollBarAsNeeded)
    area.setObjectName("PageScroll")
    return area


def clear_layout(layout) -> None:
    """清空布局并立即隐藏旧控件。

    只 deleteLater 的话，控件会等到下一轮事件循环才消失，
    切换瞬间会看到新旧内容叠在一起（重绘残影）。
    """
    while layout.count():
        item = layout.takeAt(0)
        widget = item.widget()
        if widget is not None:
            widget.hide()
            widget.setParent(None)
            widget.deleteLater()
        elif item.layout() is not None:
            clear_layout(item.layout())


# ------------------------------------------------------------------ 确认框
def confirm(parent: QWidget, title: str, text: str, *, ok_text: str = "确定",
            cancel_text: str = "取消", danger: bool = False) -> bool:
    dialog = QDialog(parent)
    dialog.setWindowTitle(title)
    dialog.setModal(True)
    dialog.setMinimumWidth(380)
    layout = QVBoxLayout(dialog)
    layout.setContentsMargins(20, 18, 20, 16)
    layout.setSpacing(10)
    head = label(title, "SectionTitle")
    layout.addWidget(head)
    body = label(text, "BodySecondary")
    body.setWordWrap(True)
    layout.addWidget(body)
    layout.addSpacing(6)
    row = QHBoxLayout()
    row.addStretch(1)
    cancel = button(cancel_text, "default")
    cancel.clicked.connect(dialog.reject)
    ok = button(ok_text, "primary" if not danger else "danger")
    if danger:
        ok.setStyleSheet(
            f"QPushButton {{ background: {theme.color('danger')}; color: #fff; "
            f"border: 1px solid {theme.color('danger')}; border-radius: 7px; padding: 0 14px; }}"
        )
    ok.clicked.connect(dialog.accept)
    row.addWidget(cancel)
    row.addWidget(ok)
    layout.addLayout(row)
    return dialog.exec() == QDialog.Accepted


def line_progress(value: int, total: int, height: int = 4) -> QWidget:
    widget = QWidget()
    widget.setFixedHeight(height)
    widget.setStyleSheet(f"background: {theme.color('border_soft')}; border-radius: {height // 2}px;")
    bar = QWidget(widget)
    ratio = 0 if total <= 0 else min(1.0, max(0.0, value / total))
    bar.setStyleSheet(f"background: {theme.color('accent')}; border-radius: {height // 2}px;")
    bar.setGeometry(0, 0, 0, height)

    def resize_event(event):  # noqa: N802
        bar.setGeometry(0, 0, int(widget.width() * ratio), height)
        QWidget.resizeEvent(widget, event)

    widget.resizeEvent = resize_event  # type: ignore[attr-defined]
    return widget