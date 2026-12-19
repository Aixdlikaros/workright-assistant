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

"""可移植数据（JSON）导入导出测试。"""

from __future__ import annotations

import datetime as dt

from sqlalchemy import func, select

from app.core import db, portable, services
from app.core.models import Document, Event, Evidence, Issue


def test_export_contains_relations(session, sample_issue, tmp_path):
    event = services.create_event(
        session,
        {"issue_id": sample_issue.id, "title": "发薪", "kind": "fact",
         "occurred_on": dt.date(2026, 10, 10)},
    )
    source = tmp_path / "pay.txt"
    source.write_text("流水", encoding="utf-8")
    entry = services.import_evidence(session, source, category="payroll",
                                    issue_ids=[sample_issue.id], event_ids=[event.id])
    services.create_document(session, sample_issue, "arbitration_application", "申请书", "正文")
    session.commit()

    data = portable.export_all(session)
    assert len(data["issues"]) == 1
    assert len(data["events"]) == 1
    assert len(data["evidence"]) == 1
    assert len(data["documents"]) == 1
    assert data["issues"][0]["evidence"] == [0]
    assert data["events"][0]["evidence"] == [0]
    assert data["events"][0]["occurred_on"] == "2026-10-10"


def test_import_appends_and_relinks(session, sample_issue, tmp_path, monkeypatch):
    event = services.create_event(
        session,
        {"issue_id": sample_issue.id, "title": "发薪", "kind": "fact",
         "occurred_on": dt.date(2026, 10, 10)},
    )
    source = tmp_path / "pay.txt"
    source.write_text("流水", encoding="utf-8")
    services.import_evidence(session, source, category="payroll",
                             issue_ids=[sample_issue.id], event_ids=[event.id])
    session.commit()
    data = portable.export_all(session)

    # 换一个全新的数据目录导入
    session.close()
    db.close_all()
    new_home = tmp_path / "second"
    new_home.mkdir()
    monkeypatch.setenv("WORKRIGHTS_HOME", str(new_home))
    db.init_engine()
    db.ensure_schema()
    with db.session_scope() as fresh:
        counts = portable.import_all(fresh, data)
        assert counts == {"issues": 1, "events": 1, "evidence": 1, "documents": 0}
    with db.session_scope() as fresh:
        assert fresh.scalar(select(func.count(Issue.id))) == 1
        assert fresh.scalar(select(func.count(Event.id))) == 1
        imported_event = fresh.scalars(select(Event)).one()
        imported_issue = fresh.scalars(select(Issue)).one()
        imported_evidence = fresh.scalars(select(Evidence)).one()
        assert imported_event.issue_id == imported_issue.id
        assert imported_evidence in imported_event.evidence
        assert imported_evidence in imported_issue.evidence
        assert imported_event.occurred_on == dt.date(2026, 10, 10)