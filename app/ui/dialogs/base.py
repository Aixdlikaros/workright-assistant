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

"""弹窗基类与表单基础件。

所有弹窗共用：40px 标题栏、可拖动、1px 边框、底部按钮区、内容区统一间距。
表单基础件（日期选择、证据勾选、分段选择）也放在这里，避免各弹窗各写一套。
"""

from __future__ import annotations

import datetime as dt

from PySide6.QtCore import QDate, QPoint, QSize, Qt, Signal
from PySide6.QtGui import QColor, QMouseEvent, QTextCharFormat
from PySide6.QtWidgets import (
    QCalendarWidget,
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .. import theme
from ..widgets import button, divider, label, tool_button


class BaseDialog(QDialog):
    def __init__(self, title: str, subtitle: str = "", parent: QWidget | None = None, *, width: int = 560):
        super().__init__(parent)
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setModal(True)
        self.setWindowTitle(title)
        self.setMinimumWidth(width)
        self.resize(width, 200)
        self._drag: QPoint | None = None

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        header = QWidget()
        header.setObjectName("DialogHeader")
        header.setFixedHeight(48)
        header.setObjectName("DialogHeader")
        header.setStyleSheet(
            f"#DialogHeader {{ background: {theme.color('surface')}; "
            f"border-bottom: 1px solid {theme.color('border')}; }}"
        )
        head_layout = QHBoxLayout(header)
        head_layout.setContentsMargins(16, 0, 8, 0)
        head_layout.setSpacing(8)
        title_label = label(title, "CardTitle")
        head_layout.addWidget(title_label)
        if subtitle:
            subtitle_label = label(subtitle, "Faint")
            subtitle_label.setWordWrap(False)
            head_layout.addWidget(subtitle_label)
        head_layout.addStretch(1)
        close = tool_button("x", "关闭", size=28, icon_size=14)
        close.clicked.connect(self.reject)
        head_layout.addWidget(close)
        header.mousePressEvent = self._header_press  # type: ignore[attr-defined]
        header.mouseMoveEvent = self._header_move  # type: ignore[attr-defined]
        header.mouseReleaseEvent = self._header_release  # type: ignore[attr-defined]
        header.mouseDoubleClickEvent = lambda _e: None  # type: ignore[attr-defined]
        root.addWidget(header)

        self.body = QWidget()
        self.body.setObjectName("DialogBody")
        self.body_layout = QVBoxLayout(self.body)
        self.body_layout.setContentsMargins(18, 16, 18, 8)
        self.body_layout.setSpacing(10)
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setAlignment(Qt.AlignTop)
        self._scroll.setFrameShape(QFrame.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._scroll.setWidget(self.body)
        # 必须带选择器：无选择器的样式会级联到所有后代控件，
        # 连带把弹层里的 QCalendarWidget 背景刷成透明，间接渲染成黑底。
        self._scroll.setStyleSheet(
            "QScrollArea { background: transparent; }"
            "QScrollArea > QWidget > QWidget { background: transparent; }"
        )
        root.addWidget(self._scroll, 1)

        footer = QWidget()
        footer.setObjectName("DialogFooter")
        footer.setStyleSheet(
            f"#DialogFooter {{ background: {theme.color('surface_alt')}; "
            f"border-top: 1px solid {theme.color('border')}; }}"
        )
        footer.setFixedHeight(54)
        self.footer_layout = QHBoxLayout(footer)
        self.footer_layout.setContentsMargins(16, 10, 16, 10)
        self.footer_layout.setSpacing(8)
        self.footer_layout.addStretch(1)
        root.addWidget(footer)

        self.setStyleSheet(
            f"QDialog {{ background: {theme.color('surface')}; border: 1px solid {theme.color('border_strong')}; }}"
        )

    def showEvent(self, event) -> None:  # noqa: N802
        """把弹窗放在父窗口中间，并保证不超出屏幕。

        之前弹窗由系统摆位，较高的弹窗会顶到屏幕最上方，
        在较小的窗口里甚至会盖住标题栏或被窗口边缘裁掉。
        """
        super().showEvent(event)
        parent = self.parentWidget()
        if parent is not None and parent.isVisible():
            frame = parent.frameGeometry()
            x = frame.x() + (frame.width() - self.width()) // 2
            y = frame.y() + (frame.height() - self.height()) // 2
        else:
            x, y = self.x(), self.y()
        screen = self.screen()
        if screen is not None:
            area = screen.availableGeometry()
            x = max(area.left() + 8, min(x, area.right() - self.width() - 8))
            y = max(area.top() + 8, min(y, area.bottom() - self.height() - 8))
        if (x, y) != (self.x(), self.y()):
            self.move(x, y)

    def add_footer(self, widget: QWidget) -> None:
        self.footer_layout.addWidget(widget)

    def add_footer_left(self, widget: QWidget) -> None:
        """放到按钮区最左边，与"取消 / 保存"拉开距离，降低误点风险。"""
        self.footer_layout.insertWidget(0, widget)
        self.footer_layout.insertSpacing(1, 12)

    def _header_press(self, event: QMouseEvent) -> None:
        if event.button() == Qt.LeftButton:
            handle = self.windowHandle()
            if handle is not None and hasattr(handle, "startSystemMove"):
                handle.startSystemMove()
                event.accept()
                return
            self._drag = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def _header_move(self, event: QMouseEvent) -> None:
        if self._drag is not None and event.buttons() & Qt.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag)

    def _header_release(self, _event: QMouseEvent) -> None:
        self._drag = None


class DateField(QWidget):
    """可清空的日期选择。没有值时明确显示"未填写"，不用假日期占位。"""

    changed = Signal()

    def __init__(self, *, optional: bool = True, placeholder: str = "选择日期",
                 parent: QWidget | None = None):
        super().__init__(parent)
        self._value: dt.date | None = None
        self._optional = optional
        self._placeholder = placeholder
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        self.setFixedHeight(30)
        self._button = QPushButton(placeholder)
        self._button.setCursor(Qt.PointingHandCursor)
        self._button.setMinimumWidth(132)
        self._button.setFixedHeight(30)
        self._button.clicked.connect(self._open_picker)
        layout.addWidget(self._button, 1)
        if optional:
            self._clear = tool_button("x", "清除日期", size=26, icon_size=12)
            self._clear.clicked.connect(self.clear)
            layout.addWidget(self._clear)
            self._clear.setVisible(False)
        else:
            self._clear = None
        self._refresh()

    def value(self) -> dt.date | None:
        return self._value

    def set_value(self, value: dt.date | None) -> None:
        self._value = value
        self._refresh()

    def clear(self) -> None:
        self._value = None
        self._refresh()
        self.changed.emit()

    def _refresh(self) -> None:
        if self._value:
            self._button.setText(self._value.strftime("%Y-%m-%d"))
            self._button.setStyleSheet(
                "QPushButton { text-align: left; padding: 0 9px; }"
            )
        else:
            self._button.setText(self._placeholder)
            self._button.setStyleSheet(
                f"QPushButton {{ color: {theme.color('text_tertiary')}; text-align: left; "
                f"padding: 0 9px; }}"
            )
        if self._clear:
            self._clear.setVisible(bool(self._value))

    def _open_picker(self) -> None:
        dialog = QDialog(self)
        dialog.setWindowFlags(Qt.Popup | Qt.FramelessWindowHint)
        # 弹层是临时窗口：关掉就销毁，否则每打开一次就多留一个 QDialog 到进程退出
        dialog.setAttribute(Qt.WA_DeleteOnClose, True)
        dialog.setStyleSheet(
            f"QDialog {{ background: {theme.color('surface')}; "
            f"border: 1px solid {theme.color('border_strong')}; }}"
        )
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)
        calendar = QCalendarWidget()
        calendar.setGridVisible(False)
        calendar.setVerticalHeaderFormat(QCalendarWidget.NoVerticalHeader)
        # 与主页月历画布保持一致：周日为第一列（dates.month_matrix 也是周日开头）
        calendar.setFirstDayOfWeek(Qt.Sunday)
        # 周末文字用主题的次级色，取代 Qt 默认的红色，避免和五套主题打架
        weekend_format = QTextCharFormat()
        weekend_format.setForeground(QColor(theme.color("text_secondary")))
        calendar.setWeekdayTextFormat(Qt.Saturday, weekend_format)
        calendar.setWeekdayTextFormat(Qt.Sunday, weekend_format)
        # QCalendarWidget 的 sizeHint 只有 153px 高，会给 QSS 撑高的行切掉第 6 周
        calendar.setMinimumHeight(184)
        current = self._value or dt.date.today()
        calendar.setSelectedDate(QDate(current.year, current.month, current.day))
        calendar.setCurrentPage(current.year, current.month)
        layout.addWidget(calendar)
        row = QHBoxLayout()
        row.addStretch(1)
        today_btn = button("今天", "ghost")
        row.addWidget(today_btn)
        ok_btn = button("确定", "primary")
        row.addWidget(ok_btn)
        layout.addLayout(row)

        def pick_today() -> None:
            calendar.setSelectedDate(QDate.currentDate())

        def accept() -> None:
            qdate = calendar.selectedDate()
            self._value = dt.date(qdate.year(), qdate.month(), qdate.day())
            self._refresh()
            self.changed.emit()
            dialog.accept()

        today_btn.clicked.connect(pick_today)
        ok_btn.clicked.connect(accept)
        calendar.activated.connect(lambda _d: accept())
        point = self._button.mapToGlobal(QPoint(0, self._button.height() + 4))
        dialog.adjustSize()
        screen = self._button.screen()
        if screen is not None:
            # 靠近屏幕底部时向上翻，避免弹层被裁掉
            area = screen.availableGeometry()
            x = max(area.left() + 8, min(point.x(), area.right() - dialog.width() - 8))
            y = point.y()
            if y + dialog.height() > area.bottom() - 8:
                y = self._button.mapToGlobal(QPoint(0, -dialog.height() - 4)).y()
            y = max(area.top() + 8, y)
            point = QPoint(x, y)
        dialog.move(point)
        dialog.exec()


