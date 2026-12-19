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

"""临时自检：核心层能否建库、写数据、算期限、生成文书、备份。"""
from __future__ import annotations

import datetime as dt
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

tmp = tempfile.mkdtemp(prefix="wr-selfcheck-")
os.environ["WORKRIGHTS_HOME"] = tmp

from app.core import analysis, backup, calc, db, deadline, documents, services  # noqa: E402
from app.core.constants import KIND_ACTION, KIND_FACT, KIND_TODO  # noqa: E402

db.init_engine()
db.ensure_schema()
print("schema version:", db.current_version())

with db.session_scope() as session:
    issue = services.create_issue(
        session,
        {
            "title": "某公司欠薪",
            "employer": "某某制造有限公司",
            "position": "操作工",
            "start_date": dt.date(2025, 3, 1),
            "end_date": dt.date(2026, 10, 20),
            "relation_status": "left",
            "wage_agreed": "6000",
            "wage_actual": "5200",
            "dispute_types": ["wage_arrears", "double_wage"],
            "dispute_summary": "9月、10月工资未足额发放。",
            "stage": "negotiate",
        },
    )
    ev = services.create_event(
        session,
        {
            "issue_id": issue.id,
            "title": "9 月工资少发 800 元",
            "kind": KIND_FACT,
            "category": "wage_paid",
            "occurred_on": dt.date(2026, 10, 10),
            "description": "应发 6000，实发 5200。",
            "status": "done",
        },
    )
    todo = services.create_event(
        session,
        {
            "issue_id": issue.id,
            "title": "整理工资流水",
            "kind": KIND_TODO,
            "category": "organize_payroll",
            "planned_on": dt.date(2026, 12, 5),
            "status": "planned",
            "remind_enabled": True,
            "remind_on": dt.date(2026, 12, 4),
        },
    )
    print("events:", len(services.list_events(session)), services.event_display_date(ev))
    print("upcoming:", [e.title for e in services.upcoming_deadlines(session, days=400)])

    result = deadline.arbitration_limitation(
        wage_claim=True,
        ongoing=False,
        infringement=None,
        termination=dt.date(2026, 10, 20),
        today=dt.date(2026, 12, 1),
    )
    print("deadline:", result.status, result.expiry, result.remaining, result.basis_article)
    print("conclusion:", result.conclusion[:60])

    unknown = deadline.double_wage_window(start=None)
    print("unknown:", unknown.status, unknown.conclusion)

    report = analysis.analyse(session, issue)
    print("analysis:", analysis.summary_line(report))
    print("next steps:", report.next_steps[:2])

    title, text = documents.build(session, issue, "arbitration_application")
    print("doc:", title, len(text), "chars")
    print(text.splitlines()[6][:60])

    print("severance:", calc.severance(6000, 1.7).amount_text)
    print("overtime:", calc.overtime(6000, weekday_hours=10, restday_hours=8).amount_text)
    print("min wage:", calc.single_award_threshold("广州")["text"][:40])

    path = backup.create_backup(note="selfcheck")
    report_b = backup.verify_backup(path)
    print("backup:", path.name, "ok=", report_b["ok"], "files=", report_b["checked"])
    ic = backup.integrity_check()
    print("integrity:", ic["ok"], ic["counts"])

print("HOME", tmp)