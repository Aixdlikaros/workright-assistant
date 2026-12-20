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

"""导出的 DOCX 必须在 XML 里显式声明中文字体。

只设 font.name 时 python-docx 只写 w:ascii / w:hAnsi，中文走 w:eastAsia，
会退回主题字体（通常是等线）。这里直接解包看 styles.xml / document.xml。
"""

from __future__ import annotations

import re
import zipfile

from app.core import documents


def _slurp(path, member: str) -> str:
    with zipfile.ZipFile(path) as archive:
        return archive.read(member).decode("utf-8")


def test_normal_style_declares_chinese_font(tmp_path):
    target = tmp_path / "doc.docx"
    documents.export_docx("一、请求事项\n1. 支付拖欠工资 13000 元。\n\n申请人：张三",
                          target, title="劳动仲裁申请书")

    styles = _slurp(target, "word/styles.xml")
    normal = re.search(r'<w:style [^>]*w:styleId="Normal".*?</w:style>', styles, re.S)
    assert normal, "找不到 Normal 样式"

    block = normal.group(0)
    assert 'w:eastAsia="宋体"' in block, f"Normal 缺少中文（eastAsia）字体：{block}"
    # 西文字体不受影响
    assert 'w:ascii="宋体"' in block
    assert 'w:hAnsi="宋体"' in block


def test_heading_run_uses_chinese_font(tmp_path):
    target = tmp_path / "doc.docx"
    documents.export_docx("一、请求事项\n正文", target, title="劳动仲裁申请书")

    body = _slurp(target, "word/document.xml")
    fonts = re.findall(r"<w:rFonts[^/]*/>", body)
    assert fonts, "正文里没有任何 rFonts"

    # 标题使用黑体，且必须带 eastAsia
    heading = [f for f in fonts if 'w:ascii="黑体"' in f]
    assert heading, f"标题没有设置为黑体：{fonts}"
    assert any('w:eastAsia="黑体"' in f for f in heading), f"标题缺少 eastAsia：{heading}"


def test_section_heading_also_has_eastasia(tmp_path):
    target = tmp_path / "doc.docx"
    documents.export_docx("正文第一行\n一、请求事项\n正文第二段", target, title="申请书")

    body = _slurp(target, "word/document.xml")
    # 「一、」开头的小标题也用黑体，并且带 eastAsia
    assert 'w:eastAsia="黑体"' in body


def test_docx_opens_with_python_docx(tmp_path):
    """改完之后文件仍然是合法 docx。"""
    from docx import Document
    from docx.oxml.ns import qn

    target = tmp_path / "doc.docx"
    documents.export_docx("一、请求事项\n1. 支付工资。", target, title="劳动仲裁申请书")

    doc = Document(str(target))
    style = doc.styles["Normal"]
    east = style.element.rPr.rFonts.get(qn("w:eastAsia"))
    assert east == "宋体"
    assert len(doc.paragraphs) >= 2