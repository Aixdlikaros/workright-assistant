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

"""内容层与主题系统测试。

内容层必须能读到随程序附带的条文；主题必须五套都能生成完整样式，
且中性色不随主题变化（只有强调色变）。
"""

from __future__ import annotations

import re

from app.core import content
from app.ui import theme


def test_content_rules_loaded_with_sources():
    rules = content.rules().get("rules", [])
    assert len(rules) >= 30
    for rule in rules[:5]:
        assert rule.get("question")
        assert rule.get("answer")
        assert rule.get("refs")
        assert any(ref.get("quote") for ref in rule["refs"])


def test_knowledge_articles_cover_categories():
    articles = content.knowledge_articles()
    assert len(articles) >= 40
    categories = set(a.category for a in articles)
    assert "evidence" in categories
    assert "onboarding" in categories
    assert content.search_articles("加班")


def test_minimum_wage_data_and_threshold():
    wages = content.minimum_wages()
    assert wages
    assert all(isinstance(v, int) and v > 1000 for v in wages.values())


def test_all_presets_produce_complete_qss():
    app = None
    for preset in theme.PRESETS:
        qss = theme.build_qss(preset)
        assert preset.accent in qss
        assert "#F2F3F5" in qss  # 中性背景在所有主题里一致
        # 语义色固定，不允许被主题覆盖
        assert theme.SEMANTIC["danger"] in qss
        assert theme.SEMANTIC["deadline"] in qss
        # 不允许未替换的占位符（如 {c('bg')} / {TYPE['body']}）
        for placeholder in ("{c(", "{TYPE", "{RADIUS", "{SEMANTIC", "{check_rule", "{chevron_rule"):
            assert placeholder not in qss
        assert "None" not in qss


def test_theme_tokens_have_contrast():
    def ratio(fg: str, bg: str) -> float:
        def luminance(hex_color: str) -> float:
            value = hex_color.lstrip("#")
            channels = [int(value[i:i + 2], 16) / 255 for i in (0, 2, 4)]
            linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
            return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]

        a, b = luminance(fg), luminance(bg)
        lighter, darker = max(a, b), min(a, b)
        return (lighter + 0.05) / (darker + 0.05)

    for preset in theme.PRESETS:
        # 正文文字与按钮文字的对比度都必须达标（WCAG AA 4.5:1）
        assert ratio(preset.color("text"), preset.color("surface")) >= 4.5
        assert ratio("#FFFFFF", preset.accent) >= 3.0
        assert ratio(preset.color("text_secondary"), preset.color("surface")) >= 4.5


def test_theme_manager_persists(qt_app, tmp_path):
    from PySide6.QtCore import QSettings

    manager = theme.ThemeManager(QSettings(str(tmp_path / "t.ini"), QSettings.IniFormat))
    manager.apply("sea_pine")
    again = theme.ThemeManager(QSettings(str(tmp_path / "t.ini"), QSettings.IniFormat))
    assert again.theme.key == "sea_pine"
    again.reset()
    assert again.theme.key == theme.DEFAULT_THEME_KEY