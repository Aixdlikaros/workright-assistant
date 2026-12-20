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

"""设计系统：颜色令牌、字体层级、间距、圆角与主题管理。

规则
----
1. 中性色（背景、边框、文字）在所有主题里保持一致，主题只换"强调色"与它的浅色底，
   这样换主题不会让界面变成另一套软件，也不会降低文字对比度。
2. 语义色（成功/警告/危险/五类事件）不参与主题化，任何主题下含义都相同。
3. 所有控件只允许使用这里的令牌，不允许在页面里写死颜色值。
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field, asdict
from pathlib import Path

from PySide6.QtCore import QObject, QSettings, Signal
from PySide6.QtGui import QColor, QFont, QFontDatabase

# ------------------------------------------------------------------ 令牌
# 中性色：不随主题变化
NEUTRAL = {
    "bg": "#F2F3F5",
    "bg_deep": "#EDEEF1",
    "surface": "#FFFFFF",
    "surface_alt": "#FAFAFB",
    "surface_sunken": "#F7F8FA",
    "border": "#E3E5E8",
    "border_strong": "#D2D6DC",
    "border_soft": "#EDEEF1",
    "text": "#1D2129",
    "text_secondary": "#4E5969",
    "text_tertiary": "#86909C",
    "text_disabled": "#A9AEB8",
    "hover": "#F2F3F5",
    "press": "#E9EBEF",
    "overlay": "#00000018",
}

# 语义色：语义固定，不随主题变化
SEMANTIC = {
    "ok": "#1A7F37",
    "ok_soft": "#EAF6EE",
    "warn": "#9A6700",
    "warn_soft": "#FDF6E3",
    "danger": "#C0392B",
    "danger_soft": "#FBEDEB",
    "info": "#2563EB",
    "info_soft": "#EFF4FF",
    "muted": "#6B7280",
    "muted_soft": "#F3F4F6",
    "fact": "#2F6FEB",
    "fact_soft": "#EFF4FE",
    "action": "#6D5BD0",
    "action_soft": "#F2EFFB",
    "todo": "#0E7C86",
    "todo_soft": "#E9F6F7",
    "deadline": "#C2410C",
    "deadline_soft": "#FDF0E9",
    "notice": "#5B6472",
    "notice_soft": "#F1F2F4",
}

FONT_STACK = ['"Microsoft YaHei UI"', '"Segoe UI"', '"Microsoft YaHei"', '"PingFang SC"', "sans-serif"]

# 字号（逻辑像素，Qt 会自动按 DPI 缩放）
TYPE = {
    "display": 22,
    "h1": 19,
    "h2": 15,
    "h3": 13,
    "body": 13,
    "small": 12,
    "micro": 11,
    "chip": 11,
}

RADIUS = {"card": 10, "control": 7, "chip": 4, "pill": 999}
SPACE = {"xs": 4, "sm": 8, "md": 12, "lg": 16, "xl": 20, "xxl": 24}


@dataclass
class Theme:
    key: str
    name: str
    accent: str
    accent_hover: str
    accent_press: str
    accent_tint: str
    accent_border: str
    description: str = ""
    neutral: dict = field(default_factory=lambda: dict(NEUTRAL))

    def color(self, key: str) -> str:
        if key in SEMANTIC:
            return SEMANTIC[key]
        if key == "accent":
            return self.accent
        if key == "accent_hover":
            return self.accent_hover
        if key == "accent_press":
            return self.accent_press
        if key == "accent_tint":
            return self.accent_tint
        if key == "accent_border":
            return self.accent_border
        if key == "on_accent":
            return "#FFFFFF"
        return self.neutral.get(key, "#000000")

    def qcolor(self, key: str) -> QColor:
        return QColor(self.color(key))

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False)


PRESETS: list[Theme] = [
    Theme(
        key="classic_white",
        name="经典白色",
        accent="#2563EB",
        accent_hover="#1D4ED8",
        accent_press="#1E40AF",
        accent_tint="#EFF4FF",
        accent_border="#C7D9FB",
        description="白色内容区 + 蓝色强调，默认方案",
    ),
    Theme(
        key="graphite",
        name="石墨灰",
        accent="#3E4A59",
        accent_hover="#2F3945",
        accent_press="#242C36",
        accent_tint="#F1F2F4",
        accent_border="#D5D9DE",
        description="中性灰，长时间阅读最安静",
    ),
    Theme(
        key="sea_pine",
        name="海松绿",
        accent="#2F6F5E",
        accent_hover="#255A4C",
        accent_press="#1E4A3F",
        accent_tint="#EDF5F2",
        accent_border="#C9DFD7",
        description="低饱和绿色，稳妥、不刺眼",
    ),
    Theme(
        key="serene_blue",
        name="静谧蓝",
        accent="#1F6FB2",
        accent_hover="#185C95",
        accent_press="#134C7B",
        accent_tint="#EAF2F9",
        accent_border="#C4DBEC",
        description="克制的蓝，接近系统工具",
    ),
    Theme(
        key="soft_violet",
        name="柔和紫",
        accent="#6D5BD0",
        accent_hover="#5A49B8",
        accent_press="#4A3B9C",
        accent_tint="#F1EEFB",
        accent_border="#D6CEF5",
        description="低饱和紫，用于个人偏好",
    ),
]

DEFAULT_THEME_KEY = PRESETS[0].key
_THEME_BY_KEY = {t.key: t for t in PRESETS}
CURRENT: Theme = PRESETS[0]


def get_theme(key: str) -> Theme:
    return _THEME_BY_KEY.get(key, PRESETS[0])


def color(key: str) -> str:
    return CURRENT.color(key)


# ------------------------------------------------------------------ 字体
def preferred_family() -> str:
    families = set(QFontDatabase.families())
    for candidate in ("Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI", "Noto Sans CJK SC",
                      "Source Han Sans SC", "SimHei"):
        if candidate in families:
            return candidate
    return QFont().defaultFamily()


def app_font(size: int = TYPE["body"], weight: int = 400) -> QFont:
    font = QFont(preferred_family())
    font.setPixelSize(size)
    font.setWeight(QFont.Weight(weight))
    font.setHintingPreference(QFont.PreferFullHinting)
    return font


# ------------------------------------------------------------------ QSS 资源
_ASSET_CACHE: dict[str, str] = {}


def _write_asset(name: str, draw) -> str:
    """把小的勾选/箭头画成 PNG 并缓存到临时目录，QSS 里用 url() 引用。"""
    if name in _ASSET_CACHE:
        return _ASSET_CACHE[name]
    import tempfile
    from pathlib import Path

    from PySide6.QtGui import QGuiApplication, QPainter, QPixmap
    from PySide6.QtCore import Qt

    if QGuiApplication.instance() is None:
        # 没有 GUI 应用时不能创建 QPixmap：返回空串，调用处会省略 image 规则。
        return ""

    folder = Path(tempfile.gettempdir()) / "workright-ui"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"{name}.png"
    pixmap = QPixmap(24, 24)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing, True)
    draw(painter)
    painter.end()
    pixmap.save(str(target))
    _ASSET_CACHE[name] = target.as_posix()
    return _ASSET_CACHE[name]


def _check_asset() -> str:
    def draw(painter) -> None:
        from PySide6.QtCore import QPointF, Qt
        from PySide6.QtGui import QPainterPath, QPen

        pen = QPen(QColor("#FFFFFF"))
        pen.setWidthF(3.0)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        painter.setPen(pen)
        path = QPainterPath(QPointF(5, 12.5))
        path.lineTo(9.6, 17)
        path.lineTo(19, 7)
        painter.drawPath(path)

    return _write_asset("check", draw)


def _chevron_asset(up: bool = False) -> str:
    """下拉箭头。up=True 时生成朝上的版本，供 QSpinBox 的上箭头使用。"""

    def draw(painter) -> None:
        from PySide6.QtCore import QPointF, Qt
        from PySide6.QtGui import QPainterPath, QPen

        pen = QPen(QColor("#86909C"))
        pen.setWidthF(2.2)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        painter.setPen(pen)
        if up:
            path = QPainterPath(QPointF(6.5, 14.5))
            path.lineTo(12, 9)
            path.lineTo(17.5, 14.5)
        else:
            path = QPainterPath(QPointF(6.5, 9.5))
            path.lineTo(12, 15)
            path.lineTo(17.5, 9.5)
        painter.drawPath(path)

    return _write_asset("chevron-up" if up else "chevron", draw)


def build_qss(theme: Theme) -> str:
    c = theme.color
    font_family = ", ".join(FONT_STACK)
    check_icon = _check_asset()
    chevron_icon = _chevron_asset()
    chevron_up_icon = _chevron_asset(up=True)
    check_rule = f"image: url({check_icon});" if check_icon else ""
    chevron_rule = f"image: url({chevron_icon});" if chevron_icon else ""
    chevron_up_rule = f"image: url({chevron_up_icon});" if chevron_up_icon else ""
    return f"""
