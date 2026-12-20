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

"""新增 / 编辑事件弹窗。

一个表单，不搞多步骤。字段随事件类型变化：
* 劳动事实 → 事实发生日期
* 维权处理 → 处理日期 + 可选计划日期 / 实际完成
* 待办事项 → 计划完成日期 + 实际完成日期
* 法律期限 → 期限日期 + 期限来源（法定 / 机构要求 / 自己计划）+ 计算依据
* 机构通知 → 通知日期 + 机构要求的截止日期
"""

from __future__ import annotations

import datetime as dt
import json

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLineEdit,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ...core import dates as D
from ...core import deadline as deadline_engine
from ...core import services
from ...core.constants import (
    CATEGORIES,
    KIND_ACTION,
    KIND_DEADLINE,
    KIND_DESCRIPTIONS,
    KIND_FACT,
    KIND_LABELS,
    KIND_NOTICE,
    KIND_TODO,
    KINDS,
    SOURCE_AGENCY,
    SOURCE_LABELS,
    SOURCE_SELF,
    SOURCE_STATUTORY,
    STATUS_LABELS,
    STATUSES,
)
from .. import theme
from ..widgets import Segmented, button, confirm, label
from .base import BaseDialog, DateField, EvidencePicker, combo, form_row, section_caption


class EventDialog(BaseDialog):
    def __init__(self, parent: QWidget, session, *, event=None, default_day: dt.date | None = None,
                 default_issue_id: int | None = None):
        editing = event is not None
        super().__init__(
            "编辑事件" if editing else "添加事件",
            "记录发生了什么、计划做什么、什么时候到期" if not editing else "修改后日历与时间线会同步更新",
            parent,
            width=596,
        )
        self.session = session
        self.event = event
        self.payload: dict | None = None
        self._deadline_meta: dict = services.deadline_meta_of(event) if editing else {}

        body = self.body_layout

        # 事件类型
        self._kind_seg = Segmented([(k, KIND_LABELS[k]) for k in KINDS], current=event.kind if editing else KIND_FACT)
        self._kind_seg.setFixedHeight(32)
        body.addWidget(form_row("事件类型", self._kind_seg, label_width=84))
        self._kind_hint = label(KIND_DESCRIPTIONS[KIND_FACT], "Micro")
        body.addWidget(form_row("", self._kind_hint, label_width=84))

        # 标题
        self._title = QLineEdit(event.title if editing else "")
        self._title.setPlaceholderText("例如：9 月工资少发 800 元 / 提交仲裁申请")
        self._title.setFixedHeight(32)
        self._title.setObjectName("TitleEdit")
        body.addWidget(form_row("事件名称", self._title, required=True, label_width=84))

        # 事项（子类型）
        self._category = QComboBox()
        self._category.setFixedHeight(30)
        body.addWidget(form_row("具体事项", self._category, label_width=84))

        body.addWidget(section_caption("时间", "不同日期含义不同，请分开填"))

        self._occurred_row = self._make_date_row(body, "发生日期", "occurred")
        self._planned_row = self._make_date_row(body, "计划日期", "planned")
        self._completed_row = self._make_date_row(body, "完成日期", "completed")
        self._deadline_row = self._make_date_row(body, "期限日期", "deadline")
        self._notice_row = self._make_date_row(body, "通知日期", "notice")

        # 期限来源
        self._source_host = QWidget()
        source_layout = QVBoxLayout(self._source_host)
        source_layout.setContentsMargins(0, 0, 0, 0)
        source_layout.setSpacing(6)
        self._source_seg = Segmented(
            [(SOURCE_STATUTORY, "法定期限"), (SOURCE_AGENCY, "机构要求"), (SOURCE_SELF, "自己计划")],
            current=(event.deadline_source if editing and event.deadline_source else SOURCE_SELF),
        )
        source_layout.addWidget(self._source_seg)
        self._source_note = label("", "Micro")
        self._source_note.setWordWrap(True)
        source_layout.addWidget(self._source_note)
        body.addWidget(form_row("期限来源", self._source_host, label_width=84))
        self._source_row = self._source_host.parentWidget()

        # 依据
        self._basis_host = QWidget()
        basis_layout = QVBoxLayout(self._basis_host)
        basis_layout.setContentsMargins(0, 0, 0, 0)
        basis_layout.setSpacing(6)
        self._basis_text = QTextEdit()
        self._basis_text.setFixedHeight(66)
        self._basis_text.setPlaceholderText(
            "写明依据：法条名称与条号，或机构通知的名称与日期。缺依据的期限不会被当成法定期限。"
        )
        self._basis_text.setStyleSheet(f"font-size: {theme.TYPE['small']}px;")
        basis_layout.addWidget(self._basis_text)
        self._calc_row = QHBoxLayout()
        self._calc_btn = button("用期限计算器算一次", "soft")
        self._calc_btn.clicked.connect(self._open_calculator)
        self._calc_hint = label("", "Micro")
        self._calc_row.addWidget(self._calc_btn)
        self._calc_row.addWidget(self._calc_hint)
        self._calc_row.addStretch(1)
        basis_layout.addLayout(self._calc_row)
        body.addWidget(form_row("计算依据", self._basis_host, label_width=84))
        self._basis_row = self._basis_host.parentWidget()

        # 关联劳动问题 + 状态
        self._issue_combo = QComboBox()
        self._issue_combo.setFixedHeight(30)
        self._issue_combo.addItem("不关联（独立事件）", None)
        issues = services.list_issues(self.session)
        for issue in issues:
            self._issue_combo.addItem(issue.title, issue.id)
        target_issue = event.issue_id if editing else default_issue_id
        if target_issue:
            index = self._issue_combo.findData(target_issue)
            if index >= 0:
                self._issue_combo.setCurrentIndex(index)
        body.addWidget(form_row("关联问题", self._issue_combo, label_width=84))

        self._status = combo([(STATUS_LABELS[s], s) for s in STATUSES], current=event.status if editing else None)
        body.addWidget(form_row("当前状态", self._status, label_width=84))

        # 说明
        self._desc = QTextEdit(event.description if editing else "")
        self._desc.setFixedHeight(68)
        self._desc.setPlaceholderText("简单写清楚经过即可，不必用法律术语。")
        body.addWidget(form_row("具体说明", self._desc, label_width=84))

        # 证据
        entries = services.list_evidence(self.session)
        self._evidence = EvidencePicker(entries)
        if editing:
            self._evidence.set_selected([e.id for e in event.evidence])
        body.addWidget(form_row("关联证据", self._evidence, hint="可多选；不选也可以先保存", label_width=84))

        # 提醒
        remind_row = QWidget()
        remind_layout = QHBoxLayout(remind_row)
        remind_layout.setContentsMargins(0, 0, 0, 0)
        remind_layout.setSpacing(10)
        self._remind_check = QCheckBox("到这个日期提醒我")
        self._remind_date = DateField(optional=True, placeholder="提醒日期")
        if event is not None and event.remind_on:
            self._remind_date.set_value(event.remind_on)
        self._remind_check.setChecked(bool(event.remind_enabled) if editing else False)
        self._remind_check.toggled.connect(self._remind_date.setEnabled)
        self._remind_date.setEnabled(self._remind_check.isChecked())
        remind_layout.addWidget(self._remind_check)
        remind_layout.addWidget(self._remind_date, 1)
        body.addWidget(form_row("提醒", remind_row, label_width=84))

        self._error = label("", "Danger")
        self._error.setWordWrap(True)
        body.addWidget(self._error)

        # 底部
        if editing:
            delete_btn = button("删除事件", "danger")
            delete_btn.clicked.connect(self._delete)
            self.add_footer_left(delete_btn)
        cancel = button("取消")
        cancel.clicked.connect(self.reject)
        save = button("保存", "primary")
        save.clicked.connect(self._save)
        self.add_footer(cancel)
        self.add_footer(save)

        self._kind_seg.changed.connect(self._on_kind_changed)
        self._source_seg.changed.connect(self._on_source_changed)
        self._populate_categories(KIND_LABELS and (event.kind if editing else KIND_FACT),
                                  event.category if editing else "")
        self._set_dates_from(event, default_day)
        self._on_kind_changed(self._kind_seg.current())
        self._on_source_changed(self._source_seg.current(), initial=True)
        self.setMinimumHeight(600)
        self.resize(596, 660)

    # ------------------------------------------------------------ 构造辅助
    def _make_date_row(self, body: QVBoxLayout, caption: str, key: str) -> QWidget:
        field = DateField(optional=True, placeholder="未填写")
        widget = form_row(caption, field, label_width=84)
        body.addWidget(widget)
        setattr(self, f"_{key}_field", field)
        field.changed.connect(lambda: self._auto_reminder(key))
        return widget

    def _populate_categories(self, kind: str, current: str = "") -> None:
        self._category.blockSignals(True)
        self._category.clear()
        for code, text in CATEGORIES.get(kind, []):
            self._category.addItem(text, code)
        if current:
            index = self._category.findData(current)
            if index >= 0:
                self._category.setCurrentIndex(index)
        self._category.blockSignals(False)

    def _set_dates_from(self, event, default_day: dt.date | None) -> None:
        if event is not None:
            self._occurred_field.set_value(event.occurred_on)
            self._planned_field.set_value(event.planned_on)
            self._completed_field.set_value(event.completed_on)
            self._deadline_field.set_value(event.deadline_on)
            self._notice_field.set_value(event.notice_on)
            if event.deadline_meta:
                self._basis_text.setPlainText(self._format_meta(event.deadline_meta))
        elif default_day is not None:
            # 只填当前类型用得到的那个日期。四个字段全填会让一条"事实"事件
            # 同时拥有计划日、期限日、通知日，污染期限带与提醒。
            for field in self._date_fields_for(self._kind_seg.current()).values():
                field.set_value(default_day)

    def _date_fields_for(self, kind: str) -> dict[str, DateField]:
        """该事件类型真正会用到的日期字段。与 _on_kind_changed 的可见性一致。"""
        table = {
            KIND_FACT: ("occurred",),
            KIND_ACTION: ("occurred", "planned", "completed"),
            KIND_TODO: ("planned", "completed"),
            KIND_DEADLINE: ("planned", "deadline"),
            KIND_NOTICE: ("notice", "deadline"),
        }
        names = table.get(kind, ("occurred",))
        return {name: getattr(self, f"_{name}_field") for name in names}

    def _auto_reminder(self, key: str) -> None:
        if not self._remind_check.isChecked():
            return
        if self._remind_date.value() is not None:
            return
        field = getattr(self, f"_{key}_field", None)
        value = field.value() if field else None
        if value:
            self._remind_date.set_value(D.add_days(value, -1))

    # ------------------------------------------------------------ 动态显示
    def _on_kind_changed(self, kind: str) -> None:
        self._kind_hint.setText(KIND_DESCRIPTIONS.get(kind, ""))
        self._populate_categories(kind, self._category.currentData() or "")
        self._occurred_row.setVisible(kind in (KIND_FACT, KIND_ACTION))
        self._planned_row.setVisible(kind in (KIND_ACTION, KIND_TODO, KIND_DEADLINE))
        self._completed_row.setVisible(kind in (KIND_ACTION, KIND_TODO))
        self._deadline_row.setVisible(kind in (KIND_DEADLINE, KIND_NOTICE))
        self._notice_row.setVisible(kind == KIND_NOTICE)
        self._source_row.setVisible(kind == KIND_DEADLINE)
        self._basis_row.setVisible(kind == KIND_DEADLINE)
        if kind == KIND_TODO:
            self._planned_row_layout_caption("计划完成日期")
        elif kind == KIND_ACTION:
            self._planned_row_layout_caption("计划处理日期")
        if kind == KIND_DEADLINE:
            self._deadline_row_layout_caption("期限届满日")
        elif kind == KIND_NOTICE:
            self._deadline_row_layout_caption("机构要求的截止日")
        if kind == KIND_TODO:
            self._occurred_row.setVisible(False)
        self._update_calc_hint()

    def _row_caption_label(self, row: QWidget):
        layout = row.layout()
        if layout is None:
            return None
        first = layout.itemAt(0)
        if first is None:
            return None
        inner = first.layout()
        if inner is None:
            return None
        item = inner.itemAt(0)
        return item.widget() if item else None

    def _planned_row_layout_caption(self, text: str) -> None:
        widget = self._row_caption_label(self._planned_row)
        if widget:
            widget.setText(text)

    def _deadline_row_layout_caption(self, text: str) -> None:
        widget = self._row_caption_label(self._deadline_row)
        if widget:
            widget.setText(text)

    def _on_source_changed(self, source: str, *, initial: bool = False) -> None:
        notes = {
            SOURCE_STATUTORY: "法定期限：必须写清依据的条文，并由你确认后才算数。",
            SOURCE_AGENCY: "机构要求的期限：填写通知名称、送达日期与要求。",
            SOURCE_SELF: "自己定的计划日期：不是法定期限，界面上会分开标注。",
        }
        self._source_note.setText(notes.get(source, ""))
        self._calc_btn.setVisible(source == SOURCE_STATUTORY)
        self._calc_hint.setVisible(source == SOURCE_STATUTORY)
        if source != SOURCE_STATUTORY and not initial:
            self._deadline_meta = {}
        self._update_calc_hint()

    def _update_calc_hint(self) -> None:
        if self._deadline_meta:
            expiry = self._deadline_meta.get("expiry", "")
            self._calc_hint.setText(f"已计算：届满 {expiry}，需你确认")
            self._calc_hint.setStyleSheet(f"color: {theme.color('accent')};")
        else:
            self._calc_hint.setText("可先算一次，把依据与结果一起记下来")
            self._calc_hint.setStyleSheet(f"color: {theme.color('text_tertiary')};")

    def _open_calculator(self) -> None:
        from .deadline_dialog import DeadlineDialog

        dialog = DeadlineDialog(self, self.session, issue_id=self._issue_combo.currentData(),
                                default_day=self._deadline_field.value())
        if dialog.exec():
            result = dialog.result_value
            if result is not None:
                self._deadline_meta = result.to_meta()
                self._deadline_field.set_value(result.expiry)
                self._basis_text.setPlainText(self._format_result(result))
                self._update_calc_hint()

    def _format_result(self, result) -> str:
        lines = [
            f"依据：{result.basis_law}{result.basis_article}",
            f"起算日：{D.iso(result.start_date)}",
            f"计算方式：{result.method}",
            f"结果：{D.iso(result.expiry)}",
        ]
        if result.special:
            lines.append("特殊情况：" + "；".join(result.special))
        lines.append("是否已确认：请本人核对后确认")
        return "\n".join(lines)

    def _format_meta(self, raw: str) -> str:
        try:
            meta = json.loads(raw)
        except Exception:
            return raw
        lines = []
        if meta.get("basis_law"):
            lines.append(f"依据：{meta.get('basis_law')}{meta.get('basis_article', '')}")
        if meta.get("start_date"):
            lines.append(f"起算日：{meta['start_date']}")
        if meta.get("method"):
            lines.append(f"计算方式：{meta['method']}")
        if meta.get("expiry"):
            lines.append(f"结果：{meta['expiry']}")
        if meta.get("special"):
            lines.append("特殊情况：" + "；".join(meta["special"]))
        return "\n".join(lines) or raw

    # ------------------------------------------------------------ 保存
    def _primary_date(self, kind: str) -> dt.date | None:
        return {
            KIND_FACT: self._occurred_field.value(),
            KIND_ACTION: self._occurred_field.value() or self._planned_field.value(),
            KIND_TODO: self._planned_field.value() or self._completed_field.value(),
            KIND_DEADLINE: self._deadline_field.value(),
            KIND_NOTICE: self._notice_field.value(),
        }.get(kind)

    def _save(self) -> None:
        kind = self._kind_seg.current()
        title = self._title.text().strip()
        if not title:
            self._error.setText("请填写事件名称。")
            self._title.setFocus()
            return
        primary = self._primary_date(kind)
        if primary is None:
            self._error.setText("这一类事件必须填写日期，请选择后再保存。")
            return
        source = self._source_seg.current()
        if kind == KIND_DEADLINE:
            if source == SOURCE_STATUTORY and not self._basis_text.toPlainText().strip() and not self._deadline_meta:
                self._error.setText("法定期限必须写清依据（条文或机构要求在计算依据里）。")
                return
            if source == SOURCE_STATUTORY and not self._deadline_meta and not self._basis_text.toPlainText().strip():
                self._error.setText("请先用期限计算器算一次，或手写依据条文。")
                return
        remind_on = self._remind_date.value() if self._remind_check.isChecked() else None
        if self._remind_check.isChecked() and remind_on is None:
            self._error.setText("勾选了提醒，但没有选择提醒日期。")
            return

        meta = json.dumps(self._deadline_meta, ensure_ascii=False) if self._deadline_meta else ""
        # 只写该类型用得到的日期；其余一律 None，避免一条事件同时占满 5 个日期字段
        dates = {
            "occurred_on": None,
            "planned_on": None,
            "completed_on": None,
            "deadline_on": None,
            "notice_on": None,
        }
        for name, field in self._date_fields_for(kind).items():
            dates[f"{name}_on"] = field.value()
        data = {
            "title": title,
            "kind": kind,
            "category": self._category.currentData() or "",
            "status": self._status.currentData(),
            "issue_id": self._issue_combo.currentData(),
            **dates,
            "remind_on": remind_on,
            "remind_enabled": self._remind_check.isChecked(),
            "description": self._desc.toPlainText().strip(),
            "evidence_ids": self._evidence.selected(),
            "deadline_meta": meta,
            "deadline_source": source if kind == KIND_DEADLINE else "",
        }
        self.payload = data
        self.accept()

    def _delete(self) -> None:
        if self.event is None:
            return
        if confirm(
            self,
            "删除这个事件？",
            f"「{self.event.title}」将从日历与时间线中移除。\n"
            "已关联的证据材料和原始文件不会被删除，只是解除关联。",
            ok_text="删除",
            danger=True,
        ):
            self.payload = {"__delete__": True}
            self.accept()