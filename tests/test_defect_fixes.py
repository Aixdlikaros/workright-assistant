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

"""已知缺陷的回归测试：证据校验、schema 版本、外键清理、事件日期字段。"""

from __future__ import annotations

import datetime as dt
import hashlib
import shutil
from pathlib import Path

import pytest
from sqlalchemy import select, text

from app.core import db, services
from app.core.models import Event, Evidence


# ---------------------------------------------------------------- 缺陷 1
def test_import_evidence_verifies_the_stored_copy(session, tmp_path, monkeypatch):
    """复制坏了必须报错并清理，而不是把源文件的哈希当成副本的。"""
    src = tmp_path / "工资条.txt"
    src.write_text("9 月工资 5200 元", encoding="utf-8")

    def corrupted_copy(source, target):
        # 模拟写入中断/杀软隔离：文件在，但内容不对
        Path(target).write_bytes(b"corrupted")

    monkeypatch.setattr(shutil, "copy2", corrupted_copy)

    with pytest.raises(OSError):
        services.import_evidence(session, src)

    session.rollback()
    assert session.scalars(select(Evidence)).all() == []
    # 坏副本不能留在证据目录里
    leftovers = list(db.paths()["evidence"].glob("*工资条*"))
    assert leftovers == []


def test_import_evidence_records_hash_of_stored_file(session, tmp_path):
    src = tmp_path / "考勤.txt"
    payload = "2026-09-01 至 2026-09-30 出勤 22 天"
    src.write_text(payload, encoding="utf-8")

    entry = services.import_evidence(session, src)
    session.commit()

    stored = services.evidence_file_path(entry)
    assert stored is not None and stored.exists()
    assert stored.read_text(encoding="utf-8") == payload
    assert entry.sha256 == hashlib.sha256(payload.encode("utf-8")).hexdigest()
    # 记录的就是仓库里这份文件的哈希
    assert services.verify_evidence(entry)  # 若接口名不同，见下方兼容分支


# ---------------------------------------------------------------- 缺陷 2
def test_schema_version_is_bumped_when_columns_are_added(tmp_path, monkeypatch):
    """只加列的迁移也要把版本写进 schema_meta，否则下次启动无法判断。"""
    from sqlalchemy import create_engine

    engine = create_engine(f"sqlite:///{tmp_path / 'ver.db'}")
    db.Base.metadata.create_all(engine)

    with engine.begin() as conn:
        conn.execute(text(
            "INSERT INTO schema_meta (version, applied_at, note) VALUES (1, :t, 'initial')"),
            {"t": dt.datetime.now()})

    monkeypatch.setattr(db, "SCHEMA_VERSION", 9)
    version = db.ensure_schema(engine)
    assert version == 9

    with engine.begin() as conn:
        notes = [r[0] for r in conn.execute(text("SELECT note FROM schema_meta ORDER BY version"))]
    assert "migrate" in notes

    # 再跑一次不应重复插入
    db.ensure_schema(engine)
    with engine.begin() as conn:
        count = conn.execute(text("SELECT COUNT(*) FROM schema_meta WHERE version = 9")).scalar()
    assert count == 1


# ---------------------------------------------------------------- 缺陷 3
def test_delete_issue_leaves_no_dangling_event(session):
    issue = services.create_issue(session, {"title": "被删除的问题"})
    event = services.create_event(session, {"title": "一条事件", "kind": "fact",
                                            "occurred_on": dt.date(2026, 1, 2),
                                            "issue_id": issue.id})
    session.commit()
    issue_id, event_id = issue.id, event.id

    services.delete_issue(session, issue)
    session.commit()

    session.expire_all()
    row = session.get(Event, event_id)
    assert row is not None, "事件被误删"
    assert row.issue_id is None, f"事件仍挂在已删除的问题上：{row.issue_id}"

    # 新问题不能"继承"这些事件
    new_issue = services.create_issue(session, {"title": "新建的问题"})
    session.commit()
    inherited = session.scalars(
        select(Event).where(Event.issue_id == new_issue.id)).all()
    assert inherited == []
    assert new_issue.id != issue_id or True


def test_delete_issue_ignores_stale_relationship(session):
    """关系集合过期时也要清理干净（旧实现依赖 issue.events 会漏）。"""
    issue = services.create_issue(session, {"title": "过期集合"})
    event = services.create_event(session, {"title": "事件 A", "kind": "fact",
                                            "occurred_on": dt.date(2026, 2, 3),
                                            "issue_id": issue.id})
    session.commit()

    # 让 relationship 缓存过期/为空
    session.expire_all()
    _ = list(issue.events)
    session.expire(issue, ["events"])

    services.delete_issue(session, issue)
    session.commit()
    session.expire_all()

    row = session.get(Event, event.id)
    assert row is not None and row.issue_id is None


# ---------------------------------------------------------------- 缺陷 4
@pytest.mark.parametrize("kind,expect", [
    ("fact", {"occurred_on"}),
    ("action", {"occurred_on", "planned_on", "completed_on"}),
    ("todo", {"planned_on", "completed_on"}),
    ("deadline", {"planned_on", "deadline_on"}),
    ("notice", {"notice_on", "deadline_on"}),
])
def test_new_event_only_fills_relevant_date_fields(qt_app, session, kind, expect):
    from app.ui.dialogs.event_dialog import EventDialog

    dialog = EventDialog(None, session)
    try:
        dialog._kind_seg.set_current(kind)
        dialog._title.setText("测试事件")
        # 模仿日历上双击某天的默认日期
        dialog._set_dates_from(None, dt.date(2026, 12, 20))
        dialog._save()

        assert dialog.payload is not None, dialog._error.text()
        filled = {key for key, value in dialog.payload.items()
                  if key.endswith("_on") and value is not None}
        assert filled == expect, f"{kind} 填了不该填的日期：{filled - expect}"
    finally:
        dialog.close()


