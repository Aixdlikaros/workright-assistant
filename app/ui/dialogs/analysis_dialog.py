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

"""用户情况分析报告：五个层次分开列，不做结论。"""

from __future__ import annotations

import datetime as dt

from PySide6.QtWidgets import QTextEdit, QVBoxLayout, QWidget

from ...core import analysis as analysis_mod
from ...core import db
from ...core.constants import RISK_COLORS, RISK_LABELS
from .. import theme
from ..widgets import Badge, button, label, scroll_area
from .base import BaseDialog


class AnalysisDialog(BaseDialog):
    def __init__(self, parent: QWidget, session, issue):
        super().__init__("用户情况分析", "区分你陈述的、有证据的、以及还需要确认的内容", parent, width=680)
        self.session = session
        self.issue = issue
        self.report = analysis_mod.analyse(session, issue)

        host = QWidget()
        layout = QVBoxLayout(host)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        layout.addWidget(label(analysis_mod.summary_line(self.report), "Faint"))

        layout.addWidget(self._section("一、你明确陈述的事实", self.report.stated, "muted"))
        layout.addWidget(self._section("二、已经有证据支持的事实", self.report.proven, "ok"))
        layout.addWidget(self._section("三、你说过、但还没有证据的事实", self.report.unproven, "warn"))
        layout.addWidget(self._section("四、系统按规则作出的判断（不是结论）", self.report.judgement, "accent"))
        layout.addWidget(self._section("五、仍需要你确认的信息", self.report.confirm, "danger"))

        if self.report.deadlines:
            card = QWidget()
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(0, 4, 0, 0)
            card_layout.addWidget(label("期限提示", "CardTitle"))
            for item in self.report.deadlines:
                row = QWidget()
                row_layout = QVBoxLayout(row)
                row_layout.setContentsMargins(0, 2, 0, 2)
                head = label(item["title"], "Body")
                head.setStyleSheet("font-weight: 600;")
                row_layout.addWidget(head)
                row_layout.addWidget(label(item["conclusion"], "Faint"))
                row_layout.addWidget(label(f"依据：{item['basis']}", "Micro"))
                card_layout.addWidget(row)
            layout.addWidget(card)

        if self.report.next_steps:
            layout.addWidget(self._steps())
        layout.addWidget(label("本页不是法律意见，也不预测结果。", "Micro"))
        layout.addStretch(1)

        body = self.body_layout
        body.addWidget(scroll_area(host), 1)

        copy_btn = button("复制全文", "default")
        copy_btn.clicked.connect(self._copy)
        self.add_footer(copy_btn)
        export_btn = button("导出文本", "default")
        export_btn.clicked.connect(self._export)
        self.add_footer(export_btn)
        close = button("关闭", "primary")
        close.clicked.connect(self.accept)
        self.add_footer(close)
        self.resize(700, 720)

    def _section(self, title: str, items: list, tone: str) -> QWidget:
        host = QWidget()
        layout = QVBoxLayout(host)
        layout.setContentsMargins(0, 4, 0, 0)
        layout.setSpacing(4)
        head = QWidget()
        head_layout = QVBoxLayout(head)
        head_layout.setContentsMargins(0, 0, 0, 0)
        head_layout.setSpacing(2)
        head_layout.addWidget(label(title, "CardTitle"))
        if not items:
            head_layout.addWidget(label("暂无", "Faint"))
        layout.addWidget(head)
        for item in items:
            row = QWidget()
            row_layout = QVBoxLayout(row)
            row_layout.setContentsMargins(0, 1, 0, 1)
            row_layout.setSpacing(1)
            row_layout.addWidget(label("· " + item.text, "BodySecondary"))
            if item.detail:
                row_layout.addWidget(label("　" + item.detail, "Faint"))
            if item.evidence_count:
                row_layout.addWidget(label(f"　关联证据 {item.evidence_count} 份", "Micro"))
            layout.addWidget(row)
        return host

    def _steps(self) -> QWidget:
        host = QWidget()
        layout = QVBoxLayout(host)
        layout.setContentsMargins(0, 6, 0, 0)
        layout.setSpacing(3)
        layout.addWidget(label("下一步要做什么", "CardTitle"))
        for step in self.report.next_steps:
            layout.addWidget(label("· " + step, "BodySecondary"))
        return host

    def _as_text(self) -> str:
        report = self.report
        lines = [
            f"劳动问题：{report.issue_title}",
            f"生成时间：{report.generated_at.strftime('%Y-%m-%d %H:%M')}",
            "",
            analysis_mod.summary_line(report),
            "",
        ]
        for title, items in (
            ("一、你明确陈述的事实", report.stated),
            ("二、已经有证据支持的事实", report.proven),
            ("三、你说过、但还没有证据的事实", report.unproven),
            ("四、系统按规则作出的判断（不是结论）", report.judgement),
            ("五、仍需要你确认的信息", report.confirm),
        ):
            lines.append(title)
            for item in items:
                lines.append(f"- {item.text}")
                if item.detail:
                    lines.append(f"  {item.detail}")
            if not items:
                lines.append("- （暂无）")
            lines.append("")
        if report.next_steps:
            lines.append("下一步要做什么")
            lines += [f"- {step}" for step in report.next_steps]
        lines.append("")
        lines.append("本页不是法律意见，也不预测结果；是否成立由有权机关认定。")
        return "\n".join(lines)

    def _copy(self) -> None:
        from PySide6.QtWidgets import QApplication

        QApplication.clipboard().setText(self._as_text())

    def _export(self) -> None:
        from PySide6.QtWidgets import QFileDialog

        path, _ = QFileDialog.getSaveFileName(
            self, "导出分析", str(db.paths()["exports"] / f"情况分析-{dt.date.today().isoformat()}.txt"),
            "文本文件 (*.txt)",
        )
        if path:
            from pathlib import Path

            Path(path).write_text(self._as_text(), encoding="utf-8")