* {{
    font-family: {font_family};
    outline: none;
}}
QWidget {{
    color: {c('text')};
    font-size: {TYPE['body']}px;
    selection-background-color: {c('accent_tint')};
    selection-color: {c('text')};
}}
QMainWindow, QDialog {{
    background: {c('bg')};
}}
QToolTip {{
    background: {c('text')};
    color: #FFFFFF;
    border: none;
    padding: 6px 8px;
    border-radius: 6px;
    font-size: {TYPE['small']}px;
}}

/* ---------- 容器 ---------- */
#ShellRoot {{ background: {c('bg')}; }}
#TitleBar {{
    background: {c('surface')};
    border-bottom: 1px solid {c('border')};
}}
#NavRail {{
    background: {c('surface_alt')};
    border-right: 1px solid {c('border')};
}}
#SidePanel {{
    background: {c('surface')};
    border-right: 1px solid {c('border')};
}}
#NavHeader {{ background: transparent; }}
#Workspace {{ background: {c('bg')}; }}
#CalendarPane {{ background: {c('surface')}; }}
#TimelinePane {{
    background: {c('surface')};
    border-left: 1px solid {c('border')};
}}
#PageScroll {{ background: transparent; border: none; }}
#PageBody {{ background: transparent; }}

QFrame#Card {{
    background: {c('surface')};
    border: 1px solid {c('border')};
    border-radius: {RADIUS['card']}px;
}}
QFrame#CardFlat {{
    background: {c('surface_alt')};
    border: 1px solid {c('border_soft')};
    border-radius: {RADIUS['card']}px;
}}
QFrame#Divider {{ background: {c('border')}; border: none; max-height: 1px; min-height: 1px; }}
QFrame#VDivider {{ background: {c('border_soft')}; border: none; max-width: 1px; min-width: 1px; }}
QFrame#ToolbarBand {{
    background: {c('surface')};
    border: none;
}}
QFrame#SubtleBand {{
    background: {c('surface_alt')};
    border-top: 1px solid {c('border_soft')};
    border-bottom: 1px solid {c('border_soft')};
}}

