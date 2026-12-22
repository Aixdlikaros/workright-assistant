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

"""数据库、迁移与业务服务测试。"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

from sqlalchemy import inspect, text

from app.core import db, services
from app.core.constants import KIND_DEADLINE, KIND_FACT, KIND_TODO


def test_schema_created_with_version(app_home):
    engine = db.get_engine()
    tables = set(inspect(engine).get_table_names())
    assert {"issues", "events", "evidence", "documents", "settings", "schema_meta"} <= tables
    assert db.current_version() == 1


def test_additive_migration_adds_missing_column(app_home):
    engine = db.get_engine()
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE events DROP COLUMN remind_enabled"))
    columns = {c["name"] for c in inspect(engine).get_columns("events")}
    assert "remind_enabled" not in columns
    db.ensure_schema(engine)
    columns = {c["name"] for c in inspect(engine).get_columns("events")}
    assert "remind_enabled" in columns


def test_settings_defaults_and_persistence(session):
    assert db.get_setting(session, "theme", "none") == "none"
    db.set_setting(session, "theme", "graphite")
    session.commit()
    assert db.get_setting(session, "theme") == "graphite"


def test_issue_crud(session):
    issue = services.create_issue(session, {"title": "欠薪", "employer": "某公司",
                                            "dispute_types": ["wage_arrears", "overtime_pay"]})
    assert issue.dispute_type_list == ["wage_arrears", "overtime_pay"]
    assert "工资" in issue.dispute_text
    services.update_issue(session, issue, {"title": "欠薪（已改）"})
    assert services.get_issue(session, issue.id).title == "欠薪（已改）"
    services.delete_issue(session, issue)
    assert services.list_issues(session) == []


def test_event_display_date_depends_on_kind(session, sample_issue):
    fact = services.create_event(
        session,
        {"issue_id": sample_issue.id, "title": "发薪", "kind": KIND_FACT,
         "occurred_on": dt.date(2026, 10, 10)},
    )
    todo = services.create_event(
        session,
        {"issue_id": sample_issue.id, "title": "整理流水", "kind": KIND_TODO,
         "planned_on": dt.date(2026, 12, 5)},
    )
    deadline = services.create_event(
        session,
        {"issue_id": sample_issue.id, "title": "仲裁时效", "kind": KIND_DEADLINE,
         "deadline_on": dt.date(2027, 10, 20), "deadline_source": "statutory"},
    )
    assert services.event_display_date(fact) == dt.date(2026, 10, 10)
    assert services.event_display_date(todo) == dt.date(2026, 12, 5)
    assert services.event_display_date(deadline) == dt.date(2027, 10, 20)


def test_event_dates_are_not_interchangeable(session, sample_issue):
    event = services.create_event(
        session,
        {"issue_id": sample_issue.id, "title": "协商", "kind": "action",
         "occurred_on": dt.date(2026, 11, 10),
         "planned_on": dt.date(2026, 11, 15),
         "completed_on": dt.date(2026, 11, 17)},
    )
    pairs = dict(services.event_date_summary(event))
    assert pairs["事实发生日期"] == dt.date(2026, 11, 10)
    assert pairs["计划处理日期"] == dt.date(2026, 11, 15)
    assert pairs["实际完成日期"] == dt.date(2026, 11, 17)


def test_delete_event_keeps_evidence_and_file(session, sample_issue, tmp_path):
    source = tmp_path / "stream.txt"
    source.write_text("工资流水", encoding="utf-8")
    entry = services.import_evidence(session, source, category="payroll", issue_ids=[sample_issue.id])
    stored = services.evidence_file_path(entry)
    assert stored is not None and stored.exists()
    event = services.create_event(
        session,
        {"issue_id": sample_issue.id, "title": "发薪", "kind": KIND_FACT,
         "occurred_on": dt.date(2026, 10, 10), "evidence_ids": [entry.id]},
    )
    assert len(event.evidence) == 1
    services.delete_event(session, event)
    session.commit()
    assert stored.exists()
    assert len(services.list_evidence(session)) == 1


def test_delete_issue_keeps_events_as_independent(session, sample_issue):
    event = services.create_event(
        session,
        {"issue_id": sample_issue.id, "title": "发薪", "kind": KIND_FACT,
         "occurred_on": dt.date(2026, 10, 10)},
    )
    services.delete_issue(session, sample_issue)
    session.commit()
    kept = services.get_event(session, event.id)
    assert kept is not None
    assert kept.issue_id is None
    assert services.unassigned_event_count(session) == 1


def test_event_without_issue_is_allowed(session):
    event = services.create_event(
        session,
        {"title": "先记一条", "kind": KIND_FACT, "occurred_on": dt.date(2026, 9, 1)},
    )
    assert event.issue_id is None
    assert len(services.list_events(session)) == 1


def test_list_events_filters(session, sample_issue):
    services.create_event(session, {"issue_id": sample_issue.id, "title": "工资少发",
                                    "kind": KIND_FACT, "occurred_on": dt.date(2026, 10, 10)})
    services.create_event(session, {"issue_id": sample_issue.id, "title": "整理材料",
                                    "kind": KIND_TODO, "planned_on": dt.date(2026, 12, 5)})
    assert len(services.list_events(session, kinds=[KIND_FACT])) == 1
    assert len(services.list_events(session, text="整理")) == 1
    assert len(services.list_events(session, start=dt.date(2026, 12, 1),
                                    end=dt.date(2026, 12, 31))) == 1


def test_evidence_import_hashes_and_copies(session, tmp_path):
    source = tmp_path / "contract.txt"
    payload = "劳动合同正文"
    source.write_text(payload, encoding="utf-8")
    entry = services.import_evidence(session, source, category="contract", note="证明劳动关系")
    assert entry.size == len(payload.encode("utf-8"))
    assert len(entry.sha256) == 64
    stored = services.evidence_file_path(entry)
    assert stored is not None and stored.exists()
    assert stored.read_text(encoding="utf-8") == payload
    ok, message = services.verify_evidence(entry)
    assert ok, message
    # 原文件被改动不影响已登记的副本，但校验会发现副本被改
    stored.write_text("被改动", encoding="utf-8")
    ok, message = services.verify_evidence(entry)
    assert not ok and "校验失败" in message


def test_upcoming_deadlines_and_reminders(session, sample_issue):
    today = dt.date(2026, 12, 1)
    services.create_event(
        session,
        {"issue_id": sample_issue.id, "title": "补正材料", "kind": KIND_DEADLINE,
         "deadline_on": dt.date(2026, 12, 11), "deadline_source": "agency"},
    )
    services.create_event(
        session,
        {"issue_id": sample_issue.id, "title": "提醒事项", "kind": KIND_TODO,
         "planned_on": dt.date(2026, 12, 3), "remind_enabled": True,
         "remind_on": dt.date(2026, 12, 2)},
    )
    upcoming = services.upcoming_deadlines(session, days=30, today=today)
    assert [e.title for e in upcoming] == ["补正材料"]
    reminders = services.reminders_due(session, today=dt.date(2026, 12, 2))
    assert [e.title for e in reminders] == ["提醒事项"]


def test_overview_counts(session, sample_issue):
    services.create_event(session, {"issue_id": sample_issue.id, "title": "a", "kind": KIND_FACT,
                                    "occurred_on": dt.date.today()})
    data = services.overview(session)
    assert data["issues"] == 1
    assert data["events"] == 1

def test_list_events_range_filter_uses_display_date(session, sample_issue):
    """按月查询时，日期粗筛不能把"落格日期在区间外"的事件带进来。"""
    services.create_event(
        session,
        {"issue_id": sample_issue.id, "title": "一月的事实", "kind": KIND_FACT,
         "occurred_on": dt.date(2026, 1, 10), "planned_on": dt.date(2026, 12, 5)},
    )
    services.create_event(
        session,
        {"issue_id": sample_issue.id, "title": "十二月的待办", "kind": KIND_TODO,
         "planned_on": dt.date(2026, 12, 5), "completed_on": dt.date(2026, 11, 20)},
    )
    services.create_event(
        session,
        {"issue_id": sample_issue.id, "title": "十二月通知", "kind": "notice",
         "notice_on": dt.date(2026, 12, 3), "deadline_on": dt.date(2027, 1, 10)},
    )
    december = services.list_events(
        session, start=dt.date(2026, 12, 1), end=dt.date(2026, 12, 31)
    )
    titles = [event.title for event in december]
    assert "十二月的待办" in titles
    assert "十二月通知" in titles
    assert "一月的事实" not in titles


def test_reminder_notifications_include_deadline_source(session, sample_issue):
    today = dt.date(2026, 12, 1)
    services.create_event(
        session,
        {"issue_id": sample_issue.id, "title": "整理流水", "kind": KIND_TODO,
         "planned_on": today, "remind_enabled": True, "remind_on": today},
    )
    services.create_event(
        session,
        {"issue_id": sample_issue.id, "title": "补正材料", "kind": KIND_DEADLINE,
         "deadline_on": today, "deadline_source": "agency"},
    )
    items = services.reminder_notifications(session, today=today)
    kinds = {item["kind"] for item in items}
    assert kinds == {"reminder", "deadline"}
    deadline_item = next(item for item in items if item["kind"] == "deadline")
    assert "机构要求" in deadline_item["title"]
    assert "今天到期" in deadline_item["title"]
    # 已完成的事项不再提醒
    event = next(item["event"] for item in items if item["kind"] == "reminder")
    services.update_event(session, event, {"status": "done"})
    again = services.reminder_notifications(session, today=today)
    assert all(item["event"].id != event.id for item in again)


def test_set_evidence_issues_updates_links(session, sample_issue, tmp_path):
    other = services.create_issue(session, {"title": "另一问题", "employer": "乙公司"})
    source = tmp_path / "proof.txt"
    source.write_text("evidence", encoding="utf-8")
    entry = services.import_evidence(session, source, category="contract", issue_ids=[sample_issue.id])
    assert {i.id for i in entry.issues} == {sample_issue.id}
    services.set_evidence_issues(session, entry, [other.id])
    assert {i.id for i in entry.issues} == {other.id}
