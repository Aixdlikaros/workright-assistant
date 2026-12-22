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

"""业务服务层：所有读写数据库的操作都集中在这里，界面只调用这些函数。

这样做的原因：让"数据怎么变"与"界面怎么显示"分开，迁移、备份、测试都能
只针对这一层，不必启动窗口。
"""

from __future__ import annotations

import contextlib
import datetime as dt
import hashlib
import mimetypes
import shutil
import uuid
from pathlib import Path

from sqlalchemy import and_, delete, func, or_, select, update
from sqlalchemy.orm import Session, selectinload

from . import db
from .constants import (
    KIND_ACTION,
    KIND_DEADLINE,
    KIND_FACT,
    KIND_NOTICE,
    KIND_TODO,
    KINDS,
    PRIMARY_DATE_ORDER,
    SOURCE_SELF,
    SOURCE_STATUTORY,
    STATUS_DONE,
    STATUS_PLANNED,
    SOON_DAYS,
)
from .models import Document, Event, Evidence, Issue


# ------------------------------------------------------------------ 工具
def event_display_date(event: Event) -> dt.date | None:
    """事件在日历上落在哪一天。按事件类型取不同优先级的日期，绝不混用字段。"""
    order = PRIMARY_DATE_ORDER.get(event.kind, ("occurred_on",))
    for name in order:
        value = getattr(event, name, None)
        if value:
            return value
    return event.notice_on or event.remind_on


def event_date_summary(event: Event) -> list[tuple[str, dt.date]]:
    """列出该事件所有已填日期，界面用它显示"计划 vs 实际"的差别。"""
    from .constants import DATE_FIELDS

    out = []
    for field, label in DATE_FIELDS:
        value = getattr(event, field, None)
        if value:
            out.append((label, value))
    return out


def event_kind_label(event: Event) -> str:
    from .constants import category_label

    return category_label(event.category, event.kind)


# ------------------------------------------------------------------ 劳动问题
def create_issue(session: Session, data: dict) -> Issue:
    issue = Issue(
        title=(data.get("title") or "未命名劳动问题").strip(),
        employer=(data.get("employer") or "").strip(),
        location=data.get("location") or "",
        position=data.get("position") or "",
        start_date=data.get("start_date"),
        end_date=data.get("end_date"),
        relation_status=data.get("relation_status") or "unknown",
        wage_agreed=data.get("wage_agreed") or "",
        wage_actual=data.get("wage_actual") or "",
        dispute_summary=data.get("dispute_summary") or "",
        stage=data.get("stage") or "collect",
        stage_note=data.get("stage_note") or "",
        notes=data.get("notes") or "",
    )
    issue.dispute_type_list = data.get("dispute_types") or []
    session.add(issue)
    session.flush()
    return issue


def update_issue(session: Session, issue: Issue, data: dict) -> Issue:
    for field in (
        "title",
        "employer",
        "location",
        "position",
        "start_date",
        "end_date",
        "relation_status",
        "wage_agreed",
        "wage_actual",
        "dispute_summary",
        "stage",
        "stage_note",
        "notes",
        "status",
    ):
        if field in data:
            setattr(issue, field, data[field])
    if "dispute_types" in data:
        issue.dispute_type_list = data["dispute_types"] or []
    session.flush()
    return issue


def delete_issue(session: Session, issue: Issue) -> None:
    """删除劳动问题。事件保留为独立事件，证据文件不动。

    不能依赖 issue.events 这个关系集合：它可能是过期缓存，也可能只加载了一部分，
    一旦漏掉，events.issue_id 就悬空指向已删除的行；SQLite 的 FK 又只在初始化
    连接上开了 PRAGMA，DELETE 本身不会帮忙置空。所以直接按 id 发一条 UPDATE。
    """
    session.execute(
        update(Event).where(Event.issue_id == issue.id).values(issue_id=None)
    )
    session.delete(issue)
    session.flush()
    session.expire_all()


def list_issues(session: Session, *, include_closed: bool = True) -> list[Issue]:
    stmt = select(Issue).order_by(Issue.status.asc(), Issue.updated_at.desc())
    if not include_closed:
        stmt = stmt.where(Issue.status != "closed")
    return list(session.scalars(stmt))


def get_issue(session: Session, issue_id: int) -> Issue | None:
    return session.get(Issue, issue_id)


def issue_event_counts(session: Session) -> dict[int, int]:
    rows = session.execute(
        select(Event.issue_id, func.count(Event.id)).group_by(Event.issue_id)
    ).all()
    return {issue_id: count for issue_id, count in rows if issue_id}


def issue_evidence_count(issue: Issue) -> int:
    return len(issue.evidence)


def current_stage_index(stage: str) -> int:
    from .constants import STAGE_ORDER

    for idx, (key, _label) in enumerate(STAGE_ORDER):
        if key == stage:
            return idx
    return 0