/* ---------- 文本层级 ---------- */
QLabel {{ background: transparent; }}
QLabel#PageTitle {{ font-size: {TYPE['h1']}px; font-weight: 600; color: {c('text')}; }}
QLabel#MonthTitle {{ font-size: {TYPE['display']}px; font-weight: 600; color: {c('text')}; }}
QLabel#SectionTitle {{ font-size: {TYPE['h2']}px; font-weight: 600; color: {c('text')}; }}
QLabel#CardTitle {{ font-size: {TYPE['h3']}px; font-weight: 600; color: {c('text')}; }}
QLabel#Subtle {{ font-size: {TYPE['small']}px; color: {c('text_secondary')}; }}
QLabel#Faint {{ font-size: {TYPE['small']}px; color: {c('text_tertiary')}; }}
QLabel#Micro {{ font-size: {TYPE['micro']}px; color: {c('text_tertiary')}; }}
QLabel#Body {{ font-size: {TYPE['body']}px; color: {c('text')}; }}
QLabel#BodySecondary {{ font-size: {TYPE['body']}px; color: {c('text_secondary')}; }}
QLabel#DateText {{ font-size: {TYPE['small']}px; color: {c('text_tertiary')}; }}
QLabel#Danger {{ color: {c('danger')}; font-size: {TYPE['small']}px; }}
QLabel#Warning {{ color: {c('warn')}; font-size: {TYPE['small']}px; }}
QLabel#Success {{ color: {c('ok')}; font-size: {TYPE['small']}px; }}
QLabel#Counter {{ font-size: {TYPE['small']}px; color: {c('text_tertiary')}; }}
QLabel#EmptyTitle {{ font-size: {TYPE['h3']}px; font-weight: 600; color: {c('text_secondary')}; }}
QLabel#EmptyBody {{ font-size: {TYPE['small']}px; color: {c('text_tertiary')}; }}