class EvidencePicker(QWidget):
    """勾选证据。只显示名称与分类，不做任何预览，避免误操作。"""

    def __init__(self, entries: list, parent: QWidget | None = None):
        super().__init__(parent)
        self._checks: dict[int, QCheckBox] = {}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        if not entries:
            layout.addWidget(
                label("还没有证据材料。可先保存事件，再到「证据资料」导入文件。", "Faint")
            )
            return
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFixedHeight(min(112, 26 * len(entries) + 8))
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet(
            f"QScrollArea {{ background: {theme.color('surface')}; border: 1px solid {theme.color('border')}; "
            f"border-radius: 7px; }}"
        )
        host = QWidget()
        host.setObjectName("PickerHost")
        host.setStyleSheet("#PickerHost { background: transparent; }")
        host_layout = QVBoxLayout(host)
        host_layout.setContentsMargins(8, 6, 8, 6)
        host_layout.setSpacing(3)
        for entry in entries:
            check = QCheckBox(f"{entry.display_name}　（{_category_label(entry.category)}）")
            check.setStyleSheet(f"font-size: {theme.TYPE['small']}px;")
            check.setChecked(False)
            host_layout.addWidget(check)
            self._checks[entry.id] = check
        host_layout.addStretch(1)
        scroll.setWidget(host)
        layout.addWidget(scroll)

    def selected(self) -> list[int]:
        return [eid for eid, check in self._checks.items() if check.isChecked()]

    def set_selected(self, ids: list[int]) -> None:
        wanted = set(ids or [])
        for eid, check in self._checks.items():
            check.setChecked(eid in wanted)


