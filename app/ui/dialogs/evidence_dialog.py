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

"""证据导入与信息编辑。

原始文件只复制、不修改；文件指纹（SHA-256）在导入时记录，之后可随时校验。
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

from PySide6.QtWidgets import QCheckBox, QComboBox, QLineEdit, QTextEdit, QVBoxLayout, QWidget

from ...core import services
from ...core.constants import EVIDENCE_CATEGORIES
from .. import theme
from ..widgets import button, label
from ..widgets import FlowLayout
from .base import BaseDialog, DateField, form_row


def _human_size(size: int) -> str:
    value = float(size)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{size} B"


class EvidenceDialog(BaseDialog):
    def __init__(self, parent: QWidget, session, *, file_path: str | Path | None = None,
                 entry=None):
        editing = entry is not None
        title = "编辑证据信息" if editing else "导入证据"
        super().__init__(title, "原文件只复制一份到证据目录，永不修改" if not editing else "只改说明，不动原始文件",
                         parent, width=560)
        self.session = session
        self.entry = entry
        self.payload: dict | None = None
        self._path = Path(file_path) if file_path else None

        body = self.body_layout
        if self._path is not None:
            info = QWidget()
            info_layout = QVBoxLayout(info)
            info_layout.setContentsMargins(0, 0, 0, 0)
            info_layout.setSpacing(2)
            info_layout.addWidget(label(self._path.name, "Body"))
            try:
                size = self._path.stat().st_size
            except OSError:
                size = 0
            info_layout.addWidget(label(f"{_human_size(size)} · {self._path.suffix or '无扩展名'}", "Faint"))
            body.addWidget(form_row("文件", info))

        self._name = QLineEdit(entry.display_name if editing else (
            self._path.stem if self._path else ""))
        self._name.setPlaceholderText("给这份证据起一个看得懂的名字")
        body.addWidget(form_row("证据名称", self._name, required=True))

        self._category = QComboBox()
        self._category.setFixedHeight(30)
        for code, text in EVIDENCE_CATEGORIES:
            self._category.addItem(text, code)
        if editing:
            index = self._category.findData(entry.category)
            if index >= 0:
                self._category.setCurrentIndex(index)
        body.addWidget(form_row("分类", self._category))

        self._added = DateField(optional=True, placeholder="添加日期")
        self._added.set_value(entry.added_on if editing else dt.date.today())
        body.addWidget(form_row("添加日期", self._added))

        self._note = QTextEdit(entry.note if editing else "")
        self._note.setFixedHeight(72)
        self._note.setPlaceholderText("这份材料能证明什么？例如：证明 9 月应发 6000 元。")
        body.addWidget(form_row("证明内容", self._note))

        issues_host = QWidget()
        issues_layout = QVBoxLayout(issues_host)
        issues_layout.setContentsMargins(0, 0, 0, 0)
        issues_layout.setSpacing(4)
        flow_host = QWidget()
        flow = FlowLayout(flow_host, margin=0, spacing=4)
        self._issue_checks: dict[int, QCheckBox] = {}
        issues = services.list_issues(self.session)
        linked = {issue.id for issue in entry.issues} if editing else set()
        if not issues:
            issues_layout.addWidget(label("还没有劳动问题，导入后也可以在事件里关联。", "Faint"))
        for issue in issues:
            check = QCheckBox(issue.title)
            check.setStyleSheet(f"font-size: {theme.TYPE['small']}px;")
            check.setChecked(issue.id in linked)
            self._issue_checks[issue.id] = check
            flow.addWidget(check)
        issues_layout.addWidget(flow_host)
        body.addWidget(form_row("关联问题", issues_host, hint="一份证据可以同时用于多个劳动问题"))

        self._error = label("", "Danger")
        body.addWidget(self._error)

        if editing:
            verify_btn = button("校验文件指纹", "soft", icon_name="shield")
            verify_btn.clicked.connect(self._verify)
            self.add_footer(verify_btn)
        cancel = button("取消")
        cancel.clicked.connect(self.reject)
        save = button("保存", "primary")
        save.clicked.connect(self._save)
        self.add_footer(cancel)
        self.add_footer(save)
        self.resize(560, 520)

    def _verify(self) -> None:
        if self.entry is None:
            return
        ok, message = services.verify_evidence(self.entry)
        self._error.setText(message)
        self._error.setObjectName("Success" if ok else "Danger")
        self._error.style().unpolish(self._error)
        self._error.style().polish(self._error)

    def _save(self) -> None:
        name = self._name.text().strip()
        if not name:
            self._error.setText("请填写证据名称。")
            return
        self.payload = {
            "display_name": name,
            "category": self._category.currentData(),
            "note": self._note.toPlainText().strip(),
            "added_on": self._added.value() or dt.date.today(),
            "issue_ids": [iid for iid, check in self._issue_checks.items() if check.isChecked()],
        }
        self.accept()