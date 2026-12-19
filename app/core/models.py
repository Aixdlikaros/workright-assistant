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

"""SQLAlchemy 数据模型。

设计要点
--------
1. 一个事件可以有六个不同含义的日期字段（发生/计划/完成/期限/通知/提醒），
   绝不用一个字段混装。
2. 事件与劳动问题是多对一，且允许 issue_id 为空（用户可以先记事件、后建问题）。
3. 证据与事件、证据与劳动问题都是多对多：一份证据可证明多个事件，
   一个事件也可以有多份证据；删事件只删关联行，永远不动原始文件。
4. 所有结构性变更通过 schema_version 与 ensure_schema() 做增量迁移，不重建数据库。
"""

from __future__ import annotations

import datetime as dt
from typing import Optional

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Table,
    Text,
    Column,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


def utcnow() -> dt.datetime:
    return dt.datetime.now().replace(microsecond=0)


issue_evidence = Table(
    "issue_evidence",
    Base.metadata,
    Column("issue_id", Integer, ForeignKey("issues.id", ondelete="CASCADE"), primary_key=True),
    Column("evidence_id", Integer, ForeignKey("evidence.id", ondelete="CASCADE"), primary_key=True),
)

event_evidence = Table(
    "event_evidence",
    Base.metadata,
    Column("event_id", Integer, ForeignKey("events.id", ondelete="CASCADE"), primary_key=True),
    Column("evidence_id", Integer, ForeignKey("evidence.id", ondelete="CASCADE"), primary_key=True),
)


class Issue(Base):
    """劳动问题。普通用户看到的是「我的劳动问题」，不是「案件」。"""

    __tablename__ = "issues"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    employer: Mapped[str] = mapped_column(String(200), default="")
    location: Mapped[str] = mapped_column(String(200), default="")
    position: Mapped[str] = mapped_column(String(120), default="")
    start_date: Mapped[Optional[dt.date]] = mapped_column(Date)
    end_date: Mapped[Optional[dt.date]] = mapped_column(Date)
    relation_status: Mapped[str] = mapped_column(String(20), default="unknown")
    wage_agreed: Mapped[str] = mapped_column(String(120), default="")
    wage_actual: Mapped[str] = mapped_column(String(120), default="")
    dispute_types: Mapped[str] = mapped_column(Text, default="")  # 逗号分隔的键
    dispute_summary: Mapped[str] = mapped_column(Text, default="")
    stage: Mapped[str] = mapped_column(String(30), default="collect")
    stage_note: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(20), default="open")
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    # 事件不随劳动问题一起删除：删除问题时只把 issue_id 置空，
    # 用户记录过的事实不能因为整理方式变化而消失。
    events: Mapped[list["Event"]] = relationship(
        back_populates="issue", cascade="save-update, merge", order_by="Event.id"
    )
    evidence: Mapped[list["Evidence"]] = relationship(
        secondary=issue_evidence, back_populates="issues"
    )
    documents: Mapped[list["Document"]] = relationship(
        back_populates="issue", cascade="all, delete-orphan"
    )

    @property
    def dispute_type_list(self) -> list[str]:
        return [x for x in (self.dispute_types or "").split(",") if x]

    @dispute_type_list.setter
    def dispute_type_list(self, values) -> None:
        self.dispute_types = ",".join(dict.fromkeys([v for v in values if v]))

    @property
    def dispute_text(self) -> str:
        from .constants import DISPUTE_LABELS

        names = [DISPUTE_LABELS.get(k, k) for k in self.dispute_type_list]
        return "、".join(names)


class Event(Base):
    """日历事件。五类事件共用一张表，用 kind 区分，日期字段各自独立。"""

    __tablename__ = "events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    issue_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("issues.id", ondelete="SET NULL"), index=True
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    kind: Mapped[str] = mapped_column(String(20), default="fact", index=True)
    category: Mapped[str] = mapped_column(String(40), default="")
    status: Mapped[str] = mapped_column(String(20), default="planned")

    occurred_on: Mapped[Optional[dt.date]] = mapped_column(Date, index=True)
    planned_on: Mapped[Optional[dt.date]] = mapped_column(Date, index=True)
    completed_on: Mapped[Optional[dt.date]] = mapped_column(Date)
    deadline_on: Mapped[Optional[dt.date]] = mapped_column(Date, index=True)
    notice_on: Mapped[Optional[dt.date]] = mapped_column(Date)
    remind_on: Mapped[Optional[dt.date]] = mapped_column(Date)
    remind_enabled: Mapped[bool] = mapped_column(Boolean, default=False)

    description: Mapped[str] = mapped_column(Text, default="")
    # 期限类事件的依据元数据（JSON 字符串）：依据条文、来源、起算日、算法、结果、
    # 特殊情况、是否经用户确认。法定期限与用户自定计划必须在界面上分开。
    deadline_meta: Mapped[str] = mapped_column(Text, default="")
    deadline_source: Mapped[str] = mapped_column(String(20), default="")

    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    issue: Mapped[Optional[Issue]] = relationship(back_populates="events")
    evidence: Mapped[list["Evidence"]] = relationship(
        secondary=event_evidence, back_populates="events"
    )

    __table_args__ = (Index("ix_events_issue_kind", "issue_id", "kind"),)


class Evidence(Base):
    """证据材料。数据库只存元数据，原始文件另存并做 SHA-256 校验。"""

    __tablename__ = "evidence"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    display_name: Mapped[str] = mapped_column(String(300), nullable=False)
    original_name: Mapped[str] = mapped_column(String(300), default="")
    stored_path: Mapped[str] = mapped_column(String(500), default="")
    sha256: Mapped[str] = mapped_column(String(64), default="", index=True)
    size: Mapped[int] = mapped_column(Integer, default=0)
    mime: Mapped[str] = mapped_column(String(120), default="")
    category: Mapped[str] = mapped_column(String(40), default="other")
    added_on: Mapped[dt.date] = mapped_column(Date, default=dt.date.today)
    note: Mapped[str] = mapped_column(Text, default="")
    verified_at: Mapped[Optional[dt.datetime]] = mapped_column(DateTime)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow)

    issues: Mapped[list[Issue]] = relationship(secondary=issue_evidence, back_populates="evidence")
    events: Mapped[list[Event]] = relationship(secondary=event_evidence, back_populates="evidence")


class Document(Base):
    """生成的文书。content 是用户确认过的正文，status 区分草稿与已确认。"""

    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    issue_id: Mapped[int] = mapped_column(ForeignKey("issues.id", ondelete="CASCADE"), index=True)
    doc_type: Mapped[str] = mapped_column(String(60), default="arbitration_application")
    title: Mapped[str] = mapped_column(String(200), default="")
    content: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(20), default="draft")
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    issue: Mapped[Issue] = relationship(back_populates="documents")


class Setting(Base):
    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[str] = mapped_column(Text, default="")


class SchemaMeta(Base):
    __tablename__ = "schema_meta"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    applied_at: Mapped[dt.datetime] = mapped_column(DateTime, default=utcnow)
    note: Mapped[str] = mapped_column(String(200), default="")