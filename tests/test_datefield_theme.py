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

"""日期选择器（DateField 弹层）的可读性与主题一致性测试。

回归的是一类真实故障：Windows 深色模式下，QCalendarWidget 的导航条没有 QSS 覆盖，
背景取自系统 palette（近黑）而文字取自应用主题（近黑），出现"黑底黑字"。

测试手段：真实点开弹层 → 抓图 → 统计区域内的主色，断言它不是深色 palette，
并且与文字颜色的对比度达标。既覆盖浅色 palette，也覆盖深色 palette。
"""

from __future__ import annotations

import datetime as dt

import pytest

from app.ui import theme
from app.ui.dialogs.base import DateField

# ---------------------------------------------------------------- 颜色工具


def luminance(hex_color: str) -> float:
    value = hex_color.lstrip("#")
    channels = [int(value[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast(fg: str, bg: str) -> float:
    a, b = luminance(fg), luminance(bg)
    lighter, darker = max(a, b), min(a, b)
    return (lighter + 0.05) / (darker + 0.05)


def dominant_color(image, left: int, top: int, width: int, height: int) -> str:
    """区域内出现次数最多的颜色（避开文字笔画，取背景主色）。"""
    counts: dict[str, int] = {}
    for y in range(top, min(top + height, image.height())):
        for x in range(left, min(left + width, image.width())):
            name = image.pixelColor(x, y).name().upper()
            counts[name] = counts.get(name, 0) + 1
    assert counts, "采样区域为空"
    return max(counts.items(), key=lambda kv: kv[1])[0]


def dark_ratio(image, threshold: float = 0.25) -> float:
    """深色像素占比。

    与具体几何无关：无论黑底出现在导航条还是日期网格，都会显著抬升这个比例。
    正常界面里只有文字笔画是深色，占比通常低于 5%。
    """
    total = 0
    dark = 0
    for y in range(image.height()):
        for x in range(image.width()):
            total += 1
            if luminance(image.pixelColor(x, y).name()) < threshold:
                dark += 1
    return dark / total if total else 0.0


def dark_palette():
    from PySide6.QtGui import QColor, QPalette

    palette = QPalette()
    palette.setColor(QPalette.Window, QColor("#1e1e1e"))
    palette.setColor(QPalette.WindowText, QColor("#e8e8e8"))
    palette.setColor(QPalette.Base, QColor("#1e1e1e"))
    palette.setColor(QPalette.Text, QColor("#e8e8e8"))
    palette.setColor(QPalette.Button, QColor("#2d2d30"))
    palette.setColor(QPalette.ButtonText, QColor("#e8e8e8"))
    palette.setColor(QPalette.Highlight, QColor("#264f78"))
    palette.setColor(QPalette.HighlightedText, QColor("#ffffff"))
    return palette


# ---------------------------------------------------------------- 夹具


@pytest.fixture()
def styled_app(qt_app):
    """应用主题样式；结束后还原 palette / 样式表 / 样式，避免污染其它用例。

    必须和 main.create_app() 一样使用 Fusion：离屏环境默认样式与真实运行时不同，
    否则像素断言的基线会和产品实际观感对不上。
    """
    original_palette = qt_app.palette()
    original_qss = qt_app.styleSheet()
    original_style = qt_app.style().objectName()
    qt_app.setStyle("Fusion")
    qt_app.setStyleSheet(theme.build_qss(theme.PRESETS[0]))
    yield qt_app
    qt_app.setStyleSheet(original_qss)
    qt_app.setPalette(original_palette)
    qt_app.setStyle(original_style)


def open_picker(field: DateField, timeout_ticks: int = 120) -> dict:
    """真实鼠标点开弹层，在弹层存活期间采集事实后关闭。

    返回 {"image", "calendar_height", "first_day", "weekend_sat", "weekend_sun", "size"}。
    必须在这里取值：弹层设置了 WA_DeleteOnClose，关闭后子控件即被销毁。
    """
    from PySide6.QtCore import Qt, QTimer
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QCalendarWidget

    captured: dict = {}

    def attempt(n: int = 0) -> None:
        dialog = QApplication.activeModalWidget()
        # 外层表单弹窗也是模态的，而且它的子树里就能 findChild 到弹层的日历，
        # 所以必须用窗口标志位认出真正的日期弹层（Qt.Popup）。
        is_picker = (dialog is not None
                     and bool(dialog.windowFlags() & Qt.Popup)
                     and dialog.findChild(QCalendarWidget) is not None)
        if not is_picker or not dialog.isVisible():
            if n < timeout_ticks:
                QTimer.singleShot(20, lambda: attempt(n + 1))
            return
        calendar = dialog.findChild(QCalendarWidget)
        for _ in range(8):
            QApplication.processEvents()
        captured["image"] = dialog.grab().toImage()
        captured["size"] = (dialog.width(), dialog.height())
        captured["calendar_height"] = calendar.height()
        captured["first_day"] = calendar.firstDayOfWeek()
        captured["weekend_sat"] = calendar.weekdayTextFormat(
            Qt.Saturday).foreground().color().name().upper()
        captured["weekend_sun"] = calendar.weekdayTextFormat(
            Qt.Sunday).foreground().color().name().upper()
        dialog.accept()

    QTimer.singleShot(0, lambda: attempt(0))
    QTest.mouseClick(field._button, Qt.LeftButton)   # 阻塞到弹层关闭
    QApplication.processEvents()
    return captured


# ---------------------------------------------------------------- 样式覆盖


def test_calendar_qss_covers_all_subwidgets():
    """导航条、按钮、年份框、网格都必须显式上色，否则会退回系统调色板。"""
    qss = theme.build_qss(theme.PRESETS[0])
    for selector in (
        "QCalendarWidget {",
        "QCalendarWidget QWidget#qt_calendar_navigationbar",
        "QCalendarWidget QToolButton",
        "QCalendarWidget QSpinBox",
        "QCalendarWidget QAbstractItemView:enabled",
    ):
        assert selector in qss, f"缺少日历样式：{selector}"
    # 占位符必须全部替换
    for placeholder in ("{chevron_up_rule", "{chevron_rule", "{c(", "{TYPE"):
        assert placeholder not in qss


@pytest.mark.parametrize("dark", [False, True])
def test_picker_background_ignores_system_palette(styled_app, dark):
    """深色 palette 下弹层背景仍必须是主题浅色，不能变黑。"""
    if dark:
        styled_app.setPalette(dark_palette())

    field = DateField(optional=True, placeholder="入职日期")
    field.show()
    try:
        shot = open_picker(field)
        image = shot.get("image")
        assert image is not None, "日期弹层没有打开"

        # 整块面板不允许出现大面积深色（黑底黑字的直接特征）。
        # 阈值按实测标定：正常界面约 6%~13%（文字笔画、蓝色选中格），
        # 黑底故障约 55%，取 30% 两侧都有余量，也不受字体差异影响。
        ratio = dark_ratio(image)
        assert ratio < 0.30, f"弹层里有 {ratio:.0%} 的像素是深色，疑似黑底"

        # 日期网格区域主色必须是卡片白
        grid_bg = dominant_color(image, 12, int(image.height() * 0.45),
                                 image.width() - 24, 18)
        assert luminance(grid_bg) > 0.9, f"日期网格背景过暗：{grid_bg}"
        assert contrast(theme.color("text"), grid_bg) >= 4.5
    finally:
        field.close()


@pytest.mark.parametrize("dark", [False, True])
def test_picker_calendar_is_not_clipped(styled_app, dark):
    """QCalendarWidget 的 sizeHint 只有 153px，会把第 6 周切掉；必须给足高度。"""
    if dark:
        styled_app.setPalette(dark_palette())

    field = DateField(optional=True, placeholder="入职日期")
    field.show()
    try:
        shot = open_picker(field)
        height = shot.get("calendar_height")
        assert height is not None, "没拿到日历控件"
        assert height >= 184, f"日历高度不足，末行会被裁切：{height}"
    finally:
        field.close()


def test_picker_uses_theme_weekend_color_and_sunday_first(styled_app):
    """周末不能用 Qt 默认红色；首列要和主页月历一致（周日）。"""
    from PySide6.QtCore import Qt

    field = DateField(optional=True, placeholder="入职日期")
    field.show()
    try:
        shot = open_picker(field)
        expected = theme.color("text_secondary").upper()
        assert shot.get("weekend_sat") == expected, f"周六颜色未跟主题：{shot.get('weekend_sat')}"
        assert shot.get("weekend_sun") == expected, f"周日颜色未跟主题：{shot.get('weekend_sun')}"
        assert shot.get("first_day") == Qt.Sunday
    finally:
        field.close()


def test_picker_selection_and_cancel_keep_value(styled_app):
    """确认写入、取消不改值：弹层交互的回归。"""
    from PySide6.QtCore import QDate, Qt, QTimer
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QCalendarWidget, QPushButton

    field = DateField(optional=True, placeholder="入职日期")
    field.set_value(dt.date(2026, 3, 15))
    field.show()
    try:
        def accept_with(qdate):
            def attempt(n=0):
                dialog = QApplication.activeModalWidget()
                if dialog is None or not dialog.isVisible():
                    if n < 120:
                        QTimer.singleShot(20, lambda: attempt(n + 1))
                    return
                for _ in range(6):
                    QApplication.processEvents()
                calendar = dialog.findChild(QCalendarWidget)
                calendar.setSelectedDate(qdate)
                for btn in dialog.findChildren(QPushButton):
                    if btn.text().strip() == "确定":
                        QTest.mouseClick(btn, Qt.LeftButton)
                        return
                dialog.accept()

            QTimer.singleShot(0, lambda: attempt(0))
            QTest.mouseClick(field._button, Qt.LeftButton)
            QApplication.processEvents()

        accept_with(QDate(2026, 7, 1))
        assert field.value() == dt.date(2026, 7, 1)

        # 取消（Esc）不改值
        def escape(n=0):
            dialog = QApplication.activeModalWidget()
            if dialog is None or not dialog.isVisible():
                if n < 120:
                    QTimer.singleShot(20, lambda: escape(n + 1))
                return
            QTest.keyClick(dialog, Qt.Key_Escape)

        QTimer.singleShot(0, lambda: escape(0))
        QTest.mouseClick(field._button, Qt.LeftButton)
        QApplication.processEvents()
        assert field.value() == dt.date(2026, 7, 1)
    finally:
        field.close()


def test_picker_inside_a_real_dialog_is_light(session):
    """从真实弹窗内部打开日期面板，背景必须是浅色。

    这是用户实际遇到的路径：入职/离职日期在 IssueDialog 里，而弹窗的内容区是
    QScrollArea。BaseDialog 曾经给滚动区设了无选择器的 `background: transparent`，
    这条规则会级联到弹层里的日历，导致调色板 Base 变成空值、整块渲染成黑底。
    独立的 DateField 测不出这个问题，必须放在弹窗上下文里测。
    """
    from PySide6.QtWidgets import QApplication

    from app.ui.dialogs.issue_dialog import IssueDialog

    dialog = IssueDialog(None, session)
    dialog.show()
    QApplication.processEvents()
    try:
        shot = open_picker(dialog._start)
        image = shot.get("image")
        assert image is not None, "弹窗内的日期面板没有打开"
        # 黑底故障时这里整块是纯黑（luminance=0），这条断言是本次回归的核心
        grid = dominant_color(image, 12, int(image.height() * 0.45),
                              image.width() - 24, 18)
        assert luminance(grid) > 0.9, f"弹窗内日期网格背景过暗：{grid}"
        assert contrast(theme.color("text"), grid) >= 4.5
        # 整块面板也不允许出现大面积深色（正常约 6%~13%，纯黑底约 55%）
        ratio = dark_ratio(image)
        assert ratio < 0.30, f"弹窗内弹层有 {ratio:.0%} 的像素是深色，疑似黑底"
    finally:
        dialog.close()
        dialog.deleteLater()
        QApplication.processEvents()


def test_every_dialog_date_field_is_the_same_widget(session):
    """所有日期入口共用同一个 DateField，不允许某个弹窗自己造控件。

    当前共 12 个：入职/离职 2 + 事件（发生/计划/完成/期限/通知）5 + 提醒 1
    + 证据添加 1 + 期限计算器 3（随所选规则变化）。
    """
    from PySide6.QtWidgets import QApplication, QWidget

    from app.ui.dialogs.deadline_dialog import DeadlineDialog
    from app.ui.dialogs.event_dialog import EventDialog
    from app.ui.dialogs.evidence_dialog import EvidenceDialog
    from app.ui.dialogs.issue_dialog import IssueDialog

    # 统一挂在一个宿主控件下，销毁顺序由 Qt 保证，避免退出时对象已删又被访问
    host = QWidget()
    dialogs = [
        IssueDialog(host, session),
        EventDialog(host, session),
        EvidenceDialog(host, session),
        DeadlineDialog(host, session),
    ]
    total = 0
    try:
        for dialog in dialogs:
            fields = dialog.findChildren(DateField)
            assert fields, f"{type(dialog).__name__} 里没有 DateField"
            total += len(fields)
    finally:
        for dialog in dialogs:
            dialog.close()
        host.close()
        host.deleteLater()
        QApplication.processEvents()
    # 入职/离职 2 + 事件 5 + 提醒 1 + 证据添加 1 + 期限计算器 3 = 12
    assert total >= 12, f"日期入口少于 12 个：{total}"