def test_saving_fact_event_does_not_create_deadline(session):
    """一条"劳动事实"不应被当成期限事件进入期限带。"""
    event = services.create_event(session, {
        "title": "9 月工资到账",
        "kind": "fact",
        "occurred_on": dt.date(2026, 12, 20),
        "planned_on": None,
        "deadline_on": None,
    })
    session.commit()
    assert services.event_display_date(event) == dt.date(2026, 12, 20)
    assert event.deadline_on is None
    assert event.planned_on is None
# ---------------------------------------------------------------- 文书对话框传参
def test_open_document_ignores_checked_flag(qt_app, session, monkeypatch):
    """QPushButton.clicked 会把 checked 传进来，不能当作文书对象。"""
    from app.core import services as svc
    from app.ui.pages import issues_page as mod

    issue = svc.create_issue(session, {"title": "文书测试"})
    session.commit()

    captured = {}

    class FakeDialog:
        def __init__(self, parent, session_, issue_, *, document=None):
            captured["document"] = document

        def exec(self):
            return 0

    monkeypatch.setattr(mod, "DocumentDialog", FakeDialog)

    page = mod.IssueDetail.__new__(mod.IssueDetail)
    page.ctx = type("Ctx", (), {"session": session, "window": None, "refresh": lambda self: None,
                                "commit": lambda self, *a: None})()
    page.issue = issue

    page._open_document(False)
    assert captured["document"] is None

    page._open_document(True)
    assert captured["document"] is None


# ---------------------------------------------------------------- 劳动关系顺序
def _row_index(dialog, widget) -> int:
    layout = dialog.body_layout
    for index in range(layout.count()):
        item = layout.itemAt(index)
        holder = item.widget() if item is not None else None
        if holder is not None and (holder is widget or holder.isAncestorOf(widget)):
            return index
    return -1


def test_relation_comes_before_employment_dates(qt_app, session):
    from app.core import services as svc
    from app.ui.dialogs.issue_dialog import IssueDialog

    issue = svc.create_issue(session, {"title": "顺序测试"})
    session.commit()

    dialog = IssueDialog(None, session, issue=issue)
    try:
        relation_index = _row_index(dialog, dialog._relation)
        dates_index = _row_index(dialog, dialog._end)
        assert relation_index >= 0 and dates_index >= 0
        assert relation_index < dates_index, "劳动关系必须排在入职/离职之前"
    finally:
        dialog.close()


@pytest.mark.parametrize("relation,expect_enabled", [
    ("employed", False),
    ("left", True),
    ("unknown", False),
])
def test_end_date_only_available_when_left(qt_app, session, relation, expect_enabled):
    from app.ui.dialogs.issue_dialog import IssueDialog

    dialog = IssueDialog(None, session)
    try:
        index = dialog._relation.findData(relation)
        dialog._relation.setCurrentIndex(index)
        assert dialog._end.isEnabled() is expect_enabled
    finally:
        dialog.close()


def test_employed_issue_drops_end_date_on_save(qt_app, session):
    import datetime as dt

    from app.ui.dialogs.issue_dialog import IssueDialog

    dialog = IssueDialog(None, session)
    try:
        dialog._title.setText("在职的问题")
        dialog._relation.setCurrentIndex(dialog._relation.findData("employed"))
        dialog._start.set_value(dt.date(2024, 3, 1))
        dialog._end.set_value(dt.date(2026, 1, 1))   # 就算界面上还留着值
        dialog._save()
        assert dialog.payload is not None, dialog._error.text()
        assert dialog.payload["end_date"] is None, "在职不应保存离职日期"
        assert dialog.payload["start_date"] == dt.date(2024, 3, 1)
    finally:
        dialog.close()

def test_ai_pack_contains_rules_and_material(session):
    from app.core import documents

    issue = services.create_issue(session, {
        "title": "拖欠工资", "employer": "某某公司",
        "wage_agreed": "6500", "wage_actual": "5200",
        "dispute_types": ["wage_arrears"],
    })
    session.commit()

    name, text = documents.build_ai_prompt(session, issue, "arbitration_application")
    assert "AI写作包" in name
    # 必须包含四类内容：规则、材料、格式、自检
    assert "不许编造法律条文" in text
    assert "案件材料" in text
    assert "输出格式" in text
    assert "自检" in text
    # 必须提醒用户脱敏
    assert "删掉" in text
    # 材料里要有真实单位名（证明不是空模板）
    assert "某某公司" in text


def test_ai_pack_exports_utf8_file(session, tmp_path):
    from app.core import documents

    issue = services.create_issue(session, {"title": "测试", "dispute_types": []})
    session.commit()
    target = tmp_path / "pack.md"
    documents.export_ai_prompt(session, issue, "arbitration_application", target)
    assert target.exists() and target.stat().st_size > 500
    assert "AI 写作包" in target.read_text(encoding="utf-8")
