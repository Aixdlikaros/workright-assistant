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

"""劳动问题：左边一列列表，右边一份可读的详情。

详情不是 CRM 表单，而是按普通人的阅读顺序排的七块：
基本情况 → 争议事实 → 情况分析 → 相关证据 → 事件时间线 → 处理进度 → 下一步 / 文书。
"""

from __future__ import annotations

import datetime as dt

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ...core import analysis as analysis_mod
from ...core import content, services
from ...core.constants import (
    DISPUTE_LABELS,
    EVIDENCE_LABELS,
    KIND_COLORS,
    KIND_LABELS,
    RISK_COLORS,
    RISK_LABELS,
    STAGE_LABELS,
    STAGE_ORDER,
    STATUS_LABELS,
)
from ...core import calc
from .. import icons, theme
from ..dialogs.analysis_dialog import AnalysisDialog
from ..dialogs.calc_dialog import CalcDialog
from ..dialogs.document_dialog import DocumentDialog
from ..dialogs.issue_dialog import IssueDialog
from ..widgets import (
    Badge,
    Card,
    Chip,
    DetailRow,
    EmptyState,
    FlowLayout,
    PageHeader,
    button,
    confirm,
    divider,
    label,
    scroll_area,
)

from ...core.constants import DOC_LABELS


class IssueRow(QFrame):
    clicked = Signal(int)

    def __init__(self, issue, counts: dict, parent: QWidget | None = None):
        super().__init__(parent)
        self.issue = issue
        self.setObjectName("ListRow")
        self.setCursor(Qt.PointingHandCursor)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(4)

        top = QHBoxLayout()
        top.setSpacing(6)
        title = label(issue.title, "CardTitle")
        title.setWordWrap(True)
        top.addWidget(title, 1)
        layout.addLayout(top)

        if issue.employer:
            layout.addWidget(label(issue.employer, "Faint"))

        chips = QWidget()
        flow = FlowLayout(chips, margin=0, spacing=4)
        stage = Badge(STAGE_LABELS.get(issue.stage, issue.stage), "accent")
        flow.addWidget(stage)
        for code in issue.dispute_type_list[:2]:
            flow.addWidget(Badge(DISPUTE_LABELS.get(code, code), "muted"))
        layout.addWidget(chips)

        meta = f"{counts.get(issue.id, 0)} 条记录 · {len(issue.evidence)} 份证据"
        if issue.end_date:
            meta += f" · 离职 {issue.end_date.strftime('%Y-%m-%d')}"
        layout.addWidget(label(meta, "Micro"))

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton:
            self.clicked.emit(self.issue.id)
        super().mousePressEvent(event)