# ------------------------------------------------------------------ 事件
def create_event(session: Session, data: dict) -> Event:
    event = Event(
        issue_id=data.get("issue_id"),
        title=(data.get("title") or "").strip() or "未命名事件",
        kind=data.get("kind") or KIND_FACT,
        category=data.get("category") or "",
        status=data.get("status") or STATUS_PLANNED,
        occurred_on=data.get("occurred_on"),
        planned_on=data.get("planned_on"),
        completed_on=data.get("completed_on"),
        deadline_on=data.get("deadline_on"),
        notice_on=data.get("notice_on"),
        remind_on=data.get("remind_on"),
        remind_enabled=bool(data.get("remind_enabled")),
        description=data.get("description") or "",
        deadline_meta=data.get("deadline_meta") or "",
        deadline_source=data.get("deadline_source") or "",
    )
    if event.kind == KIND_DEADLINE and not event.deadline_source:
        event.deadline_source = SOURCE_STATUTORY if event.deadline_meta else SOURCE_SELF
    session.add(event)
    session.flush()
    if data.get("evidence_ids") is not None:
        set_event_evidence(session, event, data["evidence_ids"])
    return event


def update_event(session: Session, event: Event, data: dict) -> Event:
    for field in (
        "issue_id",
        "title",
        "kind",
        "category",
        "status",
        "occurred_on",
        "planned_on",
        "completed_on",
        "deadline_on",
        "notice_on",
        "remind_on",
        "description",
        "deadline_meta",
        "deadline_source",
    ):
        if field in data:
            setattr(event, field, data[field])
    if "remind_enabled" in data:
        event.remind_enabled = bool(data["remind_enabled"])
    if data.get("evidence_ids") is not None:
        set_event_evidence(session, event, data["evidence_ids"])
    session.flush()
    return event


def delete_event(session: Session, event: Event) -> None:
    """删除事件：只解除与证据的关联，证据与原始文件一律保留。"""
    event.evidence.clear()
    session.delete(event)
    session.flush()


def get_event(session: Session, event_id: int) -> Event | None:
    return session.get(Event, event_id)


def list_events(
    session: Session,
    *,
    issue_id: int | None = None,
    kinds: list[str] | None = None,
    text: str = "",
    start: dt.date | None = None,
    end: dt.date | None = None,
) -> list[Event]:
    stmt = select(Event).options(selectinload(Event.evidence), selectinload(Event.issue))
    if issue_id is not None:
        stmt = stmt.where(Event.issue_id == issue_id)
    if kinds:
        stmt = stmt.where(Event.kind.in_(kinds))
    if start or end:
        # 先在数据库里按"任一日期字段落在区间内"粗筛，月视图就不必把所有事件读进内存；
        # 精确的"落格日期"仍由下面的 event_display_date 判断（不同类型取不同字段）。
        candidates = (
            Event.occurred_on,
            Event.planned_on,
            Event.completed_on,
            Event.deadline_on,
            Event.notice_on,
        )
        bounds = []
        for column in candidates:
            if start and end:
                bounds.append(and_(column >= start, column <= end))
            elif start:
                bounds.append(column >= start)
            else:
                bounds.append(column <= end)
        stmt = stmt.where(or_(*bounds))
    rows = list(session.scalars(stmt))
    needle = (text or "").strip().lower()
    out = []
    for event in rows:
        day = event_display_date(event)
        if day is None:
            continue
        if start and day < start:
            continue
        if end and day > end:
            continue
        if needle:
            haystack = " ".join(
                filter(
                    None,
                    [
                        event.title,
                        event.description,
                        event_kind_label(event),
                        event.issue.title if event.issue else "",
                    ],
                )
            ).lower()
            if needle not in haystack:
                continue
        out.append(event)
    out.sort(key=lambda e: (event_display_date(e) or dt.date.min, e.id))
    return out


def events_by_day(events: list[Event]) -> dict[dt.date, list[Event]]:
    result: dict[dt.date, list[Event]] = {}
    for event in events:
        day = event_display_date(event)
        if day:
            result.setdefault(day, []).append(event)
    return result


def issue_events(session: Session, issue_id: int, *, ascending: bool = True) -> list[Event]:
    events = list_events(session, issue_id=issue_id)
    return events if ascending else list(reversed(events))


def unassigned_event_count(session: Session) -> int:
    return int(
        session.scalar(select(func.count(Event.id)).where(Event.issue_id.is_(None))) or 0
    )


# ------------------------------------------------------------------ 期限与提醒
def deadline_value(event: Event) -> dt.date | None:
    return event.deadline_on or None


