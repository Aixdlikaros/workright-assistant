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

"""可移植数据格式：把全部业务数据导出成一个 JSON，便于换机器或长期归档。

导出只包含元数据与正文，不含证据原始文件（那部分由备份包负责）。

导入规则：
* 只追加，不覆盖：同名的劳动问题也新建一条，不合并、不删除；
* 事件与原劳动问题的关联、证据与事件的关联按序号重建；
* 证据条目只恢复登记信息，原始文件需要另外从备份包恢复。
"""

from __future__ import annotations

import datetime as dt

from . import db, services
from .constants import APP_VERSION, SCHEMA_VERSION
from .models import Document, Event, Evidence, Issue

DATE_FIELDS = (
    "occurred_on",
    "planned_on",
    "completed_on",
    "deadline_on",
    "notice_on",
    "remind_on",
)


def _iso(value):
    return value.isoformat() if value else None


def _parse(value):
    return dt.date.fromisoformat(value) if value else None


def export_all(session) -> dict:
    issues = services.list_issues(session)
    events = services.list_events(session)
    evidence = services.list_evidence(session)
    evidence_index = {entry.id: idx for idx, entry in enumerate(evidence)}
    data = {
        "app": "劳动者维权助手",
        "app_version": APP_VERSION,
        "schema_version": SCHEMA_VERSION,
        "exported_at": dt.datetime.now().isoformat(timespec="seconds"),
        "issues": [],
        "events": [],
        "evidence": [],
        "documents": [],
    }
    for issue in issues:
        data["issues"].append(
            {
                "key": issue.id,
                "title": issue.title,
                "employer": issue.employer,
                "location": issue.location,
                "position": issue.position,
                "start_date": _iso(issue.start_date),
                "end_date": _iso(issue.end_date),
                "relation_status": issue.relation_status,
                "wage_agreed": issue.wage_agreed,
                "wage_actual": issue.wage_actual,
                "dispute_types": issue.dispute_type_list,
                "dispute_summary": issue.dispute_summary,
                "stage": issue.stage,
                "stage_note": issue.stage_note,
                "status": issue.status,
                "notes": issue.notes,
                "evidence": [evidence_index[e.id] for e in issue.evidence if e.id in evidence_index],
            }
        )
    for event in events:
        data["events"].append(
            {
                "key": event.id,
                "issue_key": event.issue_id,
                "title": event.title,
                "kind": event.kind,
                "category": event.category,
                "status": event.status,
                "occurred_on": _iso(event.occurred_on),
                "planned_on": _iso(event.planned_on),
                "completed_on": _iso(event.completed_on),
                "deadline_on": _iso(event.deadline_on),
                "notice_on": _iso(event.notice_on),
                "remind_on": _iso(event.remind_on),
                "remind_enabled": bool(event.remind_enabled),
                "description": event.description,
                "deadline_meta": event.deadline_meta,
                "deadline_source": event.deadline_source,
                "evidence": [evidence_index[e.id] for e in event.evidence if e.id in evidence_index],
            }
        )
    for entry in evidence:
        data["evidence"].append(
            {
                "key": evidence_index[entry.id],
                "display_name": entry.display_name,
                "original_name": entry.original_name,
                "stored_path": entry.stored_path,
                "sha256": entry.sha256,
                "size": entry.size,
                "mime": entry.mime,
                "category": entry.category,
                "added_on": _iso(entry.added_on),
                "note": entry.note,
            }
        )
    for issue in issues:
        for doc in services.list_documents(session, issue.id):
            data["documents"].append(
                {
                    "issue_key": issue.id,
                    "doc_type": doc.doc_type,
                    "title": doc.title,
                    "content": doc.content,
                    "status": doc.status,
                    "updated_at": doc.updated_at.isoformat(timespec="seconds"),
                }
            )
    return data


def import_all(session, data: dict) -> dict:
    counts = {"issues": 0, "events": 0, "evidence": 0, "documents": 0}
    issue_map: dict[int, int] = {}
    event_map: dict[int, int] = {}
    evidence_map: dict[int, int] = {}

    for item in data.get("evidence", []):
        entry = Evidence(
            display_name=item.get("display_name") or item.get("original_name") or "证据",
            original_name=item.get("original_name") or "",
            stored_path=item.get("stored_path") or "",
            sha256=item.get("sha256") or "",
            size=int(item.get("size") or 0),
            mime=item.get("mime") or "",
            category=item.get("category") or "other",
            added_on=_parse(item.get("added_on")) or dt.date.today(),
            note=item.get("note") or "",
        )
        session.add(entry)
        session.flush()
        evidence_map[int(item.get("key", len(evidence_map)))] = entry.id
        counts["evidence"] += 1

    for item in data.get("issues", []):
        issue = services.create_issue(
            session,
            {
                "title": item.get("title") or "导入的劳动问题",
                "employer": item.get("employer") or "",
                "location": item.get("location") or "",
                "position": item.get("position") or "",
                "start_date": _parse(item.get("start_date")),
                "end_date": _parse(item.get("end_date")),
                "relation_status": item.get("relation_status") or "unknown",
                "wage_agreed": item.get("wage_agreed") or "",
                "wage_actual": item.get("wage_actual") or "",
                "dispute_types": item.get("dispute_types") or [],
                "dispute_summary": item.get("dispute_summary") or "",
                "stage": item.get("stage") or "collect",
                "stage_note": item.get("stage_note") or "",
                "notes": item.get("notes") or "",
            },
        )
        issue_map[int(item.get("key", len(issue_map)))] = issue.id
        ids = [evidence_map[i] for i in item.get("evidence", []) if i in evidence_map]
        services.set_issue_evidence(session, issue, ids)
        counts["issues"] += 1

    for item in data.get("events", []):
        event = Event(
            issue_id=issue_map.get(int(item.get("issue_key") or 0)) if item.get("issue_key") else None,
            title=item.get("title") or "导入的事件",
            kind=item.get("kind") or "fact",
            category=item.get("category") or "",
            status=item.get("status") or "planned",
            remind_enabled=bool(item.get("remind_enabled")),
            description=item.get("description") or "",
            deadline_meta=item.get("deadline_meta") or "",
            deadline_source=item.get("deadline_source") or "",
        )
        for field in DATE_FIELDS:
            setattr(event, field, _parse(item.get(field)))
        session.add(event)
        session.flush()
        ids = [evidence_map[i] for i in item.get("evidence", []) if i in evidence_map]
        if ids:
            services.set_event_evidence(session, event, ids)
        event_map[int(item.get("key", len(event_map)))] = event.id
        counts["events"] += 1

    for item in data.get("documents", []):
        issue_id = issue_map.get(int(item.get("issue_key") or 0))
        if not issue_id:
            continue
        doc = Document(
            issue_id=issue_id,
            doc_type=item.get("doc_type") or "arbitration_application",
            title=item.get("title") or "文书",
            content=item.get("content") or "",
            status=item.get("status") or "draft",
        )
        session.add(doc)
        counts["documents"] += 1

    session.flush()
    return counts