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

"""用户情况分析。

这一层只做两件事：把用户已经填的东西按"知道的程度"分开摆，以及按规则指出
还缺什么。它不评价胜负、不预测结果、不替用户认定事实。

五个层次严格分开，界面上不允许合并：
    stated     用户明确陈述的事实
    proven     已经有证据支持的事实
    unproven   用户陈述了、但还没有证据的事实
    judgement  系统按规则作出的判断（不是结论）
    confirm    仍需要用户确认的信息
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field

from . import content, deadline, services
from .constants import (
    DISPUTE_LABELS,
    KIND_FACT,
    RELATION_LABELS,
    STAGE_LABELS,
    STATUS_DONE,
)
from .models import Event, Issue

# 产品用语 → 内容层诉求类型
CLAIM_CODE_MAP = {
    "wage_arrears": "wage_arrears",
    "overtime_pay": "overtime_pay",
    "double_wage": "double_wage_difference",
    "illegal_dismissal": "illegal_dismissal_compensation",
    "severance": "severance",
    "social_insurance": "social_insurance_backpay",
    "work_injury": "work_injury",
    "labor_relation": "other",
    "other": "other",
}


@dataclass
class Item:
    kind: str
    text: str
    detail: str = ""
    evidence_count: int = 0
    source: str = ""


@dataclass
class Report:
    issue_title: str
    generated_at: dt.datetime
    stated: list[Item] = field(default_factory=list)
    proven: list[Item] = field(default_factory=list)
    unproven: list[Item] = field(default_factory=list)
    judgement: list[Item] = field(default_factory=list)
    confirm: list[Item] = field(default_factory=list)
    next_steps: list[str] = field(default_factory=list)
    deadlines: list[dict] = field(default_factory=list)
    disclaimers: list[str] = field(default_factory=list)

    @property
    def all_items(self) -> list[Item]:
        return self.stated + self.proven + self.unproven + self.judgement + self.confirm


def _issue_facts(issue: Issue) -> list[tuple[str, str]]:
    facts = []
    if issue.employer:
        facts.append(("用人单位", issue.employer))
    if issue.position:
        facts.append(("工作岗位", issue.position))
    if issue.location:
        facts.append(("工作地点", issue.location))
    if issue.start_date:
        facts.append(("入职或开始工作", issue.start_date.isoformat()))
    if issue.end_date:
        facts.append(("离职或解除", issue.end_date.isoformat()))
    if issue.relation_status:
        facts.append(("劳动关系状态", RELATION_LABELS.get(issue.relation_status, "不确定")))
    if issue.wage_agreed:
        facts.append(("约定工资", issue.wage_agreed))
    if issue.wage_actual:
        facts.append(("实际工资", issue.wage_actual))
    if issue.dispute_text:
        facts.append(("争议类型", issue.dispute_text))
    return facts


def _event_text(event: Event) -> str:
    return f"{services.event_display_date(event) or '日期未填'} · {event.title}"


def analyse(session, issue: Issue, *, today: dt.date | None = None) -> Report:
    today = today or dt.date.today()
    report = Report(
        issue_title=issue.title,
        generated_at=dt.datetime.now(),
        disclaimers=[
            "本页只整理你填写的内容，并按规则指出缺口，不是法律意见，也不预测结果。",
            "是否构成违法、能主张多少，需由仲裁机构或法院根据证据认定。",
            "证据是否充分，本工具不作出评价；下面只区分“有没有关联证据”，不判断证明力。",
        ],
    )

    # 1）用户明确陈述的事实
    for label, value in _issue_facts(issue):
        report.stated.append(Item("stated", f"{label}：{value}", source="劳动问题基本信息"))
    if issue.dispute_summary.strip():
        report.stated.append(
            Item("stated", "争议经过（按你的陈述）", detail=issue.dispute_summary.strip(), source="争议经过")
        )

    facts = [e for e in services.list_events(session, issue_id=issue.id) if e.kind == KIND_FACT]
    for event in facts:
        text = _event_text(event)
        if event.evidence:
            report.proven.append(
                Item("proven", text, detail=event.description, evidence_count=len(event.evidence))
            )
        else:
            report.unproven.append(
                Item("unproven", text, detail=event.description or "还没有关联证据材料", evidence_count=0)
            )

    # 2）按诉求类型给出规则判断（不是结论）
    for dispute in issue.dispute_type_list:
        claim_code = CLAIM_CODE_MAP.get(dispute, "other")
        claim = content.claim_by_code(claim_code)
        label = DISPUTE_LABELS.get(dispute, dispute)
        if not claim:
            report.judgement.append(
                Item(
                    "judgement",
                    f"「{label}」这一类事项还没有可靠的计算规则。",
                    detail="既不推算期限，也不估算金额；请向法律援助或仲裁立案窗口确认。",
                )
            )
            continue
        rules = claim.get("rules", [])
        rule_titles = []
        for rule_id in rules[:4]:
            for rule in content.rules().get("rules", []):
                if rule.get("id") == rule_id:
                    rule_titles.append(rule.get("question", ""))
                    break
        detail = "；".join(filter(None, rule_titles)) or "见维权知识中的对应条目"
        report.judgement.append(
            Item(
                "judgement",
                f"你填写的事项对应「{claim.get('title', label)}」。",
                detail=f"对应的规则条目：{detail}。是否成立、能否支持，由仲裁机构认定。",
                source="规则匹配",
            )
        )
        clock = claim.get("clock")
        if clock == "none":
            report.judgement.append(
                Item(
                    "judgement",
                    f"「{claim.get('title', label)}」暂不给出期限。",
                    detail=claim.get("why_none", "") + " " + claim.get("exit", ""),
                )
            )
        else:
            result = _deadline_for_claim(claim, issue, today)
            if result is not None:
                key = (result.rule, result.expiry, result.status)
                if any((d.get("_key") == key) for d in report.deadlines):
                    continue
                report.deadlines.append(
                    {
                        "title": result.title,
                        "status": result.status,
                        "conclusion": result.conclusion,
                        "expiry": result.expiry,
                        "basis": f"{result.basis_law}{result.basis_article}",
                        "method": result.method,
                        "source_url": result.source_url,
                        "needs_confirmation": result.needs_confirmation,
                        "_key": key,
                    }
                )

    # 3）仍需用户确认的信息
    if not issue.employer:
        report.confirm.append(Item("confirm", "用人单位全称还没有填写", detail="申请书需要准确的单位名称，可查营业执照或工资条。"))
    if not issue.start_date:
        report.confirm.append(Item("confirm", "入职或实际开始工作的日期还没有填写", detail="所有期限都从这个日期推算，越早确认越好。"))
    if issue.relation_status == "left" and not issue.end_date:
        report.confirm.append(Item("confirm", "劳动关系何时结束还没有填写", detail="离职日期决定仲裁时效的起算点。"))
    if not issue.dispute_summary.strip():
        report.confirm.append(Item("confirm", "争议经过还没有写", detail="按时间顺序写清楚发生了什么，一句话一件事即可。"))
    if not issue.dispute_type_list:
        report.confirm.append(Item("confirm", "争议类型还没有选择", detail="选错不影响保存，后面随时可以改。"))
    if not issue.evidence:
        report.confirm.append(Item("confirm", "这个劳动问题还没有关联任何证据", detail="到「证据资料」导入文件后，在事件里关联即可。"))
    unassigned = services.unassigned_event_count(session)
    if unassigned:
        report.confirm.append(
            Item("confirm", f"有 {unassigned} 个事件还没有关联任何劳动问题", detail="可以在事件编辑里选择所属劳动问题，或保持独立。")
        )

    # 4）下一步
    report.next_steps = _next_steps(session, issue, report, today)
    return report


def _deadline_for_claim(claim: dict, issue: Issue, today: dt.date) -> deadline.DeadlineResult | None:
    clock = claim.get("clock")
    try:
        if clock == "labor_remuneration":
            return deadline.deadline_for_issue(issue, today=today, wage_claim=True)
        if clock == "general":
            return deadline.deadline_for_issue(issue, today=today, wage_claim=False)
        if clock == "inspection":
            return deadline.inspection_window(
                conduct_start=issue.start_date,
                conduct_end=issue.end_date,
                today=today,
            )
    except Exception:
        return None
    return None


def _next_steps(session, issue: Issue, report: Report, today: dt.date) -> list[str]:
    steps: list[str] = []
    urgent = [d for d in report.deadlines if d["status"] in ("soon", "overdue")]
    if urgent:
        first = urgent[0]
        steps.append(f"先处理期限：{first['title']}——{first['conclusion']}")
    if any("用人单位全称" in item.text for item in report.confirm):
        steps.append("确认用人单位全称（营业执照或工资条上的名称），写进劳动问题。")
    if any("日期还没有填写" in item.text for item in report.confirm):
        steps.append("把入职、发薪、解除等关键日期补进劳动问题，日历里也记一条。")
    if report.unproven:
        steps.append(f"有 {len(report.unproven)} 件事还没有关联证据，先补最容易被覆盖的材料（考勤、聊天记录）。")
    if not issue.evidence:
        steps.append("到「证据资料」导入工资流水、劳动合同、考勤记录，导入后原件不会被改动。")
    pending = [
        e
        for e in services.list_events(session, issue_id=issue.id)
        if e.kind == "todo" and e.status != STATUS_DONE
    ]
    for todo in pending[:3]:
        steps.append(
            f"待办：{todo.title}"
            + (f"（计划 {todo.planned_on.isoformat()}）" if todo.planned_on else "")
        )
    if issue.stage in ("collect", "negotiate"):
        steps.append(
            f"当前进展是「{STAGE_LABELS.get(issue.stage, issue.stage)}」。材料齐了再考虑仲裁，"
            "申请书可以用「相关文书」按你填的内容生成初稿，再逐句核对。"
        )
    if not steps:
        steps.append("目前没有明显的缺口。可持续记录事件，临近期限时会出现在日历与提醒里。")
    return steps


def summary_line(report: Report) -> str:
    return (
        f"陈述 {len(report.stated)} 项 · 有证据 {len(report.proven)} 项 · "
        f"待补证据 {len(report.unproven)} 项 · 待确认 {len(report.confirm)} 项"
    )