def upcoming_deadlines(
    session: Session, *, days: int = SOON_DAYS, issue_id: int | None = None, today: dt.date | None = None
) -> list[Event]:
    today = today or dt.date.today()
    limit = today + dt.timedelta(days=days)
    stmt = select(Event).where(
        Event.deadline_on.is_not(None),
        Event.deadline_on <= limit,
        Event.status != STATUS_DONE,
    ).order_by(Event.deadline_on.asc())
    if issue_id is not None:
        stmt = stmt.where(Event.issue_id == issue_id)
    return list(session.scalars(stmt))


def due_todos(
    session: Session, *, issue_id: int | None = None, today: dt.date | None = None
) -> list[Event]:
    today = today or dt.date.today()
    stmt = select(Event).where(
        Event.kind == KIND_TODO,
        Event.status != STATUS_DONE,
        or_(Event.planned_on.is_(None), Event.planned_on <= today),
    ).order_by(Event.planned_on.asc())
    if issue_id is not None:
        stmt = stmt.where(Event.issue_id == issue_id)
    return list(session.scalars(stmt))


def reminders_due(
    session: Session, *, today: dt.date | None = None
) -> list[Event]:
    today = today or dt.date.today()
    stmt = select(Event).where(
        Event.remind_enabled.is_(True),
        Event.remind_on.is_not(None),
        Event.remind_on <= today,
        Event.status != STATUS_DONE,
    ).order_by(Event.remind_on.asc())
    return list(session.scalars(stmt))


def deadline_meta_of(event: Event) -> dict:
    import json

    if not event.deadline_meta:
        return {}
    try:
        return json.loads(event.deadline_meta)
    except Exception:
        return {}


def reminder_notifications(session: Session, *, today: dt.date | None = None) -> list[dict]:
    """需要提醒用户的事项（只做提示，不改变任何期限判断）。

    返回 {event, kind, title, text, day}：
    * kind="reminder"：用户自己设的提醒日期到了；
    * kind="deadline"：期限在 1 天内或已过期，标题里写明是法定期限还是机构要求。
    """
    from .constants import SOURCE_LABELS

    today = today or dt.date.today()
    items: list[dict] = []
    seen: set[int] = set()
    for event in reminders_due(session, today=today):
        if event.id in seen:
            continue
        seen.add(event.id)
        items.append(
            {
                "event": event,
                "kind": "reminder",
                "title": "到了你设置的提醒日期",
                "text": event.title,
                "day": event.remind_on,
            }
        )
    for event in upcoming_deadlines(session, days=1, today=today):
        if event.id in seen or event.deadline_on is None:
            continue
        seen.add(event.id)
        remaining = (event.deadline_on - today).days
        when = (
            f"已过期 {abs(remaining)} 天"
            if remaining < 0
            else ("今天到期" if remaining == 0 else f"还有 {remaining} 天")
        )
        source = SOURCE_LABELS.get(event.deadline_source, "")
        items.append(
            {
                "event": event,
                "kind": "deadline",
                "title": f"{source}：{when}" if source else when,
                "text": event.title,
                "day": event.deadline_on,
            }
        )
    return items


# ------------------------------------------------------------------ 证据
def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 256), b""):
            digest.update(chunk)
    return digest.hexdigest()


def evidence_file_path(entry: Evidence) -> Path | None:
    name = entry.stored_path
    if not name:
        return None
    candidate = Path(name)
    if candidate.is_absolute() and candidate.exists():
        return candidate
    resolved = db.paths()["evidence"] / name
    return resolved if resolved.exists() else None


def import_evidence(
    session: Session,
    src: str | Path,
    *,
    category: str = "other",
    note: str = "",
    display_name: str | None = None,
    issue_ids: list[int] | None = None,
    event_ids: list[int] | None = None,
    added_on: dt.date | None = None,
) -> Evidence:
    """导入证据：复制原始文件到证据目录，记录 SHA-256，绝不改动原文件。"""
    src = Path(src)
    if not src.exists() or not src.is_file():
        raise FileNotFoundError(f"文件不存在：{src}")
    db.ensure_dirs()
    digest = _sha256(src)
    safe_name = "".join(c for c in src.name if c not in '\\/:*?"<>|') or "file"
    target_name = f"{digest[:10]}_{uuid.uuid4().hex[:8]}_{safe_name}"
    target = db.paths()["evidence"] / target_name
    shutil.copy2(src, target)
    # 复制后必须回头校验目标文件：磁盘满、写入中断、杀软隔离都会让副本损坏，
    # 只有核对副本的哈希，记录下来的 sha256 才真的代表"仓库里这份文件"。
    actual = _sha256(target)
    if actual != digest or target.stat().st_size != src.stat().st_size:
        with contextlib.suppress(OSError):
            target.unlink()
        raise OSError(f"证据文件复制后校验失败，未保存：{src.name}")
    entry = Evidence(
        display_name=(display_name or src.stem).strip(),
        original_name=src.name,
        stored_path=target_name,
        sha256=actual,
        size=target.stat().st_size,
        mime=mimetypes.guess_type(src.name)[0] or "application/octet-stream",
        category=category,
        note=note,
        added_on=added_on or dt.date.today(),
        verified_at=dt.datetime.now(),
    )
    session.add(entry)
    session.flush()
    for issue_id in issue_ids or []:
        issue = session.get(Issue, issue_id)
        if issue and issue not in entry.issues:
            entry.issues.append(issue)
    for event_id in event_ids or []:
        event = session.get(Event, event_id)
        if event and event not in entry.events:
            entry.events.append(event)
    session.flush()
    return entry


