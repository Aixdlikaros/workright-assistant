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

"""新建 / 编辑劳动问题。"""

from __future__ import annotations

import datetime as dt

from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLineEdit, QTextEdit, QVBoxLayout, QWidget

from ...core import services
from ...core.constants import (
    DISPUTE_TYPES,
    RELATION_LABELS,
    STAGE_LABELS,
    STAGE_ORDER,
)
from .. import theme
from ..widgets import confirm
from ..widgets import button, label
from .base import BaseDialog, DateField, form_row, section_caption


class IssueDialog(BaseDialog):
    def __init__(self, parent: QWidget, session, *, issue=None):
        editing = issue is not None
        super().__init__(
            "编辑劳动问题" if editing else "新建劳动问题",
            "改完点保存；删除问题会保留它的事件与证据" if editing
            else "先把基本情况记下来，其他内容可以慢慢补",
            parent,
            width=620,
        )
        self.session = session
        self.issue = issue
        self.payload: dict | None = None

        body = self.body_layout
        body.addWidget(section_caption("基本信息", "按营业执照、工资条上的写法填"))
        self._title = QLineEdit(issue.title if editing else "")
        self._title.setPlaceholderText("例如：某公司拖欠 2026 年 9-10 月工资")
        self._title.setFixedHeight(32)
        self._title.setObjectName("TitleEdit")
        body.addWidget(form_row("问题名称", self._title, required=True))

        self._employer = QLineEdit(issue.employer if editing else "")
        self._employer.setPlaceholderText("以营业执照或工资条上的名称为准")
        body.addWidget(form_row("用人单位", self._employer))

        row = QWidget()
        row_layout = QHBoxLayout(row)
        row_layout.setContentsMargins(0, 0, 0, 0)
        row_layout.setSpacing(8)
        self._position = QLineEdit(issue.position if editing else "")
        self._position.setPlaceholderText("岗位")
        self._location = QLineEdit(issue.location if editing else "")
        self._location.setPlaceholderText("工作地点")
        row_layout.addWidget(self._position, 1)
        row_layout.addWidget(self._location, 1)
        body.addWidget(form_row("岗位与地点", row))

        body.addWidget(section_caption("劳动关系与工资"))
        # 先定劳动关系，再填日期：在职的人没有离职日期，
        # 顺序颠倒会让人以为离职日期也得填。
        self._relation = QComboBox()
        self._relation.setFixedHeight(30)
        for key, text in RELATION_LABELS.items():
            self._relation.addItem(text, key)
        if editing:
            index = self._relation.findData(issue.relation_status)
            if index >= 0:
                self._relation.setCurrentIndex(index)
        self._relation.currentIndexChanged.connect(lambda _i: self._sync_end_date())
        body.addWidget(form_row("劳动关系", self._relation))

        dates = QWidget()
        dates_layout = QHBoxLayout(dates)
        dates_layout.setContentsMargins(0, 0, 0, 0)
        dates_layout.setSpacing(8)
        self._start = DateField(optional=True, placeholder="入职日期")
        self._end = DateField(optional=True, placeholder="离职日期")
        if editing:
            self._start.set_value(issue.start_date)
            self._end.set_value(issue.end_date)
        dates_layout.addWidget(self._start, 1)
        dates_layout.addWidget(self._end, 1)
        body.addWidget(form_row(
            "入职与离职", dates,
            hint="所有期限都从这两个日期推算；仍在职时离职日期不用填"))
        self._sync_end_date()

        wages = QWidget()
        wage_layout = QHBoxLayout(wages)
        wage_layout.setContentsMargins(0, 0, 0, 0)
        wage_layout.setSpacing(8)
        self._wage_agreed = QLineEdit(issue.wage_agreed if editing else "")
        self._wage_agreed.setPlaceholderText("约定工资，如 6000")
        self._wage_actual = QLineEdit(issue.wage_actual if editing else "")
        self._wage_actual.setPlaceholderText("实际发放，如 5200")
        wage_layout.addWidget(self._wage_agreed, 1)
        wage_layout.addWidget(self._wage_actual, 1)
        body.addWidget(form_row("工资约定与实际", wages))

        # 争议类型（多选按钮）
        body.addWidget(section_caption("争议情况"))
        self._dispute_box = QWidget()
        dispute_layout = QVBoxLayout(self._dispute_box)
        dispute_layout.setContentsMargins(0, 0, 0, 0)
        dispute_layout.setSpacing(4)
        self._dispute_checks = {}
        from PySide6.QtWidgets import QCheckBox
        from ..widgets import FlowLayout

        flow_host = QWidget()
        flow = FlowLayout(flow_host, margin=0, spacing=4)
        for code, text in DISPUTE_TYPES:
            check = QCheckBox(text)
            check.setStyleSheet(f"font-size: {theme.TYPE['small']}px; padding: 2px 0;")
            if editing and code in issue.dispute_type_list:
                check.setChecked(True)
            self._dispute_checks[code] = check
            flow.addWidget(check)
        dispute_layout.addWidget(flow_host)
        body.addWidget(form_row("争议类型", self._dispute_box, hint="可多选，不确定就留空，后面随时可以改"))

        self._stage = QComboBox()
        self._stage.setFixedHeight(30)
        for key, text in STAGE_ORDER:
            self._stage.addItem(text, key)
        if editing:
            index = self._stage.findData(issue.stage)
            if index >= 0:
                self._stage.setCurrentIndex(index)
        body.addWidget(form_row("当前进展", self._stage))

        self._summary = QTextEdit(issue.dispute_summary if editing else "")
        self._summary.setFixedHeight(84)
        self._summary.setPlaceholderText("按时间顺序写：什么时候、发生了什么、对方怎么说的。一句话一件事即可。")
        body.addWidget(form_row("争议经过", self._summary))

        self._notes = QTextEdit(issue.notes if editing else "")
        self._notes.setFixedHeight(56)
        self._notes.setPlaceholderText("其他需要记下的内容（选填）")
        body.addWidget(form_row("备注", self._notes))

        self._error = label("", "Danger")
        body.addWidget(self._error)

        if editing:
            delete_btn = button("删除这个问题", "danger")
            delete_btn.clicked.connect(self._delete)
            self.add_footer_left(delete_btn)
        cancel = button("取消")
        cancel.clicked.connect(self.reject)
        save = button("保存", "primary")
        save.clicked.connect(self._save)
        self.add_footer(cancel)
        self.add_footer(save)
        self._fit_height(620)

    def _fit_height(self, width: int) -> None:
        """按内容算高度，并夹在屏幕可用区域内。

        之前固定 660，最后一行「备注」会被下沿切掉一半；
        改成按内容自适应，屏幕矮时退回滚动区滚动，不再出现半截控件。
        """
        content = self.body.sizeHint().height()
        target = content + 48 + 54 + 16      # 标题栏 + 按钮区 + 余量
        limit = 760
        screen = self.screen()
        if screen is not None:
            limit = min(limit, screen.availableGeometry().height() - 96)
        self.resize(width, max(560, min(limit, target)))

    def _sync_end_date(self) -> None:
        """仍在职 / 不确定时不收离职日期。

        字段保留在界面上（可见即可理解），但置灰；保存时按劳动关系把值置空，
        避免"在职却带着离职日期"污染工作年限与期限推算。
        """
        left = self._relation.currentData() == "left"
        self._end.setEnabled(left)
        self._end.setToolTip("" if left else "劳动关系不是已离职，不需要填离职日期")

    def _save(self) -> None:
        title = self._title.text().strip()
        if not title:
            self._error.setText("请填写问题名称。")
            self._title.setFocus()
            return
        start = self._start.value()
        relation = self._relation.currentData()
        # 只有"已离职"才采信离职日期
        end = self._end.value() if relation == "left" else None
        if start and end and end < start:
            self._error.setText("离职日期早于入职日期，请检查。")
            return
        self.payload = {
            "title": title,
            "employer": self._employer.text().strip(),
            "position": self._position.text().strip(),
            "location": self._location.text().strip(),
            "start_date": start,
            "end_date": end,
            "relation_status": relation,
            "wage_agreed": self._wage_agreed.text().strip(),
            "wage_actual": self._wage_actual.text().strip(),
            "dispute_types": [code for code, check in self._dispute_checks.items() if check.isChecked()],
            "dispute_summary": self._summary.toPlainText().strip(),
            "stage": self._stage.currentData(),
            "notes": self._notes.toPlainText().strip(),
        }
        self.accept()

    def _delete(self) -> None:
        if self.issue is None:
            return
        count = len(self.issue.events)
        if confirm(
            self,
            "删除这个劳动问题？",
            f"「{self.issue.title}」下面还有 {count} 条事件记录。\n"
            "删除后，这些事件会保留为独立事件（不再属于任何劳动问题），证据材料不会删除。",
            ok_text="删除",
            danger=True,
        ):
            self.payload = {"__delete__": True}
            self.accept()