def _category_label(code: str) -> str:
    from ...core.constants import EVIDENCE_LABELS

    return EVIDENCE_LABELS.get(code, "其他材料")


def form_row(text: str, widget: QWidget, *, hint: str = "", required: bool = False,
             label_width: int = 88) -> QWidget:
    """一行表单：左标签右控件。标签固定宽度，保证多行对齐。"""
    host = QWidget()
    layout = QHBoxLayout(host)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(10)
    caption_box = QVBoxLayout()
    caption_box.setContentsMargins(0, 0, 0, 0)
    caption_box.setSpacing(2)
    caption = label(text, "Faint")
    if required:
        # 必填星号用危险色，和灰掉的标签文字区分开
        caption.setText(f'{text} <span style="color:{theme.color("danger")}">*</span>')
    caption.setFixedWidth(label_width)
    caption.setAlignment(Qt.AlignLeft | Qt.AlignTop)
    caption_box.addWidget(caption)
    caption_box.addStretch(1)
    layout.addLayout(caption_box)
    field_box = QVBoxLayout()
    field_box.setContentsMargins(0, 0, 0, 0)
    field_box.setSpacing(8)
    field_box.addWidget(widget)
    if hint:
        field_box.addWidget(label(hint, "Micro"))
    layout.addLayout(field_box, 1)
    return host


def combo(items: list[tuple[str, object]], current=None) -> QComboBox:
    box = QComboBox()
    box.setFixedHeight(30)
    for text, data in items:
        box.addItem(text, data)
    if current is not None:
        index = box.findData(current)
        if index >= 0:
            box.setCurrentIndex(index)
    return box


def section_caption(text: str, hint: str = "") -> QWidget:
    host = QWidget()
    layout = QHBoxLayout(host)
    layout.setContentsMargins(0, 6, 0, 0)
    layout.setSpacing(8)
    layout.addWidget(label(text, "CardTitle"))
    if hint:
        layout.addWidget(label(hint, "Micro"))
    layout.addStretch(1)
    return host