def update_evidence(session: Session, entry: Evidence, data: dict) -> Evidence:
    for field in ("display_name", "category", "note", "added_on"):
        if field in data:
            setattr(entry, field, data[field])
    session.flush()
    return entry


def delete_evidence(session: Session, entry: Evidence, *, remove_file: bool = False) -> None:
    entry.events.clear()
    entry.issues.clear()
    session.delete(entry)
    session.flush()
    if remove_file:
        path = evidence_file_path(entry)
        if path and path.exists():
            path.unlink()


def verify_evidence(entry: Evidence) -> tuple[bool, str]:
    path = evidence_file_path(entry)
    if not path:
        return False, "找不到原始文件（可能被移动或删除）"
    actual = _sha256(path)
    if actual != entry.sha256:
        return False, f"校验失败：当前文件指纹与登记时不一致（{actual[:12]}…）"
    return True, "校验通过：文件未发生变化"


def list_evidence(session: Session) -> list[Evidence]:
    stmt = select(Evidence).options(selectinload(Evidence.issues), selectinload(Evidence.events))
    return sorted(session.scalars(stmt), key=lambda e: (e.added_on, e.id), reverse=True)


def set_event_evidence(session: Session, event: Event, evidence_ids: list[int]) -> None:
    wanted = {int(i) for i in evidence_ids}
    current = {ev.id for ev in event.evidence}
    for entry in list(event.evidence):
        if entry.id not in wanted:
            event.evidence.remove(entry)
    for evidence_id in wanted - current:
        entry = session.get(Evidence, evidence_id)
        if entry is not None:
            event.evidence.append(entry)
    session.flush()


def set_issue_evidence(session: Session, issue: Issue, evidence_ids: list[int]) -> None:
    wanted = {int(i) for i in evidence_ids}
    current = {ev.id for ev in issue.evidence}
    for entry in list(issue.evidence):
        if entry.id not in wanted:
            issue.evidence.remove(entry)
    for evidence_id in wanted - current:
        entry = session.get(Evidence, evidence_id)
        if entry is not None:
            issue.evidence.append(entry)
    session.flush()


def set_evidence_issues(session: Session, entry: Evidence, issue_ids: list[int]) -> None:
    wanted = {int(i) for i in issue_ids}
    current = {issue.id for issue in entry.issues}
    for issue in list(entry.issues):
        if issue.id not in wanted:
            entry.issues.remove(issue)
    for issue_id in wanted - current:
        issue = session.get(Issue, issue_id)
        if issue is not None:
            entry.issues.append(issue)
    session.flush()


# ------------------------------------------------------------------ 文书
def create_document(session: Session, issue: Issue, doc_type: str, title: str, content: str) -> Document:
    doc = Document(issue_id=issue.id, doc_type=doc_type, title=title, content=content, status="draft")
    session.add(doc)
    session.flush()
    return doc


def update_document(session: Session, doc: Document, *, content: str | None = None, status: str | None = None) -> Document:
    if content is not None:
        doc.content = content
    if status is not None:
        doc.status = status
    session.flush()
    return doc


def delete_document(session: Session, doc: Document) -> None:
    session.delete(doc)
    session.flush()


def list_documents(session: Session, issue_id: int) -> list[Document]:
    return list(
        session.scalars(
            select(Document).where(Document.issue_id == issue_id).order_by(Document.updated_at.desc())
        )
    )


# ------------------------------------------------------------------ 概览
def overview(session: Session, today: dt.date | None = None) -> dict:
    today = today or dt.date.today()
    month_start = today.replace(day=1)
    month_end = (month_start + dt.timedelta(days=32)).replace(day=1) - dt.timedelta(days=1)
    return {
        "issues": int(session.scalar(select(func.count(Issue.id))) or 0),
        "events": int(session.scalar(select(func.count(Event.id))) or 0),
        "events_this_month": len(
            list_events(session, start=month_start, end=month_end)
        ),
        "evidence": int(session.scalar(select(func.count(Evidence.id))) or 0),
        "todos_due": len(due_todos(session, today=today)),
        "deadlines": len(upcoming_deadlines(session, days=SOON_DAYS, today=today)),
        "reminders": len(reminders_due(session, today=today)),
    }