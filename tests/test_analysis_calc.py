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

"""用户情况分析与计算工具测试。"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from app.core import analysis, calc, services


def test_analysis_separates_proven_and_unproven(session, sample_issue, tmp_path):
    with_evidence = services.create_event(
        session,
        {"issue_id": sample_issue.id, "title": "9 月少发", "kind": "fact",
         "occurred_on": dt.date(2026, 10, 10)},
    )
    services.create_event(
        session,
        {"issue_id": sample_issue.id, "title": "被告知不用再来", "kind": "fact",
         "occurred_on": dt.date(2026, 11, 25)},
    )
    source = tmp_path / "pay.txt"
    source.write_text("流水", encoding="utf-8")
    services.import_evidence(session, source, category="payroll", event_ids=[with_evidence.id])
    session.commit()

    report = analysis.analyse(session, sample_issue, today=dt.date(2026, 12, 1))
    proven_titles = [item.text for item in report.proven]
    unproven_titles = [item.text for item in report.unproven]
    assert any("9 月少发" in text for text in proven_titles)
    assert any("被告知不用再来" in text for text in unproven_titles)
    assert not any("被告知不用再来" in text for text in proven_titles)


def test_analysis_uses_five_layers_and_no_conclusion(session, sample_issue):
    session.commit()
    report = analysis.analyse(session, sample_issue, today=dt.date(2026, 12, 1))
    assert report.stated
    assert report.judgement
    assert any("由仲裁机构认定" in item.detail for item in report.judgement)
    assert "不是法律意见" in report.disclaimers[0]
    assert report.next_steps


def test_analysis_confirms_missing_information(session):
    issue = services.create_issue(session, {"title": "空白问题"})
    session.commit()
    report = analysis.analyse(session, issue)
    texts = " ".join(item.text for item in report.confirm)
    assert "用人单位全称" in texts
    assert "入职" in texts


def test_analysis_dedupes_same_deadline(session):
    issue = services.create_issue(
        session,
        {"title": "两个工资类诉求", "relation_status": "left",
         "end_date": dt.date(2026, 10, 20),
         "dispute_types": ["wage_arrears", "overtime_pay"]},
    )
    session.commit()
    report = analysis.analyse(session, issue, today=dt.date(2026, 12, 1))
    keys = [(item["title"], item["expiry"]) for item in report.deadlines]
    assert len(keys) == len(set(keys))


def test_severance_rounding_and_cap():
    result = calc.severance(6000, 1.7)
    assert result.ok
    assert result.amount == Decimal("12000.00")
    text = " ".join(result.steps)
    assert "6 个月以上不满 1 年" in text


def test_illegal_dismissal_is_double_severance():
    sev = calc.severance(5000, 2)
    pen = calc.illegal_dismissal(5000, 2)
    assert pen.amount == sev.amount * 2


def test_calc_requires_input_instead_of_guessing():
    result = calc.wage_arrears(None, None)
    assert not result.ok
    assert result.amount is None
    assert "月工资" in result.missing


def test_overtime_three_tiers():
    result = calc.overtime(6000, weekday_hours=1, restday_hours=1, holiday_hours=1)
    hourly = Decimal(6000) / Decimal("21.75") / Decimal("8")
    expected = hourly * Decimal("1.5") + hourly * Decimal("2") + hourly * Decimal("3")
    assert abs(result.amount - expected) < Decimal("0.05")
    assert any("300%" in step for step in result.steps)


def test_overtime_restday_compensated_is_zero():
    result = calc.overtime(6000, restday_hours=8, restday_compensated=True)
    assert result.amount == Decimal("0.00")


def test_double_wage_caps_at_eleven_months():
    result = calc.double_wage(6000, 13)
    assert result.amount == Decimal("66000.00")
    assert any("11" in step for step in result.steps)


def test_single_award_threshold_uses_region_data():
    data = calc.single_award_threshold("深圳")
    assert data["ok"]
    assert data["threshold"] == Decimal(data["monthly"]) * 12


def test_calc_always_has_conditions_and_disclaimer():
    for result in (
        calc.severance(6000, 1),
        calc.illegal_dismissal(6000, 1),
        calc.overtime(6000, weekday_hours=2),
        calc.double_wage(6000, 3),
        calc.wage_arrears(6000, 1),
    ):
        assert result.conditions
        assert "不判断" in result.disclaimer or "不承诺" in result.disclaimer