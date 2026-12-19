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

"""线性图标。全部用内联 SVG 绘制，随主题色变化，不依赖图片资源。

所有图标统一 24×24 视框、1.6 描边、圆角线帽，保证放在一起时粗细一致。
"""

from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

from . import theme

P = {
    "calendar": '<rect x="3.5" y="5" width="17" height="15.5" rx="2.5"/><path d="M8 3.5v3M16 3.5v3M3.5 10h17"/>',
    "calendar-clock": (
        '<rect x="3.5" y="5" width="12.5" height="15.5" rx="2.5"/><path d="M7.5 3.5v3M12 3.5v3M3.5 10h12.5"/>'
        '<circle cx="17.2" cy="16.8" r="3.6"/><path d="M17.2 15.2v1.7l1.2.8"/>'
    ),
    "briefcase": (
        '<rect x="3" y="7.5" width="18" height="12" rx="2.2"/><path d="M9 7.5V6a2 2 0 0 1 2-2h2a2 2 0 0 1 2 2v1.5"/>'
        '<path d="M3 12.5h18"/>'
    ),
    "paperclip": (
        '<path d="M20 11.5 12.3 19a4.2 4.2 0 0 1-6-6l8-8a3 3 0 0 1 4.2 4.2l-8 8a1.8 1.8 0 0 1-2.6-2.6l7.4-7.4"/>'
    ),
    "book": (
        '<path d="M4 5.5A2 2 0 0 1 6 3.5h5v17H6a2 2 0 0 0-2 2z"/>'
        '<path d="M20 5.5a2 2 0 0 0-2-2h-5v17h5a2 2 0 0 1 2 2z"/>'
    ),
    "settings": (
        '<circle cx="12" cy="12" r="3.2"/>'
        '<path d="M19.4 14.5a1.6 1.6 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.6 1.6 0 0 0-2.7 1.1v.3a2 2 0 1 1-4 0v-.2a1.6 1.6 0 0 0-2.7-1.2l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.6 1.6 0 0 0-1.1-2.7h-.3a2 2 0 1 1 0-4h.2a1.6 1.6 0 0 0 1.2-2.7l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.6 1.6 0 0 0 2.7-1.1v-.3a2 2 0 1 1 4 0v.2a1.6 1.6 0 0 0 2.7 1.2l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.6 1.6 0 0 0 1.1 2.7h.3a2 2 0 1 1 0 4h-.2a1.6 1.6 0 0 0-1.5 1z"/>'
    ),
    "chevron-left": '<path d="M14.5 5.5 8 12l6.5 6.5"/>',
    "chevron-right": '<path d="M9.5 5.5 16 12l-6.5 6.5"/>',
    "chevron-down": '<path d="M5.5 9.5 12 16l6.5-6.5"/>',
    "chevron-up": '<path d="M5.5 14.5 12 8l6.5 6.5"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "search": '<circle cx="10.8" cy="10.8" r="6.3"/><path d="m15.6 15.6 4.1 4.1"/>',
    "x": '<path d="M6 6l12 12M18 6 6 18"/>',
    "minus": '<path d="M5 12h14"/>',
    "square": '<rect x="5" y="5" width="14" height="14" rx="1.6"/>',
    "restore": '<rect x="4" y="8" width="12" height="12" rx="1.8"/><path d="M8 5.5V4h11v11h-1.5"/>',
    "trash": '<path d="M4 7h16M9 7V4.8A1.3 1.3 0 0 1 10.3 3.5h3.4A1.3 1.3 0 0 1 15 4.8V7"/>'
             '<path d="M6 7l.9 12.1A1.9 1.9 0 0 0 8.8 21h6.4a1.9 1.9 0 0 0 1.9-1.9L18 7"/><path d="M10 11v6M14 11v6"/>',
    "pencil": '<path d="M16.5 4.5a2.1 2.1 0 0 1 3 3L8 19l-4.5 1.2L4.8 16z"/>',
    "upload": '<path d="M12 16V4.5M7.5 9 12 4.5 16.5 9"/><path d="M4.5 15v3.5A1.5 1.5 0 0 0 6 20h12a1.5 1.5 0 0 0 1.5-1.5V15"/>',
    "download": '<path d="M12 4v11.5M7.5 11 12 15.5 16.5 11"/><path d="M4.5 15v3.5A1.5 1.5 0 0 0 6 20h12a1.5 1.5 0 0 0 1.5-1.5V15"/>',
    "check": '<path d="m5 12.5 4.5 4.5L19 7"/>',
    "check-circle": '<circle cx="12" cy="12" r="8.5"/><path d="m8.4 12.2 2.6 2.6 4.6-4.8"/>',
    "clock": '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3.2 2"/>',
    "alert-triangle": '<path d="M10.6 4.3 3.3 17.2A1.6 1.6 0 0 0 4.7 19.6h14.6a1.6 1.6 0 0 0 1.4-2.4L13.4 4.3a1.6 1.6 0 0 0-2.8 0z"/><path d="M12 9.5v4M12 16.6v.1"/>',
    "alert-circle": '<circle cx="12" cy="12" r="8.5"/><path d="M12 8v4.6M12 15.8v.1"/>',
    "info": '<circle cx="12" cy="12" r="8.5"/><path d="M12 11v5M12 8v.1"/>',
    "palette": (
        '<path d="M12 3.5a8.5 8.5 0 0 0 0 17c1.4 0 2-1 2-1.9 0-1.5-1.6-1.7-1.6-3 0-1 .8-1.7 1.8-1.7h1.6a4.7 4.7 0 0 0 4.7-4.7c0-3.2-3.6-5.7-8.5-5.7z"/>'
        '<circle cx="8" cy="9.5" r="1.1" fill="COLOR" stroke="none"/><circle cx="12" cy="7.6" r="1.1" fill="COLOR" stroke="none"/>'
        '<circle cx="8.4" cy="14" r="1.1" fill="COLOR" stroke="none"/>'
    ),
    "database": (
        '<ellipse cx="12" cy="6" rx="7.5" ry="3"/><path d="M4.5 6v12c0 1.7 3.4 3 7.5 3s7.5-1.3 7.5-3V6"/>'
        '<path d="M4.5 12c0 1.7 3.4 3 7.5 3s7.5-1.3 7.5-3"/>'
    ),
    "printer": (
        '<path d="M7 9V3.5h10V9"/><rect x="3.5" y="9" width="17" height="7" rx="1.6"/>'
        '<path d="M7 14h10v6.5H7z"/>'
    ),
    "shield": '<path d="M12 3.2 5 6v5.6c0 4.3 3 7.5 7 9.2 4-1.7 7-4.9 7-9.2V6z"/><path d="m9 12 2.2 2.2 4-4.2"/>',
    "file-text": (
        '<path d="M13.5 3.5H7A1.8 1.8 0 0 0 5.2 5.3v13.4A1.8 1.8 0 0 0 7 20.5h10a1.8 1.8 0 0 0 1.8-1.8V9z"/>'
        '<path d="M13.5 3.5V9h5.3"/><path d="M8.5 13h7M8.5 16.5h7"/>'
    ),
    "folder": '<path d="M3.5 7.2A1.7 1.7 0 0 1 5.2 5.5h4l2 2.4h7.6a1.7 1.7 0 0 1 1.7 1.7v8a1.7 1.7 0 0 1-1.7 1.7H5.2a1.7 1.7 0 0 1-1.7-1.7z"/>',
    "image": '<rect x="3.5" y="4.5" width="17" height="15" rx="2"/><circle cx="8.6" cy="9.6" r="1.6"/><path d="m4.5 17 4.6-4.6 3.3 3.3 3-3 4.1 4.3"/>',
    "list": '<path d="M8.5 6.5h12M8.5 12h12M8.5 17.5h12"/><path d="M4 6.5h.1M4 12h.1M4 17.5h.1"/>',
    "filter": '<path d="M3.8 5.2h16.4l-6.4 7.6v6.3l-3.6 1.7v-8z"/>',
    "sort-desc": '<path d="M7 4.5v15M3.6 16 7 19.5 10.4 16"/><path d="M13.5 7h7M13.5 12h5M13.5 17h3"/>',
    "sort-asc": '<path d="M7 19.5v-15M3.6 8 7 4.5 10.4 8"/><path d="M13.5 7h7M13.5 12h5M13.5 17h3"/>',
    "panel-right-close": '<rect x="3.5" y="4.5" width="17" height="15" rx="2"/><path d="M15 4.5v15"/><path d="m11 10 2 2-2 2"/>',
    "panel-right-open": '<rect x="3.5" y="4.5" width="17" height="15" rx="2"/><path d="M15 4.5v15"/><path d="m13 10-2 2 2 2"/>',
    "panel-left-close": '<rect x="3.5" y="4.5" width="17" height="15" rx="2"/><path d="M9 4.5v15"/><path d="m13 10-2 2 2 2"/>',
    "panel-left-open": '<rect x="3.5" y="4.5" width="17" height="15" rx="2"/><path d="M9 4.5v15"/><path d="m11 10 2 2-2 2"/>',
    "more": '<circle cx="6" cy="12" r="1.4" fill="COLOR" stroke="none"/><circle cx="12" cy="12" r="1.4" fill="COLOR" stroke="none"/><circle cx="18" cy="12" r="1.4" fill="COLOR" stroke="none"/>',
    "map-pin": '<path d="M12 21s7-6.1 7-11a7 7 0 1 0-14 0c0 4.9 7 11 7 11z"/><circle cx="12" cy="10" r="2.6"/>',
    "phone": '<path d="M8.2 4.2 10 8.1 7.9 9.6a12.5 12.5 0 0 0 6.5 6.5l1.5-2.1 3.9 1.8v3a1.9 1.9 0 0 1-2.1 1.9C10.7 20 4 13.3 3.3 6.3A1.9 1.9 0 0 1 5.2 4.2z"/>',
    "arrow-right": '<path d="M4.5 12h15M13.5 6l6 6-6 6"/>',
    "rotate": '<path d="M20 12a8 8 0 1 1-2.6-5.9"/><path d="M20 4.5V10h-5.5"/>',
    "spark": '<path d="M12 3.5 13.9 9l5.6 2-5.6 2-1.9 5.5L10.1 13 4.5 11l5.6-2z"/>',
    "link": '<path d="M10 14a3.6 3.6 0 0 0 5.1 0l2.8-2.8a3.6 3.6 0 0 0-5.1-5.1l-1.4 1.4"/><path d="M14 10a3.6 3.6 0 0 0-5.1 0L6.1 12.8a3.6 3.6 0 0 0 5.1 5.1l1.4-1.4"/>',
    "pin": '<path d="M9 3.5h6l-1 5 3 3v2H7v-2l3-3z"/><path d="M12 13.5v7"/>',
    "flag": '<path d="M6 21V4.2c0-.6.5-1 1-.8 2 .7 4 1.5 6 1 1.6-.4 3-.9 3.8-1.2.5-.2 1.2.2 1.2.8v8.6c0 .5-.3.9-.8 1.1-2 .8-4.6 1.3-6.8.6-1.5-.5-3-.6-4.4-.3"/>',
    "users": '<circle cx="9.2" cy="8.4" r="3.4"/><path d="M3.2 20c0-3.3 2.7-5.6 6-5.6s6 2.3 6 5.6"/><path d="M16.2 5.4a3.4 3.4 0 0 1 0 6.6M17.5 14.8c2 .7 3.4 2.4 3.4 4.6"/>',
    "edit-doc": '<path d="M13 3.5H6.8A1.8 1.8 0 0 0 5 5.3v13.4a1.8 1.8 0 0 0 1.8 1.8h10a1.8 1.8 0 0 0 1.8-1.8V9z"/><path d="M13 3.5V9h5.3"/><path d="m9 16 2.8-.6 4-4a1.4 1.4 0 0 0-2-2l-4 4z"/>',
}


