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

"""维权知识：面向普通劳动者的阅读页。

左边分类、中间标题、右边正文。正文只做排版，不改写条文；
每条都带出处链接和"本条不判断什么"的说明。
"""

from __future__ import annotations

import html

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QListWidget,
    QListWidgetItem,
    QSplitter,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from ...core import content
from .. import theme
from ..widgets import EmptyState, PageHeader, SearchBox, label


class KnowledgePage(QWidget):
    def __init__(self, context, parent: QWidget | None = None):
        super().__init__(parent)
        self.ctx = context
        self._category = ""
        self._articles = content.knowledge_articles()
        self._current = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        header_host = QWidget()
        header_layout = QHBoxLayout(header_host)
        header_layout.setContentsMargins(24, 18, 24, 10)
        header_layout.setSpacing(10)
        titles = QVBoxLayout()
        titles.setSpacing(2)
        titles.addWidget(label("维权知识", "PageTitle"))
        self._subtitle = label(
            "按你能遇到的问题组织，不是法条数据库。每条都注明依据原文与出处。", "Faint"
        )
        self._subtitle.setWordWrap(False)
        titles.addWidget(self._subtitle)
        header_layout.addLayout(titles, 1)
        header_layout.addStretch(1)
        self._search = SearchBox("搜索：欠薪、未签合同、加班费…")
        self._search.setFixedWidth(260)
        self._search.textChanged.connect(self._on_search)
        header_layout.addWidget(self._search)
        outer.addWidget(header_host)

        splitter = QSplitter(Qt.Horizontal)
        splitter.setChildrenCollapsible(False)
        splitter.setHandleWidth(1)

        # 分类
        cat_host = QWidget()
        cat_layout = QVBoxLayout(cat_host)
        cat_layout.setContentsMargins(18, 6, 10, 14)
        cat_layout.setSpacing(6)
        cat_layout.addWidget(label("分类", "Micro"))
        self._cat_list = QListWidget()
        self._cat_list.setFrameShape(QFrame.NoFrame)
        self._cat_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._cat_list.setWordWrap(True)
        self._cat_list.setStyleSheet("QListWidget { background: transparent; border: none; }")
        self._cat_list.currentItemChanged.connect(self._on_category)
        cat_layout.addWidget(self._cat_list, 1)
        note = label("内容取自公开法律文本，逐字引用。", "Micro")
        note.setWordWrap(True)
        cat_layout.addWidget(note)
        splitter.addWidget(cat_host)

        # 标题列表
        list_host = QWidget()
        list_layout = QVBoxLayout(list_host)
        list_layout.setContentsMargins(0, 6, 0, 14)
        list_layout.setSpacing(6)
        list_layout.addWidget(label("条目", "Micro"))
        self._article_list = QListWidget()
        self._article_list.setTextElideMode(Qt.ElideRight)
        self._article_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._article_list.setFrameShape(QFrame.NoFrame)
        self._article_list.setStyleSheet(
            f"QListWidget {{ background: transparent; border: none; }}"
            f"QListWidget::item {{ padding: 8px 4px; }}"
        )
        self._article_list.currentItemChanged.connect(self._on_article)
        list_layout.addWidget(self._article_list, 1)
        splitter.addWidget(list_host)

        # 正文
        reader_host = QWidget()
        reader_layout = QVBoxLayout(reader_host)
        reader_layout.setContentsMargins(20, 6, 24, 16)
        reader_layout.setSpacing(0)
        self._reader = QTextBrowser()
        self._reader.setObjectName("Reader")
        self._reader.setOpenExternalLinks(False)
        self._reader.anchorClicked.connect(self._open_link)
        reader_layout.addWidget(self._reader, 1)
        splitter.addWidget(reader_host)
        splitter.setSizes([228, 292, 700])
        outer.addWidget(splitter, 1)

        self._build_categories()
        self.refresh_articles()

    # ------------------------------------------------------------ 分类
    def _build_categories(self) -> None:
        self._cat_list.blockSignals(True)
        self._cat_list.clear()
        item = QListWidgetItem("全部内容")
        item.setData(Qt.UserRole, "")
        self._cat_list.addItem(item)
        for key, name, note in content.knowledge_categories():
            count = sum(1 for a in self._articles if a.category == key)
            entry = QListWidgetItem(f"{name}（{count}）" if count else name)
            entry.setData(Qt.UserRole, key)
            entry.setToolTip(note)
            self._cat_list.addItem(entry)
        self._cat_list.setCurrentRow(0)
        self._cat_list.blockSignals(False)

    def _on_category(self, current, _previous) -> None:
        if current is None:
            return
        self._category = current.data(Qt.UserRole) or ""
        self.refresh_articles()

    def _on_search(self, _text: str) -> None:
        self.refresh_articles()

    # ------------------------------------------------------------ 列表
    def refresh_articles(self) -> None:
        needle = self._search.text().strip().lower()
        items = [
            a for a in content.search_articles(needle)
            if not self._category or a.category == self._category
        ]
        self._article_list.blockSignals(True)
        self._article_list.clear()
        for article in items:
            entry = QListWidgetItem(article.title)
            entry.setData(Qt.UserRole, article.id)
            entry.setToolTip(article.summary)
            self._article_list.addItem(entry)
        self._article_list.blockSignals(False)
        self._subtitle.setText(
            f"共 {len(items)} 条 · 按你能遇到的问题组织，每条都注明依据与出处"
        )
        if items:
            self._article_list.setCurrentRow(0)
            self._show_article(items[0])
        else:
            self._show_empty()

    def _on_article(self, current, _previous) -> None:
        if current is None:
            return
        article_id = current.data(Qt.UserRole)
        for article in self._articles:
            if article.id == article_id:
                self._show_article(article)
                return

    # ------------------------------------------------------------ 正文
    def _show_empty(self) -> None:
        self._reader.setHtml(
            f"<div style='padding:40px 20px; color:{theme.color('text_tertiary')}; "
            f"font-size:14px; text-align:center;'>没有找到匹配的条目。<br>换个词试试，或者点左边「全部内容」。</div>"
        )

    def _show_article(self, article) -> None:
        self._current = article
        accent = theme.color("accent")
        text = theme.color("text")
        secondary = theme.color("text_secondary")
        tertiary = theme.color("text_tertiary")
        border = theme.color("border")
        warn_soft = theme.SEMANTIC["warn_soft"]
        warn = theme.SEMANTIC["warn"]

        parts = [
            f"<div style='max-width:720px;'>",
            f"<div style='color:{accent}; font-size:12px; letter-spacing:1px;'>{html.escape(article.category_label)}</div>",
            f"<h1 style='font-size:20px; font-weight:600; color:{text}; margin:6px 0 14px 0; line-height:1.45;'>"
            f"{html.escape(article.title)}</h1>",
        ]
        if article.answer:
            for para in article.answer.split("\n"):
                para = para.strip()
                if para:
                    parts.append(
                        f"<p style='font-size:15px; line-height:1.95; color:{text}; margin:0 0 12px 0;'>"
                        f"{html.escape(para)}</p>"
                    )
        if article.bullets:
            parts.append(
                f"<div style='border-left:2px solid {border}; padding-left:14px; margin:14px 0 18px 0;'>"
            )
            for bullet in article.bullets:
                parts.append(
                    f"<p style='font-size:14px; line-height:1.85; color:{secondary}; margin:0 0 7px 0;'>"
                    f"· {html.escape(str(bullet))}</p>"
                )
            parts.append("</div>")
        if article.caution:
            parts.append(
                f"<div style='background:{warn_soft}; border:1px solid #EFD9A8; border-radius:8px; "
                f"padding:12px 14px; margin:16px 0;'>"
                f"<div style='font-size:12px; color:{warn}; font-weight:600; margin-bottom:4px;'>本条不判断什么</div>"
                f"<div style='font-size:13.5px; line-height:1.85; color:{secondary};'>"
                f"{html.escape(article.caution)}</div></div>"
            )
        if article.refs:
            parts.append(
                f"<div style='margin-top:22px; padding-top:14px; border-top:1px solid {border};'>"
                f"<div style='font-size:12px; color:{tertiary}; letter-spacing:1px; margin-bottom:8px;'>依据原文</div>"
            )
            for ref in article.refs:
                law = html.escape(str(ref.get("law", "")))
                article_no = html.escape(str(ref.get("article", "")))
                point = html.escape(str(ref.get("point", "")))
                quote = html.escape(str(ref.get("quote", ""))).replace("\n", "<br>")
                source = ref.get("quote_source") or ""
                parts.append(
                    f"<div style='margin:0 0 14px 0;'>"
                    f"<div style='font-size:13.5px; color:{text}; font-weight:600;'>"
                    f"《{law}》{article_no}</div>"
                )
                if point:
                    parts.append(
                        f"<div style='font-size:13px; color:{secondary}; margin:2px 0 6px 0;'>{point}</div>"
                    )
                if quote:
                    parts.append(
                        f"<div style='font-size:13px; line-height:1.9; color:{secondary}; "
                        f"background:{theme.color('surface_sunken')}; border-radius:6px; padding:10px 12px;'>"
                        f"{quote}</div>"
                    )
                if source:
                    parts.append(
                        f"<div style='font-size:11.5px; color:{tertiary}; margin-top:4px;'>"
                        f"<a href='{html.escape(source)}' style='color:{accent}; text-decoration:none;'>查看原文出处</a></div>"
                    )
                parts.append("</div>")
            parts.append("</div>")
        parts.append(
            f"<p style='font-size:11.5px; color:{tertiary}; margin-top:24px; line-height:1.7;'>"
            "以上为公开法律文本的整理，不构成法律意见，也不预测你的个案结果。"
            "具体适用请咨询 12348 公共法律服务热线或当地法律援助机构。</p>"
        )
        parts.append("</div>")
        self._reader.setHtml("".join(parts))
        self._reader.verticalScrollBar().setValue(0)

    def _open_link(self, url: QUrl) -> None:
        if url.scheme().startswith("http"):
            QDesktopServices.openUrl(url)