/* ---------- 按钮 ---------- */
QPushButton {{
    background: {c('surface')};
    border: 1px solid {c('border_strong')};
    border-radius: {RADIUS['control']}px;
    padding: 0 12px;
    min-height: 30px;
    color: {c('text')};
    font-size: {TYPE['body']}px;
}}
QPushButton:hover {{ background: {c('surface_sunken')}; border-color: {c('text_disabled')}; }}
QPushButton:pressed {{ background: {c('press')}; }}
QPushButton:disabled {{ color: {c('text_disabled')}; border-color: {c('border_soft')}; background: {c('surface_alt')}; }}
QPushButton[variant="primary"] {{
    background: {c('accent')};
    border: 1px solid {c('accent')};
    color: #FFFFFF;
    font-weight: 600;
}}
QPushButton[variant="primary"]:hover {{ background: {c('accent_hover')}; border-color: {c('accent_hover')}; }}
QPushButton[variant="primary"]:pressed {{ background: {c('accent_press')}; border-color: {c('accent_press')}; }}
QPushButton[variant="primary"]:disabled {{ background: {c('border_strong')}; border-color: {c('border_strong')}; color: #FFFFFF; }}
QPushButton[variant="ghost"] {{
    background: transparent;
    border: 1px solid transparent;
    color: {c('text_secondary')};
}}
QPushButton[variant="ghost"]:hover {{ background: {c('hover')}; color: {c('text')}; }}
QPushButton[variant="ghost"]:checked {{ background: {c('accent_tint')}; color: {c('accent')}; }}
QPushButton[variant="danger"] {{
    background: {c('surface')}; border: 1px solid {c('border_strong')}; color: {c('danger')};
}}
QPushButton[variant="danger"]:hover {{
    background: {c('danger_soft')}; border-color: {c('danger')};
}}
QPushButton[variant="danger"]:pressed {{ background: {c('danger_soft')}; }}
QPushButton[variant="soft"] {{
    background: {c('accent_tint')};
    border: 1px solid {c('accent_border')};
    color: {c('accent')};
}}
QPushButton[variant="soft"]:hover {{ border-color: {c('accent')}; }}

QToolButton {{
    background: transparent;
    border: 1px solid transparent;
    border-radius: {RADIUS['control']}px;
    padding: 3px;
}}
QToolButton:hover {{ background: {c('hover')}; }}
QToolButton:pressed {{ background: {c('press')}; }}
QToolButton:checked {{ background: {c('accent_tint')}; }}
QToolButton#TitleBarButton {{ padding: 0; border-radius: 0; }}
QToolButton#TitleBarButton:hover {{ background: {c('hover')}; }}
QToolButton#CloseButton:hover {{ background: #E81123; }}
QToolButton::menu-indicator {{ image: none; }}

/* ---------- 导航 ---------- */
QPushButton#NavItem {{
    text-align: left;
    border: none;
    border-radius: {RADIUS['control']}px;
    background: transparent;
    color: {c('text_secondary')};
    padding: 0 10px;
    min-height: 34px;
    font-size: {TYPE['body']}px;
}}
QPushButton#NavItem:hover {{ background: {c('hover')}; color: {c('text')}; }}
QPushButton#NavItem:checked {{
    background: {c('accent_tint')};
    color: {c('accent')};
    font-weight: 600;
}}
QLabel#NavSection {{
    font-size: {TYPE['micro']}px;
    color: {c('text_tertiary')};
    padding: 10px 12px 4px 12px;
    letter-spacing: 1px;
}}