def _svg_markup(name: str, color: str, stroke: float) -> bytes:
    body = P.get(name)
    if body is None:
        body = P["info"]
    body = body.replace("COLOR", color)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
        f'stroke="{color}" stroke-width="{stroke}" stroke-linecap="round" stroke-linejoin="round">'
        f"{body}</svg>"
    ).encode("utf-8")


@lru_cache(maxsize=512)
def pixmap(name: str, color: str, size: int = 18, dpr: float = 1.0) -> QPixmap:
    stroke = 1.6 if size >= 18 else 1.75
    renderer = QSvgRenderer(QByteArray(_svg_markup(name, color, stroke)))
    pm = QPixmap(int(size * dpr), int(size * dpr))
    pm.fill(Qt.transparent)
    pm.setDevicePixelRatio(dpr)
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.Antialiasing, True)
    renderer.render(painter, QRectF(0, 0, size, size))
    painter.end()
    return pm


def icon(name: str, *, color: str | None = None, size: int = 18, dpr: float = 1.0) -> QIcon:
    color = color or theme.color("text_secondary")
    return QIcon(pixmap(name, color, size, dpr))


def icon_colored(name: str, key: str, *, size: int = 18, dpr: float = 1.0) -> QIcon:
    return icon(name, color=theme.color(key), size=size, dpr=dpr)


def empty_pixmap(name: str = "search", *, color: str = "#A9AEB8", size: int = 48) -> QPixmap:
    return pixmap(name, color, size, 1.0)


@lru_cache(maxsize=1)
def app_icon() -> QIcon:
    """应用图标：强调色圆角底 + 白色盾牌。窗口、任务栏、托盘共用。"""
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QPainter, QPainterPath

    icon_obj = QIcon()
    accent = QColor(theme.PRESETS[0].accent)
    for size in (16, 24, 32, 48, 64, 128, 256):
        pm = QPixmap(size, size)
        pm.fill(Qt.transparent)
        painter = QPainter(pm)
        painter.setRenderHint(QPainter.Antialiasing, True)
        path = QPainterPath()
        radius = size * 0.22
        path.addRoundedRect(QRectF(0, 0, size, size), radius, radius)
        painter.fillPath(path, accent)
        renderer = QSvgRenderer(QByteArray(_svg_markup("shield", "#FFFFFF", 1.8)))
        margin = size * 0.22
        renderer.render(painter, QRectF(margin, margin, size - 2 * margin, size - 2 * margin))
        painter.end()
        icon_obj.addPixmap(pm)
    return icon_obj