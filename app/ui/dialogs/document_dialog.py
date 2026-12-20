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

"""文书生成与编辑。

生成的是初稿：用户必须能逐句改，改完保存到本机；导出 Word / 文本 / 打印三种方式。
标有【待填写】【待确认】（暂无关联证据）的内容不会被藏起来，而是明确显示。
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

from PySide6.QtCore import QMarginsF, Qt
from PySide6.QtGui import QPageLayout, QPageSize, QTextDocument
from PySide6.QtPrintSupport import QPrintDialog, QPrinter
from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QTextEdit, QVBoxLayout, QWidget

from ...core import db, documents, services
from ...core.constants import DOC_LABELS, DOC_TYPES
from .. import theme
from ..widgets import Segmented, button, label
from .base import BaseDialog


class DocumentDialog(BaseDialog):
    def __init__(self, parent: QWidget, session, issue, *, document=None):
        super().__init__("文书", "系统先按你填的内容整理初稿，提交前请逐句核对", parent, width=760)
        self.session = session
        self.issue = issue
        self.document = document

        body = self.body_layout
        seg_row = QHBoxLayout()
        seg_row.setContentsMargins(0, 0, 0, 0)
        self._seg = Segmented([(code, name) for code, name in DOC_TYPES],
                              current=document.doc_type if document else "arbitration_application")
        self._seg.setFixedHeight(32)
        seg_row.addWidget(self._seg)
        seg_row.addStretch(1)
        body.addLayout(seg_row)

        self._notice = label(
            "提示：【待填写】必须由你补全；【待确认】表示尚未确认，不能当作已证明的事实；"
            "（暂无关联证据）表示该陈述还没有对应证据。",
            "Faint",
        )
        self._notice.setWordWrap(True)
        body.addWidget(self._notice)

        self._editor = QTextEdit()
        self._editor.setStyleSheet(
            f"font-size: {theme.TYPE['body'] + 1}px; line-height: 170%; "
            f"background: {theme.color('surface')}; border: 1px solid {theme.color('border')}; "
            f"border-radius: 8px; padding: 10px;"
        )
        self._editor.setMinimumHeight(360)
        body.addWidget(self._editor, 1)

        self._status = label("", "Micro")
        body.addWidget(self._status)

        regenerate = button("按最新数据重新生成", "soft", icon_name="rotate")
        regenerate.clicked.connect(self._regenerate)
        self.add_footer(regenerate)
        save = button("保存到这个问题", "default", icon_name="check")
        save.clicked.connect(self._save)
        self.add_footer(save)
        export_word = button("导出 Word", "default", icon_name="download")
        export_word.clicked.connect(self._export_docx)
        self.add_footer(export_word)
        export_txt = button("导出文本", "default", icon_name="file-text")
        export_txt.clicked.connect(self._export_txt)
        self.add_footer(export_txt)
        export_pack = button("导出 AI 写作包", "default", icon_name="file-text")
        export_pack.setToolTip("生成含事实、规则、格式的 Markdown 文件，交给任何 AI 按标准改写")
        export_pack.clicked.connect(self._export_ai_pack)
        self.add_footer(export_pack)
        print_btn = button("打印", "default", icon_name="printer")
        print_btn.clicked.connect(self._print)
        self.add_footer(print_btn)
        close = button("关闭", "primary")
        close.clicked.connect(self.accept)
        self.add_footer(close)

        self._seg.changed.connect(lambda _key: self._regenerate())
        if document is not None:
            self._editor.setPlainText(document.content)
        else:
            self._regenerate()
        self.resize(780, 720)

    # ------------------------------------------------------------ 生成
    def _regenerate(self) -> None:
        doc_type = self._seg.current()
        title, text = documents.build(self.session, self.issue, doc_type)
        self._editor.setPlainText(text)
        self._status.setText(f"已按当前数据生成：{title}　共 {len(text)} 字")

    def _save(self) -> None:
        text = self._editor.toPlainText()
        doc_type = self._seg.current()
        title = DOC_LABELS.get(doc_type, "文书")
        if self.document is not None:
            services.update_document(self.session, self.document, content=text, status="draft")
            self.session.commit()
            self._status.setText("已更新保存。")
            return
        self.document = services.create_document(self.session, self.issue, doc_type, title, text)
        self.session.commit()
        self._status.setText("已保存到这个劳动问题，可在「相关文书」里再次打开。")

    # ------------------------------------------------------------ 导出
    def _target_path(self, suffix: str, title: str) -> str:
        exports = db.paths()["exports"]
        exports.mkdir(parents=True, exist_ok=True)
        safe = "".join(c for c in title if c not in '\\/:*?"<>|')[:40] or "文书"
        default = exports / f"{safe}-{dt.date.today().isoformat()}{suffix}"
        path, _ = QFileDialog.getSaveFileName(
            self, "导出", str(default), f"文件 (*{suffix})"
        )
        return path

    def _export_docx(self) -> None:
        title = DOC_LABELS.get(self._seg.current(), "文书")
        path = self._target_path(".docx", title)
        if not path:
            return
        try:
            documents.export_docx(self._editor.toPlainText(), path, title=f"{title}")
            self._status.setText(f"已导出：{path}")
        except Exception as exc:
            self._status.setText(f"导出失败：{exc}（可改用导出文本）")

    def _export_txt(self) -> None:
        title = DOC_LABELS.get(self._seg.current(), "文书")
        path = self._target_path(".txt", title)
        if not path:
            return
        documents.export_txt(self._editor.toPlainText(), path)
        self._status.setText(f"已导出：{path}")

    def _export_ai_pack(self) -> None:
        """导出 AI 写作包：材料 + 规则 + 格式 + 自检清单，用户自己挑 AI 去写。"""
        doc_type = self._seg.current()
        title = DOC_LABELS.get(doc_type, "文书")
        path = self._target_path(".md", f"{title}-AI写作包")
        if not path:
            return
        documents.export_ai_prompt(self.session, self.issue, doc_type, path)
        self._status.setText(f"已导出 AI 写作包：{path}（发给 AI 前可先删掉不想外传的内容）")

    def _print(self) -> None:
        printer = QPrinter(QPrinter.HighResolution)
        printer.setPageLayout(
            QPageLayout(QPageSize(QPageSize.A4), QPageLayout.Portrait, QMarginsF(18, 18, 18, 18))
        )
        dialog = QPrintDialog(printer, self)
        if dialog.exec() != QPrintDialog.Accepted:
            return
        document = QTextDocument()
        document.setPlainText(self._editor.toPlainText())
        document.print_(printer)
        self._status.setText("已发送到打印机。")