/* ---------- 输入 ---------- */
QLineEdit, QTextEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox, QDateEdit, QComboBox {{
    background: {c('surface')};
    border: 1px solid {c('border_strong')};
    border-radius: {RADIUS['control']}px;
    padding: 4px 8px;
    min-height: 28px;
    color: {c('text')};
    selection-background-color: {c('accent_tint')};
}}
QLineEdit:hover, QTextEdit:hover, QComboBox:hover, QDateEdit:hover, QSpinBox:hover, QDoubleSpinBox:hover {{
    border-color: {c('text_disabled')};
}}
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QDateEdit:focus,
QSpinBox:focus, QDoubleSpinBox:focus {{
    border: 1px solid {c('accent')};
}}
QLineEdit:disabled, QTextEdit:disabled, QComboBox:disabled, QDateEdit:disabled {{
    background: {c('surface_alt')};
    color: {c('text_disabled')};
}}
QLineEdit#SearchBox {{ padding-left: 6px; background: {c('surface_sunken')}; border-color: {c('border')}; }}
QLineEdit#SearchBox:focus {{ background: {c('surface')}; border-color: {c('accent')}; }}
QComboBox::drop-down {{ border: none; width: 24px; }}
QComboBox::down-arrow {{ {chevron_rule} width: 12px; height: 12px; }}
QComboBox QAbstractItemView {{
    background: {c('surface')};
    border: 1px solid {c('border_strong')};
    selection-background-color: {c('accent_tint')};
    selection-color: {c('text')};
    padding: 4px;
    outline: none;
}}
QDateEdit::drop-down {{ border: none; width: 24px; }}
QDateEdit::down-arrow {{ {chevron_rule} width: 12px; height: 12px; }}

/* ---------- 日历（DateField 弹层；必须显式覆盖，否则会吃系统深色调色板） ---------- */
QCalendarWidget {{
    background: {c('surface')};
    color: {c('text')};
    border: none;
}}
QCalendarWidget QWidget {{ alternate-background-color: {c('surface')}; }}
QCalendarWidget QWidget#qt_calendar_navigationbar {{
    background: {c('bg')};
    border: none;
    border-bottom: 1px solid {c('border')};
}}
QCalendarWidget QToolButton {{
    background: transparent;
    border: 1px solid transparent;
    border-radius: 5px;
    color: {c('text')};
    font-size: {TYPE['small']}px;
    font-weight: 600;
    padding: 2px 6px;
    margin: 1px;
    min-height: 22px;
}}
QCalendarWidget QToolButton:hover {{ background: {c('hover')}; }}
QCalendarWidget QToolButton:pressed {{ background: {c('press')}; }}
QCalendarWidget QToolButton::menu-indicator {{ image: none; }}
QCalendarWidget QSpinBox {{
    background: {c('surface')};
    border: 1px solid {c('border_strong')};
    border-radius: 5px;
    color: {c('text')};
    selection-background-color: {c('accent')};
    selection-color: #FFFFFF;
    padding: 1px 4px;
    min-height: 22px;
}}
QCalendarWidget QSpinBox::up-button, QCalendarWidget QSpinBox::down-button {{
    background: transparent;
    border: none;
    width: 14px;
}}
QCalendarWidget QSpinBox::up-arrow {{ {chevron_up_rule} width: 9px; height: 9px; }}
QCalendarWidget QSpinBox::down-arrow {{ {chevron_rule} width: 9px; height: 9px; }}
QCalendarWidget QAbstractItemView:enabled {{
    color: {c('text')};
    background: {c('surface')};
    selection-background-color: {c('accent')};
    selection-color: #FFFFFF;
    outline: none;
}}
QCalendarWidget QAbstractItemView:disabled {{ color: {c('text_disabled')}; }}
QCheckBox, QRadioButton {{ spacing: 8px; color: {c('text')}; }}
QCheckBox::indicator, QRadioButton::indicator {{
    width: 15px; height: 15px;
    border: 1px solid {c('text_disabled')};
    background: {c('surface')};
    border-radius: 3px;
}}
QCheckBox::indicator:hover, QRadioButton::indicator:hover {{ border-color: {c('accent')}; }}
QCheckBox::indicator:checked {{
    background: {c('accent')}; border-color: {c('accent')};
    {check_rule}
}}
QRadioButton::indicator {{ border-radius: 8px; }}
QRadioButton::indicator:checked {{ background: {c('accent')}; border-color: {c('accent')}; }}

