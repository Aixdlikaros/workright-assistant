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

"""法律期限引擎测试。

规则来自原产品 core.js，本文件逐条复验：
* 缺事实不猜（返回 unknown）；
* 期间按年/日计算的口径；
* 中止、中断只在有依据时改变结果；
* 每一份结果都带依据与"需要确认"。
"""

from __future__ import annotations

import datetime as dt

from app.core import dates as D
from app.core import deadline as engine
from app.core.constants import RISK_OK, RISK_OVERDUE, RISK_SOON, RISK_UNKNOWN, RISK_UNLIMITED

TODAY = dt.date(2026, 12, 1)


def test_parse_month_rolls_to_next_month():
    assert D.parse_date("2026-08") == dt.date(2026, 9, 1)
    assert D.parse_date("2026-12") == dt.date(2027, 1, 1)
    assert D.parse_date("2026-13-01") is None
    assert D.parse_date("") is None


def test_add_years_handles_leap_day():
    assert D.add_years(dt.date(2024, 2, 29), 1) == dt.date(2025, 2, 28)
    assert D.add_months(dt.date(2026, 1, 31), 1) == dt.date(2026, 2, 28)


def test_arbitration_requires_dates():
    result = engine.arbitration_limitation(
        wage_claim=False, ongoing=False, infringement=None, termination=None, today=TODAY
    )
    assert result.status == RISK_UNKNOWN
    assert result.expiry is None
    assert "信息不足" in result.conclusion
    assert "权利被侵害之日" in result.conclusion


def test_arbitration_wage_claim_while_employed_is_unlimited():
    result = engine.arbitration_limitation(
        wage_claim=True,
        ongoing=True,
        infringement=dt.date(2026, 1, 1),
        termination=None,
        today=TODAY,
    )
    assert result.status == RISK_UNLIMITED
    assert result.expiry is None
    assert "不受一年仲裁时效" in result.conclusion


def test_arbitration_one_year_from_termination():
    result = engine.arbitration_limitation(
        wage_claim=True,
        ongoing=False,
        infringement=None,
        termination=dt.date(2026, 10, 20),
        today=TODAY,
    )
    assert result.expiry == dt.date(2027, 10, 20)
    assert result.remaining == (dt.date(2027, 10, 20) - TODAY).days
    assert result.basis_article.startswith("第二十七条")
    assert result.needs_confirmation is True
    assert result.source_kind == "statutory"


def test_arbitration_expired_reports_overdue_but_not_giving_up():
    result = engine.arbitration_limitation(
        wage_claim=False,
        ongoing=False,
        infringement=dt.date(2024, 1, 5),
        termination=None,
        today=TODAY,
    )
    assert result.status == RISK_OVERDUE
    assert "不建议自行放弃" in result.conclusion


def test_arbitration_interruption_restarts_window():
    result = engine.arbitration_limitation(
        wage_claim=False,
        ongoing=False,
        infringement=dt.date(2025, 6, 1),
        termination=None,
        interruption=dt.date(2026, 3, 1),
        today=TODAY,
    )
    assert result.start_date == dt.date(2026, 3, 1)
    assert result.expiry == dt.date(2027, 3, 1)
    assert "中断" in result.basis_article


def test_arbitration_interruption_after_expiry_is_ignored():
    result = engine.arbitration_limitation(
        wage_claim=False,
        ongoing=False,
        infringement=dt.date(2024, 1, 1),
        termination=None,
        interruption=dt.date(2026, 6, 1),
        today=TODAY,
    )
    assert result.status == RISK_OVERDUE
    assert any("中断日期晚于届满日" in item for item in result.special)


def test_inspection_window_is_two_years_from_end_of_conduct():
    result = engine.inspection_window(
        conduct_start=dt.date(2025, 1, 1), conduct_end=dt.date(2026, 1, 1), today=TODAY
    )
    assert result.expiry == dt.date(2028, 1, 1)
    assert "劳动保障监察条例" in result.basis_law


def test_filing_acceptance_is_five_days():
    result = engine.filing_acceptance(filed=dt.date(2026, 11, 20), today=TODAY)
    assert result.expiry == dt.date(2026, 11, 25)
    assert result.status == RISK_OVERDUE


def test_trial_deadline_45_days_and_extension():
    result = engine.trial_deadline(accepted=dt.date(2026, 11, 1), today=TODAY)
    assert result.expiry == dt.date(2026, 12, 16)
    assert "2026-12-31" in result.method  # 45 + 15 日延长后的最长届满日


def test_court_filing_is_fifteen_days():
    result = engine.court_filing(award=dt.date(2026, 11, 20), today=TODAY)
    assert result.expiry == dt.date(2026, 12, 5)


def test_double_wage_window_uses_earliest_possible_dates():
    result = engine.double_wage_window(start=dt.date(2025, 3, 1), today=TODAY)
    assert result.start_date == dt.date(2025, 4, 2)
    assert result.expiry == dt.date(2026, 4, 2)
    assert any("最早可能值" in item for item in result.special)


def test_double_wage_unknown_without_start():
    result = engine.double_wage_window(start=None)
    assert result.status == RISK_UNKNOWN
    assert result.expiry is None


def test_soon_status_within_sixty_days():
    result = engine.arbitration_limitation(
        wage_claim=False,
        ongoing=False,
        infringement=dt.date(2026, 1, 15),
        termination=None,
        today=TODAY,
    )
    assert result.status == RISK_SOON
    assert result.remaining == 45


def test_meta_round_trip_contains_audit_fields():
    result = engine.arbitration_limitation(
        wage_claim=True,
        ongoing=False,
        infringement=None,
        termination=dt.date(2026, 10, 20),
        today=TODAY,
    )
    meta = result.to_meta()
    for key in ("basis_law", "basis_article", "start_date", "method", "expiry", "special", "needs_confirmation"):
        assert key in meta
    assert meta["expiry"] == "2027-10-20"


def test_rule_catalog_matches_engine():
    for entry in engine.RULE_CATALOG:
        assert entry["id"]
        assert entry["basis"]
        assert entry["url"].startswith("http")
    names = {entry["id"] for entry in engine.RULE_CATALOG}
    assert "arbitration_limitation" in names
    assert len(names) == 6