class IssueDetail(QWidget):
    navigate_requested = Signal(str)

    def __init__(self, page: "IssuesPage", issue):
        super().__init__()
        self.page = page
        self.ctx = page.ctx
        self.issue = issue
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        host = QWidget()
        host.setObjectName("PageBody")
        self._body = QVBoxLayout(host)
        self._body.setContentsMargins(24, 20, 24, 28)
        self._body.setSpacing(14)
        area = scroll_area(host)
        layout.addWidget(area, 1)
        self._build()

    # ------------------------------------------------------------ 结构
    def _build(self) -> None:
        issue = self.issue
        session = self.ctx.session
        report = analysis_mod.analyse(session, issue)

        # 顶部
        head = QWidget()
        head_layout = QVBoxLayout(head)
        head_layout.setContentsMargins(0, 0, 0, 0)
        head_layout.setSpacing(6)
        title_row = QHBoxLayout()
        title_row.setSpacing(8)
        title = label(issue.title, "PageTitle")
        title_row.addWidget(title, 1)
        edit_btn = button("编辑", "default", icon_name="pencil")
        edit_btn.clicked.connect(self._edit)
        title_row.addWidget(edit_btn)
        head_layout.addLayout(title_row)

        meta_row = QHBoxLayout()
        meta_row.setSpacing(6)
        meta_row.addWidget(Badge(STAGE_LABELS.get(issue.stage, issue.stage), "accent"))
        meta_row.addWidget(Badge(f"{len(issue.events)} 条记录", "muted"))
        meta_row.addWidget(Badge(f"{len(issue.evidence)} 份证据", "muted"))
        if issue.relation_status:
            from ...core.constants import RELATION_LABELS

            meta_row.addWidget(Badge(RELATION_LABELS.get(issue.relation_status, "不确定"), "muted"))
        meta_row.addStretch(1)
        help_btn = button("情况分析", "soft", icon_name="list")
        help_btn.clicked.connect(self._open_analysis)
        meta_row.addWidget(help_btn)
        doc_btn = button("生成文书", "primary", icon_name="file-text")
        doc_btn.clicked.connect(self._open_document)
        meta_row.addWidget(doc_btn)
        head_layout.addLayout(meta_row)
        self._body.addWidget(head)

        # 一、基本情况
        basic = Card()
        basic.body().addWidget(label("基本情况", "SectionTitle"))
        grid = QWidget()
        grid_layout = QVBoxLayout(grid)
        grid_layout.setContentsMargins(0, 0, 0, 0)
        grid_layout.setSpacing(0)
        for name, value in (
            ("用人单位", issue.employer),
            ("工作地点", issue.location),
            ("工作岗位", issue.position),
            ("入职时间", issue.start_date.strftime("%Y-%m-%d") if issue.start_date else ""),
            ("离职 / 解除", issue.end_date.strftime("%Y-%m-%d") if issue.end_date else ""),
            ("工资约定", issue.wage_agreed),
            ("实际工资", issue.wage_actual),
            ("争议类型", issue.dispute_text),
        ):
            grid_layout.addWidget(DetailRow(name, value))
        basic.body().addWidget(grid)
        self._body.addWidget(basic)

        # 二、争议事实
        facts = Card()
        facts.body().addWidget(label("争议事实（按你的陈述）", "SectionTitle"))
        if issue.dispute_summary.strip():
            text = label(issue.dispute_summary.strip(), "Body")
            text.setWordWrap(True)
            facts.body().addWidget(text)
        else:
            facts.body().addWidget(label("还没有填写争议经过。可以按时间顺序写，一句话一件事。", "Faint"))
        self._body.addWidget(facts)

        # 三、情况分析
        analysis_card = Card()
        analysis_card.body().addWidget(label("情况分析", "SectionTitle"))
        counts_row = QWidget()
        counts_layout = QHBoxLayout(counts_row)
        counts_layout.setContentsMargins(0, 0, 0, 0)
        counts_layout.setSpacing(16)
        for text, value, color in (
            ("你陈述的事实", len(report.stated), theme.color("text_secondary")),
            ("有证据支持", len(report.proven), theme.color("ok")),
            ("待补证据", len(report.unproven), theme.color("warn")),
            ("待确认", len(report.confirm), theme.color("danger")),
        ):
            block = QWidget()
            block_layout = QVBoxLayout(block)
            block_layout.setContentsMargins(0, 0, 0, 0)
            block_layout.setSpacing(0)
            number = label(str(value), "SectionTitle")
            number.setStyleSheet(f"color: {color}; font-size: 20px; font-weight: 600;")
            block_layout.addWidget(number)
            block_layout.addWidget(label(text, "Micro"))
            counts_layout.addWidget(block)
        counts_layout.addStretch(1)
        analysis_card.body().addWidget(counts_row)

        for item in report.deadlines[:2]:
            deadline_row = QWidget()
            deadline_layout = QHBoxLayout(deadline_row)
            deadline_layout.setContentsMargins(0, 4, 0, 0)
            deadline_layout.setSpacing(8)
            tone = "danger" if item["status"] == "overdue" else (
                "warn" if item["status"] == "soon" else "ok")
            deadline_layout.addWidget(Badge(RISK_LABELS.get(item["status"], ""), tone))
            text_box = QVBoxLayout()
            text_box.setSpacing(1)
            title_text = label(item["title"], "Body")
            title_text.setStyleSheet("font-weight: 600;")
            text_box.addWidget(title_text)
            text_box.addWidget(label(item["conclusion"], "Faint"))
            text_box.addWidget(label(f"依据：{item['basis']}", "Micro"))
            deadline_layout.addLayout(text_box, 1)
            analysis_card.body().addWidget(deadline_row)
        if not report.deadlines:
            analysis_card.body().addWidget(
                label("目前没有可以可靠计算的期限；补齐日期后会自动出现。", "Faint")
            )
        analysis_card.body().addWidget(divider())
        analysis_card.body().addWidget(label("下一步要做什么", "CardTitle"))
        for step in report.next_steps[:4]:
            analysis_card.body().addWidget(label("· " + step, "BodySecondary"))
        more = button("查看完整分析", "ghost")
        more.clicked.connect(self._open_analysis)
        analysis_card.body().addWidget(more)
        self._body.addWidget(analysis_card)

        # 四、相关证据
        evidence_card = Card()
        header_row = QHBoxLayout()
        header_row.addWidget(label("相关证据", "SectionTitle"))
        header_row.addStretch(1)
        go_evidence = button("去证据资料", "ghost")
        go_evidence.clicked.connect(lambda: self.navigate_requested.emit("evidence"))
        header_row.addWidget(go_evidence)
        evidence_card.body().addLayout(header_row)
        if issue.evidence:
            for entry in sorted(issue.evidence, key=lambda e: (e.added_on, e.id)):
                row = QWidget()
                row_layout = QHBoxLayout(row)
                row_layout.setContentsMargins(0, 2, 0, 2)
                row_layout.setSpacing(8)
                row_layout.addWidget(label(entry.display_name, "Body"), 1)
                row_layout.addWidget(label(EVIDENCE_LABELS.get(entry.category, "其他材料"), "Faint"))
                from ...core.services import evidence_file_path

                path = evidence_file_path(entry)
                row_layout.addWidget(Badge("文件在" if path else "文件缺失", "ok" if path else "danger"))
                evidence_card.body().addWidget(row)
        else:
            evidence_card.body().addWidget(
                label("这个劳动问题还没有关联证据。导入文件后可以在事件里勾选。", "Faint")
            )
        self._body.addWidget(evidence_card)

        # 五、事件时间线
        timeline_card = Card()
        tl_head = QHBoxLayout()
        tl_head.addWidget(label("事件时间线", "SectionTitle"))
        tl_head.addStretch(1)
        go_calendar = button("在日历中查看", "ghost")
        go_calendar.clicked.connect(lambda: self.navigate_requested.emit("calendar"))
        tl_head.addWidget(go_calendar)
        timeline_card.body().addLayout(tl_head)
        events = services.issue_events(session, issue.id)
        if events:
            for event in events[-6:]:
                timeline_card.body().addWidget(self._event_line(event))
            if len(events) > 6:
                timeline_card.body().addWidget(label(f"仅显示最近 6 条，共 {len(events)} 条", "Micro"))
        else:
            timeline_card.body().addWidget(label("还没有记录事件。", "Faint"))
        self._body.addWidget(timeline_card)

        # 六、处理进度
        stage_card = Card()
        stage_card.body().addWidget(label("当前处理进度", "SectionTitle"))
        stage_card.body().addWidget(self._stepper())
        if issue.stage_note.strip():
            stage_card.body().addWidget(label(issue.stage_note, "Faint"))
        self._body.addWidget(stage_card)

        # 七、相关文书
        doc_card = Card()
        doc_head = QHBoxLayout()
        doc_head.addWidget(label("相关文书", "SectionTitle"))
        doc_head.addStretch(1)
        new_doc = button("生成文书", "soft", icon_name="file-text")
        new_doc.clicked.connect(self._open_document)
        doc_head.addWidget(new_doc)
        doc_card.body().addLayout(doc_head)
        docs = services.list_documents(session, issue.id)
        if docs:
            for doc in docs:
                row = QWidget()
                row_layout = QHBoxLayout(row)
                row_layout.setContentsMargins(0, 2, 0, 2)
                row_layout.setSpacing(8)
                row_layout.addWidget(label(DOC_LABELS.get(doc.doc_type, doc.title), "Body"), 1)
                row_layout.addWidget(label(doc.updated_at.strftime("%m-%d %H:%M"), "Micro"))
                open_btn = button("打开", "ghost")
                open_btn.clicked.connect(lambda _=False, d=doc: self._open_document(d))
                row_layout.addWidget(open_btn)
                doc_card.body().addWidget(row)
        else:
            doc_card.body().addWidget(
                label("还没有生成文书。生成的是初稿，提交前需要逐句核对。", "Faint")
            )
        self._body.addWidget(doc_card)

        # 工具
        tools = Card(flat=True)
        tools.body().addWidget(label("计算工具", "CardTitle"))
        tools_row = QHBoxLayout()
        tools_row.setSpacing(8)
        wage = issue.wage_actual or issue.wage_agreed
        for key, text in (("arrears", "欠薪金额"), ("severance", "经济补偿"), ("overtime", "加班费")):
            btn = button(text, "default")
            btn.clicked.connect(lambda _=False, k=key: self._open_calc(k, wage))
            tools_row.addWidget(btn)
        tools_row.addStretch(1)
        tools.body().addLayout(tools_row)
        self._body.addWidget(tools)

        self._body.addStretch(1)

    def _event_line(self, event) -> QWidget:
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 1, 0, 1)
        layout.setSpacing(8)
        day = services.event_display_date(event)
        date_text = day.strftime("%m-%d") if day else "—"
        date_label = label(date_text, "DateText")
        date_label.setFixedWidth(48)
        layout.addWidget(date_label)
        layout.addWidget(Chip(event.kind))
        title = label(event.title, "Body")
        layout.addWidget(title, 1)
        layout.addWidget(label(STATUS_LABELS.get(event.status, ""), "Micro"))
        return row

    def _stepper(self) -> QWidget:
        host = QWidget()
        layout = QHBoxLayout(host)
        layout.setContentsMargins(0, 4, 0, 0)
        layout.setSpacing(0)
        current = services.current_stage_index(self.issue.stage)
        for index, (key, text) in enumerate(STAGE_ORDER):
            step = QWidget()
            step_layout = QVBoxLayout(step)
            step_layout.setContentsMargins(0, 0, 0, 0)
            step_layout.setSpacing(4)
            dot = QLabel("●" if index <= current else "○")
            dot.setAlignment(Qt.AlignCenter)
            color = theme.color("accent") if index <= current else theme.color("text_disabled")
            dot.setStyleSheet(f"color: {color}; font-size: 13px;")
            step_layout.addWidget(dot)
            text_label = label(text, "Micro")
            text_label.setAlignment(Qt.AlignCenter)
            if index == current:
                text_label.setStyleSheet(f"color: {theme.color('accent')}; font-weight: 600;")
            step_layout.addWidget(text_label)
            layout.addWidget(step, 1)
            if index < len(STAGE_ORDER) - 1:
                line = QFrame()
                line.setFixedHeight(1)
                line.setStyleSheet(
                    f"background: {theme.color('accent') if index < current else theme.color('border')};"
                )
                line.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
                line.setMaximumWidth(40)
                layout.addWidget(line)
        return host

    # ------------------------------------------------------------ 操作
    def _edit(self) -> None:
        dialog = IssueDialog(self.ctx.window or self, self.ctx.session, issue=self.issue)
        if not dialog.exec() or not dialog.payload:
            return
        payload = dialog.payload
        if payload.get("__delete__"):
            services.delete_issue(self.ctx.session, self.issue)
            self.ctx.commit("劳动问题已删除，相关事件保留为独立事件。")
            self.page.refresh()
            return
        services.update_issue(self.ctx.session, self.issue, payload)
        self.ctx.commit("劳动问题已更新。")
        self.page.refresh()

    def _open_analysis(self) -> None:
        AnalysisDialog(self.ctx.window or self, self.ctx.session, self.issue).exec()

    def _open_document(self, document=None) -> None:
        # QPushButton.clicked 会把 checked(bool) 当第一个参数传进来；
        # 直接连到本槽时 document 会是 False/True，不能当成 Document 用。
        if isinstance(document, bool):
            document = None
        self.ctx.session.commit()
        dialog = DocumentDialog(self.ctx.window or self, self.ctx.session, self.issue, document=document)
        dialog.exec()
        self.ctx.session.commit()
        self.ctx.refresh()

    def _open_calc(self, tool: str, wage: str) -> None:
        CalcDialog(self.ctx.window or self, monthly_wage=wage, tool=tool).exec()