/* ---------- 列表 / 表格 ---------- */
QListWidget, QTreeWidget, QTableWidget, QListView, QTreeView, QTableView {{
    background: {c('surface')};
    border: 1px solid {c('border')};
    border-radius: {RADIUS['card']}px;
    outline: none;
    alternate-background-color: {c('surface_alt')};
    gridline-color: {c('border_soft')};
}}
QListWidget::item, QTreeWidget::item {{ padding: 6px 8px; border-radius: 6px; }}
QListWidget::item:hover, QTreeWidget::item:hover {{ background: {c('hover')}; }}
QListWidget::item:selected, QTreeWidget::item:selected, QTableWidget::item:selected {{
    background: {c('accent_tint')};
    color: {c('text')};
}}
QHeaderView::section {{
    background: {c('surface_alt')};
    border: none;
    border-bottom: 1px solid {c('border')};
    padding: 6px 8px;
    color: {c('text_secondary')};
    font-size: {TYPE['small']}px;
    font-weight: 600;
}}
QTableWidget {{ gridline-color: {c('border_soft')}; }}
QTableWidget::item {{ padding: 4px 8px; }}

/* ---------- 滚动条 ---------- */
QScrollArea {{ background: transparent; border: none; }}
QScrollBar:vertical {{
    background: transparent; width: 10px; margin: 2px 2px 2px 0;
}}
QScrollBar::handle:vertical {{
    background: #D7DAE0; border-radius: 4px; min-height: 32px;
}}
QScrollBar::handle:vertical:hover {{ background: #BFC4CC; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 0 2px 2px 2px; }}
QScrollBar::handle:horizontal {{ background: #D7DAE0; border-radius: 4px; min-width: 32px; }}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; }}
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{ background: transparent; }}

/* ---------- 选项卡 ---------- */
QTabWidget::pane {{ border: none; background: transparent; }}
QTabBar {{ background: transparent; }}
QTabBar::tab {{
    background: transparent;
    color: {c('text_secondary')};
    padding: 7px 14px;
    margin-right: 4px;
    border: none;
    border-bottom: 2px solid transparent;
    font-size: {TYPE['body']}px;
}}
QTabBar::tab:hover {{ color: {c('text')}; }}
QTabBar::tab:selected {{ color: {c('accent')}; border-bottom: 2px solid {c('accent')}; font-weight: 600; }}

/* ---------- 分段控件 ---------- */
QWidget#Segment {{
    background: {c('surface_sunken')};
    border: 1px solid {c('border')};
    border-radius: {RADIUS['control']}px;
}}
QPushButton#SegmentButton {{
    background: transparent;
    border: none;
    border-radius: 5px;
    padding: 0 10px;
    min-height: 26px;
    color: {c('text_secondary')};
    font-size: {TYPE['small']}px;
}}
QPushButton#SegmentButton:hover {{ color: {c('text')}; }}
QPushButton#SegmentButton:checked {{
    background: {c('surface')};
    color: {c('text')};
    font-weight: 600;
    border: 1px solid {c('border')};
}}

/* ---------- 状态徽标 ---------- */
QLabel[badge="ok"] {{ color: {c('ok')}; background: {c('ok_soft')}; border-radius: 4px; padding: 1px 6px; font-size: {TYPE['micro']}px; }}
QLabel[badge="warn"] {{ color: {c('warn')}; background: {c('warn_soft')}; border-radius: 4px; padding: 1px 6px; font-size: {TYPE['micro']}px; }}
QLabel[badge="danger"] {{ color: {c('danger')}; background: {c('danger_soft')}; border-radius: 4px; padding: 1px 6px; font-size: {TYPE['micro']}px; }}
QLabel[badge="muted"] {{ color: {c('text_secondary')}; background: {c('muted_soft')}; border-radius: 4px; padding: 1px 6px; font-size: {TYPE['micro']}px; }}
QLabel[badge="accent"] {{ color: {c('accent')}; background: {c('accent_tint')}; border-radius: 4px; padding: 1px 6px; font-size: {TYPE['micro']}px; }}

