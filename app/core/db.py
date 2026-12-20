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

"""数据库与会话管理，含前向兼容的增量迁移。

数据落在用户目录，不写程序目录：
    %LOCALAPPDATA%\\WorkRightsAssistant\\
        workright.db      业务数据
        evidence\\         证据原始文件（永不修改）
        backups\\          备份包
        exports\\          导出文件

测试或便携运行可用环境变量 WORKRIGHTS_HOME 覆盖整个目录。
"""

from __future__ import annotations

import contextlib
import datetime as dt
import os
import shutil
from pathlib import Path
from typing import Iterator, Optional

import platformdirs
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from .constants import SCHEMA_VERSION
from .models import Base, SchemaMeta, Setting

_ENGINE: Optional[Engine] = None
_SESSION_FACTORY: Optional[sessionmaker] = None


APP_DIR_NAME = "WorkRightsAssistant"


def app_home() -> Path:
    """数据根目录。

    WORKRIGHTS_HOME 优先（测试与便携运行依赖它）；否则交给 platformdirs，
    Windows 下等价于 %LOCALAPPDATA%\\WorkRightsAssistant，与旧实现逐字节一致。
    """
    override = os.environ.get("WORKRIGHTS_HOME")
    if override:
        return Path(override)
    return Path(platformdirs.user_data_dir(APP_DIR_NAME, appauthor=False, roaming=False))


def paths() -> dict[str, Path]:
    home = app_home()
    return {
        "home": home,
        "db": home / "workright.db",
        "evidence": home / "evidence",
        "backups": home / "backups",
        "exports": home / "exports",
    }


def ensure_dirs() -> None:
    for key, path in paths().items():
        if key == "db":
            path.parent.mkdir(parents=True, exist_ok=True)
        else:
            path.mkdir(parents=True, exist_ok=True)


def init_engine(url: str | None = None, *, echo: bool = False) -> Engine:
    """初始化全局引擎。传 url 便于测试使用临时数据库。"""
    global _ENGINE, _SESSION_FACTORY
    if _ENGINE is not None:
        _ENGINE.dispose()
    if url is None:
        ensure_dirs()
        url = f"sqlite:///{paths()['db'].as_posix()}"
    engine = create_engine(url, echo=echo, future=True)
    if url.startswith("sqlite"):
        with engine.connect() as conn:
            conn.execute(text("PRAGMA foreign_keys=ON"))
            conn.execute(text("PRAGMA journal_mode=WAL"))
    _ENGINE = engine
    _SESSION_FACTORY = sessionmaker(bind=engine, expire_on_commit=False, future=True)
    return engine


def get_engine() -> Engine:
    if _ENGINE is None:
        return init_engine()
    return _ENGINE


def get_session_factory() -> sessionmaker:
    if _SESSION_FACTORY is None:
        init_engine()
    assert _SESSION_FACTORY is not None
    return _SESSION_FACTORY


@contextlib.contextmanager
def session_scope() -> Iterator[Session]:
    session = get_session_factory()()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def open_session() -> Session:
    return get_session_factory()()


# ------------------------------------------------------------------ 迁移
# 只做加法：新增表、新增列、新增索引。不删除列，不改类型，不重建库。
_ADDITIVE_COLUMNS: dict[str, dict[str, str]] = {
    "issues": {
        "stage_note": "TEXT DEFAULT ''",
        "notes": "TEXT DEFAULT ''",
        "wage_actual": "VARCHAR(120) DEFAULT ''",
    },
    "events": {
        "remind_enabled": "BOOLEAN DEFAULT 0",
        "remind_on": "DATE",
        "deadline_source": "VARCHAR(20) DEFAULT ''",
        "completed_on": "DATE",
        "notice_on": "DATE",
    },
    "evidence": {
        "verified_at": "DATETIME",
        "mime": "VARCHAR(120) DEFAULT ''",
    },
}


def ensure_schema(engine: Engine | None = None) -> int:
    """建表并把老库缺的列补上，返回当前 schema 版本。"""
    engine = engine or get_engine()
    Base.metadata.create_all(engine)
    insp = inspect(engine)
    existing_tables = set(insp.get_table_names())
    with engine.begin() as conn:
        for table, columns in _ADDITIVE_COLUMNS.items():
            if table not in existing_tables:
                continue
            have = {c["name"] for c in insp.get_columns(table)}
            for name, ddl in columns.items():
                if name not in have:
                    conn.execute(text(f'ALTER TABLE {table} ADD COLUMN "{name}" {ddl}'))
        row = conn.execute(text("SELECT COUNT(*) FROM schema_meta")).scalar()
        applied = conn.execute(text("SELECT MAX(version) FROM schema_meta")).scalar() or 0
        if not row:
            conn.execute(
                text("INSERT INTO schema_meta (version, applied_at, note) VALUES (:v, :t, :n)"),
                {"v": SCHEMA_VERSION, "t": dt.datetime.now(), "n": "initial"},
            )
        elif int(applied) < SCHEMA_VERSION:
            # 只加列的迁移也要留痕，否则 MAX(version) 永远停在旧值，
            # 下次启动无法判断"这一步到底做过没有"。
            conn.execute(
                text("INSERT INTO schema_meta (version, applied_at, note) VALUES (:v, :t, :n)"),
                {"v": SCHEMA_VERSION, "t": dt.datetime.now(), "n": "migrate"},
            )
    return current_version(engine)


def current_version(engine: Engine | None = None) -> int:
    engine = engine or get_engine()
    with engine.connect() as conn:
        try:
            value = conn.execute(text("SELECT MAX(version) FROM schema_meta")).scalar()
        except Exception:
            return 0
    return int(value or 0)


# ------------------------------------------------------------------ 设置
DEFAULT_SETTINGS = {
    "theme": "classic_white",
    "nav_collapsed": "0",
    "timeline_collapsed": "0",
    "calendar_view": "month",
    "last_issue_id": "",
    "reminders_enabled": "1",
    "deadline_confirm_required": "1",
}


def get_setting(session: Session, key: str, default: str | None = None) -> str:
    row = session.get(Setting, key)
    if row is not None and row.value is not None:
        return row.value
    if default is not None:
        return default
    return DEFAULT_SETTINGS.get(key, "")


def set_setting(session: Session, key: str, value: str) -> None:
    row = session.get(Setting, key)
    if row is None:
        session.add(Setting(key=key, value=str(value)))
    else:
        row.value = str(value)
    session.flush()


def reset_database(engine: Engine | None = None) -> None:
    """仅供测试：删表重建。业务代码不得调用。"""
    engine = engine or get_engine()
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)


def backup_dir() -> Path:
    ensure_dirs()
    return paths()["backups"]


def close_all() -> None:
    """关闭全局引擎（测试与退出时使用）。"""
    global _ENGINE, _SESSION_FACTORY
    if _ENGINE is not None:
        _ENGINE.dispose()
    _ENGINE = None
    _SESSION_FACTORY = None


def copy_file_safe(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)