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

"""期限计算器。

每一次计算都必须留下：依据条文、来源、起算日、计算方式、结果、特殊情况、
是否需要用户确认。缺少事实时只显示「信息不足，暂不能准确计算」，不给日期。
"""

from __future__ import annotations

import datetime as dt

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QComboBox, QHBoxLayout, QVBoxLayout, QWidget

from ...core import dates as D
from ...core import deadline as engine
from ...core.constants import RISK_COLORS, RISK_LABELS
from .. import theme
from ..widgets import Badge, button, label
from .base import BaseDialog, DateField, form_row


class DeadlineDialog(BaseDialog):
    def __init__(self, parent: QWidget, session, *, issue_id: int | None = None,
                 default_day: dt.date | None = None):
        super().__init__("期限计算器", "只按你填写的事实推算，并记录计算依据", parent, width=600)
        self.session = session
        self.result_value: engine.DeadlineResult | None = None
        self._issue_id = issue_id
        self._fields: dict[str, QWidget] = {}

        body = self.body_layout

        self._rule_combo = QComboBox()
        self._rule_combo.setFixedHeight(30)
        for rule in engine.RULE_CATALOG:
            self._rule_combo.addItem(rule["title"], rule["id"])
        body.addWidget(form_row("计算项目", self._rule_combo, label_width=84))
        self._rule_summary = label("", "Faint")
        body.addWidget(form_row("", self._rule_summary, label_width=84))
        self._rule_basis = label("", "Micro")
        self._rule_basis.setWordWrap(True)
        body.addWidget(form_row("依据条文", self._rule_basis, label_width=84))

        self._inputs_host = QWidget()
        self._inputs_layout = QVBoxLayout(self._inputs_host)
        self._inputs_layout.setContentsMargins(0, 0, 0, 0)
        self._inputs_layout.setSpacing(8)
        body.addWidget(self._inputs_host)

        self._result_card = QWidget()
        self._result_card.setObjectName("ResultCard")
        self._result_card.setStyleSheet(
            f"#ResultCard {{ background: {theme.color('surface_alt')}; "
            f"border: 1px solid {theme.color('border')}; border-radius: 8px; }}"
        )
        result_layout = QVBoxLayout(self._result_card)
        result_layout.setContentsMargins(14, 12, 14, 12)
        result_layout.setSpacing(8)
        head = QHBoxLayout()
        self._result_badge = Badge("尚未计算", "muted")
        head.addWidget(self._result_badge)
        head.addStretch(1)
        result_layout.addLayout(head)
        self._result_text = label("填写日期后点击「计算」。", "Body")
        self._result_text.setWordWrap(True)
        result_layout.addWidget(self._result_text)
        self._details_host = QWidget()
        self._details_layout = QVBoxLayout(self._details_host)
        self._details_layout.setContentsMargins(0, 0, 0, 0)
        self._details_layout.setSpacing(3)
        result_layout.addWidget(self._details_host)
        self._confirm_check = QCheckBox("我已核对起算日与依据，确认这个期限")
        self._confirm_check.setStyleSheet(f"font-size: {theme.TYPE['small']}px;")
        self._confirm_check.setEnabled(False)
        result_layout.addWidget(self._confirm_check)
        body.addWidget(self._result_card)

        calc = button("计算", "soft", icon_name="clock")
        calc.clicked.connect(self._compute)
        self.add_footer(calc)
        cancel = button("取消")
        cancel.clicked.connect(self.reject)
        self.add_footer(cancel)
        self._save_btn = button("保存为期限事件", "primary")
        self._save_btn.setEnabled(False)
        self._save_btn.clicked.connect(self._accept)
        self.add_footer(self._save_btn)

        self._rule_combo.currentIndexChanged.connect(self._rebuild_inputs)
        self._rebuild_inputs()
        if default_day:
            for name in ("infringement", "termination", "conduct_start", "filed", "accepted", "award", "start"):
                field = self._fields.get(name)
                if field is not None and not field.value():
                    field.set_value(default_day)
        self.resize(600, 640)

    # ------------------------------------------------------------ 动态字段
    def _clear_inputs(self) -> None:
        while self._inputs_layout.count():
            item = self._inputs_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self._fields = {}

    def _add_date(self, key: str, caption: str, hint: str = "") -> DateField:
        field = DateField(optional=True, placeholder="未填写")
        self._fields[key] = field
        self._inputs_layout.addWidget(form_row(caption, field, hint=hint, label_width=96))
        field.changed.connect(self._invalidate)
        return field

    def _add_check(self, key: str, text: str, checked: bool = False, hint: str = "") -> QCheckBox:
        box = QCheckBox(text)
        box.setChecked(checked)
        box.setStyleSheet(f"font-size: {theme.TYPE['small']}px;")
        self._fields[key] = box
        self._inputs_layout.addWidget(form_row("", box, hint=hint, label_width=96))
        box.toggled.connect(self._invalidate)
        return box

    def _rebuild_inputs(self) -> None:
        self._clear_inputs()
        rule_id = self._rule_combo.currentData()
        for rule in engine.RULE_CATALOG:
            if rule["id"] == rule_id:
                self._rule_summary.setText(rule["summary"])
                self._rule_basis.setText(f"{rule['basis']}　{rule['url']}")
                break
        if rule_id == "arbitration_limitation":
            self._add_check("wage_claim", "属于工资、加班费等劳动报酬争议", True)
            self._add_check("ongoing", "劳动关系目前仍然存续", False)
            self._add_date("infringement", "权利被侵害之日", "知道或应当知道自己权利被侵害的那天")
            self._add_date("termination", "劳动关系终止之日", "离职或解除的日期；工资类争议尤其重要")
            self._add_date("interruption", "时效中断之日", "对方同意履行、你主张权利或申请救济的日期，可不填")
            self._add_check("suspension", "存在时效中止事由（不可抗力等）", False)
        elif rule_id == "inspection_window":
            self._add_date("conduct_start", "违法行为发生之日")
            self._add_date("conduct_end", "行为终了之日", "连续或继续状态的，填最后一天；不填则按发生之日算")
        elif rule_id == "filing_acceptance":
            self._add_date("filed", "递交仲裁申请之日", "以仲裁委出具的收件凭证为准")
        elif rule_id == "trial_deadline":
            self._add_date("accepted", "仲裁受理之日")
        elif rule_id == "court_filing":
            self._add_date("award", "收到裁决书之日", "以送达签收日期为准")
        elif rule_id == "double_wage_window":
            self._add_date("start", "实际用工之日")
        self._invalidate()

    def _invalidate(self) -> None:
        self.result_value = None
        self._save_btn.setEnabled(False)
        self._confirm_check.setEnabled(False)
        self._confirm_check.setChecked(False)
        self._result_badge.setText("尚未计算")
        self._result_badge.set_tone("muted")

    # ------------------------------------------------------------ 计算
    def _values(self) -> dict:
        values: dict = {"today": dt.date.today()}
        for key, widget in self._fields.items():
            if isinstance(widget, QCheckBox):
                values[key] = widget.isChecked()
            elif isinstance(widget, DateField):
                values[key] = widget.value()
        return values

    def _compute(self) -> None:
        rule_id = self._rule_combo.currentData()
        values = self._values()
        result = engine.compute(rule_id, **values)
        self.result_value = result
        self._result_badge.setText(RISK_LABELS.get(result.status, result.status))
        tone = "ok" if result.status in ("ok", "unlimited") else (
            "warn" if result.status == "soon" else ("danger" if result.status == "overdue" else "muted")
        )
        self._result_badge.set_tone(tone)
        self._result_text.setText(result.conclusion)

        while self._details_layout.count():
            item = self._details_layout.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        details = []
        if result.basis_law:
            details.append(("依据", f"{result.basis_law}{result.basis_article}"))
        if result.start_date:
            details.append(("起算日", D.iso(result.start_date)))
        if result.method:
            details.append(("计算方式", result.method))
        if result.special:
            details.append(("特殊情况", "；".join(result.special)))
        if result.confirm_note:
            details.append(("需要确认", result.confirm_note))
        for name, value in details:
            row = QWidget()
            row_layout = QVBoxLayout(row)
            row_layout.setContentsMargins(0, 0, 0, 0)
            row_layout.setSpacing(0)
            row_layout.addWidget(label(name, "Micro"))
            value_label = label(value, "Faint")
            value_label.setWordWrap(True)
            row_layout.addWidget(value_label)
            self._details_layout.addWidget(row)
        confirmable = result.status not in ("unknown",)
        self._confirm_check.setEnabled(confirmable)
        self._confirm_check.setChecked(result.status in ("ok", "soon", "overdue") and result.can_calc)
        self._save_btn.setEnabled(result.status != "unknown")
        if result.status == "unknown":
            self._confirm_check.setChecked(False)

    def _accept(self) -> None:
        if self.result_value is None:
            return
        if self._confirm_check.isEnabled() and not self._confirm_check.isChecked():
            self._result_text.setText("请先核对依据与起算日，勾选确认后再保存为期限事件。")
            return
        self.accept()