class IssuesPage(QWidget):
    navigate_requested = Signal(str)

    def __init__(self, context, parent: QWidget | None = None):
        super().__init__(parent)
        self.ctx = context
        self._current_id: int | None = context.current_issue_id

        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # 左列
        left = QWidget()
        left.setObjectName("SidePanel")
        left.setFixedWidth(304)
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(16, 18, 12, 16)
        left_layout.setSpacing(10)
        head = QHBoxLayout()
        head.addWidget(label("劳动问题", "PageTitle"))
        head.addStretch(1)
        add = button("新建", "primary", icon_name="plus")
        add.clicked.connect(self._new_issue)
        head.addWidget(add)
        left_layout.addLayout(head)
        self._count = label("", "Faint")
        left_layout.addWidget(self._count)
        self._search = None

        self._list_host = QWidget()
        self._list_layout = QVBoxLayout(self._list_host)
        self._list_layout.setContentsMargins(0, 0, 4, 0)
        self._list_layout.setSpacing(6)
        self._list_layout.addStretch(1)
        area = scroll_area(self._list_host)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        left_layout.addWidget(area, 1)
        outer.addWidget(left)

        # 右列
        self._right = QWidget()
        self._right_layout = QVBoxLayout(self._right)
        self._right_layout.setContentsMargins(0, 0, 0, 0)
        self._right_layout.setSpacing(0)
        outer.addWidget(self._right, 1)

        self.ctx.data_changed.connect(self.refresh)
        self.ctx.issue_changed.connect(lambda _id: None)
        self.refresh()

    # ------------------------------------------------------------ 刷新
    def refresh(self) -> None:
        session = self.ctx.session
        issues = services.list_issues(session)
        counts = services.issue_event_counts(session)
        from ..widgets import clear_layout

        while self._list_layout.count() > 1:
            item = self._list_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()
        self._count.setText(f"共 {len(issues)} 个劳动问题" if issues else "还没有劳动问题")
        if not issues:
            empty = EmptyState(
                "还没有劳动问题",
                "可以先在日历里记事件；要整理一件事的来龙去脉时，再新建劳动问题，把事件关联过来。",
                "briefcase",
            )
            create = button("新建劳动问题", "primary")
            create.clicked.connect(self._new_issue)
            empty.add_action(create)
            self._list_layout.insertWidget(0, empty)
            self._show_detail(None)
            return

        if self._current_id not in {issue.id for issue in issues}:
            preferred = self.ctx.current_issue_id
            self._current_id = preferred if preferred in {i.id for i in issues} else issues[0].id
        for issue in issues:
            row = IssueRow(issue, counts)
            row.clicked.connect(self._select_issue)
            if issue.id == self._current_id:
                row.setProperty("selected", "true")
            self._list_layout.insertWidget(self._list_layout.count() - 1, row)
        self._show_detail(self._current_id)

    def _select_issue(self, issue_id: int) -> None:
        if issue_id == self._current_id:
            return
        self._current_id = issue_id
        self.ctx.set_current_issue(issue_id, broadcast=False)
        self.refresh()

    def _show_detail(self, issue_id: int | None) -> None:
        from ..widgets import clear_layout

        clear_layout(self._right_layout)
        session = self.ctx.session
        issue = services.get_issue(session, issue_id) if issue_id else None
        if issue is None:
            empty = EmptyState(
                "选择左边的一个劳动问题",
                "每个劳动问题都会单独保存自己的基本信息、证据、事件与文书。",
                "briefcase",
            )
            create = button("新建劳动问题", "primary")
            create.clicked.connect(self._new_issue)
            empty.add_action(create)
            self._right_layout.addWidget(empty)
            return
        detail = IssueDetail(self, issue)
        detail.navigate_requested.connect(self.navigate_requested.emit)
        self._right_layout.addWidget(detail)

    def _new_issue(self) -> None:
        dialog = IssueDialog(self.ctx.window or self, self.ctx.session)
        if dialog.exec() and dialog.payload and not dialog.payload.get("__delete__"):
            issue = services.create_issue(self.ctx.session, dialog.payload)
            self._current_id = issue.id
            self.ctx.commit(f"已创建：{issue.title}")
            self.ctx.set_current_issue(issue.id, broadcast=False)
            self.refresh()