/* 五类事件标签：颜色固定，保证任何主题下含义一致 */
QLabel[chip="fact"] {{ color: {SEMANTIC['fact']}; background: {SEMANTIC['fact_soft']}; border-radius: 4px; padding: 0 5px; font-size: {TYPE['micro']}px; }}
QLabel[chip="action"] {{ color: {SEMANTIC['action']}; background: {SEMANTIC['action_soft']}; border-radius: 4px; padding: 0 5px; font-size: {TYPE['micro']}px; }}
QLabel[chip="todo"] {{ color: {SEMANTIC['todo']}; background: {SEMANTIC['todo_soft']}; border-radius: 4px; padding: 0 5px; font-size: {TYPE['micro']}px; }}
QLabel[chip="deadline"] {{ color: {SEMANTIC['deadline']}; background: {SEMANTIC['deadline_soft']}; border-radius: 4px; padding: 0 5px; font-size: {TYPE['micro']}px; }}
QLabel[chip="notice"] {{ color: {SEMANTIC['notice']}; background: {SEMANTIC['notice_soft']}; border-radius: 4px; padding: 0 5px; font-size: {TYPE['micro']}px; }}

/* ---------- 左侧列表行 ---------- */
QFrame#ListRow {{
    background: {c('surface')};
    border: 1px solid {c('border')};
    border-radius: {RADIUS['card']}px;
}}
QFrame#ListRow:hover {{ border-color: {c('border_strong')}; background: {c('surface_alt')}; }}
QFrame#ListRow[selected="true"] {{
    border-color: {c('accent_border')};
    background: {c('accent_tint')};
}}

/* ---------- 阅读区 ---------- */
QTextBrowser#Reader {{
    background: {c('surface')};
    border: none;
    padding: 0;
}}
QTextBrowser#DocPreview {{
    background: {c('surface')};
    border: 1px solid {c('border')};
    border-radius: {RADIUS['card']}px;
    padding: 8px;
}}

/* ---------- 菜单 ---------- */
QMenu {{
    background: {c('surface')};
    border: 1px solid {c('border_strong')};
    border-radius: 8px;
    padding: 6px;
}}
QMenu::item {{ padding: 6px 18px 6px 12px; border-radius: 5px; }}
QMenu::item:selected {{ background: {c('accent_tint')}; color: {c('text')}; }}
QMenu::separator {{ height: 1px; background: {c('border_soft')}; margin: 4px 6px; }}

QProgressBar {{
    background: {c('surface_sunken')};
    border: none;
    border-radius: 3px;
    height: 6px;
    text-align: center;
    color: transparent;
}}
QProgressBar::chunk {{ background: {c('accent')}; border-radius: 3px; }}

QSplitter::handle {{ background: transparent; }}
QSplitter::handle:horizontal {{ width: 6px; }}
QSplitter::handle:hover {{ background: {c('border_soft')}; }}
"""


# ------------------------------------------------------------------ 设置存储
def ui_settings() -> QSettings:
    """界面偏好（主题、窗口位置）的存放位置。

    默认写本机用户注册表；设置 WORKRIGHTS_SETTINGS 环境变量可改为 ini 文件，
    便于测试、截图和便携使用，且不会污染真实用户偏好。
    """
    override = os.environ.get("WORKRIGHTS_SETTINGS")
    if override:
        Path(override).parent.mkdir(parents=True, exist_ok=True)
        return QSettings(override, QSettings.IniFormat)
    return QSettings("WorkRights", "Assistant")


# ------------------------------------------------------------------ 主题管理
class ThemeManager(QObject):
    """负责主题的读取、保存与广播。所有页面连接 changed 信号即可同步刷新。"""

    changed = Signal(object)

    def __init__(self, settings: QSettings | None = None) -> None:
        super().__init__()
        self._settings = settings or ui_settings()
        self._theme = get_theme(str(self._settings.value("ui/theme", DEFAULT_THEME_KEY)))

    @property
    def theme(self) -> Theme:
        return self._theme

    def apply(self, key: str, *, persist: bool = True) -> None:
        global CURRENT
        theme = get_theme(key)
        _THEME_BY_KEY[theme.key] = theme
        self._theme = theme
        CURRENT = theme
        if persist:
            self._settings.setValue("ui/theme", theme.key)
            self._settings.sync()
        self.changed.emit(theme)

    def reset(self) -> None:
        self.apply(DEFAULT_THEME_KEY)


# 供绘制型控件直接取色（它们自己 paint，不走 QSS）
def current() -> Theme:
    return CURRENT