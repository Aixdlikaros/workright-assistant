# -*- coding: utf-8 -*-
"""生成应用图标（shield 线性图形，强调色底）。"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QRectF, Qt  # noqa: E402
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPainterPath  # noqa: E402
from PySide6.QtSvg import QSvgRenderer  # noqa: E402
from PySide6.QtCore import QByteArray  # noqa: E402

from app.ui import icons, theme  # noqa: E402


def main() -> int:
    app = QGuiApplication.instance() or QGuiApplication([])
    assets = ROOT / "assets"
    assets.mkdir(exist_ok=True)
    for size in (256, 128, 64, 32):
        image = QImage(size, size, QImage.Format_ARGB32)
        image.fill(Qt.transparent)
        painter = QPainter(image)
        painter.setRenderHint(QPainter.Antialiasing, True)
        radius = size * 0.22
        path = QPainterPath()
        path.addRoundedRect(QRectF(0, 0, size, size), radius, radius)
        painter.fillPath(path, QColor(theme.PRESETS[0].accent))
        # 白色盾牌
        markup = icons._svg_markup("shield", "#FFFFFF", 1.8)  # noqa: SLF001
        renderer = QSvgRenderer(QByteArray(markup))
        margin = size * 0.22
        renderer.render(painter, QRectF(margin, margin, size - 2 * margin, size - 2 * margin))
        painter.end()
        image.save(str(assets / f"app-{size}.png"))
    big = QImage(str(assets / "app-256.png"))
    big.save(str(assets / "app.ico"))
    print("icon written:", assets / "app.ico")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())