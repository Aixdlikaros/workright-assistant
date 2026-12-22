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

"""备份、恢复与完整性检查测试。"""

from __future__ import annotations

import datetime as dt
import zipfile
from pathlib import Path

from sqlalchemy import func, select

from app.core import backup, db, services
from app.core.models import Event, Evidence, Issue


def _seed(session, tmp_path):
    issue = services.create_issue(session, {"title": "欠薪", "employer": "某公司"})
    services.create_event(
        session,
        {"issue_id": issue.id, "title": "发薪", "kind": "fact",
         "occurred_on": dt.date(2026, 10, 10)},
    )
    source = tmp_path / "pay.txt"
    source.write_text("流水", encoding="utf-8")
    services.import_evidence(session, source, category="payroll", issue_ids=[issue.id])
    session.commit()
    return issue


def test_backup_creates_manifest_and_verifies(app_home, session, tmp_path):
    _seed(session, tmp_path)
    path = backup.create_backup(note="测试")
    assert path.exists()
    report = backup.verify_backup(path)
    assert report["ok"], report["errors"]
    assert report["manifest"]["counts"]["issues"] == 1
    assert "workright.db" in report["manifest"]["files"]
    assert any(name.startswith("evidence/") for name in report["manifest"]["files"])


def test_verify_detects_tampered_file(app_home, session, tmp_path):
    _seed(session, tmp_path)
    path = backup.create_backup()
    with zipfile.ZipFile(path) as source:
        items = {name: source.read(name) for name in source.namelist()}
    items["workright.db"] = items["workright.db"] + b"broken"
    with zipfile.ZipFile(path, "w") as target:
        for name, data in items.items():
            target.writestr(name, data)
    report = backup.verify_backup(path)
    assert not report["ok"]
    assert any("校验不一致" in error or "完整性" in error for error in report["errors"])


def test_restore_brings_data_back(app_home, session, tmp_path):
    _seed(session, tmp_path)
    path = backup.create_backup()
    session.close()
    with db.session_scope() as work:
        work.query(Evidence).delete()
        work.query(Event).delete()
        work.query(Issue).delete()
    with db.session_scope() as work:
        assert work.scalar(select(func.count(Issue.id))) == 0

    result = backup.restore_backup(path)
    assert result["ok"], result
    with db.session_scope() as work:
        assert work.scalar(select(func.count(Issue.id))) == 1
        assert work.scalar(select(func.count(Event.id))) == 1
        evidence = work.scalars(select(Evidence)).all()
        assert len(evidence) == 1
        assert services.evidence_file_path(evidence[0]) is not None


def test_integrity_check_flags_missing_file(app_home, session, tmp_path):
    _seed(session, tmp_path)
    entry = services.list_evidence(session)[0]
    file_path = services.evidence_file_path(entry)
    file_path.unlink()
    report = backup.integrity_check()
    assert not report["ok"]
    assert report["evidence_missing"]


def test_integrity_check_ok_on_clean_data(app_home, session, tmp_path):
    _seed(session, tmp_path)
    report = backup.integrity_check()
    assert report["db_ok"]
    assert report["evidence_total"] == 1
    assert report["ok"], report


def test_verify_rejects_zip_slip_member(app_home, session, tmp_path):
    _seed(session, tmp_path)
    path = backup.create_backup()
    with zipfile.ZipFile(path, "a") as zf:
        zf.writestr("../escape.txt", "boom")
    report = backup.verify_backup(path)
    assert not report["ok"]
    assert any("不安全" in